# Deployment

The app is **live** on Vercel with a Supabase Postgres database.

| Piece | URL / resource |
|---|---|
| Web app (public) | https://ai-merchandiser-bd.vercel.app |
| API (public) | https://ai-merchandiser-bd-api.vercel.app |
| API docs | https://ai-merchandiser-bd-api.vercel.app/docs |
| Source | https://github.com/saidurhridoy/ApparelAi |
| Database | Supabase project `ai-merchandiser-bd` (`somfbdvsjfrynobuzphf`), ap-southeast-1 |

## Topology

Two Vercel projects deploy from the same repo and branch:

| Vercel project | Root directory | Framework |
|---|---|---|
| `ai-merchandiser-bd` | `frontend` | Next.js |
| `ai-merchandiser-bd-api` | `backend` | FastAPI (`backend/index.py` exports `app`) |

The browser only talks to the web app. Every `/api/*` call is forwarded to the API
project by the route handler `frontend/app/api/[...path]/route.ts`, so the UI stays
same-origin and CORS never enters the picture.

**Do not replace that handler with a `next.config.js` rewrite.** A rewrite hands the
hop to the platform proxy; when the backend answers slowly the browser receives an
HTML `FUNCTION_INVOCATION_FAILED` page with no JSON, and the UI can only say "a
server error has occurred". The route handler passes the backend status and headers
through untouched and turns a failed hop into a readable JSON 502.

## Environment variables

`ai-merchandiser-bd-api`
| Key | Value |
|---|---|
| `DATABASE_URL` | `postgresql://postgres.<ref>:<password>@aws-1-<region>.pooler.supabase.com:6543/postgres?sslmode=require` (transaction pooler) |
| `SECRET_KEY` | random 48-byte URL-safe string (encrypted) |
| `CORS_ORIGINS` | comma-separated extra origins (optional) |
| `RATE_LIMIT_REQUESTS` | requests per IP per window, default `120` |
| `GEMINI_API_KEY` | optional; Google AI Studio key. Without it the UI reports AI in development mode and drafting is unavailable |
| `GEMINI_MODEL` | optional; defaults to `gemini-3.5-flash-lite` (auto-falls back if Google retires it) |
| `AUTO_CREATE_SCHEMA` | `1` to create missing tables on boot; **unset on Vercel** (see below) |
| `DIAGNOSTIC_KEY` | optional; enables `GET /api/health/selfcheck` and `POST /api/health/schema`. Leave it **unset** unless you are diagnosing an incident |

`ai-merchandiser-bd`
| Key | Value |
|---|---|
| `BACKEND_URL` | `https://ai-merchandiser-bd-api.vercel.app` — must be the **public** API domain, not a per-deployment `*-<hash>-*.vercel.app` host |
| `NEXT_PUBLIC_API_URL` | empty (the `/api` proxy is used) |
| `DIAGNOSTIC_KEY` | optional; the same value as the API, enables `GET /api/diag` |

## Serverless notes

* **Both projects run in `sin1`** (`backend/vercel.json`, `frontend/vercel.json`),
  the region of the Supabase pooler. Running them in the default `iad1` made every
  request pay a ~2 s US East -> Singapore hop twice (web -> API, API -> database),
  which is what pushed product creation past the gateway limit.
* `backend/app/database.py` normalises `postgres://` / `postgresql://` to the
  `psycopg` driver and keeps a **small pool** (`pool_size=2`) in a warm serverless
  instance, so the TLS handshake to the pooler is paid once per instance rather
  than on every request.
* **Nothing touches the database while the function is importing.** A connect or a
  `CREATE TABLE` during module init makes the function fail to load, and the
  platform reports that as an opaque `FUNCTION_INVOCATION_FAILED` for whichever
  request happened to be first - the intermittent crash users saw. Schema work is
  `database.ensure_schema()` (never raises) and is opt-in on serverless.
* Generated PDFs/XLSX are written to `/tmp` **and** stored in Postgres
  (`document_files.data`), so downloads survive a cold start or a fresh instance.
  `GET /api/documents/{id}/download` serves the disk copy when present and falls
  back to the database.
* The canonical DDL lives in `database/schema.sql` and matches the live schema. To
  apply it to a deployment, run it as a Supabase migration, or set
  `AUTO_CREATE_SCHEMA=1`, or call `POST /api/health/schema?key=<DIAGNOSTIC_KEY>`.

## Diagnosing a live incident

| Question | Where to look |
|---|---|
| Is the database reachable, and how fast? | `GET https://ai-merchandiser-bd-api.vercel.app/health` -> `db.ok`, `db.latency_ms` (single-digit ms when healthy) |
| Does the whole browser flow work through the public web origin? | `GET https://ai-merchandiser-bd.vercel.app/api/diag?key=<DIAGNOSTIC_KEY>` - unauthenticated write -> JSON 401, register, login, create product, read back; it deletes what it created and reports every step with status and timing |
| Does the API work on its own, bypassing the web proxy? | `GET /api/health/selfcheck?key=<DIAGNOSTIC_KEY>` |
| Which user request broke? | the JSON 500 body carries `error_ref` (8 chars) and `path`; the same ref is in the function log |

## Database

Supabase project `ai-merchandiser-bd`, region `ap-southeast-1`. The schema was applied
as a migration; `database/schema.sql` is the source of truth. Ten tables:
`organizations`, `users`, `products`, `measurements`, `bom_items`, `documents`,
`document_files`, `subscriptions`, `feedback`, `audit_logs`.

## Bootstrap the super admin

The live database already has one:
`admin@aimerchandiserbd.com` / `AdminPass123!` (role `super_admin`, change the password
after the first login). To create another:

```
cd backend && python create_super_admin.py you@example.com 'strong-password' "Your Name"
```

## Local development

```
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload
cd frontend && npm install && npm run dev      # BACKEND_URL defaults to localhost:8000
```

Local dev uses SQLite automatically when `DATABASE_URL` is unset.

## Post-deploy checks

1. `GET /health` → `{"status":"ok","service":"ai-merchandiser-bd","ai_mode":"development"}`.
2. `GET /api/users/plans` → every plan priced `0` and labelled **Free**.
3. Register → login → create product → add measurement → generate Tech Pack PDF.
4. Run fabric and costing calculators; export Excel; download the file twice (the
   second read comes from Postgres).
5. Submit feedback without signing in → appears in the admin inbox.
6. Confirm a second account cannot open the first account's product or document.
