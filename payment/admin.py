from django.contrib import admin

from .models import (
    PaypalPayment,
    StripeCheckoutSession,
    StripePaymentIntent,
    StripeCharge,
    StripeProduct,
    StripePrice,
    StripeCustomer,
    StripeWebhookEvent
    )


class PaypalPaymentAdmin(admin.ModelAdmin):
    search_fields = ['paypalOrderID', 'paypalPayerID', 'brainTreeID']

    class Meta:
        model = PaypalPayment


class StripeChargeAdmin(admin.ModelAdmin):
    ordering = ('charge_id', 'created_at')
    search_fields = ['charge_id', 'metadata']

    class Meta:
        model = StripeCharge


class StripeCheckoutSessionAdmin(admin.ModelAdmin):
    search_fields = ['event_id']

    class Meta:
        model = StripeCheckoutSession


class StripePaymentIntentAdmin(admin.ModelAdmin):
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripePaymentIntent

class StripeProductAdmin(admin.ModelAdmin):
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeProduct


class StripePriceAdmin(admin.ModelAdmin):
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripePrice


class StripeCustomerAdmin(admin.ModelAdmin):
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeCustomer


class StripeWebhookEventAdmin(admin.ModelAdmin):
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeWebhookEvent

admin.site.register(PaypalPayment, PaypalPaymentAdmin)
admin.site.register(StripeCharge, StripeChargeAdmin)
admin.site.register(StripeCheckoutSession, StripeCheckoutSessionAdmin)
admin.site.register(StripePaymentIntent, StripePaymentIntentAdmin)
admin.site.register(StripeProduct, StripeProductAdmin)
admin.site.register(StripePrice, StripePriceAdmin)
admin.site.register(StripeCustomer, StripeCustomerAdmin)
admin.site.register(StripeWebhookEvent, StripeWebhookEventAdmin)