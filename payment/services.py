import logging
import os
import stripe
from django.conf import settings
from django.db import transaction, IntegrityError
from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import View

from carts.models import Cart
from orders.models import Order
from products.models import Product

from .models import (
    StripeCharge,
    StripeCheckoutSession,
    StripePaymentIntent,
    StripeProduct,
    StripePrice,
    StripeCustomer,
    StripeWebhookEvent,
    process_checkout_payment,
    )

now = timezone.now()
stripe_debug = logging.getLogger("stripe_debug")
stripe_public_key = os.environ["STRIPE_PUB_KEY"]
stripe_api_key = os.environ["STRIPE_SECRET_API_KEY"]
stripe_webhook_secret = os.environ["STRIPE_WEBHOOK_SECRET"]

client = stripe.StripeClient(stripe_api_key)


@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhook(View):
    
    def post(self, request):
        payload = request.body
        signature = request.META.get('HTTP_STRIPE_SIGNATURE')
        try:
            event = client.construct_event(payload, signature, stripe_webhook_secret)
        except Exception as E:
            stripe_debug.debug(f'[{now}] Webhook signature verification failed.\n{type(E)} {E}', exc_info=True)
            print(f'[{now}] Webhook signature verification failed.\n{type(E)} {E}', flush=True)
            data = {"success":False}
            return JsonResponse(data, status=400)

        event_type = event['type']
        event_id = event['id']

        try:
            with transaction.atomic():

                # Claim this event using its unique Stripe ID.
                StripeWebhookEvent.objects.create(event_id=event_id, event_type=event_type, status="PROCESSING")

                if event_type in [
                    "checkout.session.completed",
                    "checkout.session.async_payment_succeeded",
                ]:
                    event_obj = event["data"]["object"]
                    process_checkout_payment(event_obj)

                # Record successful processing.
                StripeWebhookEvent.objects.filter(event_id=event_id).update(status="PROCESSED", processed_at=timezone.now())

        except IntegrityError:
            # This event ID has already been claimed/processed.
            stripe_debug.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f"[{now}] Duplicate Stripe event ignored\n{event_id}", exc_info=True)
            return JsonResponse({"success": True, "duplicate": True}, status=200)

        except Exception as e:
            stripe_debug.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f"[{now}] Stripe webhook processing failed {event_id}\n{type(e)} {e}",
                exc_info=True)
            return JsonResponse({"success": False}, status=500)

        match event_type:
            case "checkout.session.async_payment_failed":
                try:
                    with transaction.atomic():
                        checkout_obj = StripeCheckoutSession.objects.select_for_update().get(event_id=event_id)
                        checkout_obj.payment_status=="Declined"
                        checkout_obj.save(update_fields=['payment_status'])
                        order_obj = Order.objects.select_for_update().get(order_id=order_id)
                        order_obj.status =="declined"
                        order_obj.save(update_fields=['Declined'])
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] checkout.session.async_payment_failed error.\n{type(e)} {e}', exc_info=True)
            case "checkout.session.completed":
                try:
                    order_id = event_obj["metadata"]["order_id"]
                    cart_obj = event_obj["metadata"]["cart_obj"]
                    checkout_obj, created = StripeCheckoutSession.objects.new_or_get(event=event)
                    with transaction.atomic():
                        cart_obj = Cart.objects.select_for_update().get(id=cart_obj)
                        order_obj = Order.objects.select_for_update().get(order_id=order_id)
                        if checkout_obj.payment_status == "paid":
                            order_obj.mark_paid()
                        if order_obj.confirmation_email_sent_at is None:
                            Order.objects.email_order(order_obj.order_id)
                            order_obj.confirmation_email_sent_at = timezone.now()
                            order_obj.save(update_fields=["confirmation_email_sent_at"])
                        for cart_item in cart_obj.cart_items.all():
                            product = Product.objects.select_for_update().get(id=cart_item.product.id)
                            product.decrease_qty_of_product(quantity=cart_item.quantity)
                    return JsonResponse({"success": True}, status=200) 
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] checkout.session.completed error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "charge.updated":
                try:
                    Charge_obj, created = StripeCharge.objects.new_or_get(event=event)
                    return JsonResponse({"success": True}, status=200)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] charge.updated error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "charge.succeeded":
                try:
                    charge_obj, created = StripeCharge.objects.new_or_get(event=event)
                    charge_obj.is_paid = True
                    charge_obj.save()
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] charge.succeeded error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "payment_intent.created":
                try:
                    stripe_obj = StripePaymentIntent.objects.new_or_get(event=event)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] payment_intent.created error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "payment_intent.succeeded":
                try:
                    stripe_obj = StripePaymentIntent.objects.new_or_get(event=event)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] payment_intent.succeeded error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "product.created":
                try:
                    stripe_obj = StripeProduct.objects.new_or_get(event=event)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] product.created error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "price.created":
                try:
                    stripe_obj = StripePrice.objects.new_or_get(event=event)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] price.created error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "customer.created":
                try:
                    stripe_obj,email,created = StripeCustomer.objects.new_or_get(event=event)
                    print(f"stripe_obj {stripe_obj} email {email} created {created}", flush=True)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] customer.created error.\n{type(e)} {e}', exc_info=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case "customer.updated":
                try:
                    stripe_obj,email,created = StripeCustomer.objects.new_or_get(event=event)
                    print(f"stripe_obj {stripe_obj} email {email} created {created}", flush=True)
                except Exception as e:
                    stripe_debug.log(
                        logging.DEBUG if settings.DEBUG else logging.WARNING,
                        f'[{now}] customer.updated Error.\n{type(e)} {e}', exc_info=True)
                    print(f'[{now}] customer.updated Error.\n{type(e)} {e}', flush=True)
                    data = {"success":False}
                    return JsonResponse(data, status=500)
            case _:
                stripe_debug.log(
                    logging.DEBUG if settings.DEBUG else logging.WARNING,
                    f'[{now}] Unhandled event type {event_type}: {event_id}\n{event}')
                data = {"success":False}
                return JsonResponse(data, status=500)
        
        return JsonResponse({"success": True}, status=200)
