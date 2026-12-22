from django.urls import path, include
from rest_framework.routers import DefaultRouter
from itechclinicapp import views

r = DefaultRouter()
r.register("users", views.UserViewSet)
r.register('appointments', views.AppointmentViewSet, basename='appointment')
r.register("doctor/schedules", views.DoctorScheduleViewSet, basename="doctor-schedules")
r.register("doctor/appointments", views.DoctorAppointmentViewSet, basename="doctor-appointments")

urlpatterns = [
    path("", include(r.urls)),
]
