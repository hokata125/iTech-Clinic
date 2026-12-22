from rest_framework import pagination


class DoctorAppointmentPaginator(pagination.PageNumberPagination):
    page_size = 10


class AppointmentPaginator(pagination.PageNumberPagination):
    page_size = 5