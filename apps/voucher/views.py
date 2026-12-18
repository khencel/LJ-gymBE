from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated

from .serializers import Voucher, VoucherSerializer


class VoucherViewSet(ModelViewSet):

    queryset = Voucher.objects.all()
    serializer_class = VoucherSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    # VALIDATE VOUCHER
    @action(detail=False, methods=["post"], url_path="validate")
    def validate_voucher(self, request):

        code = request.data.get("code")
        member_id = request.data.get("member_id")
        membership_id = request.data.get("membership_id")

        # CHECK REQUIRED FIELDS
        if not code or not member_id or not membership_id:

            return Response({
                "success": False,
                "message": "Voucher code, member and membership are required."
            }, status=status.HTTP_400_BAD_REQUEST)

        # FIND VOUCHER
        try:

            voucher = Voucher.objects.get(
                code__iexact=code.strip()
            )

        except Voucher.DoesNotExist:

            return Response({
                "success": False,
                "message": "Invalid voucher code."
            }, status=status.HTTP_404_NOT_FOUND)

        # CHECK IF USED
        if voucher.is_used:

            return Response({
                "success": False,
                "message": "This voucher has already been used."
            }, status=status.HTTP_400_BAD_REQUEST)

        # CHECK EXPIRATION
        if voucher.expire_date and voucher.expire_date < timezone.localdate():

            return Response({
                "success": False,
                "message": "This voucher has expired."
            }, status=status.HTTP_400_BAD_REQUEST)

        # CHECK MEMBER
        if voucher.member_id is not None:
            if voucher.member_id != int(member_id):

                return Response({
                    "success": False,
                    "message": "This voucher does not belong to this member."
                }, status=status.HTTP_400_BAD_REQUEST)

        # CHECK MEMBERSHIP DISCOUNT
        discount_list = voucher.discount or []

        discount_item = next(
            (
                item for item in discount_list
                if int(item.get("membership_id", 0)) == int(membership_id)
            ),
            None
        )

        if not discount_item:

            return Response({
                "success": False,
                "message": "This voucher is not applicable to the selected membership."
            }, status=status.HTTP_400_BAD_REQUEST)

        discount_amount = float(discount_item.get("less", 0))

        if discount_amount <= 0:

            return Response({
                "success": False,
                "message": "Invalid voucher discount."
            }, status=status.HTTP_400_BAD_REQUEST)

        # SUCCESS
        return Response({

            "success": True,

            "message": "Voucher successfully applied.",

            "voucher": {
                "id": voucher.id,
                "code": voucher.code,
                "discount": discount_amount,
            }

        }, status=status.HTTP_200_OK)