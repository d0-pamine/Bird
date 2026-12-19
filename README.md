<h1 align="center">Bird</h1>

<p align="center">A two-user Telegram bot that exchanges queued text messages at random — one per direction, once a day at 18:00 Tehran time.<br />aiogram 3 · async SQLAlchemy · SQLite · APScheduler</p>

<p align="center">
  <a href="https://github.com/d0-pamine/Bird">Repository</a> &nbsp; · &nbsp;
  <a href="#how-it-works">How it works</a> &nbsp; · &nbsp;
  <a href="#architecture">Architecture</a> &nbsp; · &nbsp;
  <a href="#installation">Install</a> &nbsp; · &nbsp;
  <a href="#configuration">Configuration</a> &nbsp; · &nbsp;
  <a href="#credits">Credits</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3.x" />
  <img src="https://img.shields.io/badge/SQLAlchemy-2.x%20async-D71F00" alt="SQLAlchemy 2 async" />
  <img src="https://img.shields.io/badge/database-SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/scheduler-APScheduler%203-6C4EE3" alt="APScheduler 3" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
</p>

<p align="center"><sub>Two fixed Telegram users keep private queues for each other. Every evening Bird picks one random waiting message per direction, delivers it, and deletes it only after Telegram confirms the send.</sub></p>

## What Bird does

| In the chat | Under the hood |
| --- | --- |
| Queue any number of text messages for the other person with **➕ Add Message** | Stored in a local SQLite table (`pending_messages`) with sender, recipient, text and UTC timestamp. |
| Browse, inspect and delete your own waiting texts from **📥 Pending** | Paginated 8 per page; every action re-checks ownership and pending status against the database. |
| Receive one random message from the other person each day at 18:00 Tehran time | Two independent directions (`X → Y`, `Y → X`) are processed once per run, one message each. |
| Keep going across restarts | SQLite persistence; stale in-flight claims are cleared on startup and failed sends are retried on the next run. |
| Stay closed to everyone else | Only the two configured user IDs can use the bot; any other account gets a polite refusal. |

<details>
<summary><b>Feature reference</b></summary>

