from rest_framework import mixins, parsers, permissions, viewsets

from itechclinicapp import serializers

from .models import User


class UserViewSet(mixins.CreateModelMixin, viewsets.GenericViewSet):
    queryset = User.objects.filter(is_active=True)
    serializer_class = serializers.UserSerializer
    parser_classes = [parsers.JSONParser, parsers.MultiPartParser]
    permission_classes = [permissions.AllowAny]
