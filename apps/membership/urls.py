from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import MembershipViewSet

router = DefaultRouter()

router.register("memberships", MembershipViewSet, basename="members")

urlpatterns = router.urls