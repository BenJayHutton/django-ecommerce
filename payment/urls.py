from django.urls import path

from .views import StripeCharge, StripeAdminView, PaypalAdminView
from .services import stripe_webhook_view

urlpatterns = [
    path('stripe/charge/', StripeCharge.as_view(), name='StripeCharge'),
    path('stripe/webhook/', stripe_webhook_view, name='StripeWebhook'),
    path('stripe/admin/', StripeAdminView.as_view(), name='StripeAdmin'),
    path('paypal/admin/', PaypalAdminView.as_view(), name='PaypalAdmin'),
]
