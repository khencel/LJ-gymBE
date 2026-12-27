from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import status
from rest_framework.filters import SearchFilter

from .models import AddOns
from .serializers import AddonSerializer


class AddonViewSet(ModelViewSet):
    serializer_class = AddonSerializer
    permission_classes = [IsAuthenticated]

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    filter_backends = [SearchFilter]
    search_fields = ["name"]

    def get_queryset(self):
        queryset = AddOns.objects.filter(
            user=self.request.user,
            is_deleted=False
        )

        active = self.request.query_params.get("active")

        if active == "true":
            queryset = queryset.filter(is_active=True)
        elif active == "false":
            queryset = queryset.filter(is_active=False)

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_destroy(self, instance):
        instance.delete()

    @action(detail=True, methods=["patch"])
    def restore(self, request, pk=None):
        addon = get_object_or_404(
            AddOns,
            pk=pk,
            user=request.user,
            is_deleted=True
        )

        addon.restore()

        serializer = self.get_serializer(addon)

        return Response({
            "success": True,
            "message": "Add-on restored successfully.",
            "data": serializer.data
        }, status=status.HTTP_200_OK)