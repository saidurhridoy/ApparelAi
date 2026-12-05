# Database

* `schema.sql` — PostgreSQL DDL for all tables (organizations, users, products,
  measurements, bom_items, documents, subscriptions, audit_logs).
* Development uses SQLite at `backend/app.db` (created automatically).
* Production: set `DATABASE_URL=postgresql://...` and either apply `schema.sql` or let
  SQLAlchemy create tables on first boot.

## Migrations
The MVP relies on `Base.metadata.create_all`. Before the first production schema change,
initialise Alembic:
```bash
cd backend
pip install alembic
alembic init migrations
# set sqlalchemy.url from DATABASE_URL in alembic.ini / env.py
alembic revision --autogenerate -m "initial"
alembic upgrade head
```

## Backups
Free-tier Postgres (Neon/Supabase) supports automated daily backups — enable them and
export a `pg_dump` weekly. Generated documents live in `DOCUMENTS_DIR`; back that path up
(or move to object storage) alongside the database.
