"""Add one personal Bale account using an interactive local login.

Credentials and session files are never written to this repository.
"""
from __future__ import annotations

import asyncio
import getpass
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from balelink import BaleClient
except ImportError:
    print("کتابخانه نصب نیست. ابتدا اجرا کن: pip install -r requirements.txt")
    raise SystemExit(1)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
REGISTRY_FILE = CONFIG_DIR / "accounts.json"

# Session files stay outside the Git repository.
SESSION_DIR = Path.home() / ".accountmanager" / "sessions"


def load_registry() -> dict[str, Any]:
    """Load local account metadata; this file contains no credentials."""
    if not REGISTRY_FILE.exists():
        return {"accounts": []}

    try:
        data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("فایل فهرست اکانت‌ها خراب یا غیرقابل‌خواندن است.") from exc

    if not isinstance(data, dict) or not isinstance(data.get("accounts"), list):
        raise RuntimeError("ساختار فایل فهرست اکانت‌ها معتبر نیست.")

    return data


def save_registry(data: dict[str, Any]) -> None:
    """Save non-secret account metadata with restrictive permissions."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)

    temporary_file = REGISTRY_FILE.with_suffix(".tmp")
    temporary_file.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_file.chmod(0o600)
    temporary_file.replace(REGISTRY_FILE)
    REGISTRY_FILE.chmod(0o600)


def next_account_name(accounts: list[dict[str, Any]]) -> str:
    """Return the next unused account_### session name."""
    used_names = {str(item.get("session", "")) for item in accounts}

    number = 1
    while True:
        name = f"account_{number:03d}"
        if name not in used_names and not (SESSION_DIR / f"{name}.bale").exists():
            return name
        number += 1


def mask_phone(phone: str) -> str:
    """Keep only the last four digits for the local account label."""
    digits = re.sub(r"\D", "", phone)
    return f"****{digits[-4:]}" if len(digits) >= 4 else "****"


async def add_account() -> None:
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_DIR.chmod(0o700)

    registry = load_registry()
    session_name = next_account_name(registry["accounts"])

    print("\n=== افزودن اکانت بله ===")
    print("اطلاعات ورود فقط در همین محیط محلی وارد می‌شوند.")
    phone = input("شماره تلفن: ").strip()

    if not phone:
        print("شماره تلفن وارد نشده است.")
        return

    client = BaleClient(
        session_name,
        directory=SESSION_DIR,
        min_send_interval=1.0,
    )

    try:
        print("\nدرخواست کد تأیید...")
        await client.login(
            phone,
            code=lambda: getpass.getpass("کد تأیید: "),
            password=lambda: getpass.getpass("رمز دومرحله‌ای (در صورت درخواست): "),
            attempts=3,
        )

        if not client.is_logged_in:
            raise RuntimeError("ورود تأیید نشد.")

        registry["accounts"].append({
            "id": session_name,
            "session": session_name,
            "phone_masked": mask_phone(phone),
            "added_at": datetime.now(timezone.utc).isoformat(),
        })
        save_registry(registry)

        print("\nورود موفق بود و اکانت به فهرست محلی اضافه شد.")
        print(f"شناسه اکانت: {session_name}")
        print(f"شماره: {mask_phone(phone)}")
        print("فایل نشست خارج از ریپازیتوری ذخیره شده است.")

    except KeyboardInterrupt:
        print("\nفرایند ورود لغو شد.")
    except Exception as exc:
        # Avoid printing exception details that may contain account data.
        print(f"ورود ناموفق بود ({type(exc).__name__}).")
        print("کد یا رمز را بررسی کن و بعداً دوباره تلاش کن.")


def main() -> None:
    try:
        asyncio.run(add_account())
    except KeyboardInterrupt:
        print("\nلغو شد.")
    except RuntimeError as exc:
        print(f"خطا: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
