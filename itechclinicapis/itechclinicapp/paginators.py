from rest_framework.pagination import PageNumberPagination


class DoctorAppointmentPaginator(PageNumberPagination):
    page_size = 10
