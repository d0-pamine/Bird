# Bird

Bird is a **private, two-user Telegram bot** that exchanges text messages
delivered at random — one message per direction, once per day.

Two fixed Telegram users (X and Y) can queue any number of text messages at
any time. Every day at **18:00 Tehran time (`Asia/Tehran`)** Bird picks one
random waiting message from each direction and delivers it to the other user.

## How it works

There are two independent queues:

- `X → Y`
- `Y → X`

On each scheduled run, Bird processes both directions independently:

1. Select exactly **one** random pending message for that direction.
2. Send it through Telegram.
3. **Only after a confirmed successful send**, permanently delete the message
   from the database.

If the send fails for any reason, the message is **kept** in the database and
remains available for a future delivery attempt. A successfully delivered
message is never selected again.

**Guarantees:**

- No daily limit on how many messages you can add.
- A failure in one direction never blocks the other direction.
- Empty queues are skipped (no empty messages are sent).
- Pending messages survive bot restarts (SQLite persistence).
- Overlapping scheduler runs are serialised and messages are claimed before
  sending, so a message is not double-delivered.
- Only the two configured user IDs may use the bot. Anyone else receives
  `You are not authorized to use this bot.`

## Bot UI

The entire interface is in English and is driven entirely by **inline keyboard
buttons** (`/start` is the only command, used as the entry point). All English
UI text — menu titles, button labels, prompts, confirmations, success and error
messages — is rendered in the **Unicode sans-serif italic** style (e.g.
`𝘗𝘦𝘯𝘥𝘪𝘯𝘨 𝘔𝘦𝘴𝘴𝘢𝘨𝘦𝘴`, `𝘉𝘢𝘤𝘬`, `𝘊𝘰𝘯𝘧𝘪𝘳𝔪 𝘋𝘦𝘭𝘦𝘵𝘦`). Telegram has no native
"glass" keyboard styling, so this uses standard inline keyboards with the italic
Unicode rendering for a consistent, premium feel.

> User-submitted message content is **never** italicised or otherwise altered —
> only developer-authored UI strings are. Dates, numbers, punctuation and emoji
> in UI text are preserved exactly.

Main menu (inline buttons):

- **➕ Add Message** — Bird asks `Send me the message you want to add to your queue.`
  Your next text message is stored as a pending message for the other user. On
  success: `Message added successfully.` A **Cancel** button aborts the flow.
- **📥 Pending** — opens the Pending Messages management panel (see below).
- **ℹ️ Help** — a short explanation of how Bird works, with a **Menu** button.

### Pending Messages panel

- Lists only the current user's pending (not-yet-delivered) messages, with a
  per-message selection button showing a preview, plus **Prev / Next** pagination
  (8 per page) and a **Back** button. An empty-state message is shown if there
  are none.
- Selecting a message opens its **details** (verbatim text + creation date +
  status) with **Delete** and **Back** buttons.
- **Delete** shows a confirmation prompt with **Confirm Delete** and **Cancel**:
  - Confirm removes the message from the database and the pending queue, then
    shows a success message and refreshes to the menu.
  - Cancel returns to the message details without deleting.
- Ownership and integrity are enforced: every callback re-checks the message id
  against the database. A user can only see/delete their own pending messages;
  stale, foreign, or already-claimed (in-delivery) ids are rejected safely and
  never deleted. Repeated/outdated callbacks are handled idempotently.


## Tech stack

