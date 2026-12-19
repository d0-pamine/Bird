"""Daily delivery orchestration."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiogram.exceptions import TelegramAPIError

from app.database.models import PendingMessage
from app.database.repository import MessageRepository

logger = logging.getLogger(__name__)

# A sender takes (chat_id, text) and raises on delivery failure.
SendFn = Callable[[int, str], Awaitable[None]]


class DeliveryService:
    def __init__(self, repo: MessageRepository, send_fn: SendFn) -> None:
        self._repo = repo
        self._send = send_fn
        self._lock = asyncio.Lock()

    async def deliver_direction(self, sender_user_id: int, recipient_user_id: int) -> PendingMessage | None:
        """Attempt to deliver at most one message for a single direction.

        Flow: claim a random message -> send -> delete only on success.
        On any send failure the claim is released and the message is kept.
        Returns the delivered message, or ``None`` if nothing was delivered.
        """
        msg = await self._repo.claim_random(sender_user_id, recipient_user_id)
        if msg is None:
            logger.info(
                "No pending messages for %s -> %s; skipping direction",
                sender_user_id,
                recipient_user_id,
            )
            return None

        logger.info(
            "Selected message id=%s for delivery %s -> %s",
            msg.id,
            sender_user_id,
            recipient_user_id,
        )
        try:
            await self._send(recipient_user_id, msg.text)
        except (TelegramAPIError, Exception) as exc:  # noqa: BLE001 - keep message on ANY failure
            logger.error(
                "Delivery failed for message id=%s to %s (%s); keeping message",
                msg.id,
                recipient_user_id,
                exc,
            )
            await self._repo.release_claim(msg.id)
            return None

        deleted = await self._repo.delete_delivered(msg.id)
        logger.info(
            "Delivered message id=%s to %s; deleted rows=%s",
            msg.id,
            recipient_user_id,
            deleted,
        )
        return msg

    async def run(self, pairs: list[tuple[int, int]]) -> None:
        """Process every direction independently for one scheduled run.

        A failure or blockage in one direction never prevents another from
        being attempted. The lock serialises overlapping scheduler executions.
        """
        async with self._lock:
            for sender_user_id, recipient_user_id in pairs:
                try:
                    await self.deliver_direction(sender_user_id, recipient_user_id)
                except Exception:  # noqa: BLE001 - isolate each direction
                    logger.exception(
                        "Unexpected error while processing %s -> %s",
                        sender_user_id,
                        recipient_user_id,
                    )
