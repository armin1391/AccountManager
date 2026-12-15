"""ذخیره و تطبیق تراکنش‌های فاکتور پرداخت بله."""
import sqlite3
import uuid
from pathlib import Path

DB_PATH = Path(__file__).with_name("payments.db")


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                payload TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                amount_toman INTEGER NOT NULL,
                amount_rial INTEGER NOT NULL,
                currency TEXT NOT NULL DEFAULT 'IRR',
                status TEXT NOT NULL DEFAULT 'PENDING',
                provider_charge_id TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                paid_at TEXT
            )
        """)
        db.commit()


def create_pending_transaction(user_id, chat_id, amount_toman, amount_rial):
    if amount_toman <= 0 or amount_rial != amount_toman * 10:
        raise ValueError("Invalid payment amount")
    payload = "donate_" + uuid.uuid4().hex
    with connect() as db:
        db.execute("""
            INSERT INTO payments
            (payload, user_id, chat_id, amount_toman, amount_rial, currency)
            VALUES (?, ?, ?, ?, ?, 'IRR')
        """, (payload, user_id, chat_id, amount_toman, amount_rial))
        db.commit()
    return payload


def validate_precheckout(payload, currency, total_amount, user_id):
    if not payload or currency != "IRR":
        return False
    with connect() as db:
        row = db.execute(
            "SELECT amount_rial, status, user_id FROM payments WHERE payload = ?",
            (payload,),
        ).fetchone()
    return bool(
        row
        and row["status"] == "PENDING"
        and row["amount_rial"] == total_amount
        and row["user_id"] == user_id
    )


def mark_paid(payload, successful_payment, chat_id):
    if not payload:
        return False
    if successful_payment.get("currency") != "IRR":
        return False

    total_amount = successful_payment.get("total_amount")
    provider_charge_id = successful_payment.get("provider_payment_charge_id", "")
    if not isinstance(total_amount, int) or total_amount <= 0:
        return False

    with connect() as db:
        row = db.execute(
            "SELECT amount_rial, status, chat_id FROM payments WHERE payload = ?",
            (payload,),
        ).fetchone()
        if not row or row["status"] != "PENDING":
            return False
        if row["amount_rial"] != total_amount or row["chat_id"] != chat_id:
            return False
        db.execute("""
            UPDATE payments
            SET status = 'PAID',
                provider_charge_id = ?,
                paid_at = CURRENT_TIMESTAMP
            WHERE payload = ? AND status = 'PENDING'
        """, (provider_charge_id, payload))
        db.commit()
        return db.total_changes == 1


def mark_failed(payload):
    with connect() as db:
        db.execute("""
            UPDATE payments SET status = 'FAILED'
            WHERE payload = ? AND status = 'PENDING'
        """, (payload,))
        db.commit()


init_db()
