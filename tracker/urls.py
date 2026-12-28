from django.urls import path
from . import views

app_name = 'tracker'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('quick-add/', views.quick_add_balance, name='quick_add_balance'),
    path('transaction/<int:pk>/edit/', views.edit_transaction, name='edit_transaction'),
    path('transaction/<int:pk>/delete/', views.delete_transaction, name='delete_transaction'),
    path('investments/', views.investments, name='investments'),
    path('investments/<int:pk>/edit/', views.edit_investment, name='edit_investment'),
    path('investments/<int:pk>/quick-update/', views.quick_update_investment, name='quick_update_investment'),
    path('investments/<int:pk>/skip-month/', views.skip_sip_month, name='skip_sip_month'),
    path('investments/<int:pk>/unskip-month/<int:skip_id>/', views.unskip_sip_month, name='unskip_sip_month'),
    path('investments/<int:pk>/delete/', views.delete_investment, name='delete_investment'),
]
