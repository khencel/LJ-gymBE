from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from .models import AddOns
from .serializers import AddonSerializer
from rest_framework.filters import SearchFilter


class AddonViewSet(ModelViewSet):
    serializer_class = AddonSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]
    filter_backends = [SearchFilter]
    search_fields = [
        "name"
    ]

    def get_queryset(self):
        queryset = AddOns.objects.filter(
            user=self.request.user
        )

        active = self.request.query_params.get("active")

        if active == "true":
            queryset = queryset.filter(is_active=True)
        elif active == "false":
            queryset = queryset.filter(is_active=False)

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)