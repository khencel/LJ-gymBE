from django.utils import timezone

from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import Membership
from .serializers import MembershipSerializer


class MembershipViewSet(ModelViewSet):
    serializer_class = MembershipSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Membership.objects.filter(is_deleted=False)

        active = self.request.query_params.get("active")

        if active == "true":
            queryset = queryset.filter(is_active=True)

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["is_deleted", "deleted_at"])

        return Response({
            "success": True,
            "message": "Membership deleted successfully."
        }, status=status.HTTP_200_OK)