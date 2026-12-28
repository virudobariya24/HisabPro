import calendar
from datetime import date
from decimal import Decimal
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Transaction(models.Model):
    """Represents a single daily income or expense entry in Cash or Online mode."""

    INCOME = 'income'
    EXPENSE = 'expense'
    TYPE_CHOICES = [
        (INCOME, 'Income'),
        (EXPENSE, 'Expense'),
    ]

    CASH = 'cash'
    ONLINE = 'online'
    MODE_CHOICES = [
        (CASH, 'Cash'),
        (ONLINE, 'Online'),
    ]

    date = models.DateField(default=timezone.localdate, db_index=True)
    transaction_type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    payment_mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    category = models.CharField(max_length=60)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self) -> str:
        return f"{self.date} | {self.get_transaction_type_display()} ({self.get_payment_mode_display()}) - ₹{self.amount}"


class Investment(models.Model):
    """Represents an investment entry in the My Investment portfolio."""

    CATEGORY_CHOICES = [
        ('sip', 'SIP'),
        ('stocks', 'Share'),
        ('fd', 'Fixed Deposit (FD)'),
        ('gold', 'Gold'),
        ('ppf', 'PPF / Govt Scheme'),
        ('crypto', 'Crypto'),
        ('real_estate', 'Real Estate'),
        ('other', 'Other'),
    ]

    ACTIVE = 'active'
    CLOSED = 'closed'
    STATUS_CHOICES = [
        (ACTIVE, 'Active'),
        (CLOSED, 'Closed / Redeemed'),
    ]

    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='sip')
    invested_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    monthly_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    extra_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    share_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    current_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    investment_date = models.DateField(default=timezone.localdate)
    auto_monthly = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=ACTIVE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-investment_date', '-created_at']

    def __str__(self) -> str:
        return f"{self.name} ({self.get_category_display()}) - ₹{self.invested_amount}"

    @property
    def sip_installments(self) -> int:
        """Number of non-skipped monthly SIP installments elapsed from investment_date through today."""
        if self.category != 'sip':
            return 0
        today = timezone.localdate()
        start = self.investment_date
        if start > today:
            return 0
        skipped = {(s.month.year, s.month.month) for s in self.skipped_months.all()}
        count = 0
        y, m = start.year, start.month
        while (y, m) <= (today.year, today.month):
            last_day = calendar.monthrange(y, m)[1]
            due_date = date(y, m, min(start.day, last_day))
            if start <= due_date <= today and (y, m) not in skipped:
                count += 1
            if m == 12:
                y += 1
                m = 1
            else:
                m += 1
        return count

    @property
    def effective_invested_amount(self) -> Decimal:
        """Total invested amount, summing across SIP step-ups, skipping skipped months, plus extra_amount."""
        if self.category == 'sip' and self.auto_monthly and self.monthly_amount:
            today = timezone.localdate()
            start = self.investment_date
            if start > today:
                return (self.extra_amount or Decimal('0.00')).quantize(Decimal('0.01'))

            skipped = {(s.month.year, s.month.month) for s in self.skipped_months.all()}
            revisions = list(self.revisions.order_by('effective_date', 'id'))
            total = Decimal('0.00')
            y, m = start.year, start.month
            while (y, m) <= (today.year, today.month):
                last_day = calendar.monthrange(y, m)[1]
                due_date = date(y, m, min(start.day, last_day))
                if start <= due_date <= today and (y, m) not in skipped:
                    if revisions:
                        amt = revisions[0].monthly_amount
                        for rev in revisions:
                            if rev.effective_date <= due_date:
                                amt = rev.monthly_amount
                            else:
                                break
                    else:
                        amt = self.monthly_amount
                    total += amt
                if m == 12:
                    y += 1
                    m = 1
                else:
                    m += 1
            return (total + (self.extra_amount or Decimal('0.00'))).quantize(Decimal('0.01'))
        return self.invested_amount

    @property
    def profit_loss(self) -> Decimal:
        return self.current_value - self.invested_amount

    @property
    def return_percent(self) -> Decimal:
        if self.invested_amount <= 0:
            return Decimal('0.00')
        return ((self.current_value - self.invested_amount) / self.invested_amount) * Decimal('100')


class SipRevision(models.Model):
    """Tracks historical monthly amount changes (step-ups) for a SIP."""

    investment = models.ForeignKey(Investment, on_delete=models.CASCADE, related_name='revisions')
    effective_date = models.DateField(default=timezone.localdate)
    monthly_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )

    class Meta:
        ordering = ['effective_date', 'id']

    def __str__(self) -> str:
        return f"{self.investment.name}: ₹{self.monthly_amount}/mo from {self.effective_date}"


class SipSkippedMonth(models.Model):
    """Tracks specific months skipped for a SIP."""

    investment = models.ForeignKey(Investment, on_delete=models.CASCADE, related_name='skipped_months')
    month = models.DateField(help_text="First day of the skipped month (YYYY-MM-01)")

    class Meta:
        ordering = ['month']
        unique_together = ('investment', 'month')

    def __str__(self) -> str:
        return f"{self.investment.name}: skipped {self.month.strftime('%b %Y')}"
