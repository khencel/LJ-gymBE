from django.db import models
from apps.users.models import User
from apps.membership.models import Membership
from django.utils import timezone


class Members(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="members")
    personal_info = models.JSONField(null=True, blank=True)
    emergency_contact = models.JSONField(null=True, blank=True)
    additional_info = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)
    profile_picture = models.ImageField(upload_to="profile_picture/", null=True, blank=True)
    person_id = models.IntegerField(null=True, blank=True)  # Para sa TVT face recognition system
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "members"


class MemberMembership(models.Model):

    STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("EXPIRED", "Expired"),
        ("CANCELLED", "Cancelled"),
        ("FROZEN", "Frozen"),
        ("RENEWED", "Renewed"),  # bago: pinalitan ng renewal
    ]

    id = models.AutoField(primary_key=True)

    member = models.ForeignKey(
        Members,
        on_delete=models.PROTECT,
        related_name="memberships"
    )

    membership = models.ForeignKey(
        Membership,
        on_delete=models.PROTECT,
        related_name="member_subscriptions"
    )

    transaction = models.ForeignKey(
        "transactions.Transaction",
        on_delete=models.PROTECT,
        related_name="member_memberships"
    )

    start_date = models.DateField()
    end_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="ACTIVE"
    )

    # bago: kung renewal ito, ituturo sa dating membership
    renewed_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="renewals",
    )

    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "member_memberships"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.member_id} - {self.membership.name}"

    def refresh_status(self):
        if self.status == "ACTIVE" and self.end_date < timezone.localdate():
            self.status = "EXPIRED"
            self.save(update_fields=["status", "updated_at"])