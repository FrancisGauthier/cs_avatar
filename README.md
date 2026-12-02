# CS Avatar

CS Avatar is a local web app for displaying Steam profiles and playing with
friends in avatar rooms.

## Run locally

### Prerequisites

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 22.12 or newer and npm
- Docker with Compose, or a PostgreSQL 17+ database
- A [Steam Web API key](https://steamcommunity.com/dev/apikey) for profile
  lookups

### Setup

From the repository root, start the local PostgreSQL database and create your
local environment file:

```powershell
docker compose -f infra/compose.yaml up -d postgres
Copy-Item .env.example .env
```

Edit `.env`: replace `SESSION_SECRET` with a random value of at least 32 bytes
and `STEAM_WEB_API_KEY` with your Steam Web API key. For example, generate a
secret with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Keep `.env` and your API key private; `.env` is ignored by Git.

Install dependencies and apply database migrations:

```powershell
uv sync --extra dev
npm ci
uv run alembic upgrade head
```

### Start the app

Run the backend and frontend in separate terminals, from the repository root.

Terminal 1 - API:

```powershell
uv run uvicorn cs_avatar.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws-ping-interval 20 --ws-ping-timeout 20 --no-access-log
```

Terminal 2 - web app:

```powershell
npm run dev
```

Open <http://127.0.0.1:5173>. The Vite development server proxies API and
WebSocket requests to the backend on port 8000. Sign in with Steam to use
profile and room features.

Stop the database when you are finished:

```powershell
docker compose -f infra/compose.yaml down
```

## Useful checks

```powershell
uv run pytest tests/backend
uv run ruff check src tests
npm run test -- --run
npm run typecheck
npm run build
```

For feature-specific setup and manual scenarios, see the quickstarts in
[`specs/`](./specs/).
