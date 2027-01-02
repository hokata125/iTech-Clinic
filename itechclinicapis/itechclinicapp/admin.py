from datetime import timedelta, time, datetime, date

from django.contrib import admin
from django.db.models import Count, Q
from django.db.models.aggregates import Sum
from django.template.response import TemplateResponse
from django.urls import path, reverse

from django import forms
from django.utils import timezone

from . import models
from .models import User, Appointment, Service, Disease, Payment
from .utils import years_ago, get_date, get_year

_WEEKDAYS = [
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
]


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


def _paid_revenue(start, end):
    return Payment.objects.filter(
        active=True,
        status=Payment.PaymentStatus.PAID,
        paid_at__gte=timezone.make_aware(datetime.combine(start, time.min)),
        paid_at__lt=timezone.make_aware(datetime.combine(end, time.min)),
    )


def _sum_revenue(start, end):
    return _paid_revenue(start, end).aggregate(total=Sum("total_amount"))["total"] or 0


def _revenue_by_week(day, today):
    monday = day - timedelta(days=day.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    totals = [_sum_revenue(d, d + timedelta(days=1)) for d in days]
    highest = max(totals) or 1
    return {
        "start": days[0],
        "end": days[-1],
        "total": sum(totals),
        "previous": day - timedelta(days=7),
        "next": min(day + timedelta(days=7), today),
        "is_current": days[-1] >= today,
        "days": [
            {
                "date": d,
                "weekday": _WEEKDAYS[d.weekday()],
                "total": total,
                "percent": round(total * 100 / highest),
                "is_future": d > today,
            }
            for d, total in zip(days, totals)
        ],
    }


def _revenue_by_quarter(year, quarter=None):
    starts = [date(year, month, 1) for month in (1, 4, 7, 10)] + [date(year + 1, 1, 1)]
    quarters = [quarter] if quarter else [1, 2, 3, 4]
    return [
        {"label": f"Quý {q}", "total": _sum_revenue(starts[q - 1], starts[q])}
        for q in quarters
    ]


def _revenue_by_year(years):
    return [
        {
            "label": f"Năm {y}",
            "total": _sum_revenue(date(y, 1, 1), date(y + 1, 1, 1)),
        }
        for y in years
    ]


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
            path("revenue/", self.admin_view(self.revenue_view), name="revenue"),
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
                            "name": "Bệnh nhân",
                            "object_name": "PatientStats",
                            "admin_url": stats_url,
                            "view_only": True,
                        },
                        {
                            "name": "Doanh thu",
                            "object_name": "RevenueStats",
                            "admin_url": reverse(
                                "admin:revenue", current_app=self.name
                            ),
                            "view_only": True,
                        },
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

    def revenue_view(self, request):
        today = timezone.localdate()
        year = get_year(request.GET.get("year"), today.year)
        years = range(2020, today.year + 1)
        quarter = request.GET.get("quarter")
        quarter = int(quarter) if quarter in ("1", "2", "3", "4") else None
        day = get_date(request.GET.get("day"), today)
        day_revenue = {
            "weekday": _WEEKDAYS[day.weekday()],
            "total": _sum_revenue(day, day + timedelta(days=1)),
            "payments": _paid_revenue(day, day + timedelta(days=1)).count(),
        }
        week_revenue = _revenue_by_week(day, today)
        quater_revenue = _revenue_by_quarter(year, quarter)
        year_revenue = _revenue_by_year(years)
        context = {
            **self.each_context(request),
            "title": "Báo cáo doanh thu",
            "year": year,
            "years": years,
            "quarter": quarter,
            "quarters": [1, 2, 3, 4],
            "today": today,
            "day": day,
            "day_revenue": day_revenue,
            "week_revenue": week_revenue,
            "quarter_revenue": quater_revenue,
            "year_revenue": year_revenue,
        }
        return TemplateResponse(request, "admin/revenue.html", context=context)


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
