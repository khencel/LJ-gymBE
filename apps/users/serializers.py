from rest_framework import serializers
from django.core.exceptions import ValidationError as DjangoValidationError
from django.contrib.auth.password_validation import validate_password
from .models import User, StaffAttendance

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "password",
            "gender",
            # "date_of_birth",
            "is_active",
            "is_admin"
        ]
        extra_kwargs = {
            "password" : {
                "write_only": True,
                "required":False
            }
        }
        
    def create(self, validate_data):
        password = validate_data.pop("password", None)
        
        if not password:
            password = "ljgym@123"
        
        user = User(**validate_data)
        
        if password:
            user.set_password(password)
           
            user.save()

            return user
        
    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
            
        if password:
            instance.set_password(password)
            
        instance.save()
        
        return instance
    
    
class ChangePasswordSerializer(serializers.Serializer):

    current_password = serializers.CharField(
        required=True,
        write_only=True
    )

    new_password = serializers.CharField(
        required=True,
        write_only=True
    )

    confirm_password = serializers.CharField(
        required=True,
        write_only=True
    )

    def validate(self, attrs):
        user = self.context["request"].user

        # Validate current password
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({
                "current_password": "Current password is incorrect."
            })

        # Validate password confirmation
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({
                "confirm_password": "Passwords do not match."
            })

        # Prevent same password
        if user.check_password(attrs["new_password"]):
            raise serializers.ValidationError({
                "new_password": "New password must be different from current password."
            })

        # Django password validators
        try:
            validate_password(attrs["new_password"], user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({
                "new_password": list(e.messages)
            })

        return attrs
    

class StaffAttendanceSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    email = serializers.EmailField(source="user.email", read_only=True)
    total_hours = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = StaffAttendance
        fields = [
            "id",
            "name",
            "email",
            "date",
            "time_in",
            "time_out",
            "total_hours",
            "status",
        ]

    def get_name(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}".strip()

    def get_total_hours(self, obj):
        if not obj.time_in or not obj.time_out:
            return None

        duration = obj.time_out - obj.time_in
        return round(duration.total_seconds() / 3600, 2)

    def get_status(self, obj):
        if not obj.time_in:
            return "Absent"

        return "Present"
        
        