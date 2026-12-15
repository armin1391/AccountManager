"""ساخت تراکنش نمایشی؛ هیچ پولی جابه‌جا نمی‌شود."""
from datetime import datetime, timezone
from uuid import uuid4

def create_test_transaction(user_id: int, amount: int) -> dict:
    if amount <= 0:
        raise ValueError("مبلغ باید بیشتر از صفر باشد.")
    return {
        "transaction_id": f"TEST-{uuid4().hex[:12].upper()}",
        "user_id": user_id,
        "amount": amount,
        "currency": "تومان",
        "status": "TEST_ONLY",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "message": "تراکنش آزمایشی ساخته شد؛ پرداخت واقعی انجام نشده است.",
    }
