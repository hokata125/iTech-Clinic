import re
import nh3
from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from datetime import date, timedelta
from uuid import uuid4
from PIL import Image
from rest_framework import serializers
from rest_framework.serializers import ModelSerializer
from . import utils
from .models import (
    User,
    AppointmentService,
    Service,
    Appointment,
    Disease,
    Doctor,
    Specialty,
    Prescription,
    Medicine,
    TestResult,
    DoctorSchedule,
    Patient,
    Payment,
)


class SimpleUserSerializer(ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "dob",
            "address",
            "gender",
            "avatar",
            "role",
        ]
        extra_kwargs = {
            "role": {"read_only": True},
        }

    def validate_phone(self, value):
        if not re.fullmatch(r"0[0-9]{9}", value):
            raise serializers.ValidationError(
                "Số điện thoại phải bắt đầu bằng 0 và có 10 chữ số!"
            )
        return value

    def validate_dob(self, value):
        if value > timezone.localdate() or value < date(1900, 1, 1):
            raise serializers.ValidationError("Ngày sinh không hợp lệ.")
        return value

    def validate_avatar(self, value):
        if value:
            if value.content_type not in ["image/jpeg", "image/png", "image/webp"]:
                raise serializers.ValidationError(
                    "Ảnh phải có định dạng JPEG, PNG hoặc WEBP!"
                )
            if value.size > 5 * 1024 * 1024:
                raise serializers.ValidationError("Ảnh phải có kích thước dưới 5MB!")
            try:
                img = Image.open(value)
                img.verify()
            except Exception:
                raise serializers.ValidationError("Ảnh không hợp lệ!")
            finally:
                value.seek(0)
        return value

    def validate(self, attrs):
        input_fields = ["first_name", "last_name", "address"]
        for field in input_fields:
            if field in attrs and nh3.is_html(attrs[field]):
                raise serializers.ValidationError(
                    {field: "Vui lòng nhập văn bản thuần."}
                )
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.avatar:
            data["avatar"] = instance.avatar.url
        return data


class UserSerializer(SimpleUserSerializer):
    class Meta:
        model = SimpleUserSerializer.Meta.model
        fields = SimpleUserSerializer.Meta.fields + ["username", "password"]
        extra_kwargs = {
            "password": {"write_only": True, "required": True},
            "username": {"required": True, "allow_blank": False},
            "first_name": {"required": True, "allow_blank": False},
            "last_name": {"required": True, "allow_blank": False},
            "email": {"required": True, "allow_blank": False},
            "phone": {"required": True, "allow_blank": False},
            "dob": {"required": True},
            "address": {"required": True, "allow_blank": False},
            "gender": {"required": True},
            "role": {"read_only": True},
        }

    def validate_username(self, value):
        if nh3.is_html(value):
            raise serializers.ValidationError("Username không hợp lệ!")
        return value

    def create(self, validated_data):
        user = User(**validated_data)
        user.set_password(user.password)
        user.save()
        user.refresh_from_db()
        return user


class PatientSerializer(ModelSerializer):
    class Meta:
        model = Patient
        fields = ["weight", "height", "chronic_diseases", "allergies"]

    def validate_weight(self, value):
        if not value:
            raise serializers.ValidationError("Cân nặng không được để trống")
        if not 1 < value <= 500:
            raise serializers.ValidationError("Cân nặng không phù hợp")
        return value

    def validate_height(self, value):
        if not value:
            raise serializers.ValidationError("Chiều cao không được để trống")
        if not 50 < value <= 300:
            raise serializers.ValidationError("Chiều cao không phù hợp")
        return value

    def validate(self, attrs):
        for field in ["allergies", "chronic_diseases"]:
            if attrs.get(field) and nh3.is_html(attrs[field]):
                raise serializers.ValidationError(
                    {field: "Vui lòng nhập văn bản thuần."}
                )
        return attrs


class DoctorScheduleSerializer(ModelSerializer):
    class Meta:
        model = DoctorSchedule
        fields = ["id", "start_time", "hours", "duration"]
        read_only_fields = fields


class DoctorAppointmentSerializer(ModelSerializer):
    class Meta:
        model = Appointment
        fields = [
            "id",
            "user",
            "status",
            "start",
            "reason",
            "symptoms",
            "diagnosis",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["patient_first_name"] = instance.user.first_name
        data["patient_last_name"] = instance.user.last_name
        return data


class DoctorAppointmentUpdateSerializer(ModelSerializer):
    diagnosis = serializers.PrimaryKeyRelatedField(
        queryset=Disease.objects.filter(active=True), required=False
    )

    class Meta:
        model = Appointment
        fields = ["status", "symptoms", "diagnosis"]

    def validate_symptoms(self, value):
        if value and nh3.is_html(value):
            raise serializers.ValidationError("Triệu chứng không hợp lệ!")
        return value

    def validate_status(self, value):
        if (
            self.instance.status != Appointment.AppointmentStatus.SCHEDULED
            or value != Appointment.AppointmentStatus.PENDING
        ):
            raise serializers.ValidationError(
                "Bác sĩ chỉ được chuyển lịch từ 'Đã đặt lịch' sang 'Đang khám'."
            )
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Dữ liệu không được để trống.")
        if ("symptoms" in attrs or "diagnosis" in attrs) and (
            self.instance.status != Appointment.AppointmentStatus.PENDING
        ):
            raise serializers.ValidationError(
                "Chỉ được ghi nhận triệu chứng hoặc chẩn đoán khi lịch đang khám."
            )
        return attrs


class AppointmentCompleteSerializer(serializers.Serializer):
    def validate(self, attrs):
        appointment = self.context["appointment"]

        if appointment.status == Appointment.AppointmentStatus.COMPLETED:
            if not hasattr(appointment, "payment"):
                raise serializers.ValidationError(
                    "Lịch đã hoàn tất nhưng chưa có hóa đơn."
                )
        elif appointment.status != Appointment.AppointmentStatus.PENDING:
            raise serializers.ValidationError("Chỉ được kết thúc lượt đang khám.")

        return attrs

    def create(self, validated_data):
        appointment = self.context["appointment"]

        if appointment.status == Appointment.AppointmentStatus.COMPLETED:
            return appointment.payment

        service_total = appointment.services.filter(active=True).aggregate(
            total=Sum("price", default=0)
        )["total"]
        medicine_total = appointment.prescriptions.filter(active=True).aggregate(
            total=Sum(F("quantity") * F("unit_price"), default=0)
        )["total"]
        total_amount = service_total + medicine_total

        if total_amount < 0:
            raise serializers.ValidationError("Tổng tiền không được âm.")

        paid_at = timezone.now() if total_amount == 0 else None
        payment, _ = Payment.objects.get_or_create(
            appointment=appointment,
            defaults={
                "status": (
                    Payment.PaymentStatus.PAID
                    if paid_at
                    else Payment.PaymentStatus.PENDING
                ),
                "total_amount": total_amount,
                "payment_code": f"DH{uuid4().hex[:20].upper()}",
                "paid_at": paid_at,
            },
        )

        appointment.status = Appointment.AppointmentStatus.COMPLETED
        appointment.save(update_fields=["status", "updated_at"])
        return payment


class PaymentSerializer(ModelSerializer):
    appointment_status = serializers.CharField(
        source="appointment.status", read_only=True
    )

    class Meta:
        model = Payment
        fields = (
            "id",
            "appointment",
            "appointment_status",
            "status",
            "total_amount",
            "payment_code",
            "paid_at",
        )
        read_only_fields = fields


class PaymentInvoiceSerializer(PaymentSerializer):
    qr_url = serializers.SerializerMethodField()

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ("qr_url",)

    def get_qr_url(self, payment):
        if payment.status != Payment.PaymentStatus.PENDING:
            return None

        return utils.build_sepay_qr_url(
            total_amount=payment.total_amount,
            payment_code=payment.payment_code,
        )


class SePayWebhookSerializer(serializers.Serializer):
    id = serializers.IntegerField(min_value=1)
    accountNumber = serializers.CharField()
    code = serializers.CharField(max_length=32, allow_null=True, allow_blank=True)
    transferType = serializers.ChoiceField(choices=["in", "out"])
    transferAmount = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        if attrs["transferType"] != "in":
            raise serializers.ValidationError("Chỉ xử lý giao dịch tiền vào.")

        if attrs["accountNumber"] != settings.SEPAY_ACCOUNT_NUMBER:
            raise serializers.ValidationError("Tài khoản nhận tiền không hợp lệ.")

        if not attrs["code"]:
            raise serializers.ValidationError("Giao dịch chưa có mã thanh toán.")

        return attrs

    @transaction.atomic
    def save(self):
        data = self.validated_data

        payment = (
            Payment.objects.select_for_update()
            .filter(payment_code=data["code"].upper(), active=True)
            .first()
        )

        if payment is None:
            raise serializers.ValidationError("Không tìm thấy hóa đơn.")

        if payment.total_amount != data["transferAmount"]:
            raise serializers.ValidationError(
                "Số tiền chuyển khoản không khớp với hóa đơn."
            )

        if payment.sepay_transaction_id == data["id"]:
            return payment

        if payment.status != Payment.PaymentStatus.PENDING:
            raise serializers.ValidationError("Hóa đơn đã được thanh toán.")

        if Payment.objects.filter(sepay_transaction_id=data["id"]).exists():
            raise serializers.ValidationError(
                "Giao dịch này đã được ghi nhận cho hóa đơn khác."
            )

        payment.status = Payment.PaymentStatus.PAID
        payment.sepay_transaction_id = data["id"]
        payment.paid_at = timezone.now()
        payment.save(
            update_fields=["status", "sepay_transaction_id", "paid_at", "updated_at"]
        )
        return payment


class SpecialtySerializer(ModelSerializer):
    class Meta:
        model = Specialty
        fields = ["id", "name", "description", "image"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data["image"] = instance.image.url
        return data


class DoctorSerializer(ModelSerializer):
    class Meta:
        model = Doctor
        fields = ["background", "specialty"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["specialty"] = {
            "id": instance.specialty.pk,
            "name": instance.specialty.name,
        }
        return data


class PublicDoctorSerializer(DoctorSerializer):
    id = serializers.IntegerField(source="user_id", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    avatar = serializers.CharField(
        source="user.avatar", read_only=True, allow_null=True
    )

    class Meta(DoctorSerializer.Meta):
        fields = DoctorSerializer.Meta.fields + [
            "id",
            "first_name",
            "last_name",
            "avatar",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.user.avatar:
            data["avatar"] = instance.user.avatar.url
        return data


class BriefDoctorSerializer(ModelSerializer):
    class Meta:
        model = Doctor
        fields = ["user", "specialty"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["user"] = {
            "id": instance.user_id,
            "first_name": instance.user.first_name,
            "last_name": instance.user.last_name,
        }
        data["specialty"] = {
            "id": instance.specialty_id,
            "name": instance.specialty.name,
        }
        return data


class ServiceSerializer(ModelSerializer):
    class Meta:
        model = Service
        fields = ["id", "name", "price", "description", "image"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data["image"] = instance.image.url
        return data


class DiseaseSerializer(ModelSerializer):
    class Meta:
        model = Disease
        fields = ["id", "name"]


class AppointmentSerializer(ModelSerializer):
    doctor_info = BriefDoctorSerializer(source="doctor", read_only=True)
    diagnosis = DiseaseSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "start",
            "status",
            "reason",
            "user",
            "doctor",
            "doctor_info",
            "symptoms",
            "diagnosis",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "status",
            "symptoms",
            "diagnosis",
            "updated_at",
        ]
        extra_kwargs = {
            "doctor": {"write_only": True},
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["user"] = {
            "id": instance.user_id,
            "first_name": instance.user.first_name,
            "last_name": instance.user.last_name,
        }
        if instance.status != Appointment.AppointmentStatus.COMPLETED:
            data["diagnosis"] = None
        return data

    def validate(self, attrs):
        start = attrs["start"]
        if start <= timezone.now():
            raise serializers.ValidationError("Giờ khám không phù hợp")

        schedule = (
            DoctorSchedule.objects.filter(
                active=True, doctor=attrs["doctor"], start_time__lte=start
            )
            .order_by("-start_time")
            .first()
        )
        if not schedule:
            raise serializers.ValidationError("Bác sĩ không làm việc vào ca này")
        duration = timedelta(minutes=schedule.duration)
        schedule_end = schedule.start_time + timedelta(hours=schedule.hours)
        if start + duration > schedule_end:
            raise serializers.ValidationError("Bác sĩ không làm việc vào ca này")
        self.duration = schedule.duration

        reason = attrs.get("reason")
        if reason and nh3.is_html(reason):
            raise serializers.ValidationError("Dữ liệu không hợp lệ")
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        start = validated_data["start"]
        duration = getattr(self, "duration", 15)
        doctor = Doctor.objects.select_for_update().get(pk=validated_data["doctor"].pk)
        existed_appointment = Appointment.objects.filter(
            active=True,
            doctor=doctor,
            status__in=[
                Appointment.AppointmentStatus.SCHEDULED,
                Appointment.AppointmentStatus.PENDING,
            ],
            start__lt=start + timedelta(minutes=duration),
            start__gt=start - timedelta(minutes=duration),
        ).exists()
        if existed_appointment:
            raise serializers.ValidationError("Đã bị trùng với lịch khám khác")

        return super().create(validated_data)


class TestResultSerializer(ModelSerializer):
    class Meta:
        model = TestResult
        fields = [
            "id",
            "result_data",
            "conclusion",
            "tested_by",
            "created_at",
        ]
        read_only_fields = ["id", "tested_by", "created_at"]

    def validate(self, attrs):
        if not attrs.get("result_data") and not attrs.get("conclusion"):
            raise serializers.ValidationError("Cần nhập dữ liệu kết quả hoặc kết luận.")
        for field in ("result_data", "conclusion"):
            value = attrs.get(field)
            if value and nh3.is_html(value):
                raise serializers.ValidationError(
                    {field: "Vui lòng nhập văn bản thuần."}
                )
        return attrs

    def create(self, validated_data):
        appointment_service = self.context.get("appointment_service")
        if (
            appointment_service.appointment.status
            != Appointment.AppointmentStatus.PENDING
        ):
            raise serializers.ValidationError(
                "Chỉ được ghi kết quả khi lịch đang khám."
            )
        if TestResult.objects.filter(appointment_service=appointment_service).exists():
            raise serializers.ValidationError("Chỉ định này đã có kết quả.")

        return TestResult.objects.create(
            appointment_service=appointment_service,
            tested_by=self.context.get("request").user.doctor,
            **validated_data,
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        doctor = instance.tested_by
        data["tested_by"] = {
            "id": doctor.user_id,
            "first_name": doctor.user.first_name,
            "last_name": doctor.user.last_name,
        }
        return data


class AppointmentServiceSerializer(ModelSerializer):
    test_result = TestResultSerializer(read_only=True, allow_null=True)

    class Meta:
        model = AppointmentService
        fields = ["id", "service", "price", "test_result"]
        read_only_fields = ["id", "price"]
        extra_kwargs = {"service": {"queryset": Service.objects.filter(active=True)}}

    def create(self, validated_data):
        appointment = self.context.get("appointment")
        if appointment.status != Appointment.AppointmentStatus.PENDING:
            raise serializers.ValidationError(
                "Chỉ được chỉ định dịch vụ khi lịch đang khám."
            )

        service = validated_data.get("service")
        return AppointmentService.objects.create(
            appointment=appointment, service=service, price=service.price
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["service"] = {"id": instance.service_id, "name": instance.service.name}
        return data


class PrescriptionSerializer(ModelSerializer):
    quantity = serializers.IntegerField(min_value=1)

    class Meta:
        model = Prescription
        fields = [
            "id",
            "created_at",
            "medicine",
            "quantity",
            "unit_price",
            "instruction",
        ]
        read_only_fields = ["id", "created_at", "unit_price"]
        extra_kwargs = {
            "medicine": {"required": True},
            "instruction": {
                "required": True,
                "allow_blank": False,
                "allow_null": False,
            },
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["medicine"] = {
            "id": instance.medicine_id,
            "name": instance.medicine.name,
            "unit": instance.medicine.unit,
        }
        return data

    @transaction.atomic
    def create(self, validated_data):
        appointment = self.context.get("appointment")
        if appointment.status != Appointment.AppointmentStatus.PENDING:
            raise serializers.ValidationError(
                {"err": "Chỉ được kê thuốc khi lịch đang khám."}
            )

        medicine = (
            Medicine.objects.select_for_update()
            .filter(id=validated_data.get("medicine").id)
            .first()
        )
        if not medicine or not medicine.active:
            raise serializers.ValidationError("Không tìm thấy thuốc")

        if medicine.expired < timezone.localdate():
            raise serializers.ValidationError("Thuốc đã hết hạn")

        quantity = validated_data.get("quantity")
        if quantity > medicine.stock:
            raise serializers.ValidationError("Không đủ số lượng tồn kho")

        medicine.stock -= quantity
        medicine.save()

        return Prescription.objects.create(
            appointment=appointment,
            medicine=medicine,
            quantity=quantity,
            unit_price=medicine.unit_price,
            instruction=validated_data.get("instruction"),
        )


class AppointmentDetailSerializer(AppointmentSerializer):
    services = AppointmentServiceSerializer(many=True, read_only=True)
    prescriptions = PrescriptionSerializer(many=True, read_only=True)

    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + [
            "services",
            "prescriptions",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.status == Appointment.AppointmentStatus.COMPLETED:
            return data
        # Chưa khám xong: bác sĩ phụ trách vẫn xem được đầy đủ
        request = self.context.get("request")
        if request and instance.doctor.user_id == request.user.id:
            if instance.diagnosis_id is not None:
                data["diagnosis"] = DiseaseSerializer(instance.diagnosis).data
            return data
        # Chưa khám xong: ẩn thông tin có thể làm lộ chẩn đoán với bệnh nhân
        data["prescriptions"] = []
        for service in data["services"]:
            if service["test_result"]:
                service["test_result"]["conclusion"] = None
        return data
