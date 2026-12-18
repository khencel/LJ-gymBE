from rest_framework.routers import DefaultRouter
from .views import AddonViewSet

router = DefaultRouter()
router.register(r"addons", AddonViewSet, basename="addon")

urlpatterns = router.urls