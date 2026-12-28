from collections import OrderedDict
from decimal import Decimal

from django.contrib import messages
from django.db.models import Case, DecimalField, F, Sum, Value, When
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .exports import (
    build_hisab_excel,
    build_hisab_pdf,
    build_investments_excel,
    build_investments_pdf,
)
from .forms import InvestmentForm, TransactionForm
from .models import Investment, SipRevision, SipSkippedMonth, Transaction


ZERO = Value(Decimal('0.00'), output_field=DecimalField(max_digits=12, decimal_places=2))


def _get_balance_summary():
    """Return overall Cash, Online, and Total balance aggregates."""
    agg = Transaction.objects.aggregate(
        cash_income=Coalesce(
            Sum(Case(
                When(payment_mode=Transaction.CASH, transaction_type=Transaction.INCOME, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
        cash_expense=Coalesce(
            Sum(Case(
                When(payment_mode=Transaction.CASH, transaction_type=Transaction.EXPENSE, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
        online_income=Coalesce(
            Sum(Case(
                When(payment_mode=Transaction.ONLINE, transaction_type=Transaction.INCOME, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
        online_expense=Coalesce(
            Sum(Case(
                When(payment_mode=Transaction.ONLINE, transaction_type=Transaction.EXPENSE, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
    )

    total_cash = agg['cash_income'] - agg['cash_expense']
    total_online = agg['online_income'] - agg['online_expense']
    return {
        'cash_income': agg['cash_income'],
        'cash_expense': agg['cash_expense'],
        'total_cash': total_cash,
        'online_income': agg['online_income'],
        'online_expense': agg['online_expense'],
        'total_online': total_online,
        'total_balance': total_cash + total_online,
        'total_income': agg['cash_income'] + agg['online_income'],
        'total_expense': agg['cash_expense'] + agg['online_expense'],
    }


def _group_transactions_by_day(queryset):
    """Group transactions by date (descending) with daily income, expense, and net totals."""
    days = OrderedDict()
    for tx in queryset:
        if tx.date not in days:
            days[tx.date] = {
                'date': tx.date,
                'income': Decimal('0.00'),
                'expense': Decimal('0.00'),
                'cash_net': Decimal('0.00'),
                'online_net': Decimal('0.00'),
                'transactions': [],
            }
        bucket = days[tx.date]
        bucket['transactions'].append(tx)
        signed_amount = tx.amount if tx.transaction_type == Transaction.INCOME else -tx.amount
        if tx.transaction_type == Transaction.INCOME:
            bucket['income'] += tx.amount
        else:
            bucket['expense'] += tx.amount

        if tx.payment_mode == Transaction.CASH:
            bucket['cash_net'] += signed_amount
        else:
            bucket['online_net'] += signed_amount

    for bucket in days.values():
        bucket['net'] = bucket['income'] - bucket['expense']

    return list(days.values())


def _filter_transactions(request):
    """Apply GET filters (date, month, mode, type) to Transaction queryset and return (qs, filters, label)."""
    qs = Transaction.objects.all()
    filter_date = request.GET.get('date', '').strip()
    filter_month = request.GET.get('month', '').strip()
    filter_mode = request.GET.get('mode', '').strip()
    filter_type = request.GET.get('type', '').strip()

    label_parts = []
    if filter_date:
        qs = qs.filter(date=filter_date)
        label_parts.append(f"Date: {filter_date}")
    elif filter_month and '-' in filter_month:
        parts = filter_month.split('-', 1)
        if parts[0].isdigit() and parts[1].isdigit():
            qs = qs.filter(date__year=int(parts[0]), date__month=int(parts[1]))
            label_parts.append(f"Month: {filter_month}")

    if filter_mode in (Transaction.CASH, Transaction.ONLINE):
        qs = qs.filter(payment_mode=filter_mode)
        label_parts.append(f"Mode: {filter_mode.title()}")
    if filter_type in (Transaction.INCOME, Transaction.EXPENSE):
        qs = qs.filter(transaction_type=filter_type)
        label_parts.append(f"Type: {filter_type.title()}")

    filters = {
        'date': filter_date,
        'month': filter_month,
        'mode': filter_mode,
        'type': filter_type,
    }
    label = ', '.join(label_parts) if label_parts else 'All Records'
    return qs, filters, label


def dashboard(request):
    """Daily Hisab dashboard: Cash & Online balances, quick add form, and day-wise ledger."""
    if request.method == 'POST':
        form = TransactionForm(request.POST)
        if form.is_valid():
            tx = form.save()
            messages.success(
                request,
                f"Added {tx.get_transaction_type_display()} ({tx.get_payment_mode_display()}) of ₹{tx.amount} for {tx.date}.",
            )
            return redirect('tracker:dashboard')
    else:
        form = TransactionForm(initial={
            'date': timezone.localdate(),
            'transaction_type': Transaction.EXPENSE,
            'payment_mode': Transaction.CASH,
        })

    qs, filters, _ = _filter_transactions(request)

    daily_groups = _group_transactions_by_day(qs)
    balances = _get_balance_summary()

    today = timezone.localdate()
    today_agg = Transaction.objects.filter(date=today).aggregate(
        income=Coalesce(
            Sum(Case(
                When(transaction_type=Transaction.INCOME, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
        expense=Coalesce(
            Sum(Case(
                When(transaction_type=Transaction.EXPENSE, then='amount'),
                default=ZERO,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )),
            ZERO,
        ),
    )

    active_investments = Investment.objects.filter(status=Investment.ACTIVE)
    inv_invested_total = sum(
        (inv.effective_invested_amount for inv in active_investments),
        Decimal('0.00'),
    )
    inv_current_total = sum(
        (inv.current_value for inv in active_investments),
        Decimal('0.00'),
    )

    context = {
        'form': form,
        'balances': balances,
        'today': today,
        'today_income': today_agg['income'],
        'today_expense': today_agg['expense'],
        'daily_groups': daily_groups,
        'inv_invested': inv_invested_total,
        'inv_current': inv_current_total,
        'filters': filters,
    }
    return render(request, 'tracker/dashboard.html', context)


def export_hisab_excel(request):
    """Download filtered (or all) Daily Hisab transactions as Excel."""
    qs, _, label = _filter_transactions(request)
    return build_hisab_excel(list(qs), label)


def export_hisab_pdf(request):
    """Download filtered (or all) Daily Hisab transactions as PDF."""
    qs, _, label = _filter_transactions(request)
    return build_hisab_pdf(list(qs), label)


def edit_transaction(request, pk):
    """Edit an existing daily transaction."""
    tx = get_object_or_404(Transaction, pk=pk)
    if request.method == 'POST':
        form = TransactionForm(request.POST, instance=tx)
        if form.is_valid():
            form.save()
            messages.success(request, "Transaction updated successfully.")
            return redirect('tracker:dashboard')
    else:
        form = TransactionForm(instance=tx)

    return render(request, 'tracker/edit_transaction.html', {'form': form, 'tx': tx})


@require_POST
def quick_add_balance(request):
    """Quickly add an amount directly to Cash or Online for today."""
    mode = request.POST.get('payment_mode', '').strip()
    tx_type = request.POST.get('transaction_type', Transaction.INCOME).strip()
    raw_amount = request.POST.get('amount', '').strip()
    note = request.POST.get('note', '').strip()

    if mode not in (Transaction.CASH, Transaction.ONLINE):
        messages.error(request, "Invalid payment mode.")
        return redirect('tracker:dashboard')

    if tx_type not in (Transaction.INCOME, Transaction.EXPENSE):
        tx_type = Transaction.INCOME

    try:
        amount = Decimal(raw_amount)
    except Exception:
        messages.error(request, "Please enter a valid amount.")
        return redirect('tracker:dashboard')

    if amount <= 0:
        messages.error(request, "Amount must be greater than 0.")
        return redirect('tracker:dashboard')

    tx = Transaction.objects.create(
        date=timezone.localdate(),
        transaction_type=tx_type,
        payment_mode=mode,
        category='Quick Add',
        amount=amount,
        note=note or f"Quick {tx_type} ({mode})",
    )
    messages.success(
        request,
        f"Added ₹{tx.amount} to {tx.get_payment_mode_display()} ({tx.get_transaction_type_display()}).",
    )
    return redirect('tracker:dashboard')


@require_POST
def delete_transaction(request, pk):
    """Delete a transaction."""
    tx = get_object_or_404(Transaction, pk=pk)
    tx.delete()
    messages.success(request, "Transaction deleted.")
    return redirect('tracker:dashboard')


def investments(request):
    """My Investment section: portfolio summary, add investment, and list."""
    if request.method == 'POST':
        form = InvestmentForm(request.POST)
        if form.is_valid():
            inv = form.save(commit=False)
            inv.current_value = inv.invested_amount
            inv.save()
            if inv.category == 'sip' and inv.monthly_amount:
                SipRevision.objects.create(
                    investment=inv,
                    effective_date=inv.investment_date,
                    monthly_amount=inv.monthly_amount,
                )
            messages.success(request, f"Investment '{inv.name}' added.")
            return redirect('tracker:investments')
    else:
        form = InvestmentForm(initial={
            'investment_date': timezone.localdate(),
            'auto_monthly': True,
        })

    qs = Investment.objects.all()
    filter_category = request.GET.get('category', '').strip()
    filter_status = request.GET.get('status', '').strip()

    if filter_category:
        qs = qs.filter(category=filter_category)
    if filter_status in (Investment.ACTIVE, Investment.CLOSED):
        qs = qs.filter(status=filter_status)

    sip_investments = list(qs.filter(category='sip').prefetch_related('revisions', 'skipped_months'))
    share_investments = list(qs.filter(category='stocks'))
    other_investments = list(qs.exclude(category__in=['sip', 'stocks']))

    sip_total = sum((inv.effective_invested_amount for inv in sip_investments), Decimal('0.00'))
    share_total = sum((inv.effective_invested_amount for inv in share_investments), Decimal('0.00'))
    other_total = sum((inv.effective_invested_amount for inv in other_investments), Decimal('0.00'))

    all_investments = list(Investment.objects.all())
    total_invested = sum((inv.effective_invested_amount for inv in all_investments), Decimal('0.00'))
    total_current = sum((inv.current_value for inv in all_investments), Decimal('0.00'))
    total_pnl = total_current - total_invested
    total_return_pct = (
        ((total_pnl / total_invested) * Decimal('100'))
        if total_invested > 0
        else Decimal('0.00')
    )

    context = {
        'form': form,
        'investments': qs,
        'sip_investments': sip_investments,
        'sip_total': sip_total,
        'share_investments': share_investments,
        'share_total': share_total,
        'other_investments': other_investments,
        'other_total': other_total,
        'total_invested': total_invested,
        'total_current': total_current,
        'total_pnl': total_pnl,
        'total_return_pct': total_return_pct,
        'active_count': Investment.objects.filter(status=Investment.ACTIVE).count(),
        'today': timezone.localdate(),
        'category_choices': Investment.CATEGORY_CHOICES,
        'filters': {
            'category': filter_category,
            'status': filter_status,
        },
    }
    return render(request, 'tracker/investments.html', context)


def edit_investment(request, pk):
    """Edit an existing investment entry."""
    inv = get_object_or_404(Investment, pk=pk)
    if request.method == 'POST':
        form = InvestmentForm(request.POST, instance=inv)
        if form.is_valid():
            inv = form.save(commit=False)
            inv.current_value = inv.invested_amount
            inv.save()
            if inv.category == 'sip' and inv.monthly_amount:
                if inv.revisions.count() <= 1:
                    inv.revisions.all().delete()
                    SipRevision.objects.create(
                        investment=inv,
                        effective_date=inv.investment_date,
                        monthly_amount=inv.monthly_amount,
                    )
            messages.success(request, f"Investment '{inv.name}' updated.")
            return redirect('tracker:investments')
    else:
        form = InvestmentForm(instance=inv)

    return render(request, 'tracker/edit_investment.html', {'form': form, 'inv': inv})


@require_POST
def quick_update_investment(request, pk):
    """Quickly update SIP (monthly amount, start date, auto_monthly) or Share (price, qty)."""
    inv = get_object_or_404(Investment, pk=pk)

    if inv.category == 'sip':
        raw_monthly = request.POST.get('monthly_amount', '').strip()
        raw_eff_date = request.POST.get('effective_date', '').strip()
        raw_extra = request.POST.get('add_extra', '').strip()
        auto_monthly = request.POST.get('auto_monthly') == 'on'

        try:
            monthly = Decimal(raw_monthly)
        except Exception:
            messages.error(request, "Please enter a valid monthly amount.")
            return redirect('tracker:investments')

        if monthly <= 0:
            messages.error(request, "Monthly amount must be greater than 0.")
            return redirect('tracker:investments')

        extra_added = Decimal('0.00')
        if raw_extra:
            try:
                extra_added = Decimal(raw_extra)
            except Exception:
                messages.error(request, "Please enter a valid extra amount.")
                return redirect('tracker:investments')
            if extra_added < 0:
                messages.error(request, "Extra amount cannot be negative.")
                return redirect('tracker:investments')

        eff_date = timezone.localdate()
        if raw_eff_date:
            from datetime import date as dt_date
            try:
                eff_date = dt_date.fromisoformat(raw_eff_date)
            except ValueError:
                messages.error(request, "Please enter a valid effective date.")
                return redirect('tracker:investments')

        if not inv.revisions.exists() and inv.monthly_amount:
            SipRevision.objects.create(
                investment=inv,
                effective_date=inv.investment_date,
                monthly_amount=inv.monthly_amount,
            )

        if monthly != inv.monthly_amount or not inv.revisions.exists():
            SipRevision.objects.update_or_create(
                investment=inv,
                effective_date=eff_date,
                defaults={'monthly_amount': monthly},
            )

        inv.monthly_amount = monthly
        inv.invested_amount = monthly
        inv.current_value = monthly
        inv.extra_amount = (inv.extra_amount or Decimal('0.00')) + extra_added
        inv.auto_monthly = auto_monthly
        inv.save()
        messages.success(
            request,
            f"SIP '{inv.name}' updated. Total Invested: ₹{inv.effective_invested_amount}.",
        )
    elif inv.category == 'stocks':
        raw_price = request.POST.get('share_price', '').strip()
        raw_qty = request.POST.get('quantity', '').strip()
        try:
            price = Decimal(raw_price)
            qty = Decimal(raw_qty)
        except Exception:
            messages.error(request, "Please enter valid share price and quantity.")
            return redirect('tracker:investments')

        if price <= 0 or qty <= 0:
            messages.error(request, "Price and quantity must be greater than 0.")
            return redirect('tracker:investments')

        total = (price * qty).quantize(Decimal('0.01'))
        inv.share_price = price
        inv.quantity = qty
        inv.invested_amount = total
        inv.current_value = total
        inv.save()
        messages.success(request, f"Share '{inv.name}' updated (Total: ₹{inv.invested_amount}).")

    return redirect('tracker:investments')


@require_POST
def skip_sip_month(request, pk):
    """Skip a specific month (YYYY-MM) for a SIP."""
    inv = get_object_or_404(Investment, pk=pk, category='sip')
    raw_month = request.POST.get('skip_month', '').strip()
    today = timezone.localdate()

    if raw_month and '-' in raw_month:
        parts = raw_month.split('-', 1)
        if parts[0].isdigit() and parts[1].isdigit():
            from datetime import date as dt_date
            try:
                month_date = dt_date(int(parts[0]), int(parts[1]), 1)
            except ValueError:
                messages.error(request, "Invalid month selected.")
                return redirect('tracker:investments')
        else:
            messages.error(request, "Invalid month selected.")
            return redirect('tracker:investments')
    else:
        month_date = today.replace(day=1)

    _, created = SipSkippedMonth.objects.get_or_create(investment=inv, month=month_date)
    if created:
        messages.success(request, f"Skipped {month_date.strftime('%b %Y')} for '{inv.name}'.")
    else:
        messages.info(request, f"{month_date.strftime('%b %Y')} is already skipped for '{inv.name}'.")
    return redirect('tracker:investments')


@require_POST
def unskip_sip_month(request, pk, skip_id):
    """Restore a previously skipped month for a SIP."""
    skip = get_object_or_404(SipSkippedMonth, pk=skip_id, investment_id=pk)
    label = skip.month.strftime('%b %Y')
    skip.delete()
    messages.success(request, f"Restored {label} for SIP.")
    return redirect('tracker:investments')


@require_POST
def delete_investment(request, pk):
    """Delete an investment entry."""
    inv = get_object_or_404(Investment, pk=pk)
    inv.delete()
    messages.success(request, "Investment deleted.")
    return redirect('tracker:investments')


def _filtered_investment_lists(request):
    qs = Investment.objects.all()
    filter_category = request.GET.get('category', '').strip()
    filter_status = request.GET.get('status', '').strip()
    if filter_category:
        qs = qs.filter(category=filter_category)
    if filter_status in (Investment.ACTIVE, Investment.CLOSED):
        qs = qs.filter(status=filter_status)

    sip_list = list(qs.filter(category='sip').prefetch_related('revisions', 'skipped_months'))
    share_list = list(qs.filter(category='stocks'))
    other_list = list(qs.exclude(category__in=['sip', 'stocks']))
    return sip_list, share_list, other_list


def export_investments_excel(request):
    """Download My Investment (SIP, Share, Other) as Excel."""
    sip_list, share_list, other_list = _filtered_investment_lists(request)
    return build_investments_excel(sip_list, share_list, other_list)


def export_investments_pdf(request):
    """Download My Investment (SIP, Share, Other) as PDF."""
    sip_list, share_list, other_list = _filtered_investment_lists(request)
    return build_investments_pdf(sip_list, share_list, other_list)
