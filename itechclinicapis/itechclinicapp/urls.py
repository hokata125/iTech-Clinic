from django.urls import path, include
from rest_framework.routers import DefaultRouter
from itechclinicapp import views

r = DefaultRouter()
r.register("users", views.UserViewSet, basename="user")
r.register("services", views.ServiceViewSet, basename="service")
r.register("specialties", views.SpecialtyViewSet, basename="specialty")
r.register("doctors", views.DoctorViewSet, basename="doctor")
r.register("appointments", views.AppointmentViewSet, basename="appointment")
r.register(
    "appointment-services",
    views.AppointmentServiceViewSet,
    basename="appointment-service",
)
r.register("doctor/schedules", views.DoctorScheduleViewSet, basename="doctor-schedule")
r.register(
    "doctor/appointments",
    views.DoctorAppointmentViewSet,
    basename="doctor-appointment",
)
r.register("stream", views.StreamViewSet, basename="stream")


urlpatterns = [
    path("", include(r.urls)),
    path("webhooks/sepay/", views.SePayWebhookViewSet.as_view(), name="sepay-webhook"),
]
