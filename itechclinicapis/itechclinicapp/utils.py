import hmac
from time import time
from datetime import date
from urllib.parse import urlencode

from django.conf import settings
from django.utils import timezone
from getstream.models import ChannelInput, ChannelMemberRequest, UserRequest
from getstream.stream import Stream


def years_ago(years):
    today = timezone.localdate()
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        # Nếu là 29/2 thì sẽ lùi về 28/2
        return today.replace(year=today.year - years, day=28)


def build_sepay_qr_url(total_amount, payment_code):
    bank_code = settings.SEPAY_BANK_CODE
    account_number = settings.SEPAY_ACCOUNT_NUMBER

    if not bank_code or not account_number:
        return None

    amount = int(total_amount)
    if amount <= 0 or amount != total_amount:
        return None

    params = urlencode(
        {
            "acc": account_number,
            "bank": bank_code,
            "amount": amount,
            "des": payment_code,
        }
    )
    return f"https://vietqr.app/img?{params}"


def verify_sepay_webhook(raw_body, timestamp, signature):
    secret = settings.SEPAY_WEBHOOK_SECRET
    if not secret or not timestamp or not signature:
        return False

    try:
        signed_at = int(timestamp)
    except ValueError:
        return False

    if abs(time() - signed_at) > 300:
        return False

    message = timestamp.encode() + b"." + raw_body
    digest = hmac.new(secret.encode(), message, "sha256").hexdigest()
    expected_signature = f"sha256={digest}"

    return hmac.compare_digest(expected_signature.encode(), signature.encode())


# Giới hạn tìm kiếm ngày từ 1/1/2020 đến nay
def get_date(value, default):
    try:
        value = date.fromisoformat(value or "")
        return min(max(value, date(2020, 1, 1)), timezone.localdate())
    except ValueError:
        return default


# Giới hạn tìm kiếm từ năm 2020 đến nay
def get_year(value, default):
    try:
        return min(max(int(value or ""), 2020), timezone.localdate().year)
    except ValueError:
        return default


chat_client = Stream(
    api_key=settings.STREAM_API_KEY, api_secret=settings.STREAM_API_SECRET
)


def get_or_create_chatroom(appointment):
    channel_id = f"appointment_{appointment.id}"
    doctor_id = str(appointment.doctor_id)
    patient_id = str(appointment.user_id)
    doctor_fullname = (
        f"{appointment.doctor.user.first_name} {appointment.doctor.user.last_name}"
    )
    patient_fullname = f"{appointment.user.first_name} {appointment.user.last_name}"
    chat_client.upsert_users(
        UserRequest(id=doctor_id, name=doctor_fullname, role="user"),
        UserRequest(id=patient_id, name=patient_fullname, role="user"),
    )
    channel = chat_client.chat.channel("messaging", channel_id)
    channel.get_or_create(
        data=ChannelInput(
            created_by_id=doctor_id,
            members=[
                ChannelMemberRequest(user_id=doctor_id),
                ChannelMemberRequest(user_id=patient_id),
            ],
            custom={
                "name": f"Appointment {channel_id}",
                "appointment_id": appointment.id,
            },
        )
    )
    return channel_id


def format_money(value):
    return f"{value:,.0f}".replace(",", ".")
