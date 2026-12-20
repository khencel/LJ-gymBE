from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import UserViewSet,DeleteFace, AddFace, GetDashboardData, ChangePasswordView, GetActiveMembers, LogoutView, StaffAttendanceView


router = DefaultRouter()
router.register("users", UserViewSet, basename="users")

urlpatterns = [
    *router.urls,
   
    path("get-dashboard/", GetDashboardData.as_view(), name="get-dashboard"),
    
    path("faces/<int:person_id>/delete/", DeleteFace.as_view(), name="delete-face"),
    path("faces/add/", AddFace.as_view(), name="add-face"),
    
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    
    path("get-active-members/", GetActiveMembers.as_view()),
    
    path("logout/", LogoutView.as_view(), name="logout"),
    path(
        "staff-attendance/",
        StaffAttendanceView.as_view(),
        name="staff-attendance"
    ),
]