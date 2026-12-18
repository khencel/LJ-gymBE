# serializers.py
from rest_framework import serializers
from .models import Transaction, TransactionItem, TransactionPayment
# i-import ang existing serializers mo:
from apps.members.serializers import MemberSerializer
from apps.voucher.serializers import VoucherSerializer


class TransactionItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionItem
        fields = [
            "id", "item_type", "membership_id", "addon_id",
            "item_name", "quantity", "unit_price", "subtotal",
        ]


class TransactionPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionPayment
        fields = ["method", "amount"]


class TransactionHistorySerializer(serializers.ModelSerializer):
    items = TransactionItemSerializer(many=True, read_only=True)
    payments = TransactionPaymentSerializer(many=True, read_only=True)
    member = MemberSerializer(read_only=True)      # same shape na ginagamit ng "members/"
    voucher = VoucherSerializer(read_only=True)    # same shape na ginagamit ng "voucher"

    class Meta:
        model = Transaction
        fields = [
            "id", "transaction_no", "created_at", "subtotal", "discount",
            "total", "payment_method", "status", "member", "voucher",
            "items", "payments",
        ]