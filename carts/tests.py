from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.http.response import HttpResponseBase
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from carts.models import Cart
from carts.views import checkout_done_view


class CartManagerTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def make_request(self):
        request = self.factory.get('/')
        SessionMiddleware(lambda req: None).process_request(request)
        request.session.save()
        return request

    def test_new_or_get_returns_cart_instance(self):
        request = self.make_request()

        cart_obj, created = Cart.objects.new_or_get(request)

        self.assertTrue(created)
        self.assertIsInstance(cart_obj, Cart)
        self.assertEqual(cart_obj.session_key, request.session.session_key)


class CheckoutDoneViewTests(SimpleTestCase):
    def test_failed_payment_returns_redirect_response(self):
        request = RequestFactory().get(reverse("cart:success"))
        SessionMiddleware(lambda req: None).process_request(request)
        request.session["order_obj"] = "test-order"
        request._messages = FallbackStorage(request)

        with patch(
            "carts.views.Order.objects.get",
            return_value=SimpleNamespace(status="pending"),
        ):
            response = checkout_done_view(request)

        self.assertIsInstance(response, HttpResponseBase)
        self.assertRedirects(
            response, reverse("cart:home"), fetch_redirect_response=False
        )
