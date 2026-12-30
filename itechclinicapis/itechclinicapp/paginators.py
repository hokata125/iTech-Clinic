from rest_framework import pagination


class DoctorAppointmentPaginator(pagination.PageNumberPagination):
    page_size = 10


class AppointmentPaginator(pagination.PageNumberPagination):
    page_size = 5


class ServicePaginator(pagination.PageNumberPagination):
    page_size = 10


class SpecialtyPaginator(pagination.PageNumberPagination):
    page_size = 10


class DoctorPaginator(pagination.PageNumberPagination):
    page_size = 10


class TestResultPaginator(pagination.PageNumberPagination):
    page_size = 5
