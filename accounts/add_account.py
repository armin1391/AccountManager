"""Add a personal Bale account using the same bale-sdk login flow as the
working reference project.

Access tokens are stored only in the local, git-ignored config/accounts.json.
Never upload that file or share its contents.
"""
from __future__ import annotations

import asyncio
import getpass
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from bale import BaleClient
    from bale.auth import login
except ImportError:
    print("کتابخانه نصب نیست. اجرا کن: pip install -r requirements.txt")
    raise SystemExit(1)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "accounts.json"


def normalize_phone(value: str) -> int:
    """Convert a phone number to Bale's international integer format."""
    translation = str.maketrans(
        "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
        "01234567890123456789",
    )
    digits = re.sub(r"\\D", "", value.translate(translation))

    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "98" + digits[1:]

    if not digits or len(digits) < 10:
        raise ValueError("شماره تلفن معتبر نیست. شماره را با کد کشور وارد کن.")

    return int(digits)


def load_config() -> dict[str, Any]:
    """Read the local account registry."""
    if not CONFIG_FILE.exists():
        return {"accounts": []}

    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("فایل config/accounts.json قابل‌خواندن نیست.") from exc

    if not isinstance(data, dict) or not isinstance(data.get("accounts"), list):
        raise RuntimeError("ساختار فایل accounts.json معتبر نیست.")

    return data


def save_config(data: dict[str, Any]) -> None:
    """Write tokens locally with owner-only permissions."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)

    temp_file = CONFIG_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    temp_file.chmod(0o600)
    temp_file.replace(CONFIG_FILE)
    CONFIG_FILE.chmod(0o600)


def mask_phone(phone: int) -> str:
    digits = str(phone)
    return "****" + digits[-4:]


def next_account_id(accounts: list[dict[str, Any]]) -> str:
    used = {str(item.get("id", "")) for item in accounts}
    index = 1
    while f"account_{index:03d}" in used:
        index += 1
    return f"account_{index:03d}"


async def verify_token(token: str) -> str:
    """Verify the returned token using BaleClient and read the account title."""
    async with BaleClient(token) as client:
        me = await client.get_me()
        return getattr(me, "title", "") or "اکانت بله"


def add_account() -> None:
    print("\\n=== افزودن اکانت بله با bale-sdk ===")
    print("شماره و کد تأیید فقط در همین ترمینال وارد می‌شوند.")
    print("برای لغو، هر زمان Ctrl+C بزن.\\n")

    phone = normalize_phone(input("شماره تلفن با کد کشور: ").strip())

    config = load_config()
    account_id = next_account_id(config["accounts"])

    print("\\nدر حال ورود با روش رسمی login داخل bale-sdk...")
    try:
        # This is the same login flow used by the user's working reference app.
        result = login(
            phone,
            lambda: getpass.getpass("کد تأیید بله: "),
        )
    except Exception as exc:
        print(f"ورود ناموفق بود ({type(exc).__name__}).")
        print("اگر بله پیام قدیمی‌بودن نسخه یا عدم پشتیبانی نشان داد،")
        print("از نسخه به‌روز برنامه رسمی استفاده کن و ورود را پشت‌سرهم تکرار نکن.")
        return

    token = getattr(result, "access_token", None)
    if not isinstance(token, str) or not token.strip():
        print("ورود کامل نشد؛ SDK توکن معتبری برنگرداند.")
        return

    print("\\nدر حال بررسی Access Token...")
    try:
        verified_title = asyncio.run(verify_token(token))
    except Exception as exc:
        print(f"توکن دریافت شد، اما بررسی اتصال موفق نبود ({type(exc).__name__}).")
        print("برای جلوگیری از ثبت نشست نامعتبر، چیزی در کانفیگ ذخیره نشد.")
        return

    account_title = (
        getattr(result, "user_name", None)
        or verified_title
        or "اکانت بله"
    )

    config["accounts"].append({
        "id": account_id,
        "phone_masked": mask_phone(phone),
        "title": str(account_title),
        "access_token": token,
        "added_at": datetime.now(timezone.utc).isoformat(),
    })
    save_config(config)

    print("\\nاکانت با موفقیت اضافه شد.")
    print(f"شناسه: {account_id}")
    print(f"نام: {account_title}")
    print(f"شماره: {mask_phone(phone)}")
    print("Access Token در config/accounts.json ذخیره شد.")
    print("این فایل محلی است و در Git نادیده گرفته می‌شود.")


def main() -> None:
    try:
        add_account()
    except KeyboardInterrupt:
        print("\\nفرایند لغو شد.")
    except Exception as exc:
        # Never print token, OTP, password, or raw server response.
        print(f"افزودن اکانت ناموفق بود ({type(exc).__name__}).")
        sys.exit(1)


if __name__ == "__main__":
    main()
