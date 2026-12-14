from django.contrib import admin
from django.contrib import admin
from django.db.models import Count
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.safestring import mark_safe
from django import forms


class MyAdminSite(admin.AdminSite):
    site_header = "iTech Clinic Administration"


admin_site = MyAdminSite()
