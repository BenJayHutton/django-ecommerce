import logging
from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse_lazy, reverse
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, ListView, UpdateView, DeleteView

from billing.models import BillingProfile

from .forms import AddressForm
from .models import Address, ADDRESS_TYPE
from .access import get_checkout_billing_profile, get_checkout_address_queryset

now = timezone.now()
project_error_log = logging.getLogger("project_error_log")

@require_POST
def checkout_address_create_view(request):

    allowed_types = {value for value, label in ADDRESS_TYPE}

    address_type = request.POST.get("id_shipping_type")

    if address_type not in allowed_types:
        return HttpResponseBadRequest("Invalid address type.")

    form = AddressForm(request.POST)

    if not form.is_valid():
        return render(request, "addresses/create_address.html", {"form": form}, status=400)

    if not request.session.session_key:
        request.session.create()

    billing_profile = get_checkout_billing_profile(request)

    # A guest must have established a billing profile first.
    if billing_profile is None:
        return redirect("cart:checkout")

    address = form.save(commit=False)
    address.billing_profile = billing_profile
    address.address_type = address_type
    address.session_key = request.session.session_key

    if request.user.is_authenticated:
        address.user = request.user

    address.save()

    request.session[f"{address_type}_address_id"] = address.pk
    request.session["email_obj"] = billing_profile.email

    redirect_path = (request.POST.get("next") or reverse("cart:checkout"))

    if url_has_allowed_host_and_scheme(
        redirect_path,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(redirect_path)
    return redirect("cart:checkout")
    # except Exception as e:
    #     project_error_log.log(
    #     logging.DEBUG if settings.DEBUG else logging.WARNING,
    #     f'[{now}] def checkout_address_create_view\n{type(e)} {e}', exc_info=True)
    #     return JsonResponse({"Error": str(e)}, status=400)


@require_POST
def checkout_address_reuse_view(request):

    allowed_types = {value for value, label in ADDRESS_TYPE}

    address_type = request.POST.get("address_type")

    if address_type not in allowed_types:
        return HttpResponseBadRequest("Invalid address type.")

    address_id = request.POST.get("shipping_address")

    if not address_id:
        return HttpResponseBadRequest("No address selected.")

    # This queryset is already restricted to the current owner.
    address_qs = get_checkout_address_queryset(
        request,
        address_type=address_type
    )

    # A foreign address ID will return a 404.
    address = get_object_or_404(
        address_qs,
        pk=address_id
    )

    request.session[f"{address_type}_address_id"] = address.pk

    redirect_path = (
        request.POST.get("next")
        or reverse("cart:checkout")
    )

    if url_has_allowed_host_and_scheme(
        redirect_path,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(redirect_path)

    return redirect("cart:checkout")
    # except Exception as e:
    #     project_error_log.log(
    #     logging.DEBUG if settings.DEBUG else logging.WARNING,
    #     f'[{now}] def checkout_address_reuse_view\n{type(e)} {e}', exc_info=True)
    #     return JsonResponse({"Error": str(e)}, status=400)


def checkout_address_change_view(request):
    try:
        form = AddressForm()
        next_ = request.GET.get('next')
        next_post = request.POST.get('next')
        address_type = request.GET.get('address_type') or request.POST.get('id_shipping_type', None)
        redirect_path = next_ or next_post or reverse('cart:checkout')





        address_type = (
            request.GET.get("address_type")
            or request.POST.get("id_shipping_type")
        ) 
        allowed_types = {value for value, label in ADDRESS_TYPE}

        if address_type not in allowed_types:
            return HttpResponseBadRequest("Invalid address type.")

        address_qs = get_checkout_address_queryset(
            request,
            address_type=address_type
        )
        
        # determine billing profile for this request (guest or authenticated)
        email_obj = None
        if request.user.is_authenticated:
            email_obj = request.user.email
            billing_profile, billing_obj_created = BillingProfile.objects.new_or_get(request, email=email_obj)
            address_qs = Address.objects.filter(billing_profile=billing_profile)
        else:
            email_obj = request.session.get('customer_email') or request.session.get('email_obj')

        context = {
            "form": form,
            "address_type": address_type,
            "next": redirect_path,
            "address_qs": address_qs,
            "action_url": reverse('checkout_address_reuse')
        }
        return render(request, 'addresses/create_address.html', context)
    except Exception as e:
        project_error_log.log(
        logging.DEBUG if settings.DEBUG else logging.WARNING,
        f'[{now}] def checkout_address_change_view\n{type(e)} {e}', exc_info=True)
        return JsonResponse({"Error": str(e)}, status=400)


class AddressListView(LoginRequiredMixin, ListView):
    model = Address
    template_name = 'addresses/address_list.html'
    
    def get_queryset(self):
        try:
            if self.request.user.is_authenticated:
                return Address.objects.filter(user=self.request.user)
            else:
                return Address.objects.none()
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] AddressListView get_queryset\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)


class AddressCreateView(LoginRequiredMixin, CreateView):
    model = Address
    form_class = AddressForm
    template_name = 'addresses/create_address.html'
    success_url = reverse_lazy('address:home')
    
    def form_valid(self, form):
        request = self.request
        if request.user.is_authenticated:
            form.instance.user = request.user
            billing_obj, billing_profile_created = BillingProfile.objects.new_or_get(request)
        else:
            billing_obj, billing_profile_created = BillingProfile.objects.new_or_get(request)
        if billing_obj is not None:
            form.instance.billing_profile = billing_obj
        else:
            form.instance.billing_profile = billing_profile_created
        return super().form_valid(form)
    

class AddressUpdateView(LoginRequiredMixin, UpdateView):
    model = Address
    form_class = AddressForm
    template_name = 'addresses/create_address.html'
    success_url = reverse_lazy('address:home')
    
    def get_queryset(self):
        try:
            return Address.objects.filter(user=self.request.user)
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] AddressUpdateView get_queryset\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)
        

class AddressDeleteView(LoginRequiredMixin, DeleteView):
    model = Address
    template_name = 'addresses/address_confirm_delete.html'
    success_url = reverse_lazy('address:home')

    def get_queryset(self):
        try:
            return Address.objects.filter(user=self.request.user)
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] AddressDeleteView get_queryset\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)
