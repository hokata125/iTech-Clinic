from rest_framework import parsers, viewsets, generics
from rest_framework.permissions import AllowAny
from itechclinicapp import serializers

from .models import User


class UserViewSet(viewsets.ViewSet, generics.CreateAPIView):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [AllowAny]
