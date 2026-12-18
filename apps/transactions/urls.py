from django.urls import path
from .views import CompleteSaleView, VoidTransactionAPIView, TransactionHistoryListView

urlpatterns = [
    path("complete-sale/", CompleteSaleView.as_view(), name="complete-sale"),
    path("list/", TransactionHistoryListView.as_view()),
    path(
        "<int:pk>/void/",
        VoidTransactionAPIView.as_view(),
        name="void-transaction"
    ),
]