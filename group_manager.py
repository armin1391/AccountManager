"""Safe manual group-assignment tracker for AccountManager.

This module does not call Bale group-join APIs. It selects eligible saved
accounts, enforces a five-account cap per group, and records only joins the
operator confirms were completed manually.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
STATE_FILE = CONFIG_DIR / "group_manager.json"
MAX_ACCOUNTS_PER_GROUP = 5
JOIN_COMMAND = re.compile(r"^/join\s+(@[A-Za-z0-9_]{3,}|-?\d+)\s+([1-5])$", re.IGNORECASE)


def _group_key(value: str) -> str:
    value = value.strip()
    return value.lower() if value.startswith("@") else value


def _load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"groups": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("فایل config/group_manager.json خراب یا غیرقابل‌خواندن است.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("groups"), dict):
        raise RuntimeError("ساختار فایل سابقه گروه‌ها معتبر نیست.")
    return data


def _save_state(data: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(STATE_FILE)
    STATE_FILE.chmod(0o600)


def parse_join_command(command: str) -> tuple[str, int]:
    match = JOIN_COMMAND.fullmatch(command.strip())
    if not match:
        raise ValueError("قالب دستور نادرست است. نمونه: /join @group 2")
    return _group_key(match.group(1)), int(match.group(2))


def handle_join_command(command: str, accounts: list[dict[str, Any]]) -> None:
    """Prepare a manual assignment and record only operator-confirmed joins."""
    try:
        group, requested = parse_join_command(command)
        state = _load_state()
    except (ValueError, RuntimeError) as exc:
        print(f"خطا: {exc}")
        return

    group_data = state["groups"].setdefault(group, {"joined_account_ids": []})
    joined_ids = {str(value) for value in group_data.get("joined_account_ids", [])}
    if len(joined_ids) >= MAX_ACCOUNTS_PER_GROUP:
        print(f"ظرفیت این گروه تکمیل است ({MAX_ACCOUNTS_PER_GROUP}/{MAX_ACCOUNTS_PER_GROUP}).")
        return

    remaining_capacity = MAX_ACCOUNTS_PER_GROUP - len(joined_ids)
    if requested > remaining_capacity:
        print(f"برای این گروه فقط {remaining_capacity} ظرفیت باقی مانده؛ سقف هر گروه ۵ اکانت است.")
        return

    candidates = [
        item for item in accounts
        if str(item.get("id", "")) and str(item.get("id")) not in joined_ids
    ]
    if len(candidates) < requested:
        print(f"اکانت واجد شرایط کافی نیست؛ موجود: {len(candidates)}، درخواست: {requested}.")
        return

    selected = candidates[:requested]
    print(f"\nگروه مقصد: {group}")
    print(f"اکانت‌های انتخاب‌شده ({len(selected)}):")
    for item in selected:
        print(
            f"  - {item.get('id')} | {item.get('title', 'اکانت بله')} "
            f"| {item.get('phone_masked', 'شماره نامشخص')}"
        )

    print("\nاین فهرست فقط برای انجام دستی است؛ برنامه عضویت را اجرا نمی‌کند.")
    answer = input("بعد از اینکه عضویت را دستی انجام دادی، شناسه اکانت‌های موفق را وارد کن (با کاما)؛ برای لغو Enter: ").strip()
    if not answer:
        print("ثبت سابقه لغو شد؛ هیچ اکانتی مصرف‌شده علامت نخورد.")
        return

    selected_by_id = {str(item["id"]): item for item in selected}
    confirmed = list(dict.fromkeys(part.strip() for part in answer.split(",") if part.strip()))
    invalid = [account_id for account_id in confirmed if account_id not in selected_by_id]
    if invalid:
        print("شناسه نامعتبر است؛ هیچ تغییری ذخیره نشد.")
        return
    if len(joined_ids) + len(confirmed) > MAX_ACCOUNTS_PER_GROUP:
        print("ثبت انجام نشد؛ سقف ۵ اکانت برای این گروه رعایت نمی‌شود.")
        return

    group_data["joined_account_ids"] = list(joined_ids.union(confirmed))
    _save_state(state)
    print(f"سابقه {len(confirmed)} عضویت تأییدشده برای این گروه ذخیره شد.")
    print(f"ظرفیت استفاده‌شده: {len(group_data['joined_account_ids'])}/{MAX_ACCOUNTS_PER_GROUP}")


def show_group_history() -> None:
    try:
        state = _load_state()
    except RuntimeError as exc:
        print(f"خطا: {exc}")
        return
    groups = state.get("groups", {})
    if not groups:
        print("هنوز سابقه‌ای برای گروه‌ها ثبت نشده است.")
        return
    print("\n--- سابقه گروه‌ها ---")
    for group, data in groups.items():
        ids = data.get("joined_account_ids", [])
        print(f"{group}: {len(ids)}/{MAX_ACCOUNTS_PER_GROUP} | {', '.join(map(str, ids)) or 'بدون اکانت'}")
