from rest_framework.permissions import IsAuthenticated

from .models import User


class IsDoctor(IsAuthenticated):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            super().has_permission(request, view) and user.role == User.UserRole.DOCTOR
        )


class IsAdmin(IsAuthenticated):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            super().has_permission(request, view) and user.role == User.UserRole.ADMIN
        )
