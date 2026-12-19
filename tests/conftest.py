"""Shared pytest fixtures."""
from __future__ import annotations

import os
import tempfile

import pytest

from app.config import Settings
from app.database.repository import MessageRepository
from app.database.session import Database

X_ID = 111
Y_ID = 222
STRANGER_ID = 999


@pytest.fixture
def settings() -> Settings:
    return Settings(
        BOT_TOKEN="test:token",
        USER_X_ID=X_ID,
        USER_Y_ID=Y_ID,
        TIMEZONE="Asia/Tehran",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
    )


@pytest.fixture
async def db() -> Database:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(path)  # let SQLite create it fresh
    database = Database(f"sqlite+aiosqlite:///{path}")
    await database.create_all()
    try:
        yield database
    finally:
        await database.dispose()
        if os.path.exists(path):
            os.remove(path)


@pytest.fixture
async def repo(db: Database) -> MessageRepository:
    return MessageRepository(db)


@pytest.fixture
def db_path(db: Database) -> str:
    # Derive the file path from the engine URL for restart tests.
    url = str(db.engine.url)
    return url.split("///", 1)[1]
