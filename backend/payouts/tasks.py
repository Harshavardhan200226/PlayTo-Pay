import time
import random
from celery import shared_task
from django.db import transaction
from django.utils import timezone
from .models import Payout, LedgerEntry

@shared_task(bind=True, max_retries=3)
def process_payout(self, payout_id):
    try:
        payout = Payout.objects.get(id=payout_id)
    except Payout.DoesNotExist:
        return
        
    if payout.status != 'PENDING' and payout.status != 'PROCESSING':
        return

    # Move to PROCESSING
    with transaction.atomic():
        payout = Payout.objects.select_for_update().get(id=payout_id)
        # Check State Machine constraint
        if payout.status not in ['PENDING', 'PROCESSING']:
            return
            
        payout.status = 'PROCESSING'
        payout.save()
        
    # Simulate bank API call: 70% success, 20% fail, 10% hang
    rand = random.random()
    if rand < 0.10:
        # Hang - simply don't do anything and let the beat task retry it
        return
        
    success = rand >= 0.30
    
    with transaction.atomic():
        payout = Payout.objects.select_for_update().get(id=payout_id)
        if payout.status != 'PROCESSING':
            return
            
        if success:
            payout.status = 'COMPLETED'
            payout.save()
        else:
            payout.status = 'FAILED'
            payout.save()
            # Refund the merchant atomically
            LedgerEntry.objects.create(
                merchant=payout.merchant,
                amount=payout.amount,
                entry_type='CREDIT',
                payout=payout
            )

@shared_task
def retry_stuck_payouts():
    # Find payouts stuck in PROCESSING for more than 30 seconds
    threshold = timezone.now() - timezone.timedelta(seconds=30)
    stuck_payouts = Payout.objects.filter(status='PROCESSING', updated_at__lt=threshold)
    
    for payout in stuck_payouts:
        with transaction.atomic():
            p = Payout.objects.select_for_update().get(id=payout.id)
            if p.status != 'PROCESSING':
                continue
                
            p.attempts += 1
            if p.attempts >= 3:
                p.status = 'FAILED'
                p.save()
                # Return funds
                LedgerEntry.objects.create(
                    merchant=p.merchant,
                    amount=p.amount,
                    entry_type='CREDIT',
                    payout=p
                )
            else:
                p.save()
                # Re-queue
                process_payout.delay(str(p.id))
