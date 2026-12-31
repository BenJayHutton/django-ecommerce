from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from ecommerce.utils import unique_order_id_generator

from .models import Order

@receiver(pre_save, sender=Order)
def pre_save_create_order_id(sender, instance, *args, **kwargs):
    if not instance.order_id:
        instance.order_id = unique_order_id_generator(instance)
    qs = Order.objects.filter(
        cart=instance.cart).exclude(
        billing_profile=instance.billing_profile)
    if qs.exists():
        qs.update(active=False)


@receiver(pre_save, sender=Order)
def store_previous_order_status(sender, instance, **kwargs):

    if not instance.pk:
        instance._previous_status = None
        return

    instance._previous_status = (
        sender.objects
        .filter(pk=instance.pk)
        .values_list("status", flat=True)
        .first()
    )

@receiver(post_save, sender=Order)
def post_save_order_shipped(sender, instance, created, **kwargs):
    previous_status = getattr(instance, "_previous_status", None)

    if (
        not created
        and previous_status != Order.Status.SHIPPED
        and instance.status == Order.Status.SHIPPED
    ):
        order_obj = Order
        order_obj.objects.email_order_shipped(order_id=instance.order_id)
