"""Business-logic tests for Bird."""
from __future__ import annotations

import pytest
from aiogram.types import Message, User

from app.bot.filters import IsAuthorized, IsUnauthorized
from app.config import Settings
from app.database.repository import MessageRepository
from app.database.session import Database
from app.services.delivery import DeliveryService

from tests.conftest import STRANGER_ID, X_ID, Y_ID


async def make_repo(db: Database) -> MessageRepository:
    return MessageRepository(db)


# 1 & 2: adding messages for the other user
async def test_x_can_add_message_for_y(repo: MessageRepository):
    await repo.add(X_ID, Y_ID, "Good morning")
    assert await repo.count_pending(X_ID) == 1


async def test_y_can_add_message_for_x(repo: MessageRepository):
    await repo.add(Y_ID, X_ID, "Hello")
    assert await repo.count_pending(Y_ID) == 1
    assert await repo.count_pending(X_ID) == 0


# 3: authorization filter
def _msg(user_id: int) -> Message:
    return Message.model_construct(
        message_id=1,
        date=None,
        text="hi",
        chat=None,
        from_user=User.model_construct(id=user_id, is_bot=False, first_name="u"),
    )


async def test_only_fixed_users_are_authorized(settings: Settings):
    auth = IsAuthorized(settings)
    unauth = IsUnauthorized(settings)
    assert await auth(_msg(X_ID)) is True
    assert await auth(_msg(Y_ID)) is True
    assert await auth(_msg(STRANGER_ID)) is False
    assert await unauth(_msg(STRANGER_ID)) is True
    assert await unauth(_msg(X_ID)) is False


# 4: random selection picks from the queue (and varies)
async def test_random_selection_varies_across_queue(repo: MessageRepository):
    for i in range(20):
        await repo.add(X_ID, Y_ID, f"msg {i}")
    seen: set[int] = set()
    for _ in range(20):
        claimed = await repo.claim_random(X_ID, Y_ID)
        assert claimed is not None and claimed.sender_user_id == X_ID
        seen.add(claimed.id)
        await repo.release_claim(claimed.id)
    # With 20 draws from 20 messages, a purely sequential selector would pick
    # the same first id every time. Randomness must surface several distinct ids.
    assert len(seen) > 1


# 5: successful delivery deletes the message
async def test_successful_delivery_deletes_message(repo: MessageRepository):
    await repo.add(X_ID, Y_ID, "deliver me")
    sent: list[tuple[int, str]] = []

    async def send(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    delivery = DeliveryService(repo, send)
    result = await delivery.deliver_direction(X_ID, Y_ID)
    assert result is not None
    assert sent == [(Y_ID, "deliver me")]
    assert await repo.count_pending(X_ID) == 0


# 6: failed delivery keeps the message available
async def test_failed_delivery_keeps_message(repo: MessageRepository):
    await repo.add(X_ID, Y_ID, "keep me")

    async def failing_send(chat_id: int, text: str) -> None:
        raise RuntimeError("telegram error")

    delivery = DeliveryService(repo, failing_send)
    result = await delivery.deliver_direction(X_ID, Y_ID)
    assert result is None
    # Message is still present and unclaimed so it can be retried later.
    assert await repo.count_pending(X_ID) == 1
    again = await repo.claim_random(X_ID, Y_ID)
    assert again is not None and again.text == "keep me"


# 7: at most one message per direction per scheduled run
async def test_only_one_per_direction_per_run(repo: MessageRepository):
    for i in range(5):
        await repo.add(X_ID, Y_ID, f"x{i}")
    for i in range(3):
        await repo.add(Y_ID, X_ID, f"y{i}")

    sent: list[tuple[int, str]] = []

    async def send(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    delivery = DeliveryService(repo, send)
    await delivery.run([(X_ID, Y_ID), (Y_ID, X_ID)])

    assert len(sent) == 2  # one per direction
    assert await repo.count_pending(X_ID) == 4
    assert await repo.count_pending(Y_ID) == 2


# 8: empty queues are handled without sending
async def test_empty_queues_do_nothing(repo: MessageRepository):
    calls: list[int] = []

    async def send(chat_id: int, text: str) -> None:
        calls.append(chat_id)

    delivery = DeliveryService(repo, send)
    await delivery.run([(X_ID, Y_ID), (Y_ID, X_ID)])
    assert calls == []


# 9: X->Y failure does not prevent Y->X delivery
async def test_failure_in_one_direction_does_not_block_other(repo: MessageRepository):
    await repo.add(X_ID, Y_ID, "to Y - will fail")
    await repo.add(Y_ID, X_ID, "to X - should succeed")

    delivered: list[tuple[int, str]] = []

    async def partial_send(chat_id: int, text: str) -> None:
        if chat_id == Y_ID:
            raise RuntimeError("only Y fails")
        delivered.append((chat_id, text))

    delivery = DeliveryService(repo, partial_send)
    await delivery.run([(X_ID, Y_ID), (Y_ID, X_ID)])

    assert delivered == [(X_ID, "to X - should succeed")]
    assert await repo.count_pending(X_ID) == 1  # kept after failed send
    assert await repo.count_pending(Y_ID) == 0  # delivered and deleted


# 10: pending messages survive restart / DB reinitialisation
async def test_messages_survive_restart(db_path: str):
    db1 = Database(f"sqlite+aiosqlite:///{db_path}")
    await db1.create_all()
    repo1 = MessageRepository(db1)
    await repo1.add(X_ID, Y_ID, "persist me")
    await db1.dispose()

    db2 = Database(f"sqlite+aiosqlite:///{db_path}")
    await db2.create_all()
    repo2 = MessageRepository(db2)
    assert await repo2.count_pending(X_ID) == 1
    msg = await repo2.claim_random(X_ID, Y_ID)
    assert msg is not None and msg.text == "persist me"
    await db2.dispose()
