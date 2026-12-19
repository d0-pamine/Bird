"""Small helpers shared across handler modules (kept neutral to avoid cycles)."""
from __future__ import annotations

from aiogram.types import CallbackQuery, InlineKeyboardMarkup


async def edit_or_answer_safe(cb: CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup) -> None:
    """Edit the callback's message; fall back to a fresh message on any error.

    ``edit_text`` raises when the content is unchanged or the bot lacks edit
    rights, so callers get a reliable way to (re)render a panel.
    """
    try:
        await cb.message.edit_text(text, reply_markup=reply_markup)
    except Exception:  # noqa: BLE001 - message not modified / lost edit rights
        await cb.message.answer(text, reply_markup=reply_markup)
