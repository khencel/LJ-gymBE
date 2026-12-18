import requests
from django.conf import settings
import base64

import calendar
from datetime import timedelta

from django.db.models import Sum, Count
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from apps.transactions.models import Transaction

def delete_target_face(person_id: int) -> dict:
    try:
        r = requests.post(
            f"{settings.TVT_PROXY_URL}/delete-face/{int(person_id)}",
            timeout=15,
        )
        return r.json()
    except (requests.RequestException, ValueError) as e:
        return {"success": False, "error": str(e)}


def add_target_face(
    name: str,
    image_bytes: bytes,
    *,
    sex: str = "male",
    age: int = 0,
    job_number: str = "",
    list_type: str = "strangerList",
    identify_number: str = "",
    telephone: str = "",
    comment: str = "",
) -> dict:
    payload = {
        "name": name,
        "image": base64.b64encode(image_bytes).decode("ascii"),
        "sex": sex if sex in ("male", "female") else "male",
        "age": age,
        "job_number": job_number,
        "list_type": list_type,
        "identify_number": identify_number,
        "telephone": telephone,
        "comment": comment,
    }
    try:
        r = requests.post(
            f"{settings.TVT_PROXY_URL}/add-face",
            json=payload,
            timeout=30,
        )
        return r.json()
    except (requests.RequestException, ValueError) as e:
        return {"success": False, "error": str(e), "person_id": None}
    
    
def get_revenue_data(user=None):
    today = timezone.localdate()
    current_year = today.year
    current_month = today.month

    # Base queryset: completed transactions only
    transactions = Transaction.objects.filter(
        status="COMPLETED"
    )

    # Optional user filter
    if user is not None:
        transactions = transactions.filter(user=user)

    def aggregate(start_date, end_date):
        """
        Get revenue and unique members within a date range.
        """
        return transactions.filter(
            created_at__date__gte=start_date,
            created_at__date__lte=end_date,
        ).aggregate(
            revenue=Sum("total"),
            members=Count("member", distinct=True),
        )

    def format_result(name, data):
        return {
            "name": name,
            "revenue": float(data["revenue"] or 0),
            "members": data["members"] or 0,
        }

    # --------------------------------------------------
    # WEEK: Monday to Sunday
    # --------------------------------------------------

    start_week = today - timedelta(days=today.weekday())
    week_data = []

    for i in range(7):
        current_date = start_week + timedelta(days=i)

        result = aggregate(current_date, current_date)

        week_data.append(
            format_result(
                current_date.strftime("%a"),
                result
            )
        )

    # --------------------------------------------------
    # MONTH: Week 1 to Week 5
    # Each week covers days 1-7, 8-14, etc.
    # --------------------------------------------------

    _, days_in_month = calendar.monthrange(
        current_year,
        current_month
    )

    month_data = []

    for week_number, start_day in enumerate(range(1, days_in_month + 1, 7), 1):
        end_day = min(start_day + 6, days_in_month)

        start_date = today.replace(day=start_day)
        end_date = today.replace(day=end_day)

        result = aggregate(start_date, end_date)

        month_data.append(
            format_result(
                f"Week {week_number}",
                result
            )
        )

    # --------------------------------------------------
    # YEAR: January to December
    # --------------------------------------------------

    year_data = []

    monthly_results = transactions.filter(
        created_at__year=current_year
    ).annotate(
        period=TruncMonth("created_at")
    ).values(
        "period"
    ).annotate(
        revenue=Sum("total"),
        members=Count("member", distinct=True),
    )

    # Convert query results to dictionary for easy lookup
    monthly_lookup = {
        item["period"].month: item
        for item in monthly_results
    }

    for month_number in range(1, current_month + 1):
        result = monthly_lookup.get(month_number, {})

        year_data.append({
            "name": calendar.month_abbr[month_number],
            "revenue": float(result.get("revenue") or 0),
            "members": result.get("members") or 0,
        })

    return {
        "week": week_data,
        "month": month_data,
        "year": year_data,
    }