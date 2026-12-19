"""Authorization filters: only the two fixed users may interact with the bot."""
from __future__ import annotations

import logging

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

from app.config import Settings

logger = logging.getLogger(__name__)


class IsAuthorized(BaseFilter):
    """Authorize the two fixed users for incoming messages."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def __call__(self, message: Message) -> bool:
        user_id = message.from_user.id if message.from_user else None
        if user_id in self._settings.authorized_ids:
            return True
        logger.warning("Unauthorized message attempt from user id=%s", user_id)
        return False


class IsUnauthorized(BaseFilter):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def __call__(self, message: Message) -> bool:
        user_id = message.from_user.id if message.from_user else None
        return user_id not in self._settings.authorized_ids


class IsAuthorizedCallback(BaseFilter):
    """Authorize the two fixed users for inline button callbacks."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def __call__(self, callback: CallbackQuery) -> bool:
        user_id = callback.from_user.id if callback.from_user else None
        if user_id in self._settings.authorized_ids:
            return True
        logger.warning("Unauthorized callback attempt from user id=%s", user_id)
        # Answer to dismiss the button spinner for a stranger.
        await callback.answer("Not authorized", show_alert=False)
        return False
