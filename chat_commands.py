"""Receive authorized chat commands and one-time private-chat consent."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from group_manager import process_chat_command

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "accounts.json"
SESSIONS_DIR = (CONFIG_DIR / "sessions").resolve()
CONSENT_VERSION = 1
CONSENT_TEXT = "من قوانین را می‌پذیرم"


def _normalize_text(value: str) -> str:
    return " ".join(
        value.replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک").split()
    )


def _save_accounts(accounts: list[dict[str, Any]]) -> None:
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


async def run_chat_listeners(accounts: list[dict[str, Any]]) -> None:
    try:
        from aiobale import Client, Dispatcher, F
    except ImportError:
        print("aiobale-py نصب نیست؛ ابتدا requirements.txt را نصب کن.")
        return

    ready = []
    for item in accounts:
        if not (item.get("access_token") and item.get("session_file") and item.get("user_id")):
            continue
        session_path = (ROOT / str(item["session_file"])).resolve()
        try:
            session_path.relative_to(SESSIONS_DIR)
        except ValueError:
            continue
        if session_path.is_file():
            ready.append((item, session_path))

    if not ready:
        print("اکانت آماده‌ای برای دریافت دستورهای چت پیدا نشد.")
        return

    authorized_sender_ids = {str(item["user_id"]) for item, _ in ready}

    # رضایت از طریق ترمینال و جداگانه برای هر اکانت ثبت می‌شود.
    changed = False
    for account, _ in ready:
        consent = account.get("group_consent")
        if isinstance(consent, dict) and consent.get("status") == "approved" and consent.get("scope") == "manual_group_management" and consent.get("version") == CONSENT_VERSION:
            print(f"رضایت {account.get('id', 'اکانت')} قبلاً ثبت شده است. ✅")
            continue
        print()\n        print("======================================")
        print(f"ثبت رضایت برای اکانت: {account.get('id', 'نامشخص')}")
        print(f"شناسه اکانت: {account.get('user_id', 'نامشخص')}")
        print("این رضایت فقط برای قابلیت‌های مجاز مدیریت دستی گروه است.")
        print("عضویت خودکار یا دور زدن محدودیت‌های بله فعال نمی‌شود.")
        answer = input("برای تأیید، دقیقاً بنویس «تایید»: ").strip()
        if answer == "تایید":
            account["group_consent"] = {
                "status": "approved",
                "scope": "manual_group_management",
                "version": CONSENT_VERSION,
                "approved_at": datetime.now(timezone.utc).isoformat(),
            }
            changed = True
            print("رضایت این اکانت ثبت شد. ✅")
        else:
            print("رضایت ثبت نشد؛ این اکانت در انتخاب‌های گروهی استفاده نمی‌شود.")
    if changed:
        _save_accounts(accounts)

    clients: list[Client] = []
    seen_messages: set[tuple[str, str]] = set()
    seen_lock = asyncio.Lock()
    consent_lock = asyncio.Lock()

    def register_handlers(dispatcher: Dispatcher, account: dict[str, Any]) -> None:
        own_user_id = str(account["user_id"])
        account_id = str(account["id"])

        @dispatcher.message(F.text.startswith("/join"))
        async def join_command_handler(message):
            if str(getattr(message, "sender_id", "")) not in authorized_sender_ids:
                return

            chat = getattr(message, "chat", None)
            chat_id = str(getattr(chat, "id", ""))
            message_id = str(getattr(message, "id", ""))
            if not chat_id or not message_id:
                return

            key = (chat_id, message_id)
            async with seen_lock:
                if key in seen_messages:
                    return
                seen_messages.add(key)
                if len(seen_messages) > 2000:
                    seen_messages.clear()
                    seen_messages.add(key)

            response = process_chat_command(str(message.text), accounts)
            if response:
                await message.reply(response)

    for item, session_path in ready:
        dispatcher = Dispatcher()
        register_handlers(dispatcher, item)
        clients.append(
            Client(
                dispatcher,
                session_file=str(session_path),
                token=str(item["access_token"]),
            )
        )

    approved_count = sum(1 for item, _ in ready if isinstance(item.get("group_consent"), dict) and item["group_consent"].get("status") == "approved" and item["group_consent"].get("scope") == "manual_group_management" and item["group_consent"].get("version") == CONSENT_VERSION)
    print(f"دریافت‌کننده برای {len(clients)} اکانت آماده است؛ رضایت ثبت‌شده: {approved_count}.")
    print("دستورهای پیگیری گروه فقط از اکانت‌های دارای رضایت استفاده می‌کنند؛ برای توقف Ctrl+C بزن.")
    try:
        await asyncio.gather(*(client.start() for client in clients))
    finally:
        await asyncio.gather(*(client.stop() for client in clients), return_exceptions=True)
