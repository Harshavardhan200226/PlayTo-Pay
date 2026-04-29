from django.urls import path
from .views import MerchantBalanceView, PayoutRequestView, PayoutListView

urlpatterns = [
    path('api/v1/merchants/<uuid:id>/balance', MerchantBalanceView.as_view(), name='merchant-balance'),
    path('api/v1/payouts', PayoutRequestView.as_view(), name='payout-request'),
    path('api/v1/payouts/list', PayoutListView.as_view(), name='payout-list'),
]
