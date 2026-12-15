"""نمونه تنظیمات؛ آن را به config.py تغییر نام دهید و مقادیر را وارد کنید.

فایل config.py در .gitignore است و نباید در GitHub بارگذاری شود.
توکن‌ها را در پیام یا مخزن عمومی منتشر نکنید.
"""

BOT_TOKEN = "توکن_ربات_دریافتی_از_BotFather"
PAYMENT_TOKEN = "توکن_پرداخت_دریافتی_از_BotFather"

API_BASE = "https://tapi.bale.ai"
BOT_TITLE = "حمایت مالی"

# مبالغ به تومان هستند؛ هنگام ساخت فاکتور به ریال تبدیل می‌شوند.
AMOUNTS_TOMAN = (10000, 20000, 50000, 100000)

REQUEST_TIMEOUT = 35
POLL_TIMEOUT = 25
