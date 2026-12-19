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
admin.site.register(PaypalPayment, PaypalPaymentAdmin)


class StripeChargeAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'charge_id', 'created_at')
    search_fields = ['event_id', 'charge_id', 'metadata']

    class Meta:
        model = StripeCharge
admin.site.register(StripeCharge, StripeChargeAdmin)


class StripeCheckoutSessionAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'checkout_session_id', 'created_at')
    search_fields = ['event_id']

    class Meta:
        model = StripeCheckoutSession
admin.site.register(StripeCheckoutSession, StripeCheckoutSessionAdmin)


class StripePaymentIntentAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'payment_intent_id', 'created_at')
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripePaymentIntent
admin.site.register(StripePaymentIntent, StripePaymentIntentAdmin)


class StripeProductAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'product_id', 'created_at')
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeProduct
admin.site.register(StripeProduct, StripeProductAdmin)


class StripePriceAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'price_id', 'created_at')
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripePrice
admin.site.register(StripePrice, StripePriceAdmin)


class StripeCustomerAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'customer_id', 'created_at')
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeCustomer
admin.site.register(StripeCustomer, StripeCustomerAdmin)


class StripeWebhookEventAdmin(admin.ModelAdmin):
    ordering = ('event_id', 'customer_id', 'created_at')
    search_fields = ['payment_intent_id']

    class Meta:
        model = StripeWebhookEvent
admin.site.register(StripeWebhookEvent, StripeWebhookEventAdmin)
