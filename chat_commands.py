"""Receive authorized /join tracking commands in Bale chats.

Only account selection/reservation and status replies are performed.
No automated group joining is implemented.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from group_manager import process_chat_command

ROOT = Path(__file__).resolve().parent
SESSIONS_DIR = (ROOT / "config" / "sessions").resolve()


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

    # Commands are accepted only from one of the user's saved accounts.
    authorized_sender_ids = {str(item["user_id"]) for item, _ in ready}
    clients: list[Client] = []
    seen_messages: set[tuple[str, str]] = set()
    seen_lock = asyncio.Lock()

    for item, session_path in ready:
        dispatcher = Dispatcher()
        client = Client(
            dispatcher,
            session_file=str(session_path),
            token=str(item["access_token"]),
        )
        clients.append(client)

        @dispatcher.message(F.text.startswith("/join"))
        async def join_command_handler(message, client: Client):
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

    print(f"دریافت‌کننده برای {len(clients)} اکانت آماده است.")
    print("در چت بله دستور /join @group 2 را بفرست؛ برای توقف Ctrl+C بزن.")
    try:
        await asyncio.gather(*(client.start() for client in clients))
    finally:
        await asyncio.gather(*(client.stop() for client in clients), return_exceptions=True)
