"""Bird bot handlers: inline navigation, the add-message flow, and access control.

All normal navigation is via inline buttons; ``/start`` remains only as the
entry point. UI strings are rendered in the Unicode italic style via :func:`it`,
while user-submitted message content is always shown exactly as entered.
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.filters import IsAuthorized, IsAuthorizedCallback, IsUnauthorized
from app.bot.keyboards.menu import CB_ADD, CB_HELP, CB_MENU, home_kb, main_menu
from app.bot.text_style import it
from app.bot.handlers.shared import edit_or_answer_safe
from app.config import Settings
from app.database.repository import MessageRepository
from app.bot.handlers.pending import register_pending

logger = logging.getLogger(__name__)

router = Router(name="bird")

CB_CANCEL_ADD = "cxadd"

ADD_PROMPT = it("Send me the message you want to add to your queue.")
ADDED_OK = it("Message added successfully.")


class BirdStates(StatesGroup):
    awaiting_message = State()


HELP_TEXT = (
    it("Bird privately delivers one random message per day.")
    + "\n\n"
    + it("➕ Add Message") + " — " + it("queue a text for the other user, any time.")
    + "\n"
    + it("📥 Pending Messages") + " — " + it("view and manage your queue.")
    + "\n\n"
    + it(
        "Every day at 18:00 Tehran time, Bird delivers one random waiting "
        "message in each direction. A message is removed only after it is "
        "successfully sent."
    )
)


def _sender_id(message: Message) -> int:
    assert message.from_user is not None
    return message.from_user.id


def cancel_add_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=it("✖ Cancel"), callback_data=CB_CANCEL_ADD)],
            [InlineKeyboardButton(text=it("🏠 Menu"), callback_data=CB_MENU)],
        ]
    )


def register(router: Router, settings: Settings, repo: MessageRepository) -> Router:
    authorized = IsAuthorized(settings)
    cb_auth = IsAuthorizedCallback(settings)

    @router.message(IsUnauthorized(settings))
    async def unauthorized(message: Message) -> None:
        await message.answer(it("You are not authorized to use this bot."))

    @router.message(authorized, CommandStart())
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer(it("Welcome to Bird. Choose an option below."), reply_markup=main_menu())

    @router.callback_query(cb_auth, F.data == CB_MENU)
    async def cb_menu(cb: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await edit_or_answer_safe(cb, it("Bird main menu."), main_menu())
        await cb.answer()

    @router.callback_query(cb_auth, F.data == CB_HELP)
    async def cb_help(cb: CallbackQuery) -> None:
        await edit_or_answer_safe(cb, HELP_TEXT, home_kb())
        await cb.answer()

    @router.callback_query(cb_auth, F.data == CB_ADD)
    async def cb_add(cb: CallbackQuery, state: FSMContext) -> None:
        await state.set_state(BirdStates.awaiting_message)
        await edit_or_answer_safe(cb, ADD_PROMPT, cancel_add_kb())
        await cb.answer()

    @router.callback_query(cb_auth, F.data == CB_CANCEL_ADD)
    async def cb_cancel_add(cb: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await edit_or_answer_safe(cb, it("Cancelled. Bird main menu."), main_menu())
        await cb.answer()

    @router.message(authorized, BirdStates.awaiting_message, F.text)
    async def add_capture(message: Message, state: FSMContext) -> None:
        sender_id = _sender_id(message)
        recipient_id = settings.recipient_of(sender_id)
        await repo.add(sender_id, recipient_id, message.text)
        await state.clear()
        logger.info("Message stored: %s -> %s", sender_id, recipient_id)
        await message.answer(ADDED_OK, reply_markup=main_menu())

    register_pending(router, settings, repo, cb_auth)
    return router
