import json
import os
import stripe
import logging
import random
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models, transaction, IntegrityError
from django.utils import timezone

from decimal import Decimal

from carts.models import Cart
from accounts.models import User
from billing.models import BillingProfile
from bookkeeping.models import CashBook
from orders.models import Order
from products.models import Product

project_error_log = logging.getLogger("project_error_log")
project_access_log = logging.getLogger("project_access_log")

now = timezone.now()
random_num = random.randint(1,100000)

stripe_api_key = os.environ["STRIPE_SECRET_API_KEY"]
if stripe_api_key:
    stripe.api_key = stripe_api_key
    client = stripe.StripeClient(stripe_api_key)

PAYMENT_STATUS = [
    ('unpaid','Unpaid'),
    ('paid','Paid'),
    ('subsciption','Subscription'),
    ('unpaid','Unpaid'),
    ('refund','Refunded'),
    ('declined','Declined'),
    ('cancelled','Cancelled'),
    ('created','Created'),
]

PAYMENT_PROCESSOR = [
    ('stripr', 'Stripe'),
    ('paypal', 'PayPal'),
    ('cash', 'Cash'),
    ('no payment', 'No payment'),
]


class PaypalPaymentManager(models.Manager):
    def new_or_get(self, request):
        user_obj = request.user
        billing_profile_obj = BillingProfile.object.new_or_get(request)
        created = False
        
        return created


class PaypalPayment(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    billing_profile = models.ForeignKey(BillingProfile, default=None, blank=True, null=True, on_delete=models.SET_NULL)
    paypalOrderID = models.CharField(null=True, blank=True, default=None, max_length=128)
    paypalPayerID = models.CharField(null=True, blank=True, default=None, max_length=128)
    brainTreeID = models.CharField(null=True, blank=True, default=None, max_length=128)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)

    objects = PaypalPaymentManager()


class StripeCheckoutSessionManager(models.Manager):
    def new_or_get(self, event, *args, **kwargs):
        event_id = event["id"]        
        checkout_session_id=event["data"]["object"]["id"]
        amount_total = Decimal(int(event["data"]["object"]["amount_total"])/100)
        vat = Decimal(int(event["data"]["object"]["total_details"]["amount_tax"])/100)
        amount_subtotal = Decimal(int(event["data"]["object"]["amount_subtotal"])/100)
        customer_email = event["data"]["object"]["customer_details"]["email"]
        stripe_obj = self.get_queryset().filter(event_id=event_id)
        created = False
        if not stripe_obj.exists():
            stripe_obj = self.model.objects.create(
                event_id=event_id,
                checkout_session_id=checkout_session_id,
                customer_email = customer_email,
                sub_total = amount_subtotal,
                vat = vat,
                total = amount_total,
                currency = event["data"]["object"]["currency"],
                metadata = event
                )
            created = True
            return stripe_obj, created


class StripeCheckoutSession(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    class PaymentStatus(models.TextChoices):
        UNPAID = 'unpaid','Unpaid'
        PAID = 'paid','Paid'
        SUBSCRIPTION = 'subscription','Subscription'
        REFUNDED = 'refunded','Refunded'
        DECLINED = 'declined','Declined'
        CANCELLED = 'cancelled','Cancelled'
        CREATED = 'created','Created'

    event_id = models.CharField(max_length=255, unique=True)
    checkout_session_id = models.CharField(unique=True, null=True, blank=True, default=None, max_length=128)
    customer_email = models.EmailField(null=True, blank=True, default=None)
    sub_total = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    vat = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    total = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    currency = models.CharField(default="GBP", max_length=3)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.CREATED)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeCheckoutSessionManager()

    def __str__(self):
        return f"{self.event_id}: {self.checkout_session_id}"


class StripePaymentIntentManager(models.Manager):
    def new_or_get(self, event, *args, **kwargs):
        created = False
        event_id = event["id"]
        payment_intent_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(payment_intent_id=payment_intent_id)
        if not obj.exists():
            obj = self.model.objects.create(
                event_id= event_id,
                payment_intent_id=payment_intent_id,
                metadata = event
            )
            created = True
        return obj, created
    
    def get_stripe_payment_intent(self, *args, **kwargs):
        payment_id = None
        return payment_id


class StripePaymentIntent(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    event_id = models.CharField(max_length=255, unique=True)
    payment_intent_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripePaymentIntentManager()

    def __str__(self):
        return f"{self.event_id}: {self.payment_intent_id}"


class StripeChargeManager(models.Manager):
    def new_or_get(self, event, request=None):
        created=False
        event_id = event["id"]
        charge_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(event_id=event_id)
        if not obj.exists():
            obj = self.model.objects.create(
                event_id=event_id,
                charge_id=charge_id,
                amount=event["data"]["object"]["amount"],
                metadata=event)
            created = True
        return obj, created

    def get_stripe_charge(self, *args, **kwargs):
        charge_id = None
        return charge_id


class StripeCharge(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    event_id = models.CharField(max_length=255, unique=True)
    charge_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    amount = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeChargeManager()

    def __str__(self):
        return f"{self.event_id}: {self.charge_id}"


class StripeProductManager(models.Manager):
    def new_or_get(self, event, request=None):
        created = False
        event_id = event["id"]
        product_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(product_id=product_id)
        if not obj.exists():
            obj = self.model.objects.create(
                event_id = event_id,
                product_id=product_id,
                metadata=event
            )
            created = True
        return obj, created

    def get_stripe_product(self, *args, **kwargs):
        product_id = None
        return product_id


class StripeProduct(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    event_id = models.CharField(max_length=255, unique=True)
    product_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    processed_at = models.DateTimeField(null=True, blank=True)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeProductManager()

    def __str__(self):
        return f"{self.event_id}: {self.product_id}"


class StripePriceManager(models.Manager):
    def new_or_get(self, event, request=None):
        created = False
        price_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(price_id=price_id)
        if obj.exists():
            for obj in obj:
                obj.metadata = event
                obj.save()
        else:
            obj = self.model.objects.create(price_id=price_id, metadata=event)
            created = True
        return obj, created

    def get_stripe_price(self, *args, **kwargs):
        price_id = None
        return price_id


class StripePrice(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    event_id = models.CharField(max_length=255, unique=True)
    price_id = models.CharField(unique=True, null=True, blank=True, default=None, max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    processed_at = models.DateTimeField(null=True, blank=True)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripePriceManager()

    def __str__(self):
        return f"{self.event_id}: {self.price_id}"


class StripeCustomerManager(models.Manager):
    def new_or_get(self, event, request=None):
        created = False
        customer_id=event["data"]["object"]["id"]
        delinquent = event["data"]["object"]["delinquent"]
        email = event["data"]["object"]["email"]
        obj =  self.get_queryset().filter(customer_id=customer_id)
        if obj.exists():
            for obj in obj:
                obj.balance = event["data"]["object"]["balance"]
                obj.delinquent = event["data"]["object"]["delinquent"]
                obj.email = event["data"]["object"]["email"]
                obj.metadata = event
                obj.save()
        else:
            obj = self.model.objects.create(customer_id=customer_id, metadata=event, delinquent=delinquent, email=email)
            created = True
        return customer_id, email, created

    def retrieve_customer_by_email(self,*args, **kwargs):
        customer_obj = None
        full_name = kwargs.get("full_name")
        email = kwargs.get("email")
        created = False
        try:
            if email is not None:
                customer_obj = client.v1.customers.search({"query": f'email:"{email}"'})                
                if customer_obj["data"]:
                    return customer_obj["data"][0]["id"], created
                else:
                    obj = client.v1.customers.create({
                        "name":full_name,
                        "email":email
                        })
                    created = True
                    return obj, created
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] retrieve_customer_by_email error\n{type(e)} {e}\n{customer_obj}', exc_info=True)
            return json.dumps({"error finding customer":f"{type(e)}: {e}"})

    def retrieve_customer_by_customer_id(self,*args, **kwargs):
        customer_obj = None
        full_name = kwargs.get("full_name")
        customer_id = kwargs.get("customer_id")
        created = False
        try:
            return customer_obj, created
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] retrieve_customer_by_customer_id error\n{type(e)} {e}\n{customer_obj}', exc_info=True)
            return json.dumps({"error finding customer":f"{type(e)}: {e}"})


class StripeCustomer(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"
        
    event_id = models.CharField(max_length=255, unique=True)
    customer_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    full_name = models.CharField(null=True, blank=True, default=None, max_length=128)
    email = models.EmailField(blank=True, null=True, default=None)
    created_at = models.DateTimeField(default=timezone.now)
    delinquent = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    processed_at = models.DateTimeField(null=True, blank=True)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeCustomerManager()

    def __str__(self):
        return f"{self.event_id}: {self.customer_id}"


def process_checkout_payment(event_obj):
    
    metadata = event_obj["metadata"]
    order_id = event_obj["metadata"]["order_id"]

    if not order_id:
        raise ValueError("Missing order_id in Stripe metadata.")

    # Only fulfil an order after Stripe confirms payment.
    if event_obj["payment_status"] != "paid":
        return False

    with transaction.atomic():
        order_obj, cart_obj = validate_order_cart_relationship(order_id)
        
        # Lock the order to prevent concurrent fulfilment.
        order_obj = (Order.objects.select_for_update().get(order_id=order_id))

        # Protect against duplicate payment events.
        if order_obj.status == Order.Status.PAID:
            return False

        if not order_obj.cart_id:
            raise ValueError("Order has no associated cart.")

        # Ensure the cart metadata matches the order.
        cart_id = event_obj["metadata"]["cart_obj"]

        if str(order_obj.cart_id) != str(cart_id):
            raise ValueError("Cart does not match order.")

        cart_items = list(order_obj.cart.cart_items.all())

        # Lock and validate every product before deducting stock.
        products = {}

        for item in cart_items:
            product = (Product.objects.select_for_update().get(pk=item.product_id))

            if item.quantity <= 0:
                raise ValueError("Invalid cart item quantity.")

            if product.quantity < item.quantity:
                raise ValueError(f"Insufficient stock for {product.title}.")

            products[product.pk] = product

        # Deduct stock only after all products have passed validation.
        for item in cart_items:
            product = products[item.product_id]
            product.decrease_qty_of_product(quantity=item.quantity)

        # Mark paid after all stock deductions succeed.
        order_obj.mark_paid()
    return True


def validate_order_cart_relationship(session):
    metadata = session.metadata

    if not metadata:
        raise ValidationError("Stripe session has no metadata.")

    order_id = metadata.get("order_id")
    cart_id = metadata.get("cart_id")

    if not order_id or not cart_id:
        raise ValidationError("Stripe session is missing order or cart ID.")

    try:
        order_obj = Order.objects.get(pk=order_id)
    except (Order.DoesNotExist, ValueError, TypeError):
        raise ValidationError("Invalid order reference.")

    try:
        cart_obj = Cart.objects.get(pk=cart_id)
    except (Cart.DoesNotExist, ValueError, TypeError):
        raise ValidationError("Invalid cart reference.")

    if order_obj.cart != cart_obj.pk:
        raise ValidationError("The cart does not belong to this order.")

    return order_obj, cart_obj


class StripeWebhookEvent(models.Model):
    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event_type}: {self.event_id}"

    def mark_processed(self):
        self.status = self.Status.PROCESSED
        self.processed_at = timezone.now()
        self.last_error = ""
        self.save(update_fields=[
            "status",
            "processed_at",
            "last_error",
            "updated_at"
        ])

class EmailOutbox(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="email_outbox")
    email_type = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "email_type"], name="unique_order_email_type")
        ]
