from django.db.models import Q

from billing.models import BillingProfile
from .models import Address


def get_checkout_billing_profile(request):

    if request.user.is_authenticated:
        billing_profile, created = BillingProfile.objects.new_or_get(
            request,
            email=request.user.email
        )
        return billing_profile

    session_key = request.session.session_key

    if not session_key:
        return None

    return BillingProfile.objects.filter(
        user__isnull=True,
        session_key=session_key
    ).first()


def get_checkout_address_queryset(request, address_type=None):

    billing_profile = get_checkout_billing_profile(request)

    if billing_profile is None:
        return Address.objects.none()

    if request.user.is_authenticated:
        queryset = Address.objects.filter(
            billing_profile=billing_profile
        ).filter(
            Q(user=request.user) | Q(user__isnull=True)
        )
    else:
        session_key = request.session.session_key

        queryset = Address.objects.filter(
            billing_profile=billing_profile,
            session_key=session_key,
            user__isnull=True
        )

    if address_type:
        queryset = queryset.filter(address_type=address_type)

    return queryset