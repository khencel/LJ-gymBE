from django.shortcuts import render

# Create your views here.
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
# from rest_framework.filters import SearchFilter

from .models import Membership
from .serializers import MembershipSerializer


class MembershipViewSet(ModelViewSet):
    serializer_class = MembershipSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Membership.objects.filter(user=self.request.user)

        active = self.request.query_params.get("active")

        if active == "true":
            queryset = queryset.filter(is_active=True)

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)