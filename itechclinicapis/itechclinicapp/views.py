from datetime import datetime

from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from rest_framework import parsers, viewsets, generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from itechclinicapp import serializers

from .models import Appointment, DoctorSchedule, User
from .perms import IsDoctor


class UserViewSet(viewsets.ViewSet, generics.CreateAPIView):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [AllowAny]


class DoctorScheduleViewSet(viewsets.ViewSet, generics.ListAPIView):
    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsDoctor]
    serializer_class = serializers.DoctorScheduleSerializer

    def get_queryset(self):
        queryset = DoctorSchedule.objects.filter(
            active=True, doctor__user=self.request.user
        ).order_by("start_time")
        date_value = self.request.query_params.get("date")
        if date_value:
            try:
                if len(date_value) != 10:
                    raise ValueError
                day = datetime.strptime(date_value, "%Y-%m-%d").date()
            except ValueError:
                raise ValidationError({"date": "Use YYYY-MM-DD."})
            queryset = queryset.filter(start_time__date=day)
        return queryset


class DoctorAppointmentViewSet(
    viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView
):
    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsDoctor]
    serializer_class = serializers.DoctorAppointmentSerializer

    def get_queryset(self):
        queryset = Appointment.objects.filter(
            active=True, doctor__user=self.request.user
        ).select_related("user").order_by("start")
        date_value = self.request.query_params.get("date")
        if date_value:
            try:
                if len(date_value) != 10:
                    raise ValueError
                day = datetime.strptime(date_value, "%Y-%m-%d").date()
            except ValueError:
                raise ValidationError({"date": "Use YYYY-MM-DD."})
            queryset = queryset.filter(start__date=day)
        status = self.request.query_params.get("status")
        if status:
            if status not in Appointment.AppointmentStatus.values:
                raise ValidationError({"status": "Invalid appointment status."})
            queryset = queryset.filter(status=status)
        return queryset
