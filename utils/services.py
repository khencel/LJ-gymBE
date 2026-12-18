from django.db.models import Exists, OuterRef
from django.utils import timezone

from utils.face_sync import block_target_face
from apps.members.models import Members, MemberMembership


def sync_expired_plans(members=None):
    """
    I-block sa face device ang mga member na wala nang ACTIVE plan
    pero may EXPIRED na plan.

    members: optional queryset ng Members. Default: lahat ng hindi deleted.
    """
    today = timezone.localdate()

    # 1 query lang: i-expire lahat ng ACTIVE na lumampas na ang end_date
    MemberMembership.objects.filter(
        status="ACTIVE",
        end_date__lt=today,
    ).update(status="EXPIRED", updated_at=timezone.now())

    active_plan = MemberMembership.objects.filter(
        member=OuterRef("pk"),
        status="ACTIVE",
        end_date__gte=today,
    )
    expired_plan = MemberMembership.objects.filter(
        member=OuterRef("pk"),
        status="EXPIRED",
    )

    if members is None:
        members = Members.objects.filter(is_deleted=False)

    # 1 query lang: kunin agad ang mga dapat i-block
    to_block = list(
        members
        .filter(person_id__isnull=False)
        .filter(Exists(expired_plan))
        .filter(~Exists(active_plan))
        .values_list("id", "person_id")
    )

    blocked_members = []
    failed_members = []

    for member_id, person_id in to_block:
        result = block_target_face(person_id)

        print(f"BLOCK MEMBER {member_id}: {result}", flush=True)

        if result.get("success"):
            blocked_members.append(member_id)
        else:
            failed_members.append({
                "member_id": member_id,
                "error": result.get("error"),
            })

    return {
        "success": True,
        "date_checked": str(today),
        "blocked_count": len(blocked_members),
        "blocked_members": blocked_members,
        "failed_members": failed_members,
    }