from rest_framework import parsers, viewsets, generics, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from itechclinicapp import serializers

from .models import User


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
