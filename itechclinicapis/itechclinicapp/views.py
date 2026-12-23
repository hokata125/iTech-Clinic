from datetime import timezone

from django.utils import timezone
from django.db import transaction
from rest_framework import parsers, viewsets, generics, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from itechclinicapp import paginators, serializers

from .models import Appointment, DoctorSchedule, User
from .perms import IsDoctor


class UserViewSet(viewsets.ViewSet, generics.CreateAPIView):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [AllowAny]

    @action(
        methods=["get", "patch"],
        url_path="current-user",
        detail=False,
        permission_classes=[IsAuthenticated],
    )
    def get_current_user(self, request):
        user = request.user
        if self.request.method.__eq__("PATCH"):
            serializer = serializers.SimpleUserSerializer(
                user, data=request.data, partial=True
            )
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)

        data = serializers.UserSerializer(user).data
        if user.role == User.UserRole.PATIENT:
            patient = getattr(user, "patient", None)
            data["patient"] = (
                serializers.PatientSerializer(patient).data if patient else None
            )
        elif user.role == User.UserRole.DOCTOR:
            doctor = getattr(user, "doctor", None)
            data["doctor"] = (
                serializers.DoctorSerializer(doctor).data if doctor else None
            )
        return Response(data, status=status.HTTP_200_OK)


class DoctorScheduleViewSet(viewsets.ViewSet, generics.ListAPIView):
    permission_classes = [IsDoctor]
    serializer_class = serializers.DoctorScheduleSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {"start_time": ["date"]}

    def get_queryset(self):
        return DoctorSchedule.objects.filter(
            active=True, doctor__user=self.request.user
        ).order_by("start_time")


class DoctorAppointmentViewSet(
    viewsets.ViewSet,
    generics.ListAPIView,
    generics.RetrieveAPIView,
):
    serializer_class = serializers.DoctorAppointmentSerializer
    pagination_class = paginators.DoctorAppointmentPaginator
    permission_classes = [IsDoctor]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {
        "status": ["exact"],
        "start": ["date"],
    }

    def get_queryset(self):
        queryset = Appointment.objects.filter(
            active=True, doctor__user=self.request.user
        )
        if self.action == "partial_update":
            return queryset.select_for_update()
        if self.action == "retrieve":
            return queryset.select_related(
                "user", "doctor__user", "doctor__specialty", "diagnosis"
            ).prefetch_related(
                "services__service",
                "services__test_result__tested_by__user",
                "prescriptions",
            )
        return queryset.select_related("user").order_by("-start", "-id")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return serializers.AppointmentDetailSerializer
        if self.action == "partial_update":
            return serializers.DoctorAppointmentUpdateSerializer
        return super().get_serializer_class()

    @transaction.atomic
    def partial_update(self, request, pk=None):
        appointment = self.get_object()
        serializer = self.get_serializer(appointment, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class AppointmentViewSet(
    viewsets.ViewSet,
    generics.ListAPIView,
    generics.RetrieveAPIView,
    generics.CreateAPIView,
):
    pagination_class = paginators.AppointmentPaginator
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        query = Appointment.objects.filter(
            active=True, user=self.request.user
        ).select_related("user", "doctor__user", "doctor__specialty", "diagnosis")

        if self.action == "retrieve":
            return query.prefetch_related(
                "services__service",
                "services__test_result__tested_by__user",
                "prescriptions__medicine",
            )

        status_param = self.request.query_params.get("status")
        if status_param:
            query = query.filter(status=status_param)

        return query.order_by("-start")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return serializers.AppointmentDetailSerializer
        return serializers.AppointmentSerializer

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(methods=["patch"], url_path="cancel", detail=True)
    def cancel(self, request, pk):
        appointment = self.get_object()
        now = timezone.now()

        if appointment.start <= now:
            raise ValidationError(
                {"error_msg": "Không thể hủy lịch hẹn đã qua giờ khám"}
            )
        updated = Appointment.objects.filter(
            pk=appointment.pk,
            status=Appointment.AppointmentStatus.SCHEDULED,
            active=True,
        ).update(
            status=Appointment.AppointmentStatus.CANCELED,
            updated_at=now,
        )

        if not updated:
            raise ValidationError(
                {"error_msg": "Chỉ có thể hủy lịch hẹn khi đã đặt lịch"}
            )

        appointment.refresh_from_db(fields=["status", "updated_at"])
        return Response(
            self.get_serializer(appointment).data, status=status.HTTP_200_OK
        )
