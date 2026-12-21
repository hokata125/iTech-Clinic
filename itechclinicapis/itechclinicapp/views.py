from rest_framework import parsers, viewsets, generics, status
from rest_framework.decorators import action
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

        return Response(
            serializers.UserSerializer(user).data, status=status.HTTP_200_OK
        )


class DoctorScheduleViewSet(viewsets.ViewSet, generics.ListAPIView):
    permission_classes = [IsDoctor]
    serializer_class = serializers.DoctorScheduleSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {"start_time": ["date"]}

    def get_queryset(self):
        return DoctorSchedule.objects.filter(
            active=True, doctor__user=self.request.user
        ).order_by("start_time")


class DoctorAppointmentViewSet(viewsets.ViewSet, generics.ListAPIView):
    serializer_class = serializers.DoctorAppointmentSerializer
    pagination_class = paginators.DoctorAppointmentPaginator
    permission_classes = [IsDoctor]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = {
        "status": ["exact"],
        "start": ["date"],
    }

    def get_queryset(self):
        return (
            Appointment.objects.filter(active=True, doctor__user=self.request.user)
            .select_related("user")
            .order_by("-start", "-id")
        )
