import re
import nh3
from django.utils import timezone
from datetime import date
from PIL import Image
from rest_framework import serializers
from rest_framework.serializers import ModelSerializer
from .models import User, AppointmentService, Service, Appointment, Disease, Doctor, Specialty, PrescriptionDetail, \
    Prescription, TestResult, DoctorSchedule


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
                raise serializers.ValidationError({field: "Dữ liệu không hợp lệ"})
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


class DoctorScheduleSerializer(ModelSerializer):
    class Meta:
        model = DoctorSchedule
        fields = ["id", "start_time", "hours", "duration"]
        read_only_fields = fields


class DoctorAppointmentSerializer(ModelSerializer):
    class Meta:
        model = Appointment
        fields = [
            "id", "user", "status", "start", "reason",
            "symptoms", "diagnosis",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["patient_first_name"] = instance.user.first_name
        data["patient_last_name"] = instance.user.last_name
        return data


class SpecialtySerializer(ModelSerializer):
    class Meta:
        model = Specialty
        fields = ['id', 'name', 'description', 'image']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data['image'] = instance.image.url
        return data


class DoctorSerializer(ModelSerializer):
    class Meta:
        model = Doctor
        fields = ['user_id', 'background', 'specialty']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['id'] = instance.user_id
        data['first_name'] = instance.user.first_name
        data['last_name'] = instance.user.last_name
        data['email'] = instance.user.email
        data['specialty'] = {'id': instance.specialty.pk, 'name': instance.specialty.name}
        if instance.user.avatar:
            data['avatar'] = instance.user.avatar.url
        return data


class BriefDoctorSerializer(ModelSerializer):
    class Meta:
        model = Doctor
        fields = ['user', 'specialty']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['user'] = {'id': instance.user_id, 'first_name': instance.user.first_name,
                        'last_name': instance.user.last_name}
        data["specialty"] = {
            "id": instance.specialty_id,
            "name": instance.specialty.name,
        }
        return data


class ServiceSerializer(ModelSerializer):
    class Meta:
        model = Service
        fields = '__all__'

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data["image"] = instance.image.url
        return data


class DiseaseSerializer(ModelSerializer):
    class Meta:
        model = Disease
        fields = ['id', 'name']


class AppointmentSerializer(ModelSerializer):
    doctor = BriefDoctorSerializer(read_only=True)
    diagnosis = DiseaseSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = ['id', 'start', 'status', 'reason', 'user', 'doctor', 'diagnosis']
        extra_kwargs = {
            'user': {'read_only': True},
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['user'] = {'id': instance.user_id, 'first_name': instance.user.first_name,
                        'last_name': instance.user.last_name}
        if instance.status != Appointment.AppointmentStatus.COMPLETED:
            data["diagnosis"] = None
        return data


class TestResultSerializer(ModelSerializer):
    class Meta:
        model = TestResult
        fields = ['id', 'result_type', 'result_data', 'conclusion', 'tested_by', 'created_at']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        doctor = instance.tested_by
        data['tested_by'] = {'id': doctor.user_id, 'first_name': doctor.user.first_name,
                             'last_name': doctor.user.last_name}
        return data

class AppointmentServiceSerializer(ModelSerializer):
    test_result = TestResultSerializer(read_only=True, allow_null=True)
    class Meta:
        model = AppointmentService
        fields = ['id', 'service', 'quantity', 'unit_price', 'result', 'test_result']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['service'] = {'id': instance.service_id, 'name': instance.service.name}
        return data

class PrescriptionDetailSerializer(ModelSerializer):
    class Meta:
        model = PrescriptionDetail
        fields = ['id', 'medicine', 'quantity', 'dose', 'frequency', 'duration_day', 'unit_price', 'note']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['medicine'] = {'id': instance.medicine_id, 'name': instance.medicine.name, 'unit': instance.medicine.unit}
        return data

class PrescriptionSerializer(ModelSerializer):
    details = PrescriptionDetailSerializer(many=True, read_only=True)
    class Meta:
        model = Prescription
        fields = ['id', 'status', 'created_at', 'details']


class AppointmentDetailSerializer(AppointmentSerializer):
    services = AppointmentServiceSerializer(many=True, read_only=True)
    prescriptions = PrescriptionSerializer(source='prescription_set', many=True, read_only=True)
    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + ['symptoms', 'services', 'prescriptions']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.status == Appointment.AppointmentStatus.COMPLETED:
            return data
        # Chưa khám xong: bác sĩ phụ trách vẫn xem được đầy đủ
        request = self.context.get('request')
        if request and instance.doctor_id == request.user.id:
            data['diagnosis'] = DiseaseSerializer(instance.diagnosis).data
            return data
        # Chưa khám xong: ẩn thông tin có thể làm lộ chẩn đoán với bệnh nhân
        data['prescriptions'] = []
        for service in data['services']:
            service['result'] = None
            if service['test_result']:
                service['test_result']['conclusion'] = None
        return data