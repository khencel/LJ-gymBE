from django.utils import timezone
from .models import StaffAttendance


def record_time_in(user):
    if not user or not user.is_authenticated:
        return None

    now = timezone.now()
    today = timezone.localdate()

    attendance, created = StaffAttendance.objects.get_or_create(
        user=user,
        date=today,
    )

    # First successful login lang ang magiging Time In.
    if attendance.time_in is None:
        attendance.time_in = now
        attendance.save(update_fields=["time_in", "updated_at"])

    return attendance


def record_time_out(user):
    if not user or not user.is_authenticated:
        return None

    today = timezone.localdate()

    attendance = StaffAttendance.objects.filter(
        user=user,
        date=today,
    ).first()

    if attendance and attendance.time_in:
        attendance.time_out = timezone.now()
        attendance.save(update_fields=["time_out", "updated_at"])

    return attendance