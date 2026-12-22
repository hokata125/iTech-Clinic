from django.urls import path, include
from rest_framework.routers import DefaultRouter
from itechclinicapp import views

r = DefaultRouter()
r.register("users", views.UserViewSet)
r.register('appointments', views.AppointmentViewSet, basename='appointment')

urlpatterns = [
    path("", include(r.urls)),
]
