from rest_framework import serializers
from .models import AddOns


class AddonSerializer(serializers.ModelSerializer):
    class Meta:
        model = AddOns
        fields = [
            "id",
            "category",
            "name",
            "price",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]