from rest_framework import serializers
from .models import Voucher
from apps.members.models import Members

class VoucherSerializer(serializers.ModelSerializer):
    member = serializers.SerializerMethodField()

    member_id = serializers.PrimaryKeyRelatedField(
        queryset=Members.objects.all(),
        source="member",
        write_only=True,
        required=False,
        allow_null=True
    )

    class Meta:
        model = Voucher
        fields = "__all__"

    def get_member(self, obj):
        if obj.member:
            return {
                "id": obj.member.id,
                "personal_info": obj.member.personal_info,
            }
        return None