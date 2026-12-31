from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from payment.models import EmailOutbox


class Command(BaseCommand):

    help = "Send pending order confirmation emails."

    def handle(self, *args, **options):

        pending_ids = list(
            EmailOutbox.objects.filter(
                status__in=[
                    EmailOutbox.Status.PENDING,
                    EmailOutbox.Status.FAILED,
                ]
            ).values_list("pk", flat=True)[:100]
        )

        for outbox_id in pending_ids:

            with transaction.atomic():

                outbox = (
                    EmailOutbox.objects
                    .select_for_update()
                    .select_related("order")
                    .get(pk=outbox_id)
                )

                if outbox.status == EmailOutbox.Status.SENT:
                    continue

                outbox.attempts += 1

                try:
                    order = outbox.order

                    # Replace with your existing order email
                    # implementation and correct recipient field.
                    send_mail(
                        subject=f"Order confirmation #{order.pk}",
                        message="Thank you for your order.",
                        from_email=None,
                        recipient_list=[order.billing_profile.email],
                        fail_silently=False,
                    )

                    outbox.status = EmailOutbox.Status.SENT
                    outbox.sent_at = timezone.now()
                    outbox.last_error = ""

                except Exception as exc:
                    outbox.status = EmailOutbox.Status.FAILED
                    outbox.last_error = str(exc)[:4000]

                outbox.save()