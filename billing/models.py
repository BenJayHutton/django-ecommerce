from django.db import models
from django.urls import reverse

from accounts.models import GuestEmail, User


class BillingProfileManager(models.Manager):
    def new_or_get(self, request, email=None):

        if not request.session.session_key:
            request.session.create()

        session_key = request.session.session_key
        user = request.user

        if user.is_authenticated:
            billing_obj = self.filter(user=user).first()
            if billing_obj:
                return billing_obj, False

            # Only attach a previously anonymous profile
            # if it belongs to this same session.
            billing_obj = self.filter(email=user.email,user__isnull=True,session_key=session_key).first()

            if billing_obj:
                billing_obj.user = user
                billing_obj.save(update_fields=["user", "update"])
                return billing_obj, False

            billing_obj = self.create(user=user,email=user.email,session_key=session_key)
            return billing_obj, True

        # Guest checkout: identify the profile by session.
        if not email:
            return None, False

        billing_obj = self.filter(user__isnull=True, session_key=session_key).first()

        if billing_obj:
            if billing_obj.email != email:
                raise ValueError("The guest email does not match this session's billing profile.")
            return billing_obj, False

        # Do not take over an existing profile belonging to
        # another session just because the email matches.
        if self.filter(email=email).exists():
            raise ValueError(
                "A billing profile already exists for this email. "
                "Please sign in to use it."
            )

        billing_obj = self.create(email=email,session_key=session_key)
        return billing_obj, True


class BillingProfile(models.Model):
    user = models.OneToOneField(User, null=True, blank=True, on_delete=models.SET_NULL)
    guest_user = models.OneToOneField(GuestEmail, null=True, blank=True, on_delete=models.SET_NULL)
    email = models.EmailField(unique=True)
    active = models.BooleanField(default=True)
    update = models.DateTimeField(auto_now=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    session_key = models.CharField(max_length=255, null=True, blank=True)
    stripe_customer_id = models.CharField(max_length=255, null=True, blank=True)
    meta_data = models.TextField(null=True, blank=True)

    objects = BillingProfileManager()

    def __str__(self):
        return self.email

    def get_cards(self):
        return self.card_set.all()

    def get_payment_method_url(self):
        return reverse('billing:billing-payment-method')

    @property
    def has_card(self):
        card_qs = self.get_cards()
        return card_qs.exists()

    @property
    def default_card(self):
        default_cards = self.get_cards().filter(active=True, default=True)
        if default_cards.exists():
            return default_cards.first()
        return None

    def set_cards_inactive(self):
        card_qs = self.get_cards()
        card_qs.update(active=False)
        return card_qs.filter(active=True).count()
