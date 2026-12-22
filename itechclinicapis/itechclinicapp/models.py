from django.db import models
from cloudinary.models import CloudinaryField
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _


class BaseModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    active = models.BooleanField(default=True)

    class Meta:
        abstract = True


class User(AbstractUser):
    class UserRole(models.TextChoices):
        DOCTOR = "DOCTOR", 'Bác sĩ'
        PATIENT = "PATIENT", 'Bệnh nhân'
        ADMIN = "ADMIN", 'Quản trị viên'

    class Gender(models.TextChoices):
        MALE = "MALE", 'Nam'
        FEMALE = "FEMALE", 'Nữ'


    role = models.CharField(
        max_length=20, choices=UserRole.choices, default=UserRole.PATIENT
    )
    phone = models.CharField(max_length=10, null=False, unique=True)
    avatar = CloudinaryField(null=False, default="a4uvsgmyp7sn10hurnjf.jpg")
    address = models.TextField(null=False)
    gender = models.CharField(max_length=10, choices=Gender.choices, null=False)
    dob = models.DateField(null=False)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Patient(BaseModel):
    class BloodType(models.TextChoices):
        A = "A"
        B = "B"
        AB = "AB"
        O = "O"

    user = models.OneToOneField(
        User, on_delete=models.PROTECT, primary_key=True, related_name="patient"
    )
    weight = models.FloatField(null=False)
    height = models.IntegerField(null=False)
    allergies = models.TextField(null=True, blank=True)
    chronic_diseases = models.TextField(null=True, blank=True)
    blood_type = models.CharField(max_length=2, choices=BloodType.choices, null=True)

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name}"


class Specialty(BaseModel):
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    image = CloudinaryField(null=True)

    def __str__(self):
        return self.name


class Doctor(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.PROTECT, primary_key=True, related_name="doctor"
    )
    specialty = models.ForeignKey(Specialty, on_delete=models.PROTECT)
    background = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"BS. {self.user.first_name} {self.user.last_name}"


class DoctorSchedule(BaseModel):
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT)
    start_time = models.DateTimeField(null=False)
    hours = models.IntegerField(default=1)
    duration = models.IntegerField(default=15)


class Disease(BaseModel):
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Appointment(BaseModel):
    class AppointmentStatus(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Đã đặt lịch"
        PENDING = "PENDING", "Đang chờ khám"
        COMPLETED = "COMPLETED", "Đã khám"
        CANCELED = "CANCELED", "Đã hủy"

    user = models.ForeignKey(User, on_delete=models.PROTECT)
    doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="doctor_appointments"
    )
    status = models.CharField(
        max_length=20,
        choices=AppointmentStatus.choices,
        default=AppointmentStatus.SCHEDULED,
    )
    start = models.DateTimeField()
    reason = models.TextField(null=True, blank=True)
    symptoms = models.TextField(null=True, blank=True)
    diagnosis = models.ForeignKey(Disease, on_delete=models.PROTECT, default=1)
    # Luồng: patient đặt appointment -> doctor tạo appointmentservice dựa vào appointment -> doctor sửa diagnosis dựa vào result ở appointmentservice


class Prescription(BaseModel):
    class PrescriptionStatus(models.TextChoices):
        PENDING = "PENDING", "Đang chờ xác nhận"
        PAID = "PAID", "Đã thanh toán"
        DISPENSED = "DISPENSED", "Đã phân phát"

    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT)
    status = models.CharField(
        max_length=20,
        choices=PrescriptionStatus.choices,
        default=PrescriptionStatus.PENDING,
    )

    medicine = models.ForeignKey("Medicine", on_delete=models.PROTECT, default=1)
    quantity = models.IntegerField(null=False, default=1)
    dose = models.IntegerField(null=False, default=1)
    frequency = models.IntegerField(null=False, default=1)
    duration_day = models.IntegerField(null=False, default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    note = models.TextField(null=True, blank=True)


class MedicineCategory(BaseModel):
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Medicine(BaseModel):
    name = models.CharField(max_length=100)
    category = models.ForeignKey(
        MedicineCategory, on_delete=models.PROTECT, related_name="medicines", default=1
    )
    stock = models.IntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=50)
    expired = models.DateField()

    def __str__(self):
        return self.name

    class Meta:
        unique_together = ("name", "category")


class Service(BaseModel):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField(null=True, blank=True)
    image = CloudinaryField(null=True)

    def __str__(self):
        return self.name


class AppointmentService(BaseModel):
    appointment = models.ForeignKey(
        Appointment, on_delete=models.PROTECT, related_name="services"
    )
    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    quantity = models.IntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    result = models.TextField(null=True, blank=True)

class TestResult(BaseModel):
    class ResultType(models.TextChoices):
        BLOOD = "BLOOD", "Máu"
        URINE = "URINE", "Nước tiểu"
        XRAY = "XRAY", "X-quang"
        ULTRASOUND = "ULTRASOUND", "Siêu âm"
        OTHER = "OTHER", "Khác"

    appointment_service = models.OneToOneField(
        AppointmentService, on_delete=models.PROTECT, related_name="test_result"
    )
    result_type = models.CharField(
        max_length=20, choices=ResultType.choices, default=ResultType.OTHER
    )
    tested_by = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="test_results"
    )
    result_data = models.JSONField(null=True, blank=True)
    conclusion = models.TextField(null=True, blank=True)