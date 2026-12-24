from django.utils import timezone


def years_ago(years):
    today = timezone.localdate()
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        # Nếu là 29/2 thì sẽ lùi về 28/2
        return today.replace(year=today.year - years, day=28)
