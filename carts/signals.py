from django.db.models.signals import post_save
from django.dispatch import receiver
from decimal import Decimal
from .models import Cart


def cart_item_post_save_reciever(sender, instance, *args, **kwargs):
    try:
        quantity = int(instance.quantity)
        weight_in_grams = instance.product.weight_in_grams
    except BaseException:
        quantity = 0
        weight_in_grams = 0
    try:
        price_of_item = instance.product.price
    except BaseException as e:
        price_of_item = Decimal(0)
    instance.weight_in_grams = quantity * weight_in_grams
    instance.total = quantity * price_of_item
