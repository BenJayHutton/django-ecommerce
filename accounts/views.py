import logging
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.generic import CreateView, FormView, DetailView, View, UpdateView
from django.views.generic.edit import FormMixin

from ecommerce.mixins import NextUrlMixin, RequestFormAttachMixin
from addresses.models import Address
from billing.models import BillingProfile
from orders.models import Order

from .forms import LoginForm, RegisterForm, GuestForm, ReactivateEmailForm, UserDetailChangeForm
from .models import EmailActivation, User, GuestEmail

now = timezone.now()
project_error_log = logging.getLogger("project_error_log")

class Accounts(LoginRequiredMixin, DetailView):
    template_name = 'accounts/home.html'

    def get_context_data(self, *args, **kwargs):
        try:
            request = self.request
            context = super(Accounts, self).get_context_data(*args, **kwargs)
            context['title'] = "Account Home"
            context['description'] = "Account Home"
            return context
        except Exception as e:
            project_error_log.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f'[{now}] Accounts get_context_data\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)
        
    def get_object(self):
        return self.request.user


class AccountEmailActivateView(FormMixin, View):
    success_url = '/'
    form_class = ReactivateEmailForm
    key = None

    def get(self, request, key=None, *args, **kwargs):
        try:
            self.key = key
            if key is not None:
                qs = EmailActivation.objects.filter(key__iexact=key)
                confirm_qs = qs.confirmable()
                if confirm_qs.count() == 1:
                    obj = confirm_qs.first()
                    obj.activate()
                    messages.success(
                        request, "your email has been confirmed, please login.")
                    return redirect("accounts:login")
                else:
                    activated_qs = qs.filter(activated=True)
                    if activated_qs.exists():
                        reset_link = reverse("password_reset")
                        msg = """Your email has already been confirmed
                        Do you need to <a href="{link}">reset your password?</a>
                        """.format(link=reset_link)
                        messages.success(request, mark_safe(msg))
                        return redirect("accounts:login")
            context = {
                'form': self.get_form(),
                'key': key,
            }
            return render(request, 'registration/activation-error.html', context)
        except Exception as e:
            project_error_log.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f'[{now}] AccountEmailActivateView GET\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)

    def post(self, request, *args, **kwargs):
        try:
            form = self.get_form()
            if form.is_valid():
                return self.form_valid(form)
            else:
                return self.form_invalid(form)
        except Exception as e:
            project_error_log.log(
            logging.DEBUG if settings.DEBUG else logging.WARNING,
            f'[{now}] AccountEmailActivateView post\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)

    def form_valid(self, form):
        msg = """Activation link sent, please check email"""
        messages.success(self.request, msg)
        email = form.cleaned_data.get("email")
        obj = EmailActivation.objects.email_exists(email).first()
        user = obj.user
        new_activation = EmailActivation.objects.create(user=user, email=email)
        new_activation.send_activation_email()
        return super(AccountEmailActivateView, self).form_valid(form)

    def form_invalid(self, form):
        request = self.request
        context = {
            'form': form,
            'key': self.key,
        }
        return render(request, 'registration/activation-error.html', context)


class GuestRegisterView(NextUrlMixin, RequestFormAttachMixin, CreateView):
    model = GuestEmail
    form_class = GuestForm
    default_next = reverse_lazy('accounts:register')

    def get_success_url(self):
        return self.get_next_url()
    
    def form_valid(self, form):

        request = self.request
        email = form.cleaned_data['email'].strip().lower()

        # Ensure the session has a key.
        if not request.session.session_key:
            request.session.create()

        session_key = request.session.session_key

        guest_obj, created = GuestEmail.objects.get_or_create(
            email=email,
            session_key=session_key
        )

        # Store the exact GuestEmail record in the session.
        request.session['guest_email_id'] = guest_obj.pk

        return redirect(self.get_next_url())

    def form_invalid(self, form):
        return redirect(self.default_next)


class LoginView(NextUrlMixin, RequestFormAttachMixin, FormView):
    form_class = LoginForm
    success_url = '/'
    template_name = 'accounts/login.html'
    default_next = "/"

    def form_valid(self, form):
        next_path = self.get_next_url()
        return redirect(next_path)


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('accounts:login')

    def form_valid(self, form):
        request = self.request
        if not request.session.session_key:
            request.session.create()
        session_key = request.session.session_key

        try:
            with transaction.atomic():

                # Create the registered user.
                user = form.save()

                email = user.email.strip().lower()

                # Lock or create the BillingProfile.
                billing_profile, created = (
                    BillingProfile.objects.select_for_update()
                    .get_or_create(
                        email=email,
                        defaults={'user': user, 'session_key': session_key}
                    )
                )

                # Ensure the BillingProfile belongs to this user.
                if billing_profile.user_id not in (None, user.pk):
                    raise ValidationError("This BillingProfile belongs to another user.")

                billing_profile.user = user
                billing_profile.session_key = session_key
                billing_profile.save(update_fields=['user', 'session_key', 'update'])

                # Find the GuestEmail belonging to this session.
                guest_email_id = request.session.get('guest_email_id')

                guest_obj = None

                if guest_email_id:
                    guest_obj = GuestEmail.objects.select_for_update().filter(
                        pk=guest_email_id,
                        email__iexact=email,
                        session_key=session_key
                    ).first()

                # Associate the guest record if available.
                if guest_obj:
                    existing_profile = (
                        BillingProfile.objects.filter(guest_user=guest_obj).exclude(pk=billing_profile.pk).first()
                    )

                    if existing_profile:
                        raise ValidationError(
                            "Guest email is already associated \nwith another BillingProfile."
                        )


                    if guest_obj:
                        # Is this GuestEmail already assigned elsewhere?
                        existing_profile = BillingProfile.objects.filter(guest_user=guest_obj
                        ).exclude(pk=billing_profile.pk).first()

                        if existing_profile:
                            raise ValidationError("This guest email is already assigned to another profile.")

                        # Is this BillingProfile already assigned another GuestEmail?
                        if billing_profile.guest_user_id not in (None,guest_obj.pk):
                            raise ValidationError("This BillingProfile already has another guest association.")

                        billing_profile.guest_user = guest_obj
                        billing_profile.save(update_fields=['guest_user', 'update'])

                # Associate guest addresses.
                Address.objects.filter(session_key=session_key, user__isnull=True).update(user=user)

                Address.objects.filter(
                    session_key=session_key,
                    billing_profile__isnull=True
                ).update(billing_profile=billing_profile)

                # Associate existing orders.
                Order.objects.filter(
                    session_key=session_key,
                    billing_profile__isnull=True
                ).update(billing_profile=billing_profile)

                # Remove guest session reference.
                request.session.pop('guest_email_id', None)

                # Set the guest flag correctly.
                if user.guest:
                    user.guest = False
                    user.save(update_fields=['guest'])

                transaction.on_commit(
                    lambda: messages.success(request, "Account created. Please check your email to activate.")
                )
        except Exception as e:
            project_error_log.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f"RegisterView transaction failed\n{e}", exc_info=True)

            form.add_error(None, "Your registration could not be completed.\nPlease try again.")
            return self.form_invalid(form)

        return super().form_valid(form)


class UserDetailUpdateView(LoginRequiredMixin, UpdateView):
    form_class = UserDetailChangeForm
    template_name = 'accounts/detail-update-view.html'

    def get_object(self):
        try:
            return self.request.user
        except Exception as e:
            project_error_log.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f'[{now}] UserDetailUpdateView get_object\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)

    def get_context_data(self, *args, **kwargs):
        try:
            context = super(
                UserDetailUpdateView,
                self).get_context_data(*args, **kwargs)
            context['title'] = 'Change your Account Details'
            return context
        except Exception as e:
            project_error_log.log(
                logging.DEBUG if settings.DEBUG else logging.WARNING,
                f'[{now}] UserDetailUpdateView get_context_data\n{type(e)} {e}', exc_info=True)
            return JsonResponse({"Error": str(e)}, status=400)

    def get_success_url(self):
        return reverse("account:home")


def logout_view(request):
    logout(request)
    return redirect("account:login")
