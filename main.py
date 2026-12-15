"""ربات حمایت مالی بله با فاکتور پرداخت بله."""
import logging
import time
import requests

from config import (
    API_BASE, BOT_TOKEN, PAYMENT_TOKEN, AMOUNTS_TOMAN,
    REQUEST_TIMEOUT, POLL_TIMEOUT, BOT_TITLE,
)
from payment import (
    create_pending_transaction, validate_precheckout,
    mark_paid,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("BaleDonationBot")
API_URL = f"{API_BASE.rstrip('/')}/bot{BOT_TOKEN}"


class BaleBot:
    def __init__(self):
        self.offset = 0
        self.session = requests.Session()

    def api(self, method: str, payload=None):
        response = self.session.post(
            f"{API_URL}/{method}",
            json=payload or {},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok", False):
            raise RuntimeError(f"Bale API error in {method}: {data}")
        return data.get("result")

    def send_message(self, chat_id, text, reply_markup=None):
        payload = {"chat_id": chat_id, "text": text}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.api("sendMessage", payload)

    def answer_callback(self, callback_id, text=""):
        if not callback_id:
            return
        try:
            self.api("answerCallbackQuery", {
                "callback_query_id": callback_id,
                "text": text,
                "show_alert": False,
            })
        except Exception:
            log.exception("Could not answer callback query")

    @staticmethod
    def home_keyboard():
        return {"inline_keyboard": [[
            {"text": "💙 حمایت می‌کنم", "callback_data": "donate"}
        ]]}

    @staticmethod
    def amount_keyboard():
        return {
            "inline_keyboard": [
                [{
                    "text": f"{amount:,} تومان",
                    "callback_data": f"amount:{amount}",
                }]
                for amount in AMOUNTS_TOMAN
            ]
        }

    def send_donation_invoice(self, chat_id, user_id, amount_toman):
        # BotFather/Bale payment API expects IRR; 1 toman = 10 rials.
        amount_rial = amount_toman * 10
        payload_id = create_pending_transaction(
            user_id=user_id,
            chat_id=chat_id,
            amount_toman=amount_toman,
            amount_rial=amount_rial,
        )
        try:
            self.api("sendInvoice", {
                "chat_id": chat_id,
                "title": BOT_TITLE,
                "description": f"حمایت مالی به مبلغ {amount_toman:,} تومان",
                "payload": payload_id,
                "provider_token": PAYMENT_TOKEN,
                "currency": "IRR",
                "prices": [{
                    "label": "حمایت مالی",
                    "amount": amount_rial,
                }],
                "start_parameter": "donate",
            })
        except Exception:
            # A network timeout can happen after Bale has accepted the invoice.
            # Keep the pending record so a real successful payment can still match.
            raise

    def handle_message(self, message):
        chat_id = (message.get("chat") or {}).get("id")
        if not chat_id:
            return

        successful_payment = message.get("successful_payment")
        if successful_payment:
            payload_id = successful_payment.get("invoice_payload", "")
            paid = mark_paid(payload_id, successful_payment, chat_id)
            if paid:
                amount_rial = successful_payment.get("total_amount", 0)
                amount_toman = amount_rial // 10
                self.send_message(
                    chat_id,
                    "✅ پرداخت شما با موفقیت تأیید شد.\n\n"
                    f"💙 مبلغ حمایت: {amount_toman:,} تومان\n"
                    "از حمایت شما سپاسگزاریم.",
                    self.home_keyboard(),
                )
            else:
                self.send_message(
                    chat_id,
                    "⚠️ پیام پرداخت دریافت شد، اما تطبیق تراکنش انجام نشد. "
                    "لطفاً با پشتیبانی تماس بگیرید.",
                )
            return

        text = (message.get("text") or "").strip()
        if text.startswith("/start"):
            self.send_message(
                chat_id,
                "سلام 💙\nاز اینکه قصد حمایت داری ممنونیم.\n"
                "برای ادامه دکمه زیر را بزن:",
                self.home_keyboard(),
            )
        else:
            self.send_message(
                chat_id,
                "برای شروع دستور /start را بفرست.",
                self.home_keyboard(),
            )

    def handle_callback(self, callback):
        callback_id = callback.get("id")
        data = callback.get("data", "")
        message = callback.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        user_id = (callback.get("from") or {}).get("id")

        if not chat_id or not user_id:
            self.answer_callback(callback_id, "اطلاعات کاربر دریافت نشد.")
            return

        if data == "donate":
            self.answer_callback(callback_id)
            self.send_message(
                chat_id, "مبلغ حمایت را انتخاب کن 💙", self.amount_keyboard()
            )
            return

        if data.startswith("amount:"):
            try:
                amount = int(data.split(":", 1)[1])
                if amount not in AMOUNTS_TOMAN:
                    raise ValueError("Invalid amount")
                self.answer_callback(callback_id, "در حال ساخت فاکتور پرداخت...")
                self.send_donation_invoice(chat_id, user_id, amount)
            except ValueError:
                self.answer_callback(callback_id, "مبلغ انتخاب‌شده معتبر نیست.")
            except Exception:
                log.exception("Could not create/send payment invoice")
                self.send_message(
                    chat_id,
                    "❌ ساخت فاکتور پرداخت انجام نشد. "
                    "لطفاً بعداً دوباره تلاش کن یا با پشتیبانی تماس بگیر.",
                    self.home_keyboard(),
                )
            return

        self.answer_callback(callback_id, "درخواست ناشناخته است.")

    def handle_pre_checkout(self, query):
        query_id = query.get("id")
        payload_id = query.get("invoice_payload", "")
        currency = query.get("currency", "")
        total_amount = query.get("total_amount", 0)
        user_id = (query.get("from") or {}).get("id")

        valid = validate_precheckout(
            payload_id, currency, total_amount, user_id
        )
        answer = {
            "pre_checkout_query_id": query_id,
            "ok": bool(valid),
        }
        if not valid:
            answer["error_message"] = (
                "اطلاعات فاکتور معتبر نیست. لطفاً دوباره فاکتور دریافت کنید."
            )
        self.api("answerPreCheckoutQuery", answer)

    def handle_update(self, update):
        if update.get("message"):
            self.handle_message(update["message"])
        elif update.get("callback_query"):
            self.handle_callback(update["callback_query"])
        elif update.get("pre_checkout_query"):
            self.handle_pre_checkout(update["pre_checkout_query"])

    def run(self):
        log.info("Bale donation bot started.")
        while True:
            try:
                updates = self.api("getUpdates", {
                    "offset": self.offset,
                    "timeout": POLL_TIMEOUT,
                    "allowed_updates": [
                        "message", "callback_query", "pre_checkout_query"
                    ],
                }) or []
                for update in updates:
                    self.offset = max(self.offset, update["update_id"] + 1)
                    try:
                        self.handle_update(update)
                    except Exception:
                        log.exception("Update handling failed")
            except requests.RequestException:
                log.exception("Network error; retrying in 5 seconds")
                time.sleep(5)
            except Exception:
                log.exception("Unexpected error; retrying in 5 seconds")
                time.sleep(5)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN را در config.py وارد کنید.")
    if not PAYMENT_TOKEN:
        raise RuntimeError("PAYMENT_TOKEN را در config.py وارد کنید.")
    BaleBot().run()


if __name__ == "__main__":
    main()
