"""تنظیمات ربات؛ مقادیر محرمانه از فایل .env خوانده می‌شوند."""
import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BALE_BOT_TOKEN", "").strip()
PAYMENT_MODE = os.getenv("PAYMENT_MODE", "test").strip().lower()
API_BASE = "https://tapi.bale.ai"
REQUEST_TIMEOUT = 35
POLL_TIMEOUT = 25

if PAYMENT_MODE != "test":
    raise RuntimeError("این نسخه فقط با PAYMENT_MODE=test اجرا می‌شود.")
if not BOT_TOKEN:
    raise RuntimeError("توکن ربات را در فایل .env وارد کنید.")