- Python 3.12+
- [aiogram 3.x](https://docs.aiogram.dev/) — Telegram Bot API
- [SQLAlchemy 2.x](https://www.sqlalchemy.org/) (async) + SQLite (`aiosqlite`)
- [APScheduler 3.x](https://apscheduler.readthedocs.io/) — timezone-aware cron
- [pydantic-settings](https://docs.pydantic.dev/latest/pydantic_settings/) — config

No Docker, Redis, PostgreSQL, or Celery. This is intentionally a small bot.

## Installation

```bash
# From the project root
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
# For tests
pip install -r requirements-dev.txt
```

## Configuration

Copy the example env file and fill in real values:

```bash
# Windows
copy .env.example .env
# Linux/macOS
cp .env.example .env
```

`.env`:

```env
BOT_TOKEN=your_bot_token_here
USER_X_ID=123456789
USER_Y_ID=987654321
TIMEZONE=Asia/Tehran
```

| Variable | Required | Description |
|----------|----------|-------------|
| `BOT_TOKEN` | yes | Telegram bot token from BotFather. |
| `USER_X_ID` | yes | Numeric Telegram user ID of user X. |
| `USER_Y_ID` | yes | Numeric Telegram user ID of user Y. |
| `TIMEZONE` | no (default `Asia/Tehran`) | Timezone used for the daily 18:00 delivery. |
| `DATABASE_URL` | no (default `sqlite+aiosqlite:///./bird.db`) | SQLAlchemy async SQLite URL. |
| `DELIVERY_HOUR` / `DELIVERY_MINUTE` | no (default `18` / `0`) | Wall-clock delivery time in `TIMEZONE`. |

Never commit `.env` (it is git-ignored).

### Getting the bot token

1. Message **@BotFather** on Telegram and send `/newbot`.
2. Follow the prompts; BotFather returns an HTTP API token like
   `123456789:AA...`. Put it in `BOT_TOKEN`.

### Getting the two user IDs

Ask each user to message an ID bot (e.g. **@userinfobot**) and note their
numeric ID, then set `USER_X_ID` and `USER_Y_ID`. Only these two IDs are
authorised.

## Running the bot

```bash
# Windows
.venv\Scripts\python -m app.main
# Linux/macOS
.venv/bin/python -m app.main
```

On startup Bird initialises the SQLite database, clears any stale in-flight
claims from a previous run, starts the scheduler, and long-polls Telegram.

## The 18:00 Tehran scheduler

Bird uses APScheduler with an explicit `CronTrigger` set to
`hour=18, minute=0, timezone=Asia/Tehran` (from `TIMEZONE`). The timezone is
set on both the scheduler and the trigger, so the job runs at the correct local
wall-clock time **even if the server is in a different country/timezone**.

## How messages are stored and consumed

Each stored row (`pending_messages` table) contains: `id`, `sender_user_id`,
`recipient_user_id`, `text`, `created_at`, and an internal `claimed_at` used to
reserve a message during an in-flight send.

- **Add**: a message from X is stored as `sender=X, recipient=Y`; from Y as
  `sender=Y, recipient=X`.
- **Deliver**: a random unclaimed row for the direction is claimed, sent, then
  deleted on success. On failure the claim is released so the row is retried.
- **Restart**: rows persist in `bird.db`; stale claims are cleared on startup.

## Running tests

```bash
# Windows
.venv\Scripts\python -m pytest
# Linux/macOS
.venv/bin/python -m pytest
```

The suite covers: adding for either direction, authorization of only the two
fixed users, random selection, delete-on-success, keep-on-failure, one delivery
per direction per run, empty queues, independent per-direction failures, and
persistence across a restart; plus the new italic style, pending-panel listing
and pagination, ownership-checked safe deletion, stale/foreign/in-delivery
handling, and that a deleted message can never be delivered by the scheduler.

## Project structure

```text
bird/
├── app/
│   ├── bot/
│   │   ├── handlers/menu.py      # inline navigation, add-message flow, access control
│   │   ├── handlers/pending.py   # pending panel: list, details, delete+confirm
│   │   ├── handlers/shared.py    # edit_or_answer_safe helper
│   │   ├── keyboards/menu.py     # inline keyboards + callback-data scheme
│   │   ├── filters.py            # authorization filters (message + callback)
│   │   └── text_style.py         # Unicode sans-serif italic for UI text
│   ├── database/                 # SQLAlchemy models, async session, repository
│   ├── scheduler/jobs.py         # timezone-aware daily cron
│   ├── services/delivery.py      # select → send → delete-only-on-success
│   ├── config.py                 # env-based settings
│   └── main.py                   # entrypoint / wiring
├── tests/
├── .env.example
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
└── README.md
```
