import requests
from datetime import timedelta

from django.conf import settings
from rest_framework.viewsets import ModelViewSet
from .serializers import UserSerializer
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.filters import SearchFilter

from rest_framework.permissions import AllowAny

from apps.members.models import Members, MemberMembership
from apps.transactions.models import Transaction
from django.db.models import Sum, Exists, OuterRef
from django.utils import timezone

from .services import get_revenue_data
from utils.services import sync_expired_plans
from .serializers import ChangePasswordSerializer, User, StaffAttendance, StaffAttendanceSerializer
from apps.transactions.serializers import TransactionHistorySerializer
from .attendance import record_time_in, record_time_out
from django.utils.dateparse import parse_date
from rest_framework.pagination import PageNumberPagination



class StaffAttendancePagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
    
    
class UserViewSet(ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    
    filter_backends = [SearchFilter]
    search_fields = [
        "first_name",
        "last_name",
        "email",
    ]
    
    @action(
        detail=False,
        methods=["get"],
        url_path="all",
        pagination_class=None
    )
    def all_users(self, request):
        users = self.get_queryset()
        serializer = self.get_serializer(users, many=True)

        return Response(serializer.data)
    

class GetDashboardData(APIView):
    def get(self, request):
        
        
        currentDate = timezone.localdate()

        try:
            days = int(request.query_params.get("days", 10))
        except (TypeError, ValueError):
            days = 10
        days = max(1, min(days, 10))

        member = Members.objects.filter(
            is_deleted=False
        ).count()

        # Bilang ng MEMBERS (hindi memberships) na may ACTIVE na membership,
        # para tugma sa list sa "Active Members" modal.
        active_member = (
            MemberMembership.objects
            .filter(status="ACTIVE", member__is_deleted=False)
            .values("member")
            .distinct()
            .count()
        )

        revenue_queryset = Transaction.objects.filter(
            status="COMPLETED",
            created_at__date=currentDate
        )

        # Staff: sariling revenue lang
        if not request.user.is_admin:
            revenue_queryset = revenue_queryset.filter(user=request.user)

        todays_revenue = revenue_queryset.aggregate(
            total_revenue=Sum("total")
        )["total_revenue"] or 0

        # ===== NEW MEMBERS (this month vs last month) =====
        first_of_month = currentDate.replace(day=1)
        last_month_start = (first_of_month - timedelta(days=1)).replace(day=1)

        new_members = Members.objects.filter(
            is_deleted=False,
            created_at__date__gte=first_of_month,
        ).count()

        new_members_last_month = Members.objects.filter(
            is_deleted=False,
            created_at__date__gte=last_month_start,
            created_at__date__lt=first_of_month,
        ).count()

        expiring_soon = getExpiringSoon(request, days)

        res = {
            "member":member,
            "active_member":active_member,
            "todays_revenue":todays_revenue,
            "new_members": new_members,
            "new_members_last_month": new_members_last_month,
            "expiring_soon": expiring_soon,
            "expiring_soon_count": len(expiring_soon),
            "get_revenue_data":get_revenue_data(),
            "transaction":get_transaction(request.user)
        }
        
        return Response(res)


from .services import delete_target_face, add_target_face
from rest_framework.parsers import JSONParser
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser


def getExpiringSoon(request=None, days=10):
    """
    Mga member na ACTIVE ang membership at mag-eexpire sa loob ng `days` araw
    (kasama ang ngayon). Ang pinakamalapit mag-expire ang una.
    Hindi isasama kung may isa pa siyang ACTIVE membership na lampas pa sa window
    (ibig sabihin nag-renew na).
    """
    today = timezone.localdate()
    limit = today + timedelta(days=days)

    renewed = MemberMembership.objects.filter(
        member=OuterRef("member"),
        status="ACTIVE",
        end_date__gt=limit,
    )

    qs = (
        MemberMembership.objects
        .filter(
            status="ACTIVE",
            member__is_deleted=False,
            end_date__gte=today,
            end_date__lte=limit,
        )
        .filter(~Exists(renewed))
        .select_related("member", "membership")
        .order_by("end_date")
    )

    result = []
    for mm in qs:
        m = mm.member
        info = m.personal_info or {}

        picture = None
        if m.profile_picture:
            picture = m.profile_picture.url
            if request is not None:
                picture = request.build_absolute_uri(picture)

        result.append({
            "member_id": m.id,
            "member_membership_id": mm.id,
            "first_name": info.get("first_name", ""),
            "last_name": info.get("last_name", ""),
            "email": info.get("email", ""),
            "contact_number": info.get("contact_number", ""),
            "profile_picture": picture,
            "membership": mm.membership.name,
            "start_date": mm.start_date,
            "end_date": mm.end_date,
            "days_left": (mm.end_date - today).days,
        })

    return result


def getActiveMembers(request=None):
    """Mga member na may ACTIVE na membership (isang row kada member)."""
    today = timezone.localdate()

    qs = (
        MemberMembership.objects
        .filter(status="ACTIVE", member__is_deleted=False)
        .select_related("member", "membership")
        .order_by("member_id", "-end_date")  # una ang pinakamatagal mag-expire kada member
    )

    result = []
    seen = set()
    for mm in qs:
        if mm.member_id in seen:
            continue
        seen.add(mm.member_id)

        m = mm.member
        info = m.personal_info or {}

        picture = None
        if m.profile_picture:
            picture = m.profile_picture.url
            if request is not None:
                picture = request.build_absolute_uri(picture)

        result.append({
            "member_id": m.id,
            "member_membership_id": mm.id,
            "first_name": info.get("first_name", ""),
            "last_name": info.get("last_name", ""),
            "email": info.get("email", ""),
            "contact_number": info.get("contact_number", ""),
            "profile_picture": picture,
            "membership": mm.membership.name,
            "start_date": mm.start_date,
            "end_date": mm.end_date,
            "days_left": (mm.end_date - today).days,
        })

    result.sort(key=lambda r: r["end_date"])
    return result


class GetActiveMembers(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(getActiveMembers(request))

    
class DeleteFace(APIView):
    def post(self, request, person_id):
        result = delete_target_face(person_id)
        return Response(result)
    
    
class AddFace(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        data = request.data

        name = data.get("name")
        photo = request.FILES.get("image")
        if not name or not photo:
            return Response(
                {"success": False, "error": "'name' at 'image' (file) ay required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            age = int(data.get("age", 0))
        except (TypeError, ValueError):
            return Response(
                {"success": False, "error": "age must be an integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = add_target_face(
                name=name,
                image_bytes=photo.read(),
                sex=data.get("sex", "male"),
                age=age,
                job_number=data.get("job_number", ""),
                list_type=data.get("list_type", "strangerList"),
                identify_number=data.get("identify_number", ""),
                telephone=data.get("telephone", ""),
                comment=data.get("comment", ""),
            )
        except requests.RequestException:
            return Response(
                {"success": False, "error": "proxy unreachable"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        http_status = status.HTTP_200_OK if result.get("success") else status.HTTP_400_BAD_REQUEST
        return Response(result, status=http_status)
    
    


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request}
        )

        if serializer.is_valid():
            request.user.set_password(
                serializer.validated_data["new_password"]
            )

            request.user.save()

            return Response({
                "message": "Password changed successfully."
            }, status=status.HTTP_200_OK)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )
        
        
def get_transaction(user):
    transactions = (
        Transaction.objects
        .select_related("member")
        .prefetch_related("items", "payments")
        .order_by("-created_at")
    )

    
    if not user.is_admin:
        transactions = transactions.filter(user=user)

    transactions = transactions[:50]

    return TransactionHistorySerializer(transactions, many=True).data


class StaffAttendanceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        queryset = StaffAttendance.objects.select_related("user").all()

        # Admin: lahat ng staff attendance
        # Non-admin: sariling attendance lang
        if not user.is_admin:
            queryset = queryset.filter(user=user)

        search = request.query_params.get("search")
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")

        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(user__first_name__icontains=search) |
                Q(user__last_name__icontains=search) |
                Q(user__email__icontains=search)
            )

        if date_from:
            queryset = queryset.filter(date__gte=date_from)

        if date_to:
            queryset = queryset.filter(date__lte=date_to)

        # Latest attendance first
        queryset = queryset.order_by("-date", "-time_in")

        paginator = StaffAttendancePagination()

        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self
        )

        serializer = StaffAttendanceSerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        record_time_out(request.user)

        return Response(
            {"message": "Logged out successfully."},
            status=status.HTTP_200_OK
        )