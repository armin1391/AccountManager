"""Receive authorized /join tracking commands in Bale chats.

The listener only selects/reserves account records and replies with status.
It never calls a group-join method.
"""
from __future__ import annotations

import asyncio
from typing import Any

try:
    from aiobale import Client, Dispatcher, F
except ImportError as exc:
    raise RuntimeError("aiobale-py نصب نیست؛ requirements.txt را نصب کن.") from exc

from group_manager import process_chat_command


async def run_chat_listeners(accounts: list[dict[str, Any]]) -> None:
    valid_accounts = [
        item for item in accounts
        if item.get("access_token") and item.get("session_file") and item.get("user_id")
    ]
    if not valid_accounts:
        print("هیچ اکانت آماده‌ای برای دریافت دستورهای چت وجود ندارد.")
        return

    # Only messages sent by one of the user's own saved accounts are accepted.
    authorized_sender_ids = {str(item["user_id"]) for item in valid_accounts}
    clients: list[Client] = []
    seen_messages: set[tuple[str, str]] = set()
    seen_lock = asyncio.Lock()

    for item in valid_accounts:
        dispatcher = Dispatcher()
        client = Client(
            dispatcher,
            session_file=str(item["session_file"]),
            token=str(item["access_token"]),
        )
        clients.append(client)

        @dispatcher.message(F.text.startswith("/join"))
        async def join_command_handler(message, client: Client):
            sender_id = str(getattr(message, "sender_id", ""))
            if sender_id not in authorized_sender_ids:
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

    print(f"دریافت‌کننده دستورهای چت برای {len(clients)} اکانت آماده می‌شود.")
    print("در چت بله دستور /join @group 2 را بفرست. برای توقف Ctrl+C بزن.")
    try:
        await asyncio.gather(*(client.start() for client in clients))
    finally:
        await asyncio.gather(*(client.stop() for client in clients), return_exceptions=True)
