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

The browser only talks to the web app. Every `/api/*` call is rewritten by
`frontend/next.config.js` to the API project, so the UI stays same-origin and CORS
never enters the picture.

## Environment variables

`ai-merchandiser-bd-api`
| Key | Value |
|---|---|
| `DATABASE_URL` | `postgresql://postgres.<ref>:<password>@aws-1-<region>.pooler.supabase.com:6543/postgres?sslmode=require` (transaction pooler) |
| `SECRET_KEY` | random 48-byte URL-safe string (encrypted) |
| `CORS_ORIGINS` | comma-separated extra origins (optional) |
| `RATE_LIMIT_REQUESTS` | requests per IP per window, default `120` |
| `OPENAI_API_KEY` | optional; without it the UI reports AI in development mode |

`ai-merchandiser-bd`
| Key | Value |
|---|---|
| `BACKEND_URL` | `https://ai-merchandiser-bd-api.vercel.app` — must be the **public** API domain, not a per-deployment `*-<hash>-*.vercel.app` host |
| `NEXT_PUBLIC_API_URL` | empty (the `/api` proxy is used) |

## Serverless notes

* `backend/app/database.py` normalises `postgres://` / `postgresql://` to the
  `psycopg` driver and uses `NullPool` under Vercel so no connection is carried
  between invocations.
* Generated PDFs/XLSX are written to `/tmp` **and** stored in Postgres
  (`document_files.data`), so downloads survive a cold start or a fresh instance.
  `GET /api/documents/{id}/download` serves the disk copy when present and falls
  back to the database.
* Tables are created with `Base.metadata.create_all` at import time; the canonical
  DDL lives in `database/schema.sql` and matches the live schema.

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
