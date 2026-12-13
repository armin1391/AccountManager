"""Main local entry point for AccountManager.

This CLI manages locally authorized Bale accounts. Session contents are never printed.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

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
    temp.write_text(
        json.dumps({"accounts": accounts}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp.chmod(0o600)
    temp.replace(CONFIG_FILE)
    CONFIG_FILE.chmod(0o600)


def show_accounts() -> None:
    accounts = load_accounts()
    print("\n--- اکانت‌های ثبت‌شده ---")
    if not accounts:
        print("هنوز اکانتی ثبت نشده است.")
        return

    for item in accounts:
        print(
            f"{item.get('id', 'بدون شناسه')} | "
            f"{item.get('title', 'اکانت بله')} | "
            f"{item.get('phone_masked', 'شماره نامشخص')}"
        )
    print(f"\nتعداد اکانت‌ها: {len(accounts)}")


def add_account() -> None:
    print("\nابزار ورود در حال اجراست...\n")
    result = subprocess.run(
        [sys.executable, str(ROOT / "accounts" / "add_account.py")],
        cwd=ROOT,
        check=False,
    )
    if result.returncode:
        print("\nفرایند افزودن اکانت با خطا یا لغو پایان یافت.")


def remove_account() -> None:
    accounts = load_accounts()
    if not accounts:
        print("\nاکانتی برای حذف وجود ندارد.")
        return

    show_accounts()
    account_id = input("\nشناسه اکانتی که باید حذف شود: ").strip()
    selected = next(
        (item for item in accounts if str(item.get("id")) == account_id),
        None,
    )
    if selected is None:
        print("شناسه پیدا نشد.")
        return

    confirm = input(f"اکانت {account_id} حذف شود؟ (y/N): ").strip().lower()
    if confirm != "y":
        print("حذف لغو شد.")
        return

    session_value = selected.get("session_file")
    if session_value:
        session_path = (ROOT / str(session_value)).resolve()
        try:
            session_path.relative_to(SESSIONS_DIR)
        except ValueError:
            print("مسیر فایل نشست معتبر نیست؛ برای امنیت، حذف انجام نشد.")
            return
        try:
            session_path.unlink(missing_ok=True)
        except OSError:
            print("فایل نشست حذف نشد؛ اکانت از فهرست هم حذف نشد.")
            return

    accounts = [
        item for item in accounts
        if str(item.get("id")) != account_id
    ]
    save_accounts(accounts)
    print("اکانت و فایل نشست محلی آن حذف شدند.")


def main() -> None:
    while True:
        print("\n" + "=" * 38)
        print("          AccountManager")
        print("=" * 38)
        print("1) افزودن اکانت بله")
        print("2) نمایش اکانت‌ها")
        print("3) حذف اکانت از فهرست")
        print("0) خروج")

        choice = input("\nانتخاب: ").strip()
        if choice == "1":
            add_account()
        elif choice == "2":
            show_accounts()
        elif choice == "3":
            remove_account()
        elif choice == "0":
            print("خروج از AccountManager.")
            break
        else:
            print("گزینه معتبر نیست.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nبرنامه متوقف شد.")
