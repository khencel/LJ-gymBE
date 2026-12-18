from rest_framework.routers import DefaultRouter
from .views import PromotionViewSet

router = DefaultRouter()
router.register(r'promo', PromotionViewSet, basename='promo')

urlpatterns = router.urls