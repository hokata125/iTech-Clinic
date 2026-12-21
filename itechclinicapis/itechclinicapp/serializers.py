import re
import nh3
from django.utils import timezone
from datetime import date
from PIL import Image
from rest_framework import serializers
from rest_framework.serializers import ModelSerializer
from .models import Appointment, DoctorSchedule, User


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