- **Daily random delivery** — every day at **18:00 `Asia/Tehran`** (configurable via `DELIVERY_HOUR`, `DELIVERY_MINUTE`, `TIMEZONE`) APScheduler fires a timezone-aware cron job. The timezone is set on both the scheduler and the trigger, so the job runs at the right wall-clock time even if the server lives in another timezone.
- **Claim → send → delete** — a random unclaimed message is reserved atomically (`claimed_at`), sent through Telegram, and deleted **only after** the send succeeds. A failure releases the claim and keeps the message for a future run. Delivered messages are never selected again.
- **Isolation between directions** — a failure or empty queue in one direction never blocks the other. Empty queues are skipped silently.
- **Overlap safety** — the delivery job runs with `max_instances=1`, `coalesce=True`, an in-process `asyncio.Lock`, and atomic claim/delete statements, so overlapping runs cannot double-deliver a message.
- **Pending Messages panel** — lists only your own unclaimed messages with a short preview (trimmed safely to Telegram's 64-byte button limit), pagination (◀ Prev / Next ▶), message details (verbatim text + creation date + status), and a two-step **Delete → Confirm Delete** flow.
- **Ownership-safe callbacks** — stale, foreign, or already-claimed message ids are rejected safely and never deleted; repeated or outdated button presses are handled idempotently.
- **English inline UI** — `/start` is the only command and serves as the entry point; the rest of the interface is driven by inline keyboard buttons. Static UI labels are rendered in Unicode sans-serif italic (`𝘗𝘦𝘯𝘥𝘪𝘯𝘨`), while user-submitted message content is always shown verbatim.
- **Config validation without leaks** — missing or invalid settings produce a clear list of the offending environment variables, never echoing their values (so `BOT_TOKEN` can never end up in logs).
- **No infrastructure** — no Docker, Redis, PostgreSQL or Celery. One Python process and one SQLite file.

</details>

## Before you run

You need a Telegram bot token from **@BotFather**, the numeric Telegram user IDs of the two people (X and Y), Python 3.10+, and a writable folder for `bird.db`. Both users must have started a chat with the bot first, because Telegram does not let bots message people who have never pressed **Start**.

<a name="how-it-works"></a>

## How it works

There are two independent queues: `X → Y` and `Y → X`. On each scheduled run Bird processes both directions independently:

1. Pick exactly **one** random unclaimed message for that direction.
2. Mark it claimed (`claimed_at`) so no other run can touch it.
3. Send its text to the recipient through Telegram.
4. Only after a confirmed successful send, permanently delete the row. If the send fails for any reason, clear the claim and keep the message for a future delivery attempt.

**Guarantees**

- No daily limit on how many messages you can add.
- A failure in one direction never blocks the other direction.
- Empty queues are skipped (no empty messages are sent).
- Pending messages survive bot restarts.
- Overlapping scheduler runs are serialised and messages are claimed before sending, so a message is not double-delivered.
- Only the two configured user IDs may use the bot. Anyone else receives `You are not authorized to use this bot.`

<a name="architecture"></a>

## Architecture

```text
                         Telegram Bot API
                    ┌────────────────────────────┐
                    │  long polling · aiogram 3  │
                    └─────────────┬──────────────┘
                                  │
          ┌───────────────────────┴────────────────────────┐
          │                                                │
┌─────────▼──────────────────────┐          ┌──────────────▼───────────────┐
│ bot/handlers                   │          │ scheduler/jobs.py            │
│  menu.py     add / menu / help │          │  daily cron at 18:00         │
│  pending.py  list / view / del │          │  Asia/Tehran (configurable)  │
│  keyboards   inline buttons    │          └──────────────┬───────────────┘
│  filters     two-user allowlist│                         │
└─────────┬──────────────────────┘          ┌──────────────▼───────────────┐
          │                                 │ services/delivery.py         │
          │                                 │  claim → send → delete       │
          │                                 │  (delete only on success)    │
          │                                 └──────────────┬───────────────┘
          │                                                │
          └───────────────────────┬────────────────────────┘
                                  │
                     ┌────────────▼─────────────┐
                     │ database/repository.py   │
                     │  SQLAlchemy 2 async      │
                     │  SQLite · bird.db        │
                     │  table: pending_messages │
                     └──────────────────────────┘
```

<details>
<summary><b>📁 File map</b></summary>

| Path | Purpose |
|---|---|
| `app/main.py` | Entry point: loads settings, creates tables, clears stale claims, builds bot, repository, delivery service and scheduler, then long-polls Telegram |
| `app/config.py` | Pydantic settings loaded from `.env` in the project root (independent of cwd), with friendly validation errors that never echo secret values |
| `app/bot/handlers/menu.py` | Inline navigation, `/start`, add-message FSM flow, main menu, help screen, access control |
| `app/bot/handlers/pending.py` | Pending Messages panel: paginated list, message details, delete confirmation, ownership-safe deletion |
| `app/bot/handlers/shared.py` | `edit_or_answer_safe` helper (edits a callback message, falls back to a fresh message) |
| `app/bot/keyboards/menu.py` | All inline keyboards, callback-data scheme, 8-per-page pagination, byte-safe button label trimming |
| `app/bot/filters.py` | `IsAuthorized`, `IsUnauthorized`, `IsAuthorizedCallback` filters for messages and button callbacks |
| `app/bot/text_style.py` | `it()` — maps ASCII letters to Unicode sans-serif italic for developer-authored UI strings only |
| `app/database/models.py` | SQLAlchemy `PendingMessage` model (`pending_messages`) |
| `app/database/session.py` | `Database` wrapper around the async engine and session factory |
| `app/database/repository.py` | `MessageRepository`: add, count, paginated list, get, claim random, delete pending/delivered, release claim(s) |
| `app/scheduler/jobs.py` | `build_scheduler()` — `AsyncIOScheduler` + timezone-aware `CronTrigger` (`max_instances=1`, `coalesce=True`) |
| `app/services/delivery.py` | `DeliveryService` — serialised per-direction delivery: claim → send → delete only on success |
| `tests/` | 34 pytest tests (`test_bird.py`, `test_config.py`, `test_pending_panel.py`, `test_text_style.py`) |
| `.env.example` | Placeholder environment file — copy to `.env` |
| `requirements.txt` / `requirements-dev.txt` | Runtime and test dependencies |
| `pytest.ini` | Pytest configuration (`asyncio_mode = auto`, `testpaths = tests`) |

</details>

<details>
<summary><b>🗄 Database table</b></summary>

Each stored row in `pending_messages` contains:

| Column | Type | Meaning |
|---|---|---|
| `id` | integer PK, autoincrement | Message identifier used in callback data |
| `sender_user_id` | big integer, indexed | Who queued the message (authorized user X or Y) |
| `recipient_user_id` | big integer, indexed | The other fixed user |
| `text` | text | The exact text submitted by the sender |
| `created_at` | UTC timestamp | When the message was queued |
| `claimed_at` | nullable UTC timestamp | Set while a delivery send is in flight; cleared on failure or on startup |

- **Add**: a message from X is stored as `sender=X, recipient=Y`; from Y as `sender=Y, recipient=X`.
- **Deliver**: a random unclaimed row for the direction is claimed, sent, then deleted on success. On failure the claim is released so the row is retried.
- **Restart**: rows persist in `bird.db`; stale claims are cleared at startup.

</details>

<a name="installation"></a>

## Installation

### Requirements

| Component | Version / notes |
|---|---|
| Python | 3.10 or newer |
| Database | SQLite via `aiosqlite` (no server needed) |
| Telegram | Bot token from **@BotFather**; both users must have started the bot |
| Dependencies | `aiogram` 3.x, `SQLAlchemy[asyncio]` 2.x, `APScheduler` 3.x, `pydantic` / `pydantic-settings` 2.x |

### Steps

```bash
# 1. Clone
git clone https://github.com/d0-pamine/Bird.git
cd Bird

# 2. Virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

# 3. Dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt   # only needed for tests

# 4. Configuration
cp .env.example .env                  # Windows: copy .env.example .env
# edit .env and fill in BOT_TOKEN, USER_X_ID, USER_Y_ID
```

### Running the bot

```bash
# Windows
.venv\Scripts\python -m app.main
# Linux / macOS
.venv/bin/python -m app.main
```

On startup Bird initialises the SQLite database, clears any stale in-flight claims from a previous run, starts the scheduler, pings both authorised users so the inline menu is one tap away, and begins long polling Telegram.

<a name="configuration"></a>

## Configuration

Copy the example file and fill in real values:

```bash
# Windows
copy .env.example .env
# Linux / macOS
cp .env.example .env
```

```env
BOT_TOKEN=your_bot_token_here
USER_X_ID=123456789
USER_Y_ID=987654321
TIMEZONE=Asia/Tehran
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `BOT_TOKEN` | yes | — | Telegram bot token from **@BotFather** |
| `USER_X_ID` | yes | — | Numeric Telegram user ID of user X (must be positive and different from Y) |
| `USER_Y_ID` | yes | — | Numeric Telegram user ID of user Y |
| `TIMEZONE` | no | `Asia/Tehran` | IANA timezone used for the daily delivery |
| `DELIVERY_HOUR` | no | `18` | Delivery hour (0–23) in `TIMEZONE` |
| `DELIVERY_MINUTE` | no | `0` | Delivery minute (0–59) in `TIMEZONE` |
| `DATABASE_URL` | no | `sqlite+aiosqlite:///./bird.db` | Async SQLAlchemy database URL |

`.env` is git-ignored and resolved from the project root no matter which directory you launch Python from. Configuration errors list the missing/invalid variable names without printing their values.

### Getting the bot token

1. Message **@BotFather** on Telegram and send `/newbot`.
2. Follow the prompts; BotFather returns an HTTP API token like `123456789:AA...`. Put it in `BOT_TOKEN`.

### Getting the two user IDs

Ask each user to message an ID bot (e.g. **@userinfobot**) and note their numeric ID, then set `USER_X_ID` and `USER_Y_ID`. Only these two IDs are authorised.

## Bot interface

Main menu (inline buttons):

| Button | Action |
|---|---|
| **➕ Add Message** | Bird asks for the text, stores it as a pending message for the other user, replies `Message added successfully.` A **Cancel** button aborts the flow. |
| **📥 Pending** | Opens the Pending Messages panel (below). |
| **ℹ️ Help** | Short explanation of how Bird works, with a **Menu** button. |

### Pending Messages panel

- Shows only the current user's pending (not-yet-delivered) messages as a numbered button per message with a one-line preview, plus **◀ Prev / Next ▶** pagination (8 per page) and **◀ Back**. An empty-state message is shown if there are none.
- Selecting a message opens its **details**: verbatim text, creation date (UTC) and status, with **🗑 Delete** and **◀ Back**.
- **Delete** asks for confirmation with **✅ Confirm Delete** / **✖ Cancel**:
  - Confirm removes the message from the database and the queue, then shows `Message deleted successfully.`
  - Cancel returns to the message details without deleting.
- Ownership and integrity are enforced: every callback re-checks the message id against the database. A user can only see/delete their own pending messages; stale, foreign, or already-claimed (in-delivery) ids are rejected safely and never deleted.

## Running tests

```bash
# Windows
.venv\Scripts\python -m pytest
# Linux / macOS
.venv/bin/python -m pytest
```

| Test file | Tests | Covers |
|---|---|---|
| `tests/test_bird.py` | 10 | Adding for either direction, two-user authorization, random selection, delete-on-success, keep-on-failure, one delivery per direction per run, empty queues, independent per-direction failures, persistence across restart |
| `tests/test_config.py` | 10 | Settings loading, recipient mapping, missing/invalid values, duplicate users rejected, token never leaks into errors, absolute env-file path independent of cwd |
| `tests/test_pending_panel.py` | 10 | Listing only your own messages, pagination, owner-only deletion, claimed/foreign/nonexistent protection, deleted messages never delivered, callback parsing, verbatim rendering |
| `tests/test_text_style.py` | 4 | Unicode italic letter mapping and preservation of non-letter characters |

## Security notes

- **Allowlist** — every message and callback is checked against the two configured user IDs. Strangers get `You are not authorized to use this bot.` (and a silent `Not authorized` callback toast).
- **No secret leakage** — configuration validation only reports variable names; `.env` is git-ignored; the bot token is never logged.
- **Safe deletion** — a pending message can only be deleted by its owner and only while unclaimed (`claimed_at IS NULL`) in a single SQL statement, so the scheduler can never send a row that a user just deleted.
- **Single delivery** — atomic claim (conditional `UPDATE ... WHERE claimed_at IS NULL`), delete only after a successful Telegram send, and an `asyncio.Lock` around a scheduler run.
- **SQL injection resistant** — all queries go through SQLAlchemy expression constructs with bound parameters.
- **User content untouched** — message text is stored and displayed verbatim; italic styling is applied only to developer-authored UI labels.

## Roadmap

- [ ] Attachments (photos, documents, voice notes)
- [ ] Separate delivery time per direction and quiet hours
- [ ] Send-now test button for a queued message
- [ ] Docker image and example systemd unit
- [ ] GitHub Actions workflow running pytest on push

## Contributing

Issues and pull requests are welcome on [d0-pamine/Bird](https://github.com/d0-pamine/Bird). Keep changes consistent with the existing style: small `app/` modules, explicit timezone handling, no new infrastructure, and never commit `.env` or `bird.db`. Add or update tests under `tests/` for behaviour changes.

<a name="credits"></a>

## Credits

**Bird** is built and maintained by **[d0pamine](https://github.com/d0-pamine)**.

- Repository: [github.com/d0-pamine/Bird](https://github.com/d0-pamine/Bird)
- Author / maintainer: [d0-pamine](https://github.com/d0-pamine)

## 📄 License

[MIT](LICENSE) — do whatever you want, attribution appreciated.
