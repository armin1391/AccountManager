"""Add a personal Bale account using bale-sdk only.

Access tokens are stored in the local, git-ignored config/accounts.json file.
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
    from bale import BaleClient, auth, pb
except ImportError:
    print("کتابخانه نصب نیست. اجرا کن: pip install -r requirements.txt")
    raise SystemExit(1)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "accounts.json"


def normalize_phone(value: str) -> int:
    """Convert a phone number to Bale's international integer format."""
    translation = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    digits = re.sub(r"\D", "", value.translate(translation))

    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        # Local Iranian mobile format.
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
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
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


def extract_token(data: bytes, cookies: list[str]) -> str:
    """Extract the JWT from a bale-sdk authentication response."""
    match = re.search(
        rb"(eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)",
        data,
    )
    if match:
        return match.group(1).decode("ascii")

    for cookie in cookies:
        found = re.match(r"\s*access_token=([^;]+)", cookie)
        if found:
            return found.group(1)

    raise RuntimeError("توکن ورود از پاسخ SDK دریافت نشد.")


def validate_two_factor(transaction_hash: str, password: str) -> str:
    """Complete 2FA through bale-sdk's own auth transport and protobufs.

    bale-sdk currently exposes ValidatePassword in its generated RPC schema,
    but does not yet provide a public helper for the pre-token login step.
    This uses the SDK's own private gRPC-Web helper; it may change in a future
    SDK release.
    """
    request = pb.ValidatePasswordRequest()
    request.transactionHash = transaction_hash
    request.password = password
    request.isJwt.value = True

    response_data, cookies = auth._post_grpc_web(
        "/bale.auth.v1.Auth/ValidatePassword",
        request.SerializeToString(),
    )
    return extract_token(response_data, cookies)


def looks_like_two_factor_error(error: Exception) -> bool:
    """Return True only for an explicit server password challenge.

    A missing access token alone is not proof that the account requires 2FA.
    """
    message = str(error).lower()
    markers = (
        "password_required",
        "password required",
        "two factor",
        "two-factor",
        "2fa",
    )
    return any(marker in message for marker in markers)


def explain_auth_error(error: Exception) -> None:
    """Print a safe, useful explanation without exposing server payloads."""
    message = str(error).lower()
    if any(term in message for term in (
        "old version", "outdated", "version is not supported",
        "نسخه", "پشتیبانی نمی‌شود", "پشتیبانی نمی شود",
    )):
        print("سرور بله این نسخه از کلاینت ورود را نمی‌پذیرد.")
        print("با این SDK نمی‌توانیم این محدودیت نسخه را با اطمینان برطرف کنیم.")
        print("از کلاینت رسمی و به‌روز بله استفاده کن و فعلاً درخواست کد را تکرار نکن.")
    else:
        print(f"درخواست احراز هویت ناموفق بود ({type(error).__name__}).")
        print("پاسخ خام سرور برای محافظت از اطلاعات حساب نمایش داده نمی‌شود.")


async def verify_token(token: str) -> str:
    """Verify the token by connecting with BaleClient and reading own profile."""
    async with BaleClient(token) as client:
        me = await client.get_me()
        return getattr(me, "title", "") or "اکانت بله"


def add_account() -> None:
    print("\n=== افزودن اکانت بله با bale-sdk ===")
    print("شماره، کد و رمز فقط در همین ترمینال وارد می‌شوند.")
    print("برای لغو، هر زمان Ctrl+C بزن.\n")

    phone_text = input("شماره تلفن با کد کشور: ").strip()
    phone = normalize_phone(phone_text)

    config = load_config()
    account_id = next_account_id(config["accounts"])

    print("\nدر حال درخواست کد تأیید از بله...")
    try:
        auth_session = auth.start_phone_auth(phone)
    except Exception as exc:
        explain_auth_error(exc)
        return

    if not getattr(auth_session, "transaction_hash", ""):
        print("سرور شناسه درخواست ورود را برنگرداند؛ کدی درخواست نشده است.")
        return

    sent_code_type = getattr(auth_session, "sent_code_type", None)
    print(f"پاسخ درخواست ورود دریافت شد؛ نوع ارسال اعلام‌شده: {sent_code_type}")
    if sent_code_type in (None, 0):
        print("ارسال پیامک از طرف سرور تأیید نشد؛ کد یا رمز وارد نکن.")
        return

    otp = getpass.getpass("کد تأیید: ").strip()
    if not otp:
        print("کد تأیید وارد نشد.")
        return

    try:
        result = auth.validate_code(auth_session.transaction_hash, otp)
        token = result.access_token
    except Exception as exc:
        if not looks_like_two_factor_error(exc):
            explain_auth_error(exc)
            return

        password = getpass.getpass("رمز دومرحله‌ای بله: ")
        if not password:
            print("رمز دومرحله‌ای وارد نشد.")
            return

        token = validate_two_factor(auth_session.transaction_hash, password)

    if not token:
        print("ورود کامل نشد؛ توکن دریافت نشد.")
        return

    print("\nدر حال بررسی اتصال اکانت...")
    try:
        account_title = asyncio.run(verify_token(token))
    except Exception as exc:
        print(f"توکن دریافت شد، اما بررسی اتصال موفق نبود ({type(exc).__name__}).")
        print("برای جلوگیری از ثبت نشست نامعتبر، چیزی در کانفیگ ذخیره نشد.")
        return

    config["accounts"].append({
        "id": account_id,
        "phone_masked": mask_phone(phone),
        "title": account_title,
        "access_token": token,
        "added_at": datetime.now(timezone.utc).isoformat(),
    })
    save_config(config)

    print("\nاکانت با موفقیت اضافه شد.")
    print(f"شناسه: {account_id}")
    print(f"نام: {account_title}")
    print(f"شماره: {mask_phone(phone)}")
    print("Access Token در config/accounts.json ذخیره شد.")
    print("این فایل محلی و در Git نادیده گرفته می‌شود.")


def main() -> None:
    try:
        add_account()
    except KeyboardInterrupt:
        print("\nفرایند لغو شد.")
    except Exception as exc:
        # Never print token, OTP, password, or raw server response.
        print(f"افزودن اکانت ناموفق بود ({type(exc).__name__}).")
        sys.exit(1)


if __name__ == "__main__":
    main()
