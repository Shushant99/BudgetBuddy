"""
URL configuration for Backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from Backend import api_views as v
from Backend import email_views as ev
from Backend import notification_views as nv
from Backend import report_views as rv
from Backend import savings_challenge_views as scv
from Backend import session_views as sv
from Backend import ops_views as ops
from Backend import recurring_views as rp
from Backend import import_views as iv
from Backend import debt_views as dv
from Backend import lending_views as lv
from Backend import investment_views as ivest


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/signup/', v.signup),
    path('api/login/', v.login_view),
    path('api/logout/', v.logout_view),
    path('api/change-password/', v.change_password),
    path('api/sessions/', sv.active_sessions),
    path('api/sessions/others/', sv.revoke_other_sessions),
    path('api/sessions/<int:session_id>/', sv.revoke_session),
    path('api/login-history/', sv.login_history),
    path('api/dashboard/', v.dashboard),
    path('api/transactions/', v.transactions),
    path('api/transactions/bulk/', v.transaction_bulk_update),
    path('api/transactions/import/preview/', iv.transaction_import_preview),
    path('api/transactions/import/', iv.transaction_import),
    path('api/transactions/<str:transaction_id>/', v.transaction_detail),
    path('api/tags/', v.tags),
    path('api/debts/', dv.debt_list),
    path('api/debts/<int:debt_id>/', dv.debt_detail),
    path('api/debts/<int:debt_id>/payments/', dv.debt_payment_create),
    path('api/lent-money/', lv.lent_money_list),
    path('api/lent-money/<int:lent_money_id>/', lv.lent_money_detail),
    path('api/lent-money/<int:lent_money_id>/repayments/', lv.lent_money_repayment_create),
    path('api/investments/', ivest.investment_list),
    path('api/investments/<int:investment_id>/', ivest.investment_detail),
    path('api/investments/<int:investment_id>/trades/', ivest.investment_trade_create),
    path('api/records/', v.add_record),
    path('api/recurring-payments/', rp.recurring_list),
    path('api/recurring-payments/<int:payment_id>/', rp.recurring_detail),
    path('api/recurring-payments/<int:payment_id>/pay/', rp.recurring_pay),
    path('api/savings-goals/', v.savings_goals),
    path('api/savings-goals/<int:goal_id>/contribute/', v.contribute),
    path('api/savings-challenges/', scv.savings_challenge_list),
    path(
        'api/savings-challenges/<int:challenge_id>/weeks/<int:week_number>/complete/',
        scv.savings_challenge_week_complete,
    ),
    path('api/budgets/<int:budget_id>/toggle-paid/', v.toggle_budget_paid),
    path('api/premium-request/', v.request_premium),
    path('api/notifications/', nv.notification_list),
    path('api/notifications/read-all/', nv.notifications_read_all),
    path('api/notifications/<int:notification_id>/', nv.notification_delete),
    path('api/notifications/<int:notification_id>/read/', nv.notification_read),
    path('api/reports/', rv.report),
    path('api/reports/export/', rv.report_export),
    path('api/email-settings/', ev.email_settings),
    path('api/email-settings/test/', ev.email_test),
    path('api/health/', ops.health),
    path('api/internal/check-alerts/', ops.check_alerts_job),
]