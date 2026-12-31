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


class IsPatient(IsAuthenticated):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            super().has_permission(request, view) and user.role == User.UserRole.PATIENT
        )


class AppointmentOwner(IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view) and request.user.id == obj.user_id


class AppointmentRelatedPerson(IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        if hasattr(obj, "appointment"):
            appointment = obj.appointment
        else:
            appointment = obj

        return super().has_permission(request, view) and (
            request.user == appointment.user
            or (
                request.user.role == User.UserRole.DOCTOR
                and request.user == appointment.doctor.user
            )
        )
