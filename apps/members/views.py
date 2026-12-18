from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.filters import SearchFilter
from rest_framework.decorators import APIView, action
from rest_framework.response import Response

from django.utils import timezone

from .models import Members
from .serializers import MemberSerializer
from ..users.services import delete_target_face
from utils.face_sync import edit_target_face, block_target_face, delete_target_face


class MemberViewSet(ModelViewSet):
    serializer_class = MemberSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [SearchFilter]

    search_fields = [
        "personal_info__first_name",
        "personal_info__last_name",
        "personal_info__email",
    ]

    def get_queryset(self):
        return Members.objects.filter(
            user=self.request.user,
            is_deleted=False
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        instance = serializer.save()

        if instance.person_id:
            result = edit_target_face(instance)
            print("MEMBER FACE UPDATE:", result, flush=True)

    def perform_destroy(self, instance):

        # Delete face sa TVT device
        if instance.person_id:
            result = delete_target_face(instance.person_id)

            print("DELETE MEMBER FACE:", result, flush=True)

            if not result.get("success"):
                raise Exception(
                    f"Failed to delete face: {result.get('error')}"
                )

        # Soft delete
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted", "updated_at"])

    @action(
        detail=False,
        methods=["get"],
        url_path="sync-expired-plans"
    )
    def sync_expired_plans(self, request):

        today = timezone.localdate()

        blocked_members = []
        failed_members = []

        members = self.get_queryset().filter(
            person_id__isnull=False
        )

        for member in members:

            # Kunin lahat ng membership ng member
            memberships = member.memberships.all()

            if not memberships.exists():
                continue

            # I-refresh ang status ng bawat membership
            for membership in memberships:
                membership.refresh_status()

            # Check kung may active membership pa
            has_active_plan = memberships.filter(
                status="ACTIVE",
                end_date__gte=today
            ).exists()

            # Check kung may expired membership
            has_expired_plan = memberships.filter(
                status="EXPIRED"
            ).exists()

            # I-block lang kapag wala nang active plan
            if has_expired_plan and not has_active_plan:

                result = block_target_face(member.person_id)

                print(
                    f"BLOCK MEMBER {member.id}: {result}",
                    flush=True
                )

                if result.get("success"):
                    blocked_members.append(member.id)
                else:
                    failed_members.append({
                        "member_id": member.id,
                        "error": result.get("error")
                    })

        return Response({
            "success": True,
            "date_checked": str(today),
            "blocked_count": len(blocked_members),
            "blocked_members": blocked_members,
            "failed_members": failed_members,
        })