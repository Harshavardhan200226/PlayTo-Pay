import json
import datetime
from django.utils import timezone
from django.db import transaction, IntegrityError
from django.db.models import Sum, Q
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.generics import ListAPIView
from .models import Merchant, Payout, LedgerEntry, IdempotencyKey
from .serializers import PayoutSerializer, PayoutRequestSerializer, BalanceSerializer
from .tasks import process_payout

def get_merchant_from_request(request):
    # For the purpose of the challenge, we take merchant_id from header X-Merchant-Id
    # If not provided, fallback to the first merchant (for easy testing if needed)
    merchant_id = request.headers.get('X-Merchant-Id')
    if merchant_id:
        return Merchant.objects.get(id=merchant_id)
    return Merchant.objects.first()

class MerchantBalanceView(APIView):
    def get(self, request, id=None):
        merchant = get_merchant_from_request(request)
        if not merchant:
            return Response({"error": "Merchant not found"}, status=status.HTTP_404_NOT_FOUND)
        
        # Calculate balance directly from database
        totals = LedgerEntry.objects.filter(merchant=merchant).aggregate(
            total_credits=Sum('amount', filter=Q(entry_type='CREDIT')),
            total_debits=Sum('amount', filter=Q(entry_type='DEBIT'))
        )
        
        total_credits = totals['total_credits'] or 0
        total_debits = totals['total_debits'] or 0
        available_balance = total_credits - total_debits
        
        # Held balance can be approximated as the sum of pending/processing payouts
        held_balance = Payout.objects.filter(
            merchant=merchant, 
            status__in=['PENDING', 'PROCESSING']
        ).aggregate(held=Sum('amount'))['held'] or 0
        
        serializer = BalanceSerializer({
            'available_balance': available_balance,
            'held_balance': held_balance
        })
        return Response(serializer.data)

class PayoutListView(ListAPIView):
    serializer_class = PayoutSerializer
    
    def get_queryset(self):
        merchant = get_merchant_from_request(self.request)
        return Payout.objects.filter(merchant=merchant).order_by('-created_at')

class PayoutRequestView(APIView):
    def post(self, request):
        merchant = get_merchant_from_request(request)
        if not merchant:
            return Response({"error": "Merchant not found"}, status=status.HTTP_404_NOT_FOUND)
            
        idempotency_key_val = request.headers.get('Idempotency-Key')
        if not idempotency_key_val:
            return Response({"error": "Idempotency-Key header is required"}, status=status.HTTP_400_BAD_REQUEST)
            
        serializer = PayoutRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        amount_paise = serializer.validated_data['amount_paise']
        bank_account_id = serializer.validated_data['bank_account_id']
        
        # 1. Handle Idempotency
        try:
            with transaction.atomic():
                ik = IdempotencyKey.objects.create(
                    merchant=merchant,
                    key=idempotency_key_val
                )
        except IntegrityError:
            # Key exists, let's fetch it and potentially block if it's currently being processed in another transaction
            with transaction.atomic():
                ik = IdempotencyKey.objects.select_for_update().get(merchant=merchant, key=idempotency_key_val)
                # Check expiration
                if ik.created_at < timezone.now() - datetime.timedelta(hours=24):
                    # Expired, let's allow it to proceed as new (reset it)
                    ik.response_status = None
                    ik.response_body = None
                    ik.save()
                elif ik.response_status is not None:
                    # Already completed request
                    return Response(ik.response_body, status=ik.response_status)
                else:
                    # In-flight or failed internally without saving response
                    # In a real system, we might return 409 Conflict, but prompt says:
                    # "Returns the exact same response as the first"
                    # If it's in-flight, select_for_update will block until the first completes.
                    # Once unblocked, response_status should be set unless the first tx rolled back.
                    pass
        
        # 2. Concurrency and Ledger update
        with transaction.atomic():
            # Lock the merchant row to prevent concurrent payout deductions
            locked_merchant = Merchant.objects.select_for_update().get(id=merchant.id)
            
            # Double check balance inside the lock
            totals = LedgerEntry.objects.filter(merchant=locked_merchant).aggregate(
                total_credits=Sum('amount', filter=Q(entry_type='CREDIT')),
                total_debits=Sum('amount', filter=Q(entry_type='DEBIT'))
            )
            total_credits = totals['total_credits'] or 0
            total_debits = totals['total_debits'] or 0
            balance = total_credits - total_debits
            
            if balance < amount_paise:
                resp_status = status.HTTP_400_BAD_REQUEST
                resp_body = {"error": "Insufficient balance"}
            else:
                # Create Payout
                payout = Payout.objects.create(
                    merchant=locked_merchant,
                    amount=amount_paise,
                    bank_account_id=bank_account_id,
                    status='PENDING'
                )
                
                # Deduct balance immediately
                LedgerEntry.objects.create(
                    merchant=locked_merchant,
                    amount=amount_paise,
                    entry_type='DEBIT',
                    payout=payout
                )
                
                # Serialize response
                payout_serializer = PayoutSerializer(payout)
                resp_status = status.HTTP_201_CREATED
                resp_body = payout_serializer.data
                
            # Save Idempotency response before releasing locks
            # Note: We must re-fetch or use the existing ik
            ik_to_update = IdempotencyKey.objects.get(merchant=locked_merchant, key=idempotency_key_val)
            ik_to_update.response_status = resp_status
            ik_to_update.response_body = json.loads(json.dumps(resp_body, default=str))
            ik_to_update.save()
                
        # 3. Queue background task if successful
        if resp_status == status.HTTP_201_CREATED:
            transaction.on_commit(lambda: process_payout.delay(str(payout.id)))
            
        return Response(resp_body, status=resp_status)
