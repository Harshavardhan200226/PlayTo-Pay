import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'playto_pay.settings')
django.setup()

from payouts.models import Merchant, LedgerEntry
import uuid

def seed():
    # We set a specific UUID so the frontend can hardcode it for demonstration
    merchant_id = uuid.UUID('00000000-0000-0000-0000-000000000000')
    
    # Check if exists
    if Merchant.objects.filter(id=merchant_id).exists():
        print("Database already seeded.")
        return
        
    merchant = Merchant.objects.create(
        id=merchant_id,
        name="Acme Corp India"
    )
    
    merchant_2 = Merchant.objects.create(
        name="Freelancer Studio"
    )
    
    print(f"Created Merchants: {merchant.name}, {merchant_2.name}")
    
    # Seed credits (balance in paise)
    # Acme Corp India gets ₹100, ₹500, ₹200
    LedgerEntry.objects.create(merchant=merchant, amount=10000, entry_type='CREDIT')
    LedgerEntry.objects.create(merchant=merchant, amount=50000, entry_type='CREDIT')
    LedgerEntry.objects.create(merchant=merchant, amount=20000, entry_type='CREDIT')
    
    # Freelancer Studio gets ₹1500
    LedgerEntry.objects.create(merchant=merchant_2, amount=150000, entry_type='CREDIT')
    
    print("Seeded ledger entries successfully. Balances updated.")

if __name__ == '__main__':
    seed()
