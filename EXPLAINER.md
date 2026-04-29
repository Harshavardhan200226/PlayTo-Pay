# Playto Payout Engine - Explainer

## 1. The Ledger
**Query:**
```python
totals = LedgerEntry.objects.filter(merchant=merchant).aggregate(
    total_credits=Sum('amount', filter=Q(entry_type='CREDIT')),
    total_debits=Sum('amount', filter=Q(entry_type='DEBIT'))
)
balance = (totals['total_credits'] or 0) - (totals['total_debits'] or 0)
```
**Why this model?**
By using an append-only ledger (`LedgerEntry` with `CREDIT` and `DEBIT`), we avoid updating a single mutable `balance` column, which is prone to race conditions and audit nightmares. The balance is dynamically computed using database-level aggregations (`SUM`), guaranteeing that the sum of credits minus debits perfectly aligns with the displayed balance. Amounts are strictly positive `BigIntegerField` (paise) to avoid floating-point inaccuracies.

## 2. The Lock
**Code:**
```python
locked_merchant = Merchant.objects.select_for_update().get(id=merchant.id)
```
**Explanation:**
This relies on the database primitive `SELECT ... FOR UPDATE` row-level lock. When a transaction executes this, the specific `Merchant` row is locked. If a concurrent transaction tries to fetch the same merchant with `select_for_update()`, it will block until the first transaction completes (commits or rolls back). This forces concurrent payout requests to evaluate the balance sequentially, entirely eliminating the check-then-deduct race condition.

## 3. The Idempotency
**How it knows:**
The system uses an `IdempotencyKey` model with a unique constraint on `(merchant_id, key)`. 
**In-flight requests:**
When a second request arrives, we try to insert the key. If an `IntegrityError` is thrown, the key exists. We then catch the error and execute `IdempotencyKey.objects.select_for_update().get(merchant=merchant, key=key)`. 
If the first request is still in flight, its database transaction hasn't committed yet. The `select_for_update` on the key will block the second request at the database level until the first request finishes processing and commits its transaction (saving the response). Once unblocked, the second request reads the completed response and returns it identically.

## 4. The State Machine
**Where is it blocked:**
In `backend/payouts/tasks.py`:
```python
with transaction.atomic():
    payout = Payout.objects.select_for_update().get(id=payout_id)
    # Check State Machine constraint
    if payout.status not in ['PENDING', 'PROCESSING']:
        return  # Blocks illegal transitions like FAILED -> COMPLETED
        
    payout.status = 'PROCESSING'
    payout.save()
```
Additionally, before resolving to `COMPLETED` or `FAILED`, we double-check:
```python
with transaction.atomic():
    payout = Payout.objects.select_for_update().get(id=payout_id)
    if payout.status != 'PROCESSING':
        return  # Only processing payouts can be resolved
```

## 5. The AI Audit
**Example of subtly wrong code:**
When asking an AI to implement the idempotency fallback, it initially suggested:
```python
ik, created = IdempotencyKey.objects.get_or_create(key=idempotency_key_val)
if not created:
    return Response(ik.response_body, status=ik.response_status)
```
**What I caught:**
If the first request is still in flight, `response_status` and `response_body` are `None`. The AI's code would immediately return an empty response (`200 OK` with null body) to the concurrent request, violating the requirement to return the exact identical response. 
**What I replaced it with:**
I replaced it with a transaction block utilizing `select_for_update()` to intentionally lock and wait for the first request to complete, followed by checking if the request expired (24h) and resetting it if necessary.
