from rest_framework import serializers
from .models import Members

class MemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = Members
        fields = "__all__"
        read_only_fields = ["user"]