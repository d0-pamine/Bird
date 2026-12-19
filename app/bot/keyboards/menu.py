"""Inline keyboards for Bird. All labels use the Unicode italic UI style.

Callback-data scheme (kept short to stay within Telegram's 64-byte limit):

    menu            -> main menu
    add             -> start the add-message flow
    help            -> help text
    pend:<page>     -> pending messages panel, page <page> (0-based)
    view:<id>       -> details for pending message <id>
    del:<id>        -> delete-confirmation prompt for <id>
    dc:<id>         -> confirm delete of <id>
    dx:<id>         -> cancel delete, back to details of <id>
"""
from __future__ import annotations

import math

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.text_style import it

PAGE_SIZE = 8
_MAX_BUTTON_BYTES = 64


def _fit_bytes(text: str, max_bytes: int = _MAX_BUTTON_BYTES) -> str:
    """Trim ``text`` to fit Telegram's per-button UTF-8 byte limit.

    Safe against splitting multi-byte characters (cut at a char boundary);
    appends an ellipsis when trimmed. Used only for previews of user content.
    """
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    budget = max_bytes - len("…".encode("utf-8"))
    trimmed = encoded[:budget]
    # Drop a trailing partial multi-byte sequence.
    return trimmed.decode("utf-8", errors="ignore") + "…"


# Callback action names.
CB_MENU = "menu"
CB_ADD = "add"
CB_HELP = "help"

BTN_ADD = it("➕ Add Message")
BTN_PENDING = it("📥 Pending")
BTN_HELP = it("ℹ️ Help")
BTN_BACK = it("◀ Back")
BTN_HOME = it("🏠 Menu")
BTN_DELETE = it("🗑 Delete")
BTN_CONFIRM = it("✅ Confirm Delete")
BTN_CANCEL = it("✖ Cancel")
BTN_PREV = it("◀ Prev")
BTN_NEXT = it("Next ▶")


def cb_pending(page: int = 0) -> str:
    return f"pend:{page}"


def cb_view(msg_id: int) -> str:
    return f"view:{msg_id}"


def cb_delete(msg_id: int) -> str:
    return f"del:{msg_id}"


def cb_confirm(msg_id: int) -> str:
    return f"dc:{msg_id}"


def cb_cancel(msg_id: int) -> str:
    return f"dx:{msg_id}"


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=BTN_ADD, callback_data=CB_ADD)],
            [InlineKeyboardButton(text=BTN_PENDING, callback_data=cb_pending(0))],
            [InlineKeyboardButton(text=BTN_HELP, callback_data=CB_HELP)],
        ]
    )


def home_kb() -> InlineKeyboardMarkup:
    """A single 'back to menu' row, reused by help and post-action screens."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BTN_HOME, callback_data=CB_MENU)]]
    )


def pending_list_kb(items: list, page: int, total: int) -> InlineKeyboardMarkup:
    """Keyboard listing pending ``items`` with selection + pagination + back."""

    pages = max(1, math.ceil(total / PAGE_SIZE))
    rows: list[list[InlineKeyboardButton]] = []
    for offset_in_page, msg in enumerate(items):
        preview = msg.text.splitlines()[0] if msg.text else ""
        number = page * PAGE_SIZE + offset_in_page + 1
        # Number prefix is machine-ish chrome (kept plain); the preview is user
        # content shown verbatim, only trimmed to fit the button byte limit.
        label = _fit_bytes(f"{number}. {preview}")
        rows.append(
            [InlineKeyboardButton(text=label, callback_data=cb_view(msg.id))]
        )

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text=BTN_PREV, callback_data=cb_pending(page - 1)))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text=BTN_NEXT, callback_data=cb_pending(page + 1)))
    if nav:
        rows.append(nav)

    rows.append([InlineKeyboardButton(text=BTN_BACK, callback_data=CB_MENU)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def message_actions_kb(msg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=BTN_DELETE, callback_data=cb_delete(msg_id))],
            [InlineKeyboardButton(text=BTN_BACK, callback_data=cb_pending(0))],
        ]
    )


def confirm_delete_kb(msg_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=BTN_CONFIRM, callback_data=cb_confirm(msg_id))],
            [InlineKeyboardButton(text=BTN_CANCEL, callback_data=cb_cancel(msg_id))],
        ]
    )
