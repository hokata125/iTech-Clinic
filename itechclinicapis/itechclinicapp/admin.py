from datetime import timedelta, time, datetime

from django.contrib import admin
from django.db.models import Count, Q
from django.template.response import TemplateResponse
from django.urls import path, reverse

from django import forms
from django.utils import timezone

from . import models
from .models import User, Appointment, Service, Disease
from .utils import years_ago, get_date


def _count_diseases(from_date, to_date):
    return (
        Disease.objects.filter(
            appointment__active=True,
            appointment__status=Appointment.AppointmentStatus.COMPLETED,
            appointment__start__gte=timezone.make_aware(
                datetime.combine(from_date, time.min)
            ),
            appointment__start__lt=timezone.make_aware(
                datetime.combine(to_date + timedelta(days=1), time.min)
            ),
        )
        .annotate(visits=Count("appointment__user"))
        .exclude(name__iexact="Chưa chẩn đoán")
        .values("name", "visits")
        .order_by("-visits", "name")
    )


class DiseaseForm(forms.ModelForm):
    class Meta:
        model = Disease
        fields = "__all__"

    def clean_name(self):
        name = self.cleaned_data["name"]
        same_name = Disease.objects.filter(name__iexact=name)
        if same_name.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Bệnh này đã tồn tại")
        return name


class DiseaseAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "active", "created_at", "updated_at"]
    form = DiseaseForm
    search_fields = ["name"]
    list_filter = ["created_at", "active"]


class MyAdminSite(admin.AdminSite):
    site_header = "iTech Clinic Administration"

    def get_urls(self):
        return [
            path("stats/", self.admin_view(self.stats_view), name="stats"),
        ] + super().get_urls()

    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)  # các model đã register

        if app_label is None:
            stats_url = reverse("admin:stats", current_app=self.name)
            app_list.append(
                {
                    "name": "Thống kê",
                    "app_label": "stats",
                    "app_url": stats_url,
                    "has_module_perms": True,
                    "models": [
                        {
                            "name": "Thống kê",
                            "object_name": "PatientStats",
                            "admin_url": stats_url,
                            "view_only": True,
                        }
                    ],
                }
            )

        return app_list

    def stats_view(self, request):
        d18, d31, d60 = years_ago(18), years_ago(31), years_ago(60)
        patients = User.objects.filter(role=User.UserRole.PATIENT, is_active=True)
        age_groups = patients.aggregate(
            children=Count("id", filter=Q(dob__gt=d18)),
            young=Count("id", filter=Q(dob__lte=d18, dob__gt=d31)),
            middle=Count("id", filter=Q(dob__lte=d31, dob__gt=d60)),
            elderly=Count("id", filter=Q(dob__lte=d60)),
        )

        genders = (
            patients.values("gender").annotate(total=Count("id")).order_by("gender")
        )

        services = (
            Service.objects.annotate(
                total=Count(
                    "appointmentservice",
                    filter=Q(
                        appointmentservice__active=True,
                        appointmentservice__appointment__status=Appointment.AppointmentStatus.COMPLETED,
                    ),
                ),
            )
            .values("name", "total")
            .order_by("-total")
        )
        today = timezone.localdate()

        from_date = get_date(request.GET.get("from_date"), today - timedelta(days=29))
        to_date = get_date(request.GET.get("to_date"), today)

        diseases = _count_diseases(from_date, to_date)
        context = {
            **self.each_context(request),
            "age_groups": age_groups,
            "genders": genders,
            "services": services,
            "to_date": to_date,
            "from_date": from_date,
            "diseases": diseases,
        }
        return TemplateResponse(request, "admin/stats.html", context)


admin_site = MyAdminSite()


class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "doctor", "start", "status")
    list_filter = ("status",)
    ordering = ("status", "-start")
    actions = ["cancel_scheduled_appointments"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(
        permissions=["change"],
        description="Hủy lịch đã đặt quá giờ",
    )
    def cancel_scheduled_appointments(self, request, queryset):
        appointment_status = Appointment.AppointmentStatus
        canceled_count = queryset.filter(
            active=True,
            status=appointment_status.SCHEDULED,
            start__lt=timezone.now(),
        ).update(
            status=appointment_status.CANCELED,
            updated_at=timezone.now(),
        )
        self.message_user(request, f"Đã hủy {canceled_count} lịch.")


admin_site.register(models.DoctorSchedule, admin.ModelAdmin)
admin_site.register(models.Appointment, AppointmentAdmin)
admin_site.register(models.MedicineCategory, admin.ModelAdmin)
admin_site.register(models.Medicine, admin.ModelAdmin)
