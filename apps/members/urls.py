from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import MemberViewSet

router = DefaultRouter()

router.register("members", MemberViewSet, basename="members")

urlpatterns = router.urls