from celery import shared_task

from . import emails
from .models import Appointment

RETRY = {"autoretry_for": (OSError,), "retry_backoff": True, "max_retries": 3}


def _get_appointment(appointment_id):
    return Appointment.objects.select_related(
        "user", "doctor__user", "doctor__specialty"
    ).get(pk=appointment_id)


@shared_task(**RETRY)
def send_created_mail(appointment_id):
    emails.send_appointment_created(_get_appointment(appointment_id))


@shared_task(**RETRY)
def send_canceled_mail(appointment_id):
    emails.send_appointment_canceled(_get_appointment(appointment_id))
