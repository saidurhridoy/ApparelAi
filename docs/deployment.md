# Operating the app

This repository stays deliberately quiet about where the app is hosted and what the public
domain is. That information is not needed to run the code and is not shared here.

## Shape of a deployment

Two pieces, both stateless:

| Piece | What it is | How it is configured |
|---|---|---|
| API | the FastAPI application in `backend/` (entrypoint `backend/index.py` exports `app`) | environment variables only |
| Web | the Next.js application in `frontend/` | environment variables only |
| Database | any managed PostgreSQL | `DATABASE_URL` |

The browser only ever talks to the web app. The route handler
`frontend/app/api/[...path]/route.ts` forwards every `/api/*` request to the API, so the UI
stays same-origin and CORS never enters the picture.

**Do not replace that handler with a `next.config.js` rewrite.** A rewrite hands the hop to
the platform proxy; when the backend answers slowly the browser receives an HTML crash page
with no JSON, and the UI can only say "a server error has occurred". The route handler
passes the backend status and headers through untouched and turns a failed hop into a
readable JSON 502.

## Environment variables

API

| Key | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL URL with `sslmode=require`; the pooled URL is preferred for serverless |
| `SECRET_KEY` | random 48-byte URL-safe string (encrypted) |
| `CORS_ORIGINS` | comma-separated extra origins, only needed if the API is called cross-origin |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | per-IP limiter |
| `GEMINI_API_KEY` | optional; Google AI Studio key. Without it the UI reports AI in development mode and drafting is unavailable |
| `GEMINI_MODEL` | optional; defaults to `gemini-3.5-flash-lite` (auto-falls back if Google retires it) |
| `DOCUMENTS_DIR` | where generated PDFs/Excel are written; must be a writable path |
| `AUTO_CREATE_SCHEMA` | `1` to create missing tables on boot; leave unset on an ephemeral filesystem |
| `DIAGNOSTIC_KEY` | optional; enables the self-check routes. Leave it **unset** unless you are diagnosing an incident |

Web

| Key | Purpose |
|---|---|
| `BACKEND_URL` | the **stable public** API origin, not a per-deployment preview host |
| `NEXT_PUBLIC_API_URL` | empty (the `/api` proxy is used) |
| `DIAGNOSTIC_KEY` | optional; the same value as the API, enables `GET /api/diag` |

## Serverless notes

* **Run both pieces in one region, next to the database.** Splitting them across regions
  made every request pay two trans-continental hops, which is what pushed product creation
  past the gateway limit. Region pins live in the per-service config files at the
  root of `backend/` and `frontend/`.
* `backend/app/database.py` normalises `postgres://` / `postgresql://` to the `psycopg`
  driver and keeps a **small pool** (`pool_size=2`) in a warm serverless function.
* Documents are written to a temporary directory when the filesystem is read-only; the
  database row is the source of truth and the file is re-rendered on download.

## Schema

The schema is created by SQLAlchemy metadata on first boot when `AUTO_CREATE_SCHEMA` is on.
For a managed database, apply `database/schema.sql` (or let the app create it once, then
turn the flag off). If the platform is ephemeral, never rely on boot-time creation alone.

## Health and diagnostics

| Question | How to answer it |
|---|---|
| Is the API up, and which build? | `GET /api/health` -> `status`, `build`, `db.ok`, `db.latency_ms` |
| Is the database reachable, and how fast? | the same response, or `GET /api/health/db` |
| Does the whole browser flow work end to end? | `GET /api/diag?key=<DIAGNOSTIC_KEY>` — it runs register, login, create, read back and delete through the public origin and reports every step |

Both diagnostic routes answer "Not found" unless `DIAGNOSTIC_KEY` is set and matches.

## Database backups

Take a logical dump on a schedule (`pg_dump`), keep it off the platform, and test a restore
by loading it into a throwaway database and running the test suite against it.
