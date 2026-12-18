from django.db import models
from django.contrib.auth import get_user_model
from apps.members.models import Members
from apps.membership.models import Membership
from apps.addons.models import AddOns
from apps.voucher.models import Voucher
from django.conf import settings

User = get_user_model()


class Transaction(models.Model):

    PAYMENT_METHODS = [
        ("CASH", "Cash"),
        ("GCASH", "GCash"),
        ("MAYA", "Maya"),
        ("CARD", "Card"),
    ]

    STATUS_CHOICES = [
        ("COMPLETED", "Completed"),
        ("VOIDED", "Voided"),
        ("CANCELLED", "Cancelled"),
    ]

    id = models.AutoField(primary_key=True)

    transaction_no = models.CharField(
        max_length=50,
        unique=True
    )

    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="pos_transactions"
    )

    member = models.ForeignKey(
        Members,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transactions"
    )

    voucher = models.ForeignKey(
        Voucher,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transactions"
    )

    promotion_id = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    promotion_name = models.CharField(
        max_length=255,
        null=True,
        blank=True
    )

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS
    )

    amount_tendered = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    change = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="COMPLETED"
    )
    
    payment_proof = models.ImageField(
        upload_to="payment_proofs/",
        null=True,
        blank=True
    )
    
    void_reason = models.TextField(
        blank=True,
        null=True
    )
    
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="voided_transactions"
    )

    voided_at = models.DateTimeField(
        null=True,
        blank=True
    )

    admin_authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="authorized_voids"
    )
    
    created_membership_id = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "transactions"
        ordering = ["-created_at"]

    def __str__(self):
        return self.transaction_no


class TransactionItem(models.Model):

    ITEM_TYPES = [
        ("MEMBERSHIP", "Membership"),
        ("ADDON", "Add-on"),
    ]

    id = models.AutoField(primary_key=True)

    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name="items"
    )

    item_type = models.CharField(
        max_length=20,
        choices=ITEM_TYPES
    )

    membership = models.ForeignKey(
        Membership,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    addon = models.ForeignKey(
        AddOns,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    item_name = models.CharField(max_length=255)

    quantity = models.PositiveIntegerField(default=1)

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    class Meta:
        db_table = "transaction_items"

    def __str__(self):
        return self.item_name
    
    


class TransactionPayment(models.Model):
    """
    Isang payment line ng transaction.
    Single payment = 1 row, Split payment = 2-3 rows.
    """

    METHOD_CHOICES = [
        ("CASH", "Cash"),
        ("GCASH", "GCash"),
        ("MAYA", "Maya"),
        ("CARD", "Card"),
    ]

    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name="payments",
    )

    method = models.CharField(max_length=10, choices=METHOD_CHOICES)

    # Halagang natanggap sa method na ito (para sa cash, kasama pa ang isosoli)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    # Proof para sa GCash / Maya
    proof = models.FileField(
        upload_to="payment_proofs/%Y/%m/",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.transaction.transaction_no} - {self.method} - {self.amount}"


# ---------------------------------------------------------------
# IMPORTANTE sa Transaction model:
# - Kung may choices ang Transaction.payment_method, idagdag ang
#   ("SPLIT", "Split") at ("CARD", "Card") kung wala pa.
# - Siguraduhing max_length >= 5 (para magkasya ang "SPLIT" / "GCASH").
#
# Pagkatapos:
#   python manage.py makemigrations
#   python manage.py migrate
# ---------------------------------------------------------------