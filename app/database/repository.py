"""Data-access layer for pending messages."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select, update

from app.database.models import PendingMessage
from app.database.session import Database


class MessageRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def add(self, sender_user_id: int, recipient_user_id: int, text: str) -> PendingMessage:
        msg = PendingMessage(
            sender_user_id=sender_user_id,
            recipient_user_id=recipient_user_id,
            text=text,
            created_at=datetime.now(timezone.utc),
        )
        async with self._db.session_factory() as session:
            async with session.begin():
                session.add(msg)
        return msg

    async def count_pending(self, sender_user_id: int) -> int:
        """Number of waiting (unclaimed) outgoing messages for ``sender``."""
        stmt = (
            select(func.count())
            .select_from(PendingMessage)
            .where(
                PendingMessage.sender_user_id == sender_user_id,
                PendingMessage.claimed_at.is_(None),
            )
        )
        async with self._db.session_factory() as session:
            return (await session.execute(stmt)).scalar_one()

    async def list_pending(
        self, sender_user_id: int, limit: int, offset: int
    ) -> list[PendingMessage]:
        """Return a page of the sender's still-pending (unclaimed) messages.

        Ordered oldest-first so pagination stays stable while the queue changes.
        """
        stmt = (
            select(PendingMessage)
            .where(
                PendingMessage.sender_user_id == sender_user_id,
                PendingMessage.claimed_at.is_(None),
            )
            .order_by(PendingMessage.id.asc())
            .limit(limit)
            .offset(offset)
        )
        async with self._db.session_factory() as session:
            return list((await session.execute(stmt)).scalars().all())

    async def get_by_id(self, message_id: int) -> PendingMessage | None:
        async with self._db.session_factory() as session:
            return await session.get(PendingMessage, message_id)

    async def delete_pending(self, message_id: int, sender_user_id: int) -> int:
        """Delete one of the sender's own pending messages.

        The DELETE is constrained to rows that are (a) owned by ``sender`` and
        (b) still pending (``claimed_at IS NULL``), executed in a single
        statement/transaction. This makes it safe against races with the
        delivery scheduler: a message already claimed for delivery is not
        deleted (rowcount 0), so the scheduler can never end up sending a row a
        user just deleted. Returns the number of rows actually deleted (0 or 1).
        """
        stmt = (
            PendingMessage.__table__.delete()
            .where(
                PendingMessage.id == message_id,
                PendingMessage.sender_user_id == sender_user_id,
                PendingMessage.claimed_at.is_(None),
            )
        )
        async with self._db.session_factory() as session:
            async with session.begin():
                return (await session.execute(stmt)).rowcount

    async def claim_random(self, sender_user_id: int, recipient_user_id: int) -> PendingMessage | None:
        """Atomically reserve one random unclaimed message for delivery.

        Returns the claimed message, or ``None`` when the queue is empty.
        """
        select_stmt = (
            select(PendingMessage.id)
            .where(
                PendingMessage.sender_user_id == sender_user_id,
                PendingMessage.recipient_user_id == recipient_user_id,
                PendingMessage.claimed_at.is_(None),
            )
            .order_by(func.random())
            .limit(1)
        )
        async with self._db.session_factory() as session:
            async with session.begin():
                msg_id = (await session.execute(select_stmt)).scalar_one_or_none()
                if msg_id is None:
                    return None
                now = datetime.now(timezone.utc)
                upd = (
                    update(PendingMessage)
                    .where(
                        PendingMessage.id == msg_id,
                        PendingMessage.claimed_at.is_(None),
                    )
                    .values(claimed_at=now)
                )
                result = await session.execute(upd)
                if result.rowcount != 1:
                    # Lost a race to another delivery run.
                    return None
                return await session.get(PendingMessage, msg_id)

    async def delete_delivered(self, message_id: int) -> int:
        """Permanently delete a message after confirmed delivery."""
        stmt = PendingMessage.__table__.delete().where(PendingMessage.id == message_id)
        async with self._db.session_factory() as session:
            async with session.begin():
                return (await session.execute(stmt)).rowcount

    async def release_claim(self, message_id: int) -> None:
        """Clear a claim so the message becomes available again after a failure."""
        stmt = (
            update(PendingMessage)
            .where(PendingMessage.id == message_id)
            .values(claimed_at=None)
        )
        async with self._db.session_factory() as session:
            async with session.begin():
                await session.execute(stmt)

    async def release_all_claims(self) -> None:
        """Clear stale claims left over from a previous run/restart."""
        stmt = update(PendingMessage).where(PendingMessage.claimed_at.is_not(None)).values(claimed_at=None)
        async with self._db.session_factory() as session:
            async with session.begin():
                await session.execute(stmt)
