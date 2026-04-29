import uuid
import threading
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from django.db import connection

from .models import Merchant, LedgerEntry, Payout, IdempotencyKey

class ConcurrencyAndIdempotencyTests(TransactionTestCase):
    def setUp(self):
        self.merchant = Merchant.objects.create(name="Test Merchant")
        # Give merchant 100 rupees (10000 paise)
        LedgerEntry.objects.create(
            merchant=self.merchant,
            amount=10000,
            entry_type='CREDIT'
        )
        self.client = APIClient()

    def test_concurrency_check_then_deduct(self):
        """
        A merchant with 100 rupees balance submits two simultaneous 60 rupee payout requests.
        Exactly one should succeed. The other must be rejected cleanly.
        """
        # Create a thread to fire requests simultaneously
        results = []
        
        def make_request():
            # Create a new connection for each thread to simulate concurrent requests
            connection.close()
            client = APIClient()
            res = client.post(
                reverse('payout-request'),
                data={'amount_paise': 6000, 'bank_account_id': 'bank_123'},
                headers={'X-Merchant-Id': str(self.merchant.id), 'Idempotency-Key': str(uuid.uuid4())},
                format='json'
            )
            results.append(res.status_code)

        threads = [threading.Thread(target=make_request) for _ in range(2)]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
            
        # One should succeed (201), one should fail due to insufficient funds (400)
        self.assertEqual(results.count(status.HTTP_201_CREATED), 1)
        self.assertEqual(results.count(status.HTTP_400_BAD_REQUEST), 1)
        
        # Verify final balance is 40 rupees (4000 paise)
        # Total Credits: 10000, Total Debits: 6000
        balance_res = self.client.get(
            reverse('merchant-balance', kwargs={'id': self.merchant.id}),
            headers={'X-Merchant-Id': str(self.merchant.id)}
        )
        self.assertEqual(balance_res.data['available_balance'], 4000)

    def test_idempotency_identical_requests(self):
        """
        Second call with the same idempotency key returns the exact same response as the first.
        No duplicate payout created.
        """
        idempotency_key = str(uuid.uuid4())
        
        # First request
        res1 = self.client.post(
            reverse('payout-request'),
            data={'amount_paise': 3000, 'bank_account_id': 'bank_abc'},
            headers={'X-Merchant-Id': str(self.merchant.id), 'Idempotency-Key': idempotency_key},
            format='json'
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        payout_id = res1.data['id']
        
        # Second request with identical key
        res2 = self.client.post(
            reverse('payout-request'),
            data={'amount_paise': 3000, 'bank_account_id': 'bank_abc'},
            headers={'X-Merchant-Id': str(self.merchant.id), 'Idempotency-Key': idempotency_key},
            format='json'
        )
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res2.data['id'], payout_id)
        
        # Verify only ONE payout was created
        self.assertEqual(Payout.objects.count(), 1)
        
        # Verify balance is 70 rupees (7000 paise)
        balance_res = self.client.get(
            reverse('merchant-balance', kwargs={'id': self.merchant.id}),
            headers={'X-Merchant-Id': str(self.merchant.id)}
        )
        self.assertEqual(balance_res.data['available_balance'], 7000)
