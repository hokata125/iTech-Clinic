import hmac
from time import time
from datetime import date
from urllib.parse import urlencode

from django.conf import settings
from django.utils import timezone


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
