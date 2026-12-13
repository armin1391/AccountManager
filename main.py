"""Main entry point for AccountManager. Credentials are loaded locally."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from group_manager import handle_join_command, show_group_history

try:
    from aiobale import Client
except ImportError:
    Client = None

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "accounts.json"
SESSIONS_DIR = (CONFIG_DIR / "sessions").resolve()


def load_accounts() -> list[dict[str, Any]]:
    if not CONFIG_FILE.exists():
        return []
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("\nخطا: فایل config/accounts.json خراب یا غیرقابل‌خواندن است.")
        return []
    accounts = data.get("accounts", []) if isinstance(data, dict) else []
    return accounts if isinstance(accounts, list) else []


def save_accounts(accounts: list[dict[str, Any]]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)
    temp = CONFIG_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps({"accounts": accounts}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(CONFIG_FILE)
    CONFIG_FILE.chmod(0o600)


def safe_session_path(item: dict[str, Any]) -> Path | None:
    value = item.get("session_file")
    if not value:
        return None
    path = (ROOT / str(value)).resolve()
    try:
        path.relative_to(SESSIONS_DIR)
    except ValueError:
        return None
    return path


def migrate_legacy_tokens(accounts: list[dict[str, Any]]) -> bool:
    """Extract tokens from existing session files created before token config."""
    if Client is None:
        return False
    changed = False
    for item in accounts:
        if item.get("access_token"):
            continue
        path = safe_session_path(item)
        if not path or not path.is_file():
            continue
        try:
            legacy_client = Client(session_file=str(path))
            if legacy_client.token:
                item["access_token"] = legacy_client.token
                changed = True
        except Exception:
            continue
    if changed:
        save_accounts(accounts)
    return changed


def restore_clients(accounts: list[dict[str, Any]]) -> list[tuple[dict[str, Any], Any]]:
    """Load one isolated client per account without interactive login."""
    if Client is None:
        print("کتابخانه aiobale نصب نیست؛ ابتدا requirements.txt را نصب کن.")
        return []
    restored = []
    for item in accounts:
        token = item.get("access_token")
        path = safe_session_path(item)
        if not token or not path or not path.is_file():
            print(f"اکانت {item.get('id', '?')}: توکن یا فایل نشست موجود نیست.")
            continue
        try:
            client = Client(session_file=str(path), token=str(token))
            if client.token:
                restored.append((item, client))
        except Exception as exc:
            print(f"اکانت {item.get('id', '?')}: بارگذاری ناموفق ({type(exc).__name__}).")
    return restored


def show_accounts(accounts: list[dict[str, Any]]) -> None:
    print("\n--- اکانت‌های ثبت‌شده ---")
    if not accounts:
        print("هنوز اکانتی ثبت نشده است.")
        return
    for item in accounts:
        ready = "آماده" if item.get("access_token") else "نیازمند ورود"
        print(f"{item.get('id', 'بدون شناسه')} | {item.get('title', 'اکانت بله')} | {item.get('phone_masked', 'شماره نامشخص')} | {ready}")
    print(f"\nتعداد اکانت‌ها: {len(accounts)}")


def add_account() -> None:
    print("\nابزار ورود در حال اجراست...\n")
    try:
        result = subprocess.run([sys.executable, str(ROOT / "accounts" / "add_account.py")], cwd=ROOT, check=False)
        if result.returncode:
            print("\nفرایند افزودن اکانت با خطا یا لغو پایان یافت.")
    except KeyboardInterrupt:
        print("\nفرایند افزودن اکانت لغو شد.")


def remove_account(accounts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not accounts:
        print("\nاکانتی برای حذف وجود ندارد.")
        return accounts
    show_accounts(accounts)
    account_id = input("\nشناسه اکانتی که باید حذف شود: ").strip()
    selected = next((item for item in accounts if str(item.get("id")) == account_id), None)
    if selected is None:
        print("شناسه پیدا نشد.")
        return accounts
    if input(f"اکانت {account_id} حذف شود؟ (y/N): ").strip().lower() != "y":
        print("حذف لغو شد.")
        return accounts

    path = safe_session_path(selected)
    if selected.get("session_file") and path is None:
        print("مسیر فایل نشست معتبر نیست؛ برای امنیت، حذف انجام نشد.")
        return accounts
    if path:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            print("فایل نشست حذف نشد؛ اکانت از فهرست هم حذف نشد.")
            return accounts
    remaining = [item for item in accounts if str(item.get("id")) != account_id]
    save_accounts(remaining)
    print("اکانت، توکن محلی و فایل نشست آن از این دستگاه حذف شدند.")
    return remaining


async def main_async() -> None:
    accounts = load_accounts()
    migrate_legacy_tokens(accounts)
    clients = restore_clients(accounts)
    print(f"\nتعداد اکانت‌های دارای توکن و نشست قابل‌خواندن: {len(clients)}")
    print("توکن‌ها از کانفیگ محلی خوانده شدند؛ برای راه‌اندازی مجدد کد ورود لازم نیست.")
    try:
        while True:
            print("\n" + "=" * 38)
            print("          AccountManager")
            print("=" * 38)
            print("1) افزودن اکانت بله")
            print("2) نمایش اکانت‌ها")
            print("3) حذف اکانت از فهرست")
            print("4) مدیریت دستی گروه‌ها (/join)")
            print("5) نمایش سابقه گروه‌ها")
            print("0) خروج")
            choice = (await asyncio.to_thread(input, "\nانتخاب: ")).strip()
            if choice == "1":
                await asyncio.to_thread(add_account)
                accounts = load_accounts()
                migrate_legacy_tokens(accounts)
                clients = restore_clients(accounts)
                print(f"اکانت‌های بارگذاری‌شده: {len(clients)}")
            elif choice == "2":
                show_accounts(accounts)
            elif choice == "3":
                accounts = await asyncio.to_thread(remove_account, accounts)
                clients = restore_clients(accounts)
            elif choice == "4":
                command = (await asyncio.to_thread(input, "دستور را وارد کن (مثال /join @group 2): ")).strip()
                await asyncio.to_thread(handle_join_command, command, accounts)
            elif choice == "5":
                await asyncio.to_thread(show_group_history)
            elif choice == "0":
                print("خروج از AccountManager.")
                break
            else:
                print("گزینه معتبر نیست.")
    finally:
        for _, client in clients:
            try:
                await client.stop()
            except Exception:
                pass


def main() -> None:
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nبرنامه متوقف شد.")


if __name__ == "__main__":
    main()
