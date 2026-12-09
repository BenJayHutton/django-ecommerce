from django.db.models.signals import post_save
from .models import BillingProfile
from django.conf import settings

User = settings.AUTH_USER_MODEL

def user_created_reciever(sender, instance, created, *args, **kwargs):
    if not created or not instance.email:
        return

    billing_profile = BillingProfile.objects.filter(email=instance.email).first()

    if billing_profile:
        # Reuse the guest's existing billing profile
        if billing_profile.user_id is None:
            billing_profile.user = instance
            billing_profile.save(update_fields=["user"])
    else:
        # Create a new profile for a customer
        BillingProfile.objects.create(
            user=instance,
            email=instance.email
        )

post_save.connect(user_created_reciever, sender=User)
