"""ربات آزمایشی حمایت مالی در بله."""
import logging
import time
import requests
from config import API_BASE, BOT_TOKEN, POLL_TIMEOUT, REQUEST_TIMEOUT
from payment import create_test_transaction

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("DonationBot")
API_URL = f"{API_BASE}/bot{BOT_TOKEN}"
AMOUNTS = (10000, 20000, 50000, 100000)

class BaleBot:
    def __init__(self):
        self.offset = 0
        self.session = requests.Session()

    def api(self, method: str, payload=None):
        response = self.session.post(
            f"{API_URL}/{method}", json=payload or {}, timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok", False):
            raise RuntimeError(f"Bale API error: {data}")
        return data.get("result")

    def send_message(self, chat_id, text, reply_markup=None):
        payload = {"chat_id": chat_id, "text": text}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.api("sendMessage", payload)

    def answer_callback(self, callback_id, text=""):
        try:
            self.api("answerCallbackQuery", {
                "callback_query_id": callback_id, "text": text, "show_alert": False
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
        return {"inline_keyboard": [[{
            "text": f"{amount:,} تومان", "callback_data": f"amount:{amount}"
        }] for amount in AMOUNTS]}

    def handle_message(self, message):
        chat_id = (message.get("chat") or {}).get("id")
        text = (message.get("text") or "").strip()
        if not chat_id:
            return
        if text.startswith("/start"):
            self.send_message(
                chat_id,
                "سلام 💙\nاز اینکه قصد حمایت داری ممنونیم.\nبرای ادامه دکمه زیر را بزن:",
                self.home_keyboard(),
            )
        else:
            self.send_message(chat_id, "برای شروع دستور /start را بفرست.", self.home_keyboard())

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
            self.send_message(chat_id, "مبلغ حمایت را انتخاب کن 💙", self.amount_keyboard())
            return

        if data.startswith("amount:"):
            try:
                amount = int(data.split(":", 1)[1])
                if amount not in AMOUNTS:
                    raise ValueError("مبلغ نامعتبر")
                transaction = create_test_transaction(user_id, amount)
            except (ValueError, TypeError):
                self.answer_callback(callback_id, "مبلغ نامعتبر است.")
                return

            self.answer_callback(callback_id, "تراکنش آزمایشی ساخته شد.")
            self.send_message(
                chat_id,
                "🧾 تراکنش آزمایشی ساخته شد\n\n"
                f"🔹 شناسه: {transaction['transaction_id']}\n"
                f"💰 مبلغ: {amount:,} تومان\n"
                "🧪 وضعیت: آزمایشی\n\n"
                "این نسخه به درگاه پرداخت وصل نیست و هیچ پرداختی انجام نشده است.",
                self.home_keyboard(),
            )
            return
        self.answer_callback(callback_id, "درخواست ناشناخته است.")

    def handle_update(self, update):
        if update.get("message"):
            self.handle_message(update["message"])
        elif update.get("callback_query"):
            self.handle_callback(update["callback_query"])

    def run(self):
        log.info("Donation test bot is running.")
        while True:
            try:
                updates = self.api("getUpdates", {
                    "offset": self.offset, "timeout": POLL_TIMEOUT,
                    "allowed_updates": ["message", "callback_query"],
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
    BaleBot().run()

if __name__ == "__main__":
    main()
