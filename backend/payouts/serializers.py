from rest_framework import serializers
from .models import Merchant, Payout, LedgerEntry

class PayoutSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payout
        fields = ['id', 'merchant', 'amount', 'bank_account_id', 'status', 'created_at', 'updated_at']
        read_only_fields = ['id', 'merchant', 'status', 'created_at', 'updated_at']

class PayoutRequestSerializer(serializers.Serializer):
    amount_paise = serializers.IntegerField(min_value=1)
    bank_account_id = serializers.CharField(max_length=255)

class BalanceSerializer(serializers.Serializer):
    available_balance = serializers.IntegerField()
    held_balance = serializers.IntegerField()
