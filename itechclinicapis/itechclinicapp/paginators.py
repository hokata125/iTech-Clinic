from rest_framework import pagination


class AppointmentPaginator(pagination.PageNumberPagination):
    page_size = 5