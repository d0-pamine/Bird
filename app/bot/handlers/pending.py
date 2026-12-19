"""Pending Messages management panel: paginated list, details, safe delete.

Every callback re-validates ownership and pending status against the database
before acting; a message id coming from Telegram is never trusted on its own.
User-submitted message text is shown verbatim (never italicised); only the
surrounding UI chrome uses the Unicode italic style.
"""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery

from app.bot.filters import IsAuthorizedCallback
from app.bot.keyboards.menu import (
    PAGE_SIZE,
    confirm_delete_kb,
    main_menu,
    message_actions_kb,
    pending_list_kb,
)
from app.bot.text_style import it
from app.config import Settings
from app.database.models import PendingMessage
from app.database.repository import MessageRepository
from app.bot.handlers.shared import edit_or_answer_safe

logger = logging.getLogger(__name__)


class _StartsWith(BaseFilter):
    def __init__(self, prefix: str) -> None:
        self._prefix = prefix

    async def __call__(self, callback: CallbackQuery) -> bool:
        return bool(callback.data and callback.data.startswith(self._prefix))


def _parse_int(data: str | None, prefix: str) -> int | None:
    if not data:
        return None
    try:
        return int(data[len(prefix):])
    except (ValueError, TypeError):
        return None


def _format_date(msg: PendingMessage) -> str:
    # SQLite may return a naive datetime; it is stored as UTC, so label it UTC.
    return msg.created_at.strftime("%Y-%m-%d %H:%M UTC")


def _render_item(msg: PendingMessage) -> str:
    """Body for a single pending message detail view. Message text is verbatim."""
    return (
        it("Your message") + "\n"
        + it("Added: ") + _format_date(msg) + "\n"
        + it("Status: ") + it("Pending") + "\n\n"
        + msg.text
    )


async def _show_pending_list(cb: CallbackQuery, repo: MessageRepository, user_id: int, page: int) -> None:
    total = await repo.count_pending(user_id)
    if total == 0:
        await edit_or_answer_safe(cb, it("You have no pending messages to deliver."), main_menu())
        return
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    items = await repo.list_pending(user_id, limit=PAGE_SIZE, offset=page * PAGE_SIZE)
    header = it(f"You have {total} pending message(s).") + it(f"  Page {page + 1}/{pages}")
    await edit_or_answer_safe(cb, header, pending_list_kb(items, page, total))


def register_pending(
    router: Router, settings: Settings, repo: MessageRepository, cb_auth: IsAuthorizedCallback
) -> None:

    @router.callback_query(cb_auth, _StartsWith("pend:"))
    async def pending_panel(cb: CallbackQuery) -> None:
        page = _parse_int(cb.data, "pend:") or 0
        await _show_pending_list(cb, repo, cb.from_user.id, page)
        await cb.answer()

    @router.callback_query(cb_auth, _StartsWith("view:"))
    async def view_message(cb: CallbackQuery) -> None:
        msg_id = _parse_int(cb.data, "view:")
        msg = await repo.get_by_id(msg_id) if msg_id is not None else None
        if msg is None or msg.sender_user_id != cb.from_user.id:
            await edit_or_answer_safe(cb, it("This message is no longer in your queue."), main_menu())
            await cb.answer("No longer available")
            return
        if msg.claimed_at is not None:
            await edit_or_answer_safe(cb, it("This message is currently being delivered."), main_menu())
            await cb.answer()
            return
        await edit_or_answer_safe(cb, _render_item(msg), message_actions_kb(msg.id))
        await cb.answer()

    @router.callback_query(cb_auth, _StartsWith("del:"))
    async def confirm_prompt(cb: CallbackQuery) -> None:
        msg_id = _parse_int(cb.data, "del:")
        msg = await repo.get_by_id(msg_id) if msg_id is not None else None
        if msg is None or msg.sender_user_id != cb.from_user.id or msg.claimed_at is not None:
            await edit_or_answer_safe(cb, it("This message can no longer be deleted."), main_menu())
            await cb.answer("No longer available")
            return
        prompt = it("Delete this message? This cannot be undone.") + "\n\n" + msg.text
        await edit_or_answer_safe(cb, prompt, confirm_delete_kb(msg.id))
        await cb.answer()

    @router.callback_query(cb_auth, _StartsWith("dc:"))
    async def do_delete(cb: CallbackQuery) -> None:
        msg_id = _parse_int(cb.data, "dc:")
        deleted = await repo.delete_pending(msg_id, cb.from_user.id) if msg_id is not None else 0
        if deleted:
            logger.info("Pending message id=%s deleted by user=%s", msg_id, cb.from_user.id)
            await edit_or_answer_safe(cb, it("Message deleted successfully."), main_menu())
            await cb.answer("Deleted")
        else:
            # Stale, not owned, or claimed for delivery by the scheduler.
            await edit_or_answer_safe(
                cb, it("This message is no longer pending, so nothing was deleted."), main_menu()
            )
            await cb.answer("No longer pending")

    @router.callback_query(cb_auth, _StartsWith("dx:"))
    async def cancel_delete(cb: CallbackQuery) -> None:
        msg_id = _parse_int(cb.data, "dx:")
        msg = await repo.get_by_id(msg_id) if msg_id is not None else None
        if msg is None or msg.sender_user_id != cb.from_user.id or msg.claimed_at is not None:
            await edit_or_answer_safe(cb, it("This message is no longer pending."), main_menu())
            await cb.answer()
            return
        await edit_or_answer_safe(cb, _render_item(msg), message_actions_kb(msg.id))
        await cb.answer()
