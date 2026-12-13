"""Add an authorized personal Bale account using aiobale-py.

The account session is stored locally in config/sessions/*.bale.
Never upload or share session files.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from aiobale import Client
except ImportError:
    print("کتابخانه نصب نیست. اجرا کن: pip install -r requirements.txt")
    raise SystemExit(1)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "accounts.json"
SESSIONS_DIR = CONFIG_DIR / "sessions"


def normalize_phone(value: str) -> str:
    """Convert Persian/Arabic digits and normalize an Iranian phone number."""
    translation = str.maketrans(
        "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
        "01234567890123456789",
    )
    digits = re.sub(r"\D", "", value.translate(translation))

    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "98" + digits[1:]

    if len(digits) < 10:
        raise ValueError("شماره تلفن معتبر نیست.")

    return digits


def load_config() -> dict[str, Any]:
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
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)
    SESSIONS_DIR.chmod(0o700)

    temp_file = CONFIG_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_file.chmod(0o600)
    temp_file.replace(CONFIG_FILE)
    CONFIG_FILE.chmod(0o600)


def mask_phone(phone: str) -> str:
    return "****" + phone[-4:]


def next_account_id(accounts: list[dict[str, Any]]) -> str:
    used = {str(item.get("id", "")) for item in accounts}
    index = 1
    while f"account_{index:03d}" in used:
        index += 1
    return f"account_{index:03d}"


async def authenticate(phone: str, session_path: Path) -> dict[str, Any]:
    """Login, verify a live connection, then close it while keeping the session."""
    client = Client(
        session_file=str(session_path),
        phone_number=phone,
    )

    try:
        # aiobale performs OTP and optional two-step password prompts in the terminal.
        # Background mode returns after the connection handshake succeeds.
        await asyncio.wait_for(
            client.start(run_in_background=True, signal_handling=False),
            timeout=180,
        )

        me = client.me
        if not client.token or me is None:
            raise RuntimeError("ورود کامل نشد یا اطلاعات حساب دریافت نشد.")

        return {
            "title": str(getattr(me, "name", None) or "اکانت بله"),
            "user_id": str(getattr(me, "id", "") or ""),
        }
    finally:
        await client.stop()


def add_account() -> None:
    print("\n=== افزودن اکانت بله با aiobale ===")
    print("شماره، کد تأیید و در صورت نیاز رمز دومرحله‌ای را فقط در ترمینال وارد کن.")
    print("برای لغو، Ctrl+C بزن.\n")

    phone = normalize_phone(input("شماره تلفن: ").strip())
    config = load_config()
    account_id = next_account_id(config["accounts"])

    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    SESSIONS_DIR.chmod(0o700)
    session_path = SESSIONS_DIR / f"{account_id}.bale"

    print("\nدر حال شروع ورود و بررسی اتصال...")
    try:
        account = asyncio.run(authenticate(phone, session_path))
    except asyncio.TimeoutError:
        print("زمان ورود یا اتصال تمام شد؛ نشست ثبت نشد.")
        session_path.unlink(missing_ok=True)
        return
    except Exception as exc:
        print(f"ورود یا بررسی اتصال ناموفق بود ({type(exc).__name__}).")
        print("اگر بله محدودیت نسخه یا درخواست ورود را رد کرد، از برنامه رسمی به‌روز استفاده کن.")
        session_path.unlink(missing_ok=True)
        return

    if not session_path.is_file() or session_path.stat().st_size == 0:
        print("فایل نشست ساخته نشد؛ اکانت به فهرست اضافه نشد.")
        return

    session_path.chmod(0o600)
    relative_session = session_path.relative_to(PROJECT_ROOT).as_posix()

    config["accounts"].append({
        "id": account_id,
        "phone_masked": mask_phone(phone),
        "title": account["title"],
        "user_id": account["user_id"],
        "session_file": relative_session,
        "added_at": datetime.now(timezone.utc).isoformat(),
    })
    save_config(config)

    print("\nورود و بررسی اتصال موفق بود.")
    print(f"شناسه: {account_id}")
    print(f"نام: {account['title']}")
    print(f"شماره: {mask_phone(phone)}")
    print(f"نشست محلی ذخیره شد: {relative_session}")
    print("فایل نشست مثل رمز عبور محرمانه است؛ آن را ارسال یا در GitHub بارگذاری نکن.")


def main() -> None:
    try:
        add_account()
    except KeyboardInterrupt:
        print("\nفرایند لغو شد.")
    except Exception as exc:
        print(f"افزودن اکانت ناموفق بود ({type(exc).__name__}).")
        sys.exit(1)


if __name__ == "__main__":
    main()
