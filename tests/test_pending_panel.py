"""Tests for the Pending Messages panel: listing, pagination, ownership, deletion."""
from __future__ import annotations

from datetime import datetime, timezone

from app.bot.handlers.pending import _parse_int, _render_item
from app.bot.keyboards.menu import PAGE_SIZE, pending_list_kb
from app.database.models import PendingMessage
from app.database.repository import MessageRepository
from app.services.delivery import DeliveryService

from tests.conftest import X_ID, Y_ID


# --- repository: listing & pagination ---
async def test_list_pending_only_own(repo: MessageRepository):
    await repo.add(X_ID, Y_ID, "x1")
    await repo.add(X_ID, Y_ID, "x2")
    await repo.add(Y_ID, X_ID, "y1")
    items = await repo.list_pending(X_ID, limit=10, offset=0)
    assert [m.text for m in items] == ["x1", "x2"]
    assert all(m.sender_user_id == X_ID for m in items)


async def test_pagination_pages(repo: MessageRepository):
    for i in range(PAGE_SIZE + 3):  # more than one page
        await repo.add(X_ID, Y_ID, f"m{i}")
    page0 = await repo.list_pending(X_ID, limit=PAGE_SIZE, offset=0)
    page1 = await repo.list_pending(X_ID, limit=PAGE_SIZE, offset=PAGE_SIZE)
    assert len(page0) == PAGE_SIZE
    assert len(page1) == 3
    assert {m.id for m in page0}.isdisjoint({m.id for m in page1})


# --- repository: delete with ownership + pending-status checks ---
async def test_owner_can_delete_pending(repo: MessageRepository):
    m = await repo.add(X_ID, Y_ID, "bye")
    assert await repo.delete_pending(m.id, X_ID) == 1
    assert await repo.count_pending(X_ID) == 0


async def test_cannot_delete_other_users_message(repo: MessageRepository):
    m = await repo.add(X_ID, Y_ID, "private")
    # Y tries to delete X's message -> refused, message intact.
    assert await repo.delete_pending(m.id, Y_ID) == 0
    assert await repo.get_by_id(m.id) is not None


async def test_cannot_delete_nonexistent(repo: MessageRepository):
    assert await repo.delete_pending(999999, X_ID) == 0


async def test_claimed_message_is_not_deletable(repo: MessageRepository):
    """A message claimed for delivery must not be deletable as 'pending'."""
    m = await repo.add(X_ID, Y_ID, "in flight")
    claimed = await repo.claim_random(X_ID, Y_ID)  # sets claimed_at
    assert claimed is not None
    # Simulate a user pressing Confirm Delete while it's mid-delivery.
    assert await repo.delete_pending(m.id, X_ID) == 0
    assert await repo.get_by_id(m.id) is not None  # still there to be delivered


# --- scheduler can never deliver a deleted message ---
async def test_deleted_message_never_delivered(repo: MessageRepository):
    m = await repo.add(X_ID, Y_ID, "doomed")
    await repo.delete_pending(m.id, X_ID)
    sent: list[str] = []

    async def send(chat_id: int, text: str) -> None:
        sent.append(text)

    delivery = DeliveryService(repo, send)
    result = await delivery.deliver_direction(X_ID, Y_ID)
    assert result is None
    assert sent == []


# --- helpers ---
def test_parse_int_variants():
    assert _parse_int("view:42", "view:") == 42
    assert _parse_int("pend:0", "pend:") == 0
    assert _parse_int("dc:", "dc:") is None
    assert _parse_int(None, "view:") is None
    assert _parse_int("view:abc", "view:") is None


def test_render_item_keeps_user_text_verbatim():
    raw = "Good morning ❤️ 100% https://x.example/a_b"
    msg = PendingMessage(
        id=1, sender_user_id=X_ID, recipient_user_id=Y_ID, text=raw,
        created_at=datetime.now(timezone.utc), claimed_at=None,
    )
    body = _render_item(msg)
    # The exact user content appears unchanged (not italicised) in the body.
    assert raw in body
    # UI chrome is italicised: e.g. "Added" label uses sans-serif italic letters.
    assert "𝘈𝘥𝘥𝘦𝘥" in body


def test_pending_list_kb_pagination_buttons():
    items = [
        PendingMessage(id=i, sender_user_id=X_ID, recipient_user_id=Y_ID,
                       text=f"msg {i}", created_at=datetime.now(timezone.utc))
        for i in range(1, PAGE_SIZE + 1)
    ]
    total = PAGE_SIZE + 2  # implies 2 pages
    kb = pending_list_kb(items, page=0, total=total)
    data = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert "pend:1" in data          # Next present on first page
    assert "pend:-1" not in data     # No Prev on first page
    assert "menu" in data            # Back to menu present
    # view callbacks for each shown message
    assert all(f"view:{i}" in data for i in range(1, PAGE_SIZE + 1))
