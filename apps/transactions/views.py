from decimal import Decimal, InvalidOperation
from uuid import uuid4
from datetime import datetime, time, timedelta
import json

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from apps.members.models import Members, MemberMembership
from apps.membership.models import Membership
from apps.addons.models import AddOns
from apps.voucher.models import Voucher
from apps.promotions.models import Promotion
from .models import Transaction, TransactionItem, TransactionPayment

from django.db import transaction as db_transaction
from django.db.models import Count, Q, Sum
from django.contrib.auth.hashers import check_password
from django.contrib.auth import get_user_model

from rest_framework import generics
from rest_framework.filters import SearchFilter
from .serializers import TransactionHistorySerializer
from utils.face_sync import enroll_member_face
from rest_framework.exceptions import APIException


User = get_user_model()

# -----------------------------
# PAYMENT CONSTANTS
# -----------------------------
ALLOWED_METHODS = ["CASH", "GCASH", "MAYA", "CARD", "BANK", "SPLIT"]
LINE_METHODS = ["CASH", "GCASH", "MAYA", "CARD", "BANK"]
PROOF_REQUIRED_METHODS = ["GCASH", "MAYA", "BANK"]

ALLOWED_PROOF_TYPES = ["image/jpeg", "image/png", "image/webp"]
MAX_PROOF_SIZE = 5 * 1024 * 1024  # 5MB

TWO_PLACES = Decimal("0.01")


def validate_proof_file(proof):
    """Return error message kung invalid ang proof, otherwise None."""
    if proof.content_type not in ALLOWED_PROOF_TYPES:
        return "Only JPG, PNG, and WEBP images are allowed."

    if proof.size > MAX_PROOF_SIZE:
        return "Payment proof must not exceed 5MB."

    return None


def bad_request(message, **extra):
    return Response(
        {"message": message, **extra},
        status=status.HTTP_400_BAD_REQUEST
    )


class FaceEnrollmentError(APIException):
    status_code = 502
    default_detail = "Failed to enroll member face in TVT device."
    default_code = "face_enrollment_failed"


class CompleteSaleView(APIView):

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @transaction.atomic
    def post(self, request):

        data = request.data
        current_user = request.user

        # -----------------------------
        # PAYMENT METHOD (overall)
        # -----------------------------
        payment_method = str(
            data.get("payment_method", "")
        ).upper()

        if payment_method not in ALLOWED_METHODS:
            return bad_request("Invalid payment method.")

        # -----------------------------
        # PAYMENT LINES
        # Frontend sends: payments = [{"method": "GCASH", "amount": 3000}, ...]
        # Proof files: proof_GCASH, proof_MAYA
        # Legacy single payment (walang "payments"): gagamitin ang
        # amount_tendered + payment_proof
        # -----------------------------
        raw_payments = data.get("payments")

        if raw_payments in (None, ""):

            if payment_method == "SPLIT":
                return bad_request("Split payment requires payment lines.")

            raw_payments = [{
                "method": payment_method,
                "amount": data.get("amount_tendered", "0"),
            }]

        elif isinstance(raw_payments, str):
            try:
                raw_payments = json.loads(raw_payments)
            except json.JSONDecodeError:
                return bad_request("Invalid payments data.")

        if not isinstance(raw_payments, list) or len(raw_payments) == 0:
            return bad_request("At least one payment is required.")

        if len(raw_payments) > len(LINE_METHODS):
            return bad_request("Too many payment lines.")

        payment_lines = []
        seen_methods = set()

        for line in raw_payments:

            if not isinstance(line, dict):
                return bad_request("Invalid payment line.")

            method = str(line.get("method", "")).upper()

            if method not in LINE_METHODS:
                return bad_request("Invalid payment method.")

            if method in seen_methods:
                return bad_request(
                    f"Duplicate payment method: {method}."
                )

            seen_methods.add(method)

            try:
                amount = Decimal(str(line.get("amount", "0")))

                if not amount.is_finite():
                    raise InvalidOperation

                amount = amount.quantize(TWO_PLACES)

            except (InvalidOperation, TypeError, ValueError):
                return bad_request("Invalid payment amount.")

            if amount <= 0:
                return bad_request(
                    "Each payment amount must be greater than zero."
                )

            # Proof: proof_GCASH / proof_MAYA (fallback: payment_proof kung iisa lang ang line)
            proof = request.FILES.get(f"proof_{method}")

            if proof is None and len(raw_payments) == 1:
                proof = request.FILES.get("payment_proof")

            if method in PROOF_REQUIRED_METHODS and not proof:
                return bad_request(
                    f"Payment proof is required for {method} payments."
                )

            if proof:
                proof_error = validate_proof_file(proof)

                if proof_error:
                    return bad_request(proof_error)

            payment_lines.append({
                "method": method,
                "amount": amount,
                "proof": proof,
            })

        # Consistency: payment_method vs. payment lines
        if payment_method == "SPLIT":
            if len(payment_lines) < 2:
                return bad_request(
                    "Split payment requires at least two payment methods."
                )
        else:
            if len(payment_lines) != 1 or payment_lines[0]["method"] != payment_method:
                return bad_request(
                    "Payment details do not match the selected payment method."
                )

        # Totals ng payment (galing sa backend, hindi sa client)
        amount_tendered = sum(
            (line["amount"] for line in payment_lines),
            Decimal("0.00")
        )

        cash_total = sum(
            (line["amount"] for line in payment_lines if line["method"] == "CASH"),
            Decimal("0.00")
        )

        non_cash_total = amount_tendered - cash_total

        # -----------------------------
        # MEMBER
        # -----------------------------
        # Optional: walk-in customer = walang member
        member_id = data.get("member_id")
        member = None

        if member_id not in (None, ""):
            try:
                member = Members.objects.select_for_update().get(
                    id=member_id,
                    user=current_user,
                    is_active=True
                )
            except (Members.DoesNotExist, TypeError, ValueError):
                return Response({
                    "message": "Member not found or inactive."
                }, status=status.HTTP_404_NOT_FOUND)

        # -----------------------------
        # MEMBERSHIP PLAN
        # Optional: add-ons only na bilihan = walang plan
        # -----------------------------
        membership_id = data.get("membership_id")
        membership = None
        membership_price = Decimal("0.00")
        existing_active_membership = None  # para sa renewal

        if membership_id not in (None, ""):

            # Ang membership plan ay kailangan ng member
            if not member:
                return Response({
                    "message": "Member is required for membership purchase."
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                membership = Membership.objects.get(
                    id=membership_id,
                    is_active=True,
                    user=current_user
                )

            except (Membership.DoesNotExist, TypeError, ValueError):
                return Response({
                    "message": "Membership plan not found or inactive."
                }, status=status.HTTP_404_NOT_FOUND)

            if membership.duration <= 0:
                return Response({
                    "message": "Invalid membership duration."
                }, status=status.HTTP_400_BAD_REQUEST)

            membership_price = Decimal(str(membership.price))

            # -----------------------------
            # CHECK EXISTING ACTIVE MEMBERSHIP
            # -----------------------------
            # Kapag may existing ACTIVE membership na hindi pa expired,
            # pwede lang mag-renew kapag 5 days or less na lang ang natitira.

            today = timezone.localdate()

            existing_active_membership = (
                MemberMembership.objects
                .select_for_update()
                .filter(
                    member=member,
                    status="ACTIVE",
                    end_date__gte=today
                )
                .order_by("-end_date")
                .first()
            )

            if existing_active_membership:
                days_remaining = (
                    existing_active_membership.end_date - today
                ).days

                if days_remaining > 5:
                    return Response({
                        "message": (
                            "This member already has an active membership. "
                            f"They can purchase a new plan 5 days before expiration. "
                            f"Current plan expires on "
                            f"{existing_active_membership.end_date}."
                        ),
                        "active_membership": {
                            "id": existing_active_membership.id,
                            "membership_id": existing_active_membership.membership_id,
                            "start_date": str(existing_active_membership.start_date),
                            "end_date": str(existing_active_membership.end_date),
                            "status": existing_active_membership.status,
                            "days_remaining": days_remaining,
                        }
                    }, status=status.HTTP_400_BAD_REQUEST)

        subtotal = membership_price

        # -----------------------------
        # ADD-ONS
        # -----------------------------
        addons_data = data.get("addons", "[]")

        try:
            if isinstance(addons_data, str):
                addons_data = json.loads(addons_data)

            if not isinstance(addons_data, list):
                raise ValueError("Invalid add-ons format.")

        except (json.JSONDecodeError, ValueError, TypeError):
            return Response({
                "message": "Invalid add-ons data."
            }, status=status.HTTP_400_BAD_REQUEST)

        addon_items = []

        for item in addons_data:

            try:
                addon_id = int(item.get("addon_id"))
                quantity = int(item.get("quantity"))

            except (TypeError, ValueError, AttributeError):
                return Response({
                    "message": "Invalid add-on details."
                }, status=status.HTTP_400_BAD_REQUEST)

            if quantity <= 0:
                return Response({
                    "message": "Add-on quantity must be greater than zero."
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                addon = AddOns.objects.get(
                    id=addon_id,
                    is_active=True,
                    user=current_user
                )

            except AddOns.DoesNotExist:
                return Response({
                    "message": f"Add-on {addon_id} not found or inactive."
                }, status=status.HTTP_404_NOT_FOUND)

            unit_price = Decimal(str(addon.price or 0))
            item_subtotal = unit_price * quantity

            subtotal += item_subtotal

            addon_items.append({
                "addon": addon,
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": item_subtotal,
            })

        # Kailangan ng kahit isang item
        if not membership and len(addon_items) == 0:
            return Response({
                "message": "Add at least one item (membership or add-on)."
            }, status=status.HTTP_400_BAD_REQUEST)

        # -----------------------------
        # VOUCHER VALIDATION
        # -----------------------------
        voucher = None
        discount = Decimal("0.00")

        voucher_id = data.get("voucher_id")

        if voucher_id not in (None, ""):

            # Voucher ay para sa membership ng isang member lang
            if not membership or not member:
                return Response({
                    "message": "Voucher requires a member and a membership plan."
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                voucher = Voucher.objects.select_for_update().get(
                    id=voucher_id
                )

            except Voucher.DoesNotExist:
                return Response({
                    "message": "Voucher not found."
                }, status=status.HTTP_404_NOT_FOUND)

            if voucher.user_id not in (None, current_user.id):
                return Response({
                    "message": "Voucher does not belong to this business."
                }, status=status.HTTP_400_BAD_REQUEST)

            if voucher.is_used:
                return Response({
                    "message": "Voucher has already been used."
                }, status=status.HTTP_400_BAD_REQUEST)

            if voucher.expire_date and voucher.expire_date < timezone.localdate():
                return Response({
                    "message": "Voucher has expired."
                }, status=status.HTTP_400_BAD_REQUEST)

            if voucher.member_id and voucher.member_id != member.id:
                return Response({
                    "message": "Voucher does not belong to the selected member."
                }, status=status.HTTP_400_BAD_REQUEST)

            voucher_discounts = voucher.discount or []

            if not isinstance(voucher_discounts, list):
                return Response({
                    "message": "Invalid voucher discount configuration."
                }, status=status.HTTP_400_BAD_REQUEST)

            matching_discount = next(
                (
                    item for item in voucher_discounts
                    if isinstance(item, dict)
                    and str(item.get("membership_id")) == str(membership.id)
                ),
                None
            )

            if not matching_discount:
                return Response({
                    "message": "Voucher is not applicable to this membership."
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                discount = Decimal(
                    str(matching_discount.get("less", "0"))
                )

            except (InvalidOperation, TypeError):
                return Response({
                    "message": "Invalid voucher discount amount."
                }, status=status.HTTP_400_BAD_REQUEST)

            if not discount.is_finite() or discount <= 0:
                return Response({
                    "message": "Invalid voucher discount amount."
                }, status=status.HTTP_400_BAD_REQUEST)

            # Discount applies to membership price only
            discount = min(discount, membership_price)

        # -----------------------------
        # PROMOTION VALIDATION
        # -----------------------------
        promotion_id = data.get("promotion_id")
        now = timezone.now()

        if membership and not voucher and promotion_id not in (None, "", 0, "0"):

            try:
                promotion = Promotion.objects.get(
                    id=promotion_id,
                    is_active=True
                )

            except Promotion.DoesNotExist:
                return Response({
                    "message": "Promotion not found or inactive."
                }, status=status.HTTP_404_NOT_FOUND)

            if promotion.start_date > now or promotion.end_date < now:
                return Response({
                    "message": "Promotion is not currently active."
                }, status=status.HTTP_400_BAD_REQUEST)

            promotion_discounts = promotion.membership_discounts or {}

            try:
                discount = Decimal(
                    str(promotion_discounts.get(str(membership.id), "0"))
                )

            except (InvalidOperation, TypeError):
                return Response({
                    "message": "Invalid promotion discount."
                }, status=status.HTTP_400_BAD_REQUEST)

            if not discount.is_finite() or discount <= 0:
                return Response({
                    "message": "Promotion is not applicable to this membership."
                }, status=status.HTTP_400_BAD_REQUEST)

            # Discount applies to membership price only
            discount = min(discount, membership_price)

        # -----------------------------
        # COMPUTE TOTAL
        # -----------------------------
        total = max(
            Decimal("0.00"),
            subtotal - discount
        )

        # -----------------------------
        # VALIDATE PAYMENT AGAINST TOTAL
        # -----------------------------
        if amount_tendered < total:
            return Response({
                "message": "Insufficient payment.",
                "total": str(total),
                "amount_tendered": str(amount_tendered),
                "remaining_balance": str(total - amount_tendered),
            }, status=status.HTTP_400_BAD_REQUEST)

        # GCash / Maya / Card ay exact lang. Cash lang ang pwedeng may sukli.
        if non_cash_total > total:
            return bad_request(
                "GCash/Maya/Card payments cannot exceed the total. "
                "Only cash can have change.",
                total=str(total),
                non_cash_total=str(non_cash_total),
            )

        change = amount_tendered - total

        # -----------------------------
        # CREATE TRANSACTION
        # -----------------------------
        transaction_no = (
            f"POS-{timezone.localtime().strftime('%Y%m%d%H%M%S')}-"
            f"{uuid4().hex[:6].upper()}"
        )

        # Para sa lumang payment_proof field: kunin ang unang proof (kung meron)
        first_proof = next(
            (line["proof"] for line in payment_lines if line["proof"]),
            None
        )

        sale = Transaction.objects.create(
            transaction_no=transaction_no,
            user=current_user,
            member=member,
            voucher=voucher,
            subtotal=subtotal,
            discount=discount,
            total=total,
            payment_method=payment_method,
            payment_proof=first_proof,
            amount_tendered=amount_tendered,
            change=change,
            status="COMPLETED",
        )

        # -----------------------------
        # SAVE PAYMENT LINES
        # -----------------------------
        for line in payment_lines:

            TransactionPayment.objects.create(
                transaction=sale,
                method=line["method"],
                amount=line["amount"],
                proof=line["proof"],
            )

        # -----------------------------
        # SAVE MEMBERSHIP TRANSACTION ITEM
        # -----------------------------
        if membership:
            TransactionItem.objects.create(
                transaction=sale,
                item_type="MEMBERSHIP",
                membership=membership,
                item_name=membership.name,
                quantity=1,
                unit_price=membership_price,
                subtotal=membership_price,
            )

        # -----------------------------
        # SAVE ADD-ON ITEMS
        # -----------------------------
        for item in addon_items:

            TransactionItem.objects.create(
                transaction=sale,
                item_type="ADDON",
                addon=item["addon"],
                item_name=item["addon"].name or "Add-on",
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                subtotal=item["subtotal"],
            )

        # -----------------------------
        # CREATE MEMBER MEMBERSHIP
        # -----------------------------
        # Add-ons only = walang MemberMembership
        member_membership = None

        if membership and member:

            today = timezone.localdate()
            renewed_from = None

            if existing_active_membership:
                # RENEWAL: ang bago ay tuloy pagkatapos ng luma,
                # para hindi masayang ang natitirang araw
                start_date = today
                end_date = existing_active_membership.end_date + timedelta(
                    days=membership.duration
                )

                # Isara ang luma para iisa na lang ang ACTIVE
                existing_active_membership.status = "RENEWED"
                existing_active_membership.save(
                    update_fields=["status", "updated_at"]
                )

                renewed_from = existing_active_membership
            else:
                start_date = today
                end_date = start_date + timedelta(
                    days=membership.duration - 1
                )

            # Compute actual amount paid for membership
            membership_amount_paid = max(
                Decimal("0.00"),
                membership_price - discount
            )

            member_membership = MemberMembership.objects.create(
                member=member,
                membership=membership,
                transaction=sale,
                start_date=start_date,
                end_date=end_date,
                status="ACTIVE",
                amount_paid=membership_amount_paid,
                renewed_from=renewed_from,
            )

            sale.created_membership_id = member_membership.id

            sale.save(
                update_fields=["created_membership_id"]
            )

        # -----------------------------
        # MARK VOUCHER AS USED
        # -----------------------------
        if voucher:
            voucher.is_used = True
            voucher.used_by_transaction = sale
            voucher.save(
                update_fields=[
                    "is_used",
                    "used_by_transaction",
                    "updated_at"
                ]
            )

        # -----------------------------
        # ENROLL FACE SA DEVICE
        # -----------------------------
        face_result = None

        # if member_membership and member:

        #     face_result = enroll_member_face(member)

        #     # Stop sale kapag failed ang face enrollment
        #     if not face_result.get("success") or not face_result.get("person_id"):

        #         error_message = face_result.get(
        #             "error",
        #             "Face enrollment failed."
        #         )

        #         print(
        #             "FACE ENROLLMENT FAILED:",
        #             error_message,
        #             flush=True
        #         )

        #         raise FaceEnrollmentError({
        #             "success": False,
        #             "message": "Sale cancelled. Face enrollment failed.",
        #             "face_error": error_message
        #         })

        # -----------------------------
        # RESPONSE
        # -----------------------------
        return Response({
            "success": True,
            "message": "Sale completed successfully.",

            "transaction_no": sale.transaction_no,
            "transaction_id": sale.id,

            "subtotal": str(sale.subtotal),
            "discount": str(sale.discount),
            "total": str(sale.total),

            "payment_method": sale.payment_method,
            "amount_tendered": str(sale.amount_tendered),
            "change": str(sale.change),

            "payments": [
                {
                    "method": line["method"],
                    "amount": str(line["amount"]),
                }
                for line in payment_lines
            ],

            # Para sa cash drawer reconciliation
            "cash_received": str(cash_total),
            "net_cash": str(cash_total - change),

            "member_membership": {
                "id": member_membership.id,
                "member_id": member_membership.member_id,
                "membership_id": member_membership.membership_id,
                "transaction_id": member_membership.transaction_id,
                "start_date": str(member_membership.start_date),
                "end_date": str(member_membership.end_date),
                "status": member_membership.status,
                "amount_paid": str(member_membership.amount_paid),
                "renewed_from_id": member_membership.renewed_from_id,
            } if member_membership else None,

            "face_enrolled": bool(face_result and face_result.get("success")),
            "face_error": (
                None if (face_result and face_result.get("success"))
                else (face_result or {}).get("error")
            ),

        }, status=status.HTTP_201_CREATED)


class VoidTransactionAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        admin_username = request.data.get("email", "").strip()
        admin_password = request.data.get("password", "")
        reason = request.data.get("reason", "").strip()

        # VALIDATION
        if not admin_username or not admin_password:
            return Response({
                "success": False,
                "message": "Admin credentials are required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if not reason:
            return Response({
                "success": False,
                "message": "Void reason is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if len(reason) > 1000:
            return Response({
                "success": False,
                "message": "Void reason is too long."
            }, status=status.HTTP_400_BAD_REQUEST)

        # FIND ADMIN ACCOUNT
        admin = User.objects.filter(
            email__iexact=admin_username,
            is_active=True,
            is_admin=True
        ).first()

        if not admin or not check_password(
            admin_password,
            admin.password
        ):
            return Response({
                "success": False,
                "message": "Invalid admin credentials."
            }, status=status.HTTP_401_UNAUTHORIZED)

        # ONLY SUPERUSER OR ADMIN GROUP
        is_authorized = (
            admin.is_superuser or
            admin.is_admin or
            admin.groups.filter(
                name__in=["Admin", "Manager"]
            ).exists()
        )
        if not is_authorized:
            return Response({
                "success": False,
                "message": "This account is not authorized to void transactions."
            }, status=status.HTTP_403_FORBIDDEN)

        try:

            with db_transaction.atomic():

                # LOCK TRANSACTION
                sale = Transaction.objects.select_for_update().get(
                    pk=pk
                )

                # CHECK STATUS
                if sale.status == "VOIDED":
                    return Response({
                        "success": False,
                        "message": "This transaction is already voided."
                    }, status=status.HTTP_400_BAD_REQUEST)

                if sale.status != "COMPLETED":
                    return Response({
                        "success": False,
                        "message": "Only completed transactions can be voided."
                    }, status=status.HTTP_400_BAD_REQUEST)

                # RESTORE VOUCHER ONLY IF IT BELONGS
                # TO THIS TRANSACTION
                voucher = getattr(sale, "voucher", None)

                if (
                    voucher and
                    voucher.is_used and
                    voucher.used_by_transaction_id == sale.id
                ):
                    voucher.is_used = False
                    voucher.used_by_transaction = None

                    voucher.save(update_fields=[
                        "is_used",
                        "used_by_transaction"
                    ])

                # VOID MEMBERSHIP CREATED BY THIS SALE
                # Requires created_membership_id to be saved
                # during complete-sale.
                membership_id = getattr(
                    sale,
                    "created_membership_id",
                    None
                )

                if membership_id:

                    cancelled = (
                        MemberMembership.objects
                        .select_for_update()
                        .filter(pk=membership_id)
                        .first()
                    )

                    if cancelled and cancelled.status == "ACTIVE":
                        cancelled.status = "CANCELLED"
                        cancelled.save(update_fields=["status", "updated_at"])

                        # Kung renewal ito, ibalik ang dating membership
                        if cancelled.renewed_from_id:
                            MemberMembership.objects.filter(
                                pk=cancelled.renewed_from_id,
                                status="RENEWED",
                                end_date__gte=timezone.localdate(),
                            ).update(
                                status="ACTIVE",
                                updated_at=timezone.now()
                            )

                # UPDATE TRANSACTION
                sale.status = "VOIDED"
                sale.void_reason = reason
                sale.voided_by = request.user
                sale.admin_authorized_by = admin
                sale.voided_at = timezone.now()

                sale.save(update_fields=[
                    "status",
                    "void_reason",
                    "voided_by",
                    "admin_authorized_by",
                    "voided_at"
                ])

            return Response({
                "success": True,
                "message": "Transaction successfully voided.",
                "transaction_id": sale.id,
                "transaction_no": sale.transaction_no,
                "status": sale.status,
                "void_reason": sale.void_reason,
                "voided_by": request.user.email,
                "admin_authorized_by": admin.email,
                "voided_at": sale.voided_at
            }, status=status.HTTP_200_OK)

        except Transaction.DoesNotExist:

            return Response({
                "success": False,
                "message": "Transaction not found."
            }, status=status.HTTP_404_NOT_FOUND)

        except Exception:
            # Log the exception on the server.
            return Response({
                "success": False,
                "message": "Unable to void transaction."
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ======================================================================
# TRANSACTION HISTORY (para sa Reports page)
# ======================================================================

class TransactionHistoryListView(generics.ListAPIView):
    """
    GET /transactions/history

    Admin:
      - All transactions

    Non-admin:
      - Own transactions only

    Query params:
      - search
      - status
      - date_from
      - date_to
      - page
      - page_size
    """

    permission_classes = [IsAuthenticated]
    serializer_class = TransactionHistorySerializer
    filter_backends = [SearchFilter]

    search_fields = [
        "transaction_no",
    ]

    def get_queryset(self):
        user = self.request.user

        # ADMIN: lahat ng transactions
        # NON-ADMIN: sariling transactions lang
        if user.is_admin:
            qs = Transaction.objects.all()
        else:
            qs = Transaction.objects.filter(user=user)

        qs = (
            qs.select_related("member", "voucher")
            .prefetch_related("items", "payments")
            .order_by("-created_at")
        )

        params = self.request.query_params

        # STATUS FILTER
        transaction_status = params.get("status", "").upper()

        if transaction_status:
            qs = qs.filter(status=transaction_status)

        # DATE FILTER
        date_from = parse_date(params.get("date_from", "") or "")
        date_to = parse_date(params.get("date_to", "") or "")

        tz = timezone.get_current_timezone()

        if date_from:
            start = timezone.make_aware(
                datetime.combine(date_from, time.min),
                tz
            )

            qs = qs.filter(created_at__gte=start)

        if date_to:
            end = timezone.make_aware(
                datetime.combine(
                    date_to + timedelta(days=1),
                    time.min
                ),
                tz
            )

            qs = qs.filter(created_at__lt=end)

        return qs


class TransactionSummaryView(TransactionHistoryListView):

    pagination_class = None

    def list(self, request, *args, **kwargs):
        agg = self.filter_queryset(
            self.get_queryset()
        ).aggregate(
            total_sales=Sum(
                "total",
                filter=Q(status="COMPLETED")
            ),
            voided_count=Count(
                "id",
                filter=Q(status="VOIDED")
            ),
        )

        return Response({
            "total_sales": str(agg["total_sales"] or 0),
            "voided_count": agg["voided_count"] or 0,
        })