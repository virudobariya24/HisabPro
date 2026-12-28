from django.contrib import admin
from .models import Transaction, Investment


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('date', 'transaction_type', 'payment_mode', 'category', 'amount', 'note')
    list_filter = ('transaction_type', 'payment_mode', 'date')
    search_fields = ('category', 'note')


@admin.register(Investment)
class InvestmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'invested_amount', 'current_value', 'status', 'investment_date')
    list_filter = ('category', 'status')
    search_fields = ('name', 'notes')
