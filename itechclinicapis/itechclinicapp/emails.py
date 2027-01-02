from django.core.mail import send_mail
from django.utils import timezone


def _send_appointment_mail(appointment, subject, heading, note):
    patient = appointment.user
    if not patient.email:
        return
    start = timezone.localtime(appointment.start).strftime("%H:%M ngày %d/%m/%Y")
    text = (
        f"Xin chào {patient},\n\n"
        f"{heading}\n"
        f"Bác sĩ: {appointment.doctor}\n"
        f"Chuyên khoa: {appointment.doctor.specialty}\n"
        f"Thời gian: {start}\n\n"
        f"{note}\n\n"
        "Bệnh viện đa khoa iTech Clinic"
    )

    send_mail(subject, text, None, [patient.email])


def send_appointment_created(appointment):
    _send_appointment_mail(
        appointment,
        subject="[iTech Clinic] Đặt lịch khám thành công",
        heading="Bạn đã đặt lịch khám thành công.",
        note="Vui lòng có mặt đúng giờ. Nếu bận, bạn có thể hủy lịch trong ứng dụng.",
    )


def send_appointment_canceled(appointment):
    _send_appointment_mail(
        appointment,
        subject="[iTech Clinic] Lịch khám đã được hủy",
        heading="Lịch khám của bạn đã được hủy.",
        note="Bạn có thể đặt lại lịch khác trong ứng dụng bất cứ lúc nào.",
    )
