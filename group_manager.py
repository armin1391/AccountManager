"""Manual group assignment tracker. Does not call Bale group-join APIs."""
from __future__ import annotations
import json, re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
STATE_FILE = CONFIG_DIR / "group_manager.json"
MAX_ACCOUNTS_PER_GROUP = 5
JOIN_RE = re.compile(r"^/join\s+(@[A-Za-z0-9_]{3,}|-?\d+)\s+([1-5])$", re.I)
CONFIRM_RE = re.compile(r"^/joinconfirm\s+(@[A-Za-z0-9_]{3,}|-?\d+)\s+(account_\d{3,})$", re.I)
CANCEL_RE = re.compile(r"^/joincancel\s+(@[A-Za-z0-9_]{3,}|-?\d+)\s+(account_\d{3,})$", re.I)
STATUS_RE = re.compile(r"^/joinstatus\s+(@[A-Za-z0-9_]{3,}|-?\d+)$", re.I)

def _key(value: str) -> str:
    value = value.strip()
    return value.lower() if value.startswith("@") else value

def _load() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"groups": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("فایل سابقه گروه‌ها خراب یا غیرقابل‌خواندن است.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("groups"), dict):
        raise RuntimeError("ساختار فایل سابقه گروه‌ها معتبر نیست.")
    return data

def _save(data: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(STATE_FILE)
    STATE_FILE.chmod(0o600)

def _group(data: dict[str, Any], group: str) -> dict[str, Any]:
    info = data["groups"].setdefault(group, {})
    info.setdefault("joined_account_ids", [])
    info.setdefault("pending_account_ids", [])
    return info

def process_chat_command(command: str, accounts: list[dict[str, Any]]) -> str | None:
    command = command.strip()
    try:
        data = _load()
    except RuntimeError as exc:
        return f"خطا: {exc}"

    match = JOIN_RE.fullmatch(command)
    if match:
        group, requested = _key(match.group(1)), int(match.group(2))
        info = _group(data, group)
        joined = list(dict.fromkeys(map(str, info["joined_account_ids"])))
        pending = list(dict.fromkeys(map(str, info["pending_account_ids"])))
        used = set(joined) | set(pending)
        capacity = MAX_ACCOUNTS_PER_GROUP - len(used)
        if capacity <= 0:
            return f"ظرفیت گروه {group} تکمیل است (۵/۵)."
        count = min(requested, capacity)
        candidates = [
            a for a in accounts
            if a.get("id") and a.get("access_token") and a.get("session_file")
            and isinstance(a.get("group_consent"), dict)
            and a["group_consent"].get("status") == "approved"
            and a["group_consent"].get("scope") == "manual_group_management"
            and str(a["id"]) not in used
        ]
        if not candidates:
            return "اکانت واجد شرایطی باقی نمانده است."
        selected = candidates[:count]
        selected_ids = [str(a["id"]) for a in selected]
        info["pending_account_ids"] = pending + selected_ids
        _save(data)
        lines = [f"گروه مقصد: {group}"]
        if count < requested:
            lines.append(f"ظرفیت باقی‌مانده کمتر بود؛ فقط {count} اکانت رزرو شد.")
        lines.append(f"اکانت‌های انتخاب‌شده ({count}):")
        for a in selected:
            lines.append(f"• {a.get('id')} | {a.get('title', 'اکانت بله')} | {a.get('phone_masked', 'شماره نامشخص')}")
        lines.extend([
            "",
            "این فقط انتخاب و رزرو است؛ عضویت خودکار انجام نمی‌شود.",
            "پس از اقدام دستی برای هر اکانت موفق:",
            f"/joinconfirm {group} account_001",
            "برای آزاد کردن رزرو:",
            f"/joincancel {group} account_001",
            f"وضعیت: /joinstatus {group}",
        ])
        return "\n".join(lines)

    match = CONFIRM_RE.fullmatch(command)
    if match:
        group, account_id = _key(match.group(1)), match.group(2)
        info = _group(data, group)
        pending = list(map(str, info["pending_account_ids"]))
        if account_id not in pending:
            return "این اکانت برای این گروه رزرو نشده است."
        pending.remove(account_id)
        joined = list(map(str, info["joined_account_ids"]))
        if account_id not in joined:
            joined.append(account_id)
        info["pending_account_ids"], info["joined_account_ids"] = pending, joined
        _save(data)
        return f"سابقه دستی {account_id} برای {group} ثبت شد. ظرفیت: {len(set(joined) | set(pending))}/۵."

    match = CANCEL_RE.fullmatch(command)
    if match:
        group, account_id = _key(match.group(1)), match.group(2)
        info = _group(data, group)
        pending = list(map(str, info["pending_account_ids"]))
        if account_id not in pending:
            return "رزروی با این شناسه پیدا نشد."
        pending.remove(account_id)
        info["pending_account_ids"] = pending
        _save(data)
        return f"رزرو {account_id} برای {group} آزاد شد."

    match = STATUS_RE.fullmatch(command)
    if match:
        group = _key(match.group(1))
        info = _group(data, group)
        joined = list(map(str, info["joined_account_ids"]))
        pending = list(map(str, info["pending_account_ids"]))
        return (f"وضعیت {group}:\nعضویت‌های ثبت‌شده: {len(joined)}\nرزروهای باز: {len(pending)}\n"
                f"ظرفیت مصرف‌شده: {len(set(joined) | set(pending))}/۵\n"
                f"ثبت‌شده: {', '.join(joined) or '—'}\nرزرو: {', '.join(pending) or '—'}")

    if command.startswith("/join"):
        return ("قالب دستور معتبر نیست:\n/join @group 2\n/joinconfirm @group account_001\n"
                "/joincancel @group account_001\n/joinstatus @group")
    return None

def show_group_history() -> None:
    try:
        data = _load()
    except RuntimeError as exc:
        print(f"خطا: {exc}")
        return
    groups = data.get("groups", {})
    if not groups:
        print("هنوز سابقه‌ای برای گروه‌ها ثبت نشده است.")
        return
    print("\n--- سابقه گروه‌ها ---")
    for group, info in groups.items():
        joined = list(map(str, info.get("joined_account_ids", [])))
        pending = list(map(str, info.get("pending_account_ids", [])))
        print(f"{group}: {len(set(joined) | set(pending))}/۵ | ثبت‌شده: {', '.join(joined) or '—'} | رزرو: {', '.join(pending) or '—'}")
