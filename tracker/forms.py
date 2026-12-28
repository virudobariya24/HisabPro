from decimal import Decimal
from django import forms
from .models import Transaction, Investment


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ['date', 'transaction_type', 'payment_mode', 'category', 'amount', 'note']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'transaction_type': forms.RadioSelect(),
            'payment_mode': forms.RadioSelect(),
            'category': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'e.g. Tea, Petrol, Salary, Groceries',
                'list': 'category-suggestions',
            }),
            'amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0.00',
            }),
            'note': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Optional note',
            }),
        }


class InvestmentForm(forms.ModelForm):
    invested_amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-input',
            'step': '0.01',
            'min': '0.01',
            'placeholder': '0.00',
        }),
    )

    class Meta:
        model = Investment
        fields = [
            'name',
            'category',
            'invested_amount',
            'monthly_amount',
            'share_price',
            'quantity',
            'investment_date',
            'auto_monthly',
            'status',
            'notes',
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'e.g. Nifty 50 SIP, Tata Motors',
            }),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'monthly_amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0.00',
            }),
            'share_price': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0.00',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
                'placeholder': 'e.g. 10',
            }),
            'investment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 2,
                'placeholder': 'Optional notes',
            }),
        }

    def clean(self):
        cleaned = super().clean()
        category = cleaned.get('category')
        invested = cleaned.get('invested_amount')
        monthly = cleaned.get('monthly_amount')
        price = cleaned.get('share_price')
        qty = cleaned.get('quantity')

        if category == 'sip':
            if not monthly or monthly <= 0:
                self.add_error('monthly_amount', 'Enter a valid monthly investment amount.')
            else:
                cleaned['invested_amount'] = monthly
            cleaned['share_price'] = None
            cleaned['quantity'] = None
        elif category == 'stocks':
            if not price or price <= 0:
                self.add_error('share_price', 'Enter a valid share price.')
            if not qty or qty <= 0:
                self.add_error('quantity', 'Enter a valid quantity.')
            if price and price > 0 and qty and qty > 0:
                cleaned['invested_amount'] = (price * qty).quantize(Decimal('0.01'))
            cleaned['monthly_amount'] = None
        else:
            if not invested or invested <= 0:
                self.add_error('invested_amount', 'Enter a valid invested amount.')
            cleaned['monthly_amount'] = None
            cleaned['share_price'] = None
            cleaned['quantity'] = None

        return cleaned
