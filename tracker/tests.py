from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import Investment, Transaction


class DailyHisabTests(TestCase):
    def test_cash_and_online_balances_and_daywise_grouping(self):
        Transaction.objects.create(
            date=date(2026, 12, 27),
            transaction_type=Transaction.INCOME,
            payment_mode=Transaction.CASH,
            category='Business',
            amount=Decimal('5000.00'),
        )
        Transaction.objects.create(
            date=date(2026, 12, 27),
            transaction_type=Transaction.EXPENSE,
            payment_mode=Transaction.CASH,
            category='Food',
            amount=Decimal('350.00'),
        )
        Transaction.objects.create(
            date=date(2026, 12, 28),
            transaction_type=Transaction.INCOME,
            payment_mode=Transaction.ONLINE,
            category='Salary',
            amount=Decimal('15000.00'),
        )
        Transaction.objects.create(
            date=date(2026, 12, 28),
            transaction_type=Transaction.EXPENSE,
            payment_mode=Transaction.ONLINE,
            category='Bills',
            amount=Decimal('1200.00'),
        )

        response = self.client.get(reverse('tracker:dashboard'))
        self.assertEqual(response.status_code, 200)

        balances = response.context['balances']
        self.assertEqual(balances['total_cash'], Decimal('4650.00'))
        self.assertEqual(balances['total_online'], Decimal('13800.00'))
        self.assertEqual(balances['total_balance'], Decimal('18450.00'))

        daily_groups = response.context['daily_groups']
        self.assertEqual(len(daily_groups), 2)
        self.assertEqual(daily_groups[0]['date'], date(2026, 12, 28))
        self.assertEqual(daily_groups[0]['net'], Decimal('13800.00'))
        self.assertEqual(daily_groups[1]['date'], date(2026, 12, 27))
        self.assertEqual(daily_groups[1]['net'], Decimal('4650.00'))

    def test_add_edit_delete_transaction(self):
        res = self.client.post(reverse('tracker:dashboard'), {
            'date': '2026-12-28',
            'transaction_type': Transaction.EXPENSE,
            'payment_mode': Transaction.CASH,
            'category': 'Petrol',
            'amount': '500.00',
            'note': 'Bike fuel',
        })
        self.assertEqual(res.status_code, 302)
        tx = Transaction.objects.get()
        self.assertEqual(tx.category, 'Petrol')

        edit_res = self.client.post(reverse('tracker:edit_transaction', args=[tx.pk]), {
            'date': '2026-12-28',
            'transaction_type': Transaction.EXPENSE,
            'payment_mode': Transaction.ONLINE,
            'category': 'Petrol',
            'amount': '600.00',
            'note': 'Bike fuel UPI',
        })
        self.assertEqual(edit_res.status_code, 302)
        tx.refresh_from_db()
        self.assertEqual(tx.payment_mode, Transaction.ONLINE)
        self.assertEqual(tx.amount, Decimal('600.00'))

        del_res = self.client.post(reverse('tracker:delete_transaction', args=[tx.pk]))
        self.assertEqual(del_res.status_code, 302)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_quick_add_cash_and_online(self):
        res_cash = self.client.post(reverse('tracker:quick_add_balance'), {
            'payment_mode': Transaction.CASH,
            'transaction_type': Transaction.INCOME,
            'amount': '1000.00',
        })
        self.assertEqual(res_cash.status_code, 302)

        res_online = self.client.post(reverse('tracker:quick_add_balance'), {
            'payment_mode': Transaction.ONLINE,
            'transaction_type': Transaction.INCOME,
            'amount': '2500.00',
        })
        self.assertEqual(res_online.status_code, 302)

        dashboard = self.client.get(reverse('tracker:dashboard'))
        balances = dashboard.context['balances']
        self.assertEqual(balances['total_cash'], Decimal('1000.00'))
        self.assertEqual(balances['total_online'], Decimal('2500.00'))
        self.assertEqual(balances['total_balance'], Decimal('3500.00'))


class InvestmentTests(TestCase):
    def test_sip_and_share_investments(self):
        # SIP with Start Date and Monthly Investment (3 months elapsed: Oct, Nov, Dec)
        res_sip = self.client.post(reverse('tracker:investments'), {
            'name': 'Nifty 50 SIP',
            'category': 'sip',
            'monthly_amount': '100.00',
            'investment_date': '2026-10-01',
            'auto_monthly': 'on',
            'status': 'active',
            'notes': 'Monthly SIP',
        })
        self.assertEqual(res_sip.status_code, 302)
        sip = Investment.objects.get(category='sip')
        self.assertEqual(sip.monthly_amount, Decimal('100.00'))
        self.assertTrue(sip.auto_monthly)
        self.assertEqual(sip.sip_installments, 3)
        self.assertEqual(sip.effective_invested_amount, Decimal('300.00'))

        # Share with Price and Quantity (auto-calculates invested_amount)
        res_share = self.client.post(reverse('tracker:investments'), {
            'name': 'Tata Motors',
            'category': 'stocks',
            'share_price': '850.00',
            'quantity': '10',
            'investment_date': '2026-12-10',
            'status': 'active',
            'notes': 'Long term',
        })
        self.assertEqual(res_share.status_code, 302)
        share = Investment.objects.get(category='stocks')
        self.assertEqual(share.share_price, Decimal('850.00'))
        self.assertEqual(share.quantity, Decimal('10'))
        self.assertEqual(share.invested_amount, Decimal('8500.00'))

        page = self.client.get(reverse('tracker:investments'))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['total_invested'], Decimal('8800.00'))
        self.assertEqual(len(page.context['sip_investments']), 1)
        self.assertEqual(len(page.context['share_investments']), 1)

        # Updating SIP from 100 to 200 updates monthly_amount and effective_invested_amount (3 * 200 = 600)
        edit_res = self.client.post(reverse('tracker:edit_investment', args=[sip.pk]), {
            'name': 'Nifty 50 SIP',
            'category': 'sip',
            'monthly_amount': '200.00',
            'invested_amount': '100.00',
            'investment_date': '2026-10-01',
            'auto_monthly': 'on',
            'status': 'active',
            'notes': 'Stepped up SIP',
        })
        self.assertEqual(edit_res.status_code, 302)
        sip.refresh_from_db()
        self.assertEqual(sip.monthly_amount, Decimal('200.00'))
        self.assertEqual(sip.invested_amount, Decimal('200.00'))
        self.assertEqual(sip.effective_invested_amount, Decimal('600.00'))

        # Quick update SIP: started 2025-01-01 at 100/mo, stepped up 2026-01-01 to 200/mo
        # Note: create a 2025 SIP to verify 12*100 + 12*200 = 3600
        res_2025 = self.client.post(reverse('tracker:investments'), {
            'name': 'StepUp SIP',
            'category': 'sip',
            'monthly_amount': '100.00',
            'investment_date': '2025-01-01',
            'auto_monthly': 'on',
            'status': 'active',
        })
        self.assertEqual(res_2025.status_code, 302)
        stepup_sip = Investment.objects.get(name='StepUp SIP')
        q_stepup = self.client.post(reverse('tracker:quick_update_investment', args=[stepup_sip.pk]), {
            'monthly_amount': '200.00',
            'effective_date': '2026-01-01',
            'auto_monthly': 'on',
        })
        self.assertEqual(q_stepup.status_code, 302)
        stepup_sip.refresh_from_db()
        # 2025: 12 * 100 = 1200; 2026: 12 * 200 = 2400 -> Total = 3600
        self.assertEqual(stepup_sip.effective_invested_amount, Decimal('3600.00'))

        # Add extra ₹200 separately to this SIP -> 3600 + 200 = 3800
        q_extra = self.client.post(reverse('tracker:quick_update_investment', args=[stepup_sip.pk]), {
            'monthly_amount': '200.00',
            'effective_date': '2026-12-28',
            'add_extra': '200.00',
            'auto_monthly': 'on',
        })
        self.assertEqual(q_extra.status_code, 302)
        stepup_sip.refresh_from_db()
        self.assertEqual(stepup_sip.extra_amount, Decimal('200.00'))
        self.assertEqual(stepup_sip.effective_invested_amount, Decimal('3800.00'))

        # Skip June 2025 (₹100) -> 3800 - 100 = 3700, installments = 23
        skip_res = self.client.post(reverse('tracker:skip_sip_month', args=[stepup_sip.pk]), {
            'skip_month': '2025-06',
        })
        self.assertEqual(skip_res.status_code, 302)
        self.assertEqual(stepup_sip.sip_installments, 23)
        self.assertEqual(stepup_sip.effective_invested_amount, Decimal('3700.00'))

        # Unskip June 2025 -> back to 3800, installments = 24
        skip_obj = stepup_sip.skipped_months.get()
        unskip_res = self.client.post(reverse('tracker:unskip_sip_month', args=[stepup_sip.pk, skip_obj.pk]))
        self.assertEqual(unskip_res.status_code, 302)
        self.assertEqual(stepup_sip.sip_installments, 24)
        self.assertEqual(stepup_sip.effective_invested_amount, Decimal('3800.00'))

        q_share = self.client.post(reverse('tracker:quick_update_investment', args=[share.pk]), {
            'share_price': '900.00',
            'quantity': '12',
        })
        self.assertEqual(q_share.status_code, 302)
        share.refresh_from_db()
        self.assertEqual(share.invested_amount, Decimal('10800.00'))

        del_res = self.client.post(reverse('tracker:delete_investment', args=[sip.pk]))
        self.assertEqual(del_res.status_code, 302)
        self.assertEqual(Investment.objects.count(), 2)


class ExportTests(TestCase):
    def test_hisab_and_investment_exports(self):
        Transaction.objects.create(
            date=date(2026, 12, 28),
            transaction_type=Transaction.INCOME,
            payment_mode=Transaction.CASH,
            category='Salary',
            amount=Decimal('5000.00'),
        )
        Transaction.objects.create(
            date=date(2026, 12, 28),
            transaction_type=Transaction.EXPENSE,
            payment_mode=Transaction.ONLINE,
            category='Food',
            amount=Decimal('250.00'),
        )
        Investment.objects.create(
            name='Nifty SIP',
            category='sip',
            invested_amount=Decimal('1000.00'),
            monthly_amount=Decimal('1000.00'),
            investment_date=date(2026, 12, 1),
        )

        # Unfiltered & filtered Hisab exports
        r1 = self.client.get(reverse('tracker:export_hisab_excel'))
        self.assertEqual(r1.status_code, 200)
        self.assertIn('spreadsheetml', r1['Content-Type'])

        r2 = self.client.get(reverse('tracker:export_hisab_pdf') + '?mode=cash')
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2['Content-Type'], 'application/pdf')

        # Investment exports
        r3 = self.client.get(reverse('tracker:export_investments_excel'))
        self.assertEqual(r3.status_code, 200)
        self.assertIn('spreadsheetml', r3['Content-Type'])

        r4 = self.client.get(reverse('tracker:export_investments_pdf'))
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4['Content-Type'], 'application/pdf')
