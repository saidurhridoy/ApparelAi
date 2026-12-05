# Deployment guide (free-tier friendly)

Nothing below has been executed for you — these are the steps once you approve hosting.

## 1. Backend (Render / Railway / Fly.io free tier)
```
Build:  pip install -r backend/requirements.txt
Start:  uvicorn app.main:app --host 0.0.0.0 --port $PORT   (working dir: backend)
```
Environment variables:
| Key | Value |
|---|---|
| `SECRET_KEY` | long random string |
| `DATABASE_URL` | PostgreSQL URL (Neon/Supabase free tier) |
| `CORS_ORIGINS` | your frontend URL |
| `DOCUMENTS_DIR` | mounted persistent disk path (e.g. `/var/data/docs`) |
| `OPENAI_API_KEY` | optional |

Note: ephemeral disks lose generated documents on redeploy — mount a disk or switch to
S3-compatible object storage before relying on the document library in production.

## 2. Database
Local dev uses SQLite automatically. For PostgreSQL, create the database and run
`database/schema.sql`, or let SQLAlchemy create the tables on first boot
(`Base.metadata.create_all`). Add Alembic before the first schema change in production.

## 3. Frontend (Vercel)
```
Root directory: frontend
Build: npm run build   Start: npm run start
```
Environment:
| Key | Value |
|---|---|
| `BACKEND_URL` | https://your-backend-host (used by the /api rewrite proxy) |
| `NEXT_PUBLIC_API_URL` | empty (recommended) or the backend URL if proxying is not used |

## 4. Bootstrap the super admin
```
cd backend && python create_super_admin.py you@example.com 'strong-password' "Your Name"
```

## 5. Post-deploy checks
1. `GET /health` returns `{"status":"ok","ai_mode":"development"}` (or `openai`).
2. Register → login → create product → add measurement → generate Tech Pack PDF.
3. Run fabric and costing calculators; export Excel.
4. Confirm a second account cannot open the first account's product or document.
