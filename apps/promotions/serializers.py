from rest_framework import serializers
from .models import Promotion


class PromotionSerializer(serializers.ModelSerializer):

    class Meta:
        model = Promotion
        fields = [
            'id',
            'name',
            'description',
            'membership_discounts',
            'start_date',
            'end_date',
            'is_active',
            'created_by',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'created_by',
            'created_at',
            'updated_at',
        ]

    def validate_membership_discounts(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "Membership discounts must be a JSON object."
            )

        for membership_id, discount in value.items():

            if not str(membership_id).isdigit():
                raise serializers.ValidationError(
                    f"Invalid membership ID: {membership_id}"
                )

            if not isinstance(discount, int) or isinstance(discount, bool):
                raise serializers.ValidationError(
                    f"Discount for membership {membership_id} must be a whole number."
                )

            if discount < 0:
                raise serializers.ValidationError(
                    "Discount cannot be negative."
                )

        return value

    def validate(self, attrs):
        start_date = attrs.get(
            'start_date',
            getattr(self.instance, 'start_date', None)
        )
        end_date = attrs.get(
            'end_date',
            getattr(self.instance, 'end_date', None)
        )

        if start_date and end_date and end_date <= start_date:
            raise serializers.ValidationError({
                'end_date': 'End date must be later than start date.'
            })

        return attrs