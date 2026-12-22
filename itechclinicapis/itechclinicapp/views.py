from django.db.models import Q
from rest_framework import parsers, viewsets, generics, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from itechclinicapp import serializers, paginators

from .models import User, Appointment


class UserViewSet(viewsets.ViewSet, generics.CreateAPIView):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [AllowAny]

    @action(methods=['get', 'patch'], url_path='current-user', detail=False, permission_classes = [IsAuthenticated])
    def get_current_user(self, request):
        user = request.user
        if self.request.method.__eq__('PATCH'):
            serializer = serializers.SimpleUserSerializer(user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)

        return Response(serializers.UserSerializer(user).data, status=status.HTTP_200_OK)


class AppointmentViewSet(viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView):
    pagination_class = paginators.AppointmentPaginator
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        query = Appointment.objects.filter(active=True).select_related(
            'user', 'doctor__user', 'doctor__specialty', 'diagnosis'
        )
        if user.role == User.UserRole.DOCTOR:
            query = query.filter(Q(user=user)|Q(doctor__user=user))
        else:
            query = query.filter(user=user)

        if self.action == 'retrieve':
            return query.prefetch_related(
                'services__service',
                'services__test_result__tested_by__user',
                'prescription_set__details__medicine'
            )

        status_param = self.request.query_params.get("status")
        if status_param:
            query = query.filter(status=status_param)

        return query.order_by("-start")

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return serializers.AppointmentDetailSerializer
        return  serializers.AppointmentSerializer