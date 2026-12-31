import logging
import os
import stripe
from django.conf import settings
from django.db import transaction, IntegrityError
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import View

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
stripe_logger = logging.getLogger("stripe_debug")
stripe_public_key = os.environ["STRIPE_PUB_KEY"]
stripe_api_key = os.environ["STRIPE_SECRET_API_KEY"]
stripe_webhook_secret = os.environ["STRIPE_WEBHOOK_SECRET"]
client = stripe.StripeClient(stripe_api_key)

def record_non_fulfilment_event(event):
    stripe_logger.info(
        f"Stripe event received but no fulfilment performed:\nevent_id={event.get("id")}, event_type={event.get("type")}")


def process_async_payment_failure(event):
    session = event["data"]["object"]
    stripe_logger.warning(f"Stripe asynchronous payment failed:\nevent_id={event.get("id")}, checkout_session_id={session.get("id")}")


def record_failed_event(event, error=None):
    stripe_logger.error(f"Stripe event processing failed. Event: {event.id}, Type: {event.type}, Error: %{error}")
    # Persist the failed event in your StripeWebhookEvent model,
    # allowing Stripe to retry it.


def verify_stripe_event(request):
    payload = request.body
    signature = request.headers.get("Stripe-Signature")

    if not signature:
        raise ValueError("Missing Stripe-Signature header.")

    if not settings.STRIPE_WEBHOOK_SECRET:
        raise RuntimeError("Stripe webhook secret is not configured.")

    try:
        event = stripe.Webhook.construct_event(payload, signature, settings.STRIPE_WEBHOOK_SECRET)

    except (ValueError, stripe.error.SignatureVerificationError):
        raise ValueError("Invalid Stripe webhook signature.")
    return event


def process_stripe_event(event, checkout_session):

    event_id = event["id"]
    event_type = event["type"]

    try:
        with transaction.atomic():

            receipt, created = (
                StripeWebhookEvent.objects.get_or_create(
                    event_id=event_id,
                    defaults={
                        "event_type": event_type,
                        "status": StripeWebhookEvent.Status.PROCESSING,
                    }
                )
            )

            receipt = StripeWebhookEvent.objects.select_for_update().get(pk=receipt.pk)

            if receipt.status == StripeWebhookEvent.Status.PROCESSED:
                return False

            receipt.status = StripeWebhookEvent.Status.PROCESSING
            receipt.attempts += 1
            receipt.last_error = ""
            receipt.save(update_fields=[
                "status",
                "attempts",
                "last_error",
                "updated_at",
            ])

            process_checkout_payment(event=event, checkout_session=checkout_session)
            receipt.mark_processed()
        return True

    except Exception as exc:
        # The transaction above has rolled back. Record failure
        # separately so a subsequent Stripe retry can try again.
        StripeWebhookEvent.objects.update_or_create(
            event_id=event_id,
            defaults={
                "event_type": event_type,
                "status": StripeWebhookEvent.Status.FAILED,
                "last_error": str(exc)[:4000],
            }
        )
        raise


@csrf_exempt
@require_POST
def stripe_webhook_view(request):

    try:
        event = verify_stripe_event(request)

    except ValueError:
        stripe_logger.warning("Rejected invalid Stripe webhook.")
        return HttpResponse(status=400)

    event_id = event["id"]
    event_type = event["type"]
    session = event["data"]["object"]

    supported_events = {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
        "checkout.session.async_payment_failed",
    }

    if event_type not in supported_events:
        return HttpResponse(status=200)

    # An unpaid completed session must not fulfil.
    if event_type == "checkout.session.completed":
        if session.get("payment_status") != "paid":
            record_non_fulfilment_event(event)
            return HttpResponse(status=200)

    if event_type == "checkout.session.async_payment_succeeded":
        if session.get("payment_status") != "paid":
            stripe_logger.warning(
                f"Async success event {event_id} did not contain paid status.")
            return HttpResponse(status=400)

    try:
        if event_type in {
            "checkout.session.completed",
            "checkout.session.async_payment_succeeded"}:
            process_checkout_payment(event=event)
        elif event_type == "checkout.session.async_payment_failed":
            process_async_payment_failure(event=event)
    except Exception:
        stripe_logger.exception(f"Stripe webhook processing failed: {event_id}")
        record_failed_event(event)
        # A 5xx response asks Stripe to retry.
        return HttpResponse(status=500)
    return HttpResponse(status=200)




























# class StripeWebhook(View):
    
#     def post(self, request):
#         try:
#             event = verify_stripe_event(request)
#         except Exception as E:
#             stripe_logger.debug(f'[{now}] Webhook signature verification failed.\n{type(E)} {E}', exc_info=True)
#             print(f'[{now}] Webhook signature verification failed.\n{type(E)} {E}', flush=True)
#             data = {"success":False}
#             return JsonResponse(data, status=400)

#         event_type = event['type']
#         event_id = event['id']
#         event_obj = event["data"]["object"]

#         supported_events = {
#             "checkout.session.completed",
#             "checkout.session.async_payment_succeeded",
#             "checkout.session.async_payment_failed",
#         }

#         try:
#             with transaction.atomic():

#                 # Claim this event using its unique Stripe ID.
#                 StripeWebhookEvent.objects.create(event_id=event_id, event_type=event_type, status="PROCESSING")

