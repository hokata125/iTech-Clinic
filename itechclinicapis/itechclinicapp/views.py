from datetime import timezone

from django.conf import settings
from django.db.models import Prefetch, Q
from django.utils import timezone
from django.db import transaction
from rest_framework import filters, parsers, viewsets, generics, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from itechclinicapp import paginators, serializers, utils, emails, tasks

from .models import (
    Appointment,
    AppointmentService,
    Doctor,
    DoctorSchedule,
    Service,
    Specialty,
    User,
    Prescription,
)
from .perms import IsDoctor, AppointmentOwner, AppointmentRelatedPerson


class UserViewSet(viewsets.ViewSet, generics.CreateAPIView):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [AllowAny]

    @action(
        methods=["get", "patch"],
        http_method_names=["get", "patch"],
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
        if self.action in (
            "partial_update",
            "add_appointment_service",
            "add_prescription",
            "complete_appointment",
        ):
            return queryset.select_for_update()
        if self.action == "retrieve":
            return queryset.select_related(
                "user", "doctor__user", "doctor__specialty", "diagnosis"
            ).prefetch_related(
                "services__service",
                "services__test_result__tested_by__user",
                "prescriptions__medicine",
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

    @action(
        detail=True,
        methods=["post"],
        http_method_names=["post"],
        url_path="complete",
        serializer_class=serializers.AppointmentCompleteSerializer,
    )
    @transaction.atomic
    def complete_appointment(self, request, pk=None):
        appointment = self.get_object()
        serializer = self.get_serializer(
            data=request.data,
            context={"appointment": appointment},
        )
        serializer.is_valid(raise_exception=True)
        payment = serializer.save()

        return Response(
            serializers.PaymentSerializer(payment).data,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        http_method_names=["post"],
        url_path="appointment-services",
        serializer_class=serializers.AppointmentServiceSerializer,
    )
    @transaction.atomic
    def add_appointment_service(self, request, pk=None):
        appointment = self.get_object()
        serializer = self.get_serializer(
            data=request.data, context={"request": request, "appointment": appointment}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["post"],
        http_method_names=["post"],
        url_path="prescriptions",
        serializer_class=serializers.PrescriptionSerializer,
    )
    @transaction.atomic
    def add_prescription(self, request, pk=None):
        appointment = self.get_object()
        serializer = self.get_serializer(
            data=request.data, context={"request": request, "appointment": appointment}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class AppointmentServiceViewSet(viewsets.ViewSet, generics.GenericAPIView):
    permission_classes = [IsDoctor]

    def get_queryset(self):
        return (
            AppointmentService.objects.filter(
                active=True,
                appointment__active=True,
                appointment__doctor__user=self.request.user,
            )
            .select_related("appointment")
            .select_for_update()
        )

    @action(
        methods=["post"],
        http_method_names=["post"],
        detail=True,
        url_path="results",
        serializer_class=serializers.TestResultSerializer,
    )
    @transaction.atomic
    def add_test_result(self, request, pk=None):
        appointment_service = self.get_object()
        serializer = self.get_serializer(
            data=request.data,
            context={"request": request, "appointment_service": appointment_service},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class AppointmentViewSet(
    viewsets.ViewSet,
    generics.ListAPIView,
    generics.RetrieveAPIView,
):
    pagination_class = paginators.AppointmentPaginator
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {"status"}

    def get_queryset(self):
        query = Appointment.objects.filter(active=True).select_related(
            "user", "doctor__user"
        )

        if self.action == "chat_rooms":
            user = self.request.user
            if user.role == User.UserRole.DOCTOR:
                return query.filter(Q(user=user) | Q(doctor__user=user))
            return query.filter(user=user)

        query = query.select_related("doctor__specialty", "diagnosis")

        if self.action == "list":
            query = query.filter(user=self.request.user)
        elif self.action == "retrieve":
            query = query.prefetch_related(
                Prefetch(
                    "services",
                    queryset=AppointmentService.objects.filter(
                        active=True
                    ).select_related(
                        "service",
                        "test_result__tested_by__user",
                    ),
                ),
                Prefetch(
                    "prescriptions",
                    queryset=Prescription.objects.filter(active=True).select_related(
                        "medicine",
                    ),
                ),
            )

        return query.order_by("-start")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return serializers.AppointmentDetailSerializer
        if self.action == "get_invoice":
            return serializers.PaymentInvoiceSerializer
        return serializers.AppointmentSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        if self.action == "chat_rooms":
            return [AppointmentRelatedPerson()]
        return [AppointmentOwner()]

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = serializer.save(user=request.user)
        transaction.on_commit(
            lambda: tasks.send_created_mail.delay(appointment.id), robust=True
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["get"],
        http_method_names=["get"],
        url_path="invoice",
    )
    def get_invoice(self, request, pk=None):
        appointment = self.get_object()
        payment = getattr(appointment, "payment", None)

        if payment is None or not payment.active:
            raise NotFound("Không tìm thấy hóa đơn cho lịch khám này.")

        serializer = self.get_serializer(payment)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["patch"],
        http_method_names=["patch"],
        url_path="cancel",
    )
    def cancel(self, request, pk):
        appointment = self.get_object()
        now = timezone.now()

        if appointment.start <= now:
            raise ValidationError("Không thể hủy lịch hẹn đã qua giờ khám")
        updated = Appointment.objects.filter(
            pk=appointment.pk,
            status=Appointment.AppointmentStatus.SCHEDULED,
            active=True,
        ).update(
            status=Appointment.AppointmentStatus.CANCELED,
            updated_at=now,
        )

        if not updated:
            raise ValidationError("Chỉ có thể hủy lịch hẹn khi đã đặt lịch")

        appointment.refresh_from_db(fields=["status", "updated_at"])

        transaction.on_commit(
            lambda: tasks.send_canceled_mail.delay(appointment.id), robust=True
        )

        return Response(
            self.get_serializer(appointment).data, status=status.HTTP_200_OK
        )

    @action(
        methods=["post"],
        http_method_names=["post"],
        url_path="chat-rooms",
        detail=True,
    )
    def chat_rooms(self, request, pk=None):
        appointment = self.get_object()
        channel_id = utils.get_or_create_chatroom(appointment)
        return Response(
            {
                "message": "Phòng chat đã được tạo",
                "stream_channel_id": channel_id,
                "stream_channel_type": "messaging",
            },
            status=status.HTTP_201_CREATED,
        )


class ServiceViewSet(viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView):
    queryset = Service.objects.filter(active=True).order_by("name", "id")
    serializer_class = serializers.ServiceSerializer
    pagination_class = paginators.ServicePaginator
    permission_classes = [AllowAny]
    filter_backends = [filters.SearchFilter]
    search_fields = ["name"]


class SpecialtyViewSet(
    viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView
):
    queryset = Specialty.objects.filter(active=True).order_by("name", "id")
    serializer_class = serializers.SpecialtySerializer
    pagination_class = paginators.SpecialtyPaginator
    permission_classes = [AllowAny]
    filter_backends = [filters.SearchFilter]
    search_fields = ["name"]


class DoctorViewSet(viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView):
    queryset = (
        Doctor.objects.filter(
            user__is_active=True,
            user__role=User.UserRole.DOCTOR,
        )
        .select_related("user", "specialty")
        .order_by("user__first_name", "user__last_name", "user_id")
    )
    serializer_class = serializers.PublicDoctorSerializer
    pagination_class = paginators.DoctorPaginator
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {
        "user__first_name": ["icontains"],
        "user__last_name": ["icontains"],
        "specialty_id": ["exact"],
    }


class SePayWebhookViewSet(generics.CreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = serializers.SePayWebhookSerializer

    def create(self, request):
        if not settings.SEPAY_WEBHOOK_SECRET or not settings.SEPAY_ACCOUNT_NUMBER:
            return Response(
                {"success": False},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not utils.verify_sepay_webhook(
            request.body,
            request.headers.get("X-SePay-Timestamp", ""),
            request.headers.get("X-SePay-Signature", ""),
        ):
            return Response(
                {"success": False},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({"success": True}, status=status.HTTP_201_CREATED)


class StreamViewSet(viewsets.ViewSet):
    serializer_class = None

    @action(
        methods=["get"],
        url_path="token",
        detail=False,
        permission_classes=[IsAuthenticated],
    )
    def token(self, request):
        user_id = str(request.user.id)
        token = utils.chat_client.create_token(user_id, expiration=3600)

        return Response(
            {
                "stream_token": token,
                "user_id": user_id,
                "role": request.user.role,
                "full_name": f"{request.user.first_name} {request.user.last_name}".strip(),
            },
            status=status.HTTP_200_OK,
        )
