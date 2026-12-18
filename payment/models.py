import json
import stripe
import logging
import random
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models, transaction, IntegrityError
from django.utils import timezone

from decimal import Decimal

from accounts.models import User
from billing.models import BillingProfile
from bookkeeping.models import CashBook
from orders.models import Order
from products.models import Product

project_error_log = logging.getLogger("project_error_log")
project_access_log = logging.getLogger("project_access_log")

now = timezone.now()
random_num = random.randint(1,100000)

stripe_api_key = settings.STRIPE_SECRET_API_KEY
if stripe_api_key:
    stripe.api_key = stripe_api_key
    client = stripe.StripeClient(stripe_api_key)

PAYMENT_STATUS = [
    ('UNPAID','Unpaid'),
    ('PAID','Paid'),
    ('SUBSCRIPTION','Subscription'),
    ('UNPAID','Unpaid'),
    ('REFUNDED','Refunded'),
    ('DECLINED','Declined'),
    ('CANCELLED','Cancelled'),
    ('CREATED','Created'),
]

PAYMENT_PROCESSOR = [
    ('STRIPE', 'Stripe'),
    ('PAYPAL', 'PayPal'),
    ('CASH', 'Cash'),
    ('NO_PAYMENT', 'No payment'),
]

STATUS_CHOICES = [
    ("PROCESSING", "Processing"),
    ("PROCESSED", "Processed"),
]


class PaypalPaymentManager(models.Manager):
    def new_or_get(self, request):
        user_obj = request.user
        billing_profile_obj = BillingProfile.object.new_or_get(request)
        created = False
        
        return created


class PaypalPayment(models.Model):
    billing_profile = models.ForeignKey(BillingProfile, default=None, blank=True, null=True, on_delete=models.SET_NULL)
    paypalOrderID = models.CharField(null=True, blank=True, default=None, max_length=128)
    paypalPayerID = models.CharField(null=True, blank=True, default=None, max_length=128)
    brainTreeID = models.CharField(null=True, blank=True, default=None, max_length=128)

    objects = PaypalPaymentManager()


class StripeCheckoutSessionManager(models.Manager):
    def new_or_get(self, *args, **kwargs):
        # event["data"]["object"]
        event = kwargs['event']
        print(f"StripeCheckoutSession new or get event\n{event}")
        event_id = event["id"]        
        checkout_session_id=event["data"]["object"]["id"]
        amount_total = Decimal(int(event["amount_total"])/100)
        vat = Decimal(int(event["total_details"]["amount_tax"])/100)
        amount_subtotal = Decimal(int(event["amount_subtotal"])/100)
        customer_email = event["customer_details"]["email"]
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
                currency = event["currency"],
                payment_status = event["payment_status"],
                metadata = event
                )
            created = True
            return stripe_obj, created


class StripeCheckoutSession(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    checkout_session_id = models.CharField(unique=True, null=True, blank=True, default=None, max_length=128)
    customer_email = models.EmailField(null=True, blank=True, default=None)
    sub_total = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    vat = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    total = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    currency = models.CharField(default="GBP", max_length=3)
    payment_status = models.CharField(choices=PAYMENT_STATUS, default='CREATED', max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeCheckoutSessionManager()

    def __str__(self):
        return f"{self.event_id}: {self.checkout_session_id}"


class StripePaymentIntentManager(models.Manager):
    def new_or_get(self, request=None, *args, **kwargs):
        event = kwargs['event']
        created = False
        payment_intent_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(payment_intent_id=payment_intent_id)
        if obj.exists():
            for obj in obj:
                obj.metadata = event
                obj.save()
        else:
            obj = self.model.objects.create(payment_intent_id=payment_intent_id)
            obj.metadata = event
            obj.save()
            created = True
        return obj, created
    
    def get_stripe_payment_intent(self, *args, **kwargs):
        payment_id = None
        return payment_id


class StripePaymentIntent(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    payment_intent_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    customer_email = models.EmailField(null=True, blank=True, default=None)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripePaymentIntentManager()

    def __str__(self):
        return f"{self.event_id}: {self.payment_intent_id}"


class StripeChargeManager(models.Manager):
    def new_or_get(self, event, request=None):
        created = False
        charge_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(charge_id=charge_id)
        if obj.exists():
            for obj in obj:
                obj.metadata = event
                obj.save()
        else:
            obj = self.model.objects.create(
                charge_id=charge_id,
                customer_email=event["data"]["object"]["billing_details"]["email"],
                payment_intent_id=event["data"]["object"]["payment_intent"],
                amount=event["data"]["object"]["amount"],
                amount_captured=event["data"]["object"]["amount_captured"],
                balance_transaction=event["data"]["object"]["balance_transaction"],
                metadata=event)
            created = True
        return obj, created

    def get_stripe_charge(self, *args, **kwargs):
        charge_id = None
        return charge_id


class StripeCharge(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    charge_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    amount = models.DecimalField(default=0, max_digits=12, decimal_places=4)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    metadata = models.TextField(default=None, null=True, blank=True)

    objects = StripeChargeManager()

    def __str__(self):
        return f"{self.event_id}: {self.charge_id}"


class StripeProductManager(models.Manager):
    def new_or_get(self, event, request=None):
        created = False
        product_id=event["data"]["object"]["id"]
        obj =  self.get_queryset().filter(product_id=product_id)
        if obj.exists():
            for obj in obj:
                obj.metadata = event
                obj.save()
        else:
            obj = self.model.objects.create(product_id=product_id, metadata=event)
            created = True
        return obj, created

    def get_stripe_product(self, *args, **kwargs):
        product_id = None
        return product_id


class StripeProduct(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    product_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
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
    event_id = models.CharField(max_length=255, unique=True)
    price_id = models.CharField(unique=True, null=True, blank=True, default=None, max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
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
    event_id = models.CharField(max_length=255, unique=True)
    customer_id = models.CharField(null=True, blank=True, default=None, max_length=128)
    full_name = models.CharField(null=True, blank=True, default=None, max_length=128)
    email = models.EmailField(blank=True, null=True, default=None)
    created_at = models.DateTimeField(default=timezone.now)
    delinquent = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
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
        # Lock the order to prevent concurrent fulfilment.
        order_obj = (Order.objects.select_for_update().get(order_id=order_id))

        # Protect against duplicate payment events.
        if order_obj.status == "paid":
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


class StripeWebhookEvent(models.Model):

    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PROCESSING")
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event_type}: {self.event_id}"