# colony

The application layer of a distributed system, organized like an ant colony.

## Why this exists

`reliable-redis` is the worker ants — jobs get queued, retried, and tracked. `colony`
is everything around that: the guard ants checking who's allowed in (auth), the
chambers that hold persistent state (Postgres), and the division of labor as the
system grows into separate services. This repo is that layer, built the same way as
`reliable-redis` — naive first, fix the specific gap observed.

## API reference

Run the server, then see `/docs` (Swagger UI) or `/redoc` (ReDoc) for the full list
of endpoints, request/response shapes, and descriptions — generated straight from
the code, so it never goes stale.

## Not built yet

- **Hashed API keys** — keys are stored in plaintext in Postgres. Production stores
  only a hash and shows the key once, at creation.
- **Migrations** — tables are created with `Base.metadata.create_all`; no Alembic yet,
  so schema changes are manual.
- **Job persistence** — job owners and statuses live only in Redis (statuses expire
  via TTL); only foragers (API callers) are in Postgres.
- **Async I/O** — endpoints and DB calls are sync; FastAPI runs them in a thread pool.
  Async comes once load testing shows the pool is the bottleneck.
- **App container** — Postgres, Redis and NGINX run in Docker; colony itself still
  runs on the host.
- **TLS and Redis auth** — NGINX serves plain HTTP and Redis has no password; every
  port is bound to localhost only.
- **Service split** — code is split into modules (`auth.py`, `jobs.py`), a modular
  monolith, but it's still one process and one deploy. Separate services wait for a
  real reason to split.

## Requirements

- Python 3.14, managed with `uv`
- Docker with Compose (Docker Desktop on macOS and Windows)
- A C compiler and `pg_config` (PostgreSQL client libraries) on your `PATH` — `uv sync`
  builds `psycopg[c]` from source against your local libpq. The database itself runs
  in Docker.
- A `.env` file — copy `.env.example` and set `POSTGRES_PASSWORD`

## Quickstart

Clone and install:

```bash
git clone https://github.com/Gagan-Polukonda/colony.git
cd colony
uv sync
```

Create your `.env` and generate a Postgres password:

```bash
cp .env.example .env
openssl rand -hex 32
```

Paste that output in place of `<password>` in `.env`.

Start Postgres, Redis and NGINX, then wait until Postgres and Redis show `(healthy)`:

```bash
docker compose up -d
docker compose ps
```

The `users` schema is created on the first start (`docker/postgres/init`). Create the
tables:

```bash
uv run python -c "from models import Base; from db import engine; Base.metadata.create_all(engine)"
```

Create your first forager (an API caller) and its key:

```bash
KEY=$(openssl rand -hex 32)
docker compose exec -T postgres psql -U colony -d colony -c "INSERT INTO users.foragers (username, api_key) VALUES ('<username>', '$KEY');"
echo "$KEY"
```

Save the printed key — that's your `X-API-Key`.

Run the server:

```bash
uv run uvicorn main:app --reload
```

Optional — only if you want the server to auto-restart when `.env` changes (already covered
by this repo's `uvicorn[standard]` dependency, nothing extra to install):

```bash
uv run uvicorn main:app --reload --reload-include ".env"
```

NGINX listens on `http://127.0.0.1:8080` and forwards to uvicorn on port 8000. Open
`http://127.0.0.1:8080/docs`, click **Authorize**, and paste your key.

Stop everything with `docker compose down`. Data stays in the named volumes; add `-v`
to wipe it.

## How it works

```mermaid
flowchart LR
    A[Request] --> N{NGINX: IP too fast?}
    N -- yes --> R1[429]:::failed
    N -- no --> B{Valid key?}
    B -- no --> C[401]:::failed
    B -- yes --> L{User over limit?}
    L -- yes --> R2[429]:::failed
    L -- no --> D{Route}
    D -- POST /jobs --> E[Queue job, store owner]:::active
    E --> F[200: job id]:::success
    D -- GET /jobs/id --> G{Owns job?}
    G -- no --> H[403]:::failed
    G -- yes --> I[200: status]:::success

    classDef success fill:#d4f4dd,stroke:#2f9e44,color:#1a1a1a
    classDef failed fill:#ffe3e3,stroke:#c92a2a,color:#1a1a1a
    classDef active fill:#fff3bf,stroke:#f08c00,color:#1a1a1a
```

Postgres (`users.foragers`); job owners and statuses live in Redis. Postgres, Redis
and NGINX run in Docker.

### Rate limits

| Layer | Limits by | Default | Stops |
|---|---|---|---|
| NGINX | IP address | 10 requests/s, burst of 20 | Floods of fake keys, before they reach Postgres |
| colony | User | 60 requests per 60s | One user flooding the queue |

The per-user limit is a token bucket that refills steadily. Change it in `.env` with
`RATE_LIMIT_REQUESTS` and `RATE_LIMIT_WINDOW_SECONDS`. If Redis is down, colony returns
`503` with `Retry-After`, because the queue needs Redis too.

## Project structure

```
colony/
├── main.py         # app wiring: Redis lifespan, routers, /health
├── auth.py         # who are you? API key → Postgres lookup (401)
├── ratelimit.py    # how much can you use? token bucket per user (429)
├── jobs.py         # /jobs router: submit + status, ownership check (403)
├── db.py           # SQLAlchemy engine + session factory
├── models.py       # ORM models: users.foragers (API callers)
├── config.py       # typed settings from .env; builds the database URL
├── compose.yaml    # Postgres, Redis and NGINX for local runs
├── docker/
│   ├── nginx/colony.conf             # reverse proxy to uvicorn, per-IP limit
│   ├── postgres/init/01-schemas.sql  # runs once, on the first start
│   └── redis/redis.conf              # AOF persistence
└── .env.example    # required env vars, no real values
```