from django.contrib import admin
from django.contrib import admin
from django.db.models import Count
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.safestring import mark_safe
from django import forms

from . import models


class MyAdminSite(admin.AdminSite):
    site_header = "iTech Clinic Administration"


admin_site = MyAdminSite()


class AppointmentAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False


admin_site.register(models.DoctorSchedule, admin.ModelAdmin)
admin_site.register(models.Appointment, AppointmentAdmin)
admin_site.register(models.MedicineCategory, admin.ModelAdmin)
admin_site.register(models.Medicine, admin.ModelAdmin)