#                 if event_type not in supported_events:
#                     return HttpResponse(status=200)
                
#                 # Record successful processing.
#                 StripeWebhookEvent.objects.filter(event_id=event_id).update(status="PROCESSED", processed_at=timezone.now())

#         except IntegrityError:
#             # This event ID has already been claimed/processed.
#             stripe_logger.log(
#                 logging.DEBUG if settings.DEBUG else logging.WARNING,
#                 f"[{now}] Duplicate Stripe event ignored\n{event_id}", exc_info=True)
#             return JsonResponse({"success": True, "duplicate": True}, status=200)

#         except Exception as e:
#             stripe_logger.log(
#                 logging.DEBUG if settings.DEBUG else logging.WARNING,
#                 f"[{now}] Stripe webhook processing failed {event_id}\n{type(e)} {e}",
#                 exc_info=True)
#             return JsonResponse({"success": False}, status=500)

#         match event_type:
#             case "checkout.session.async_payment_failed":
#                 try:
#                     with transaction.atomic():
#                         checkout_obj = StripeCheckoutSession.objects.select_for_update().get(event_id=event_id)
#                         checkout_obj.payment_status=="Declined"
#                         checkout_obj.save(update_fields=['payment_status'])
#                         order_obj = Order.objects.select_for_update().get(order_id=order_id)
#                         order_obj.status =="declined"
#                         order_obj.save(update_fields=['Declined'])
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] checkout.session.async_payment_failed error.\n{type(e)} {e}', exc_info=True)
#             case "checkout.session.completed":
#                 try:
#                     if event_type in {
#                         "checkout.session.completed",
#                         "checkout.session.async_payment_succeeded"}:
#                         process_checkout_payment(event=event, checkout_session=event_obj)
#                     elif event_type == "checkout.session.async_payment_failed":
#                         process_async_payment_failure(event=event, checkout_session=event_obj)
#                     # order_id = event_obj["metadata"]["order_id"]
#                     # cart_obj = event_obj["metadata"]["cart_obj"]
#                     # checkout_obj, created = StripeCheckoutSession.objects.new_or_get(event=event)
#                     # with transaction.atomic():
#                     #     cart_obj = Cart.objects.select_for_update().get(id=cart_obj)
#                     #     order_obj = Order.objects.select_for_update().get(order_id=order_id)
#                     #     if checkout_obj.payment_status == "paid":
#                     #         order_obj.mark_paid()
#                     #     if order_obj.confirmation_email_sent_at is None:
#                     #         Order.objects.email_order(order_obj.order_id)
#                     #         order_obj.confirmation_email_sent_at = timezone.now()
#                     #         order_obj.save(update_fields=["confirmation_email_sent_at"])
#                     #     for cart_item in cart_obj.cart_items.all():
#                     #         product = Product.objects.select_for_update().get(id=cart_item.product.id)
#                     #         product.decrease_qty_of_product(quantity=cart_item.quantity)
#                     # return JsonResponse({"success": True}, status=200) 
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] checkout.session.completed error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "charge.updated":
#                 try:
#                     Charge_obj, created = StripeCharge.objects.new_or_get(event=event)
#                     return JsonResponse({"success": True}, status=200)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] charge.updated error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "charge.succeeded":
#                 try:
#                     charge_obj, created = StripeCharge.objects.new_or_get(event=event)
#                     charge_obj.is_paid = True
#                     charge_obj.save()
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] charge.succeeded error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "payment_intent.created":
#                 try:
#                     stripe_obj = StripePaymentIntent.objects.new_or_get(event=event)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] payment_intent.created error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "payment_intent.succeeded":
#                 try:
#                     stripe_obj = StripePaymentIntent.objects.new_or_get(event=event)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] payment_intent.succeeded error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "product.created":
#                 try:
#                     stripe_obj = StripeProduct.objects.new_or_get(event=event)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] product.created error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "price.created":
#                 try:
#                     stripe_obj = StripePrice.objects.new_or_get(event=event)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] price.created error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "customer.created":
#                 try:
#                     stripe_obj,email,created = StripeCustomer.objects.new_or_get(event=event)
#                     print(f"stripe_obj {stripe_obj} email {email} created {created}", flush=True)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] customer.created error.\n{type(e)} {e}', exc_info=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case "customer.updated":
#                 try:
#                     stripe_obj,email,created = StripeCustomer.objects.new_or_get(event=event)
#                     print(f"stripe_obj {stripe_obj} email {email} created {created}", flush=True)
#                 except Exception as e:
#                     stripe_logger.log(
#                         logging.DEBUG if settings.DEBUG else logging.WARNING,
#                         f'[{now}] customer.updated Error.\n{type(e)} {e}', exc_info=True)
#                     print(f'[{now}] customer.updated Error.\n{type(e)} {e}', flush=True)
#                     data = {"success":False}
#                     return JsonResponse(data, status=500)
#             case _:
#                 stripe_logger.log(
#                     logging.DEBUG if settings.DEBUG else logging.WARNING,
#                     f'[{now}] Unhandled event type {event_type}: {event_id}\n{event}')
#                 data = {"success":False}
#                 return JsonResponse(data, status=500)
        
#         return JsonResponse({"success": True}, status=200)
