
from django.contrib import admin
from django.urls import path, include

from rest_framework_simplejwt.views import TokenRefreshView
from django.conf import settings
from apps.users.authentication import CustomTokenObtainPairView
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    
    path(
        "api/login/",
        CustomTokenObtainPairView.as_view(),
        name="token",
    ),

    path(
        "api/token/refresh/",
        TokenRefreshView.as_view(),
        name="token_refresh",
    ),
    
    path("api/", include("apps.users.urls")),
    path("api/", include("apps.payments.urls")),
    path("api/", include("apps.voucher.urls")),
    path("api/", include("apps.members.urls")),
    path("api/", include("apps.membership.urls")),
    path("api/", include("apps.addons.urls")),
    path("api/", include("apps.promotions.urls")),
    path("api/transactions/", include("apps.transactions.urls")),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
