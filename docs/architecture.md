# Architecture — AI Merchandiser BD

## Overview
Single repository, two deployable apps:

```
Browser ──► Next.js 14 (App Router, RSC where useful)
                │  same-origin /api/* rewrite (no CORS in dev or prod)
                ▼
           FastAPI (uvicorn)
                ├── SQLAlchemy ORM ──► SQLite (dev) / PostgreSQL (prod)
                ├── calculators.py  (pure deterministic functions)
                ├── ai_service.py   (OpenAI vision, optional; dev mode fallback)
                └── docs_service.py (reportlab PDF, openpyxl Excel → DOCUMENTS_DIR)
```

## Key decisions
| Decision | Rationale | Revisit when |
|---|---|---|
| FastAPI + SQLAlchemy | Python is required for reportlab/openpyxl and is ideal for the textile engine; typed Pydantic contracts | — |
| SQLite → Postgres via `DATABASE_URL` | Zero-cost local dev, identical code path | Schema changes → add Alembic |
| JWT in `localStorage` | Simplest cross-origin-free SPA auth | Public launch → httpOnly cookies + CSRF |
| Org-scoped queries in a single `_scope()` helper | One place to audit data isolation | Fine-grained permissions → policy layer |
| Deterministic calculator module, no AI | Figures must be auditable and repeatable | Never |
| Documents on local disk | Free tier friendly | Production → S3-compatible storage |
| In-memory per-IP rate limit | Zero infrastructure cost | Horizontal scaling → Redis |
| Dev-mode AI fallback | Honest behaviour without credentials | Never remove the fallback |

## Request flow — generating a tech pack
1. `POST /api/products` creates the product (owner + organisation stamped).
2. `POST /api/products/{id}/analyze` validates content type/size, calls `ai_service`,
   stores the draft in `products.ai_analysis` and writes an audit entry.
3. `POST /api/products/{id}/analyze/apply` whitelists keys, sets `reviewed_by_user=true`.
4. Measurements/BOM are added by the user; each row is independently editable and deletable.
5. `POST /api/documents/generate` re-runs the deterministic engine on raw calculator inputs,
   writes the file to `DOCUMENTS_DIR`, and records a `documents` row.

## Security posture (MVP)
* bcrypt password hashing; `super_admin` not self-assignable; minimum password length 8.
* JWT expiry (default 24 h); inactive accounts rejected at login and on every request.
* Upload validation: MIME + extension allow-list, 10 MB cap, non-empty body.
* Org isolation enforced in product, document and download queries.
* Rate limiting per IP (configurable window/limit).
* Audit log for register, login, product create/revise, AI apply, document generate/delete.
* Secrets only via environment variables; `.env` git-ignored.
* Gaps to close before launch: httpOnly sessions, CSRF, email verification, password reset,
  object storage, external security review.

## Localisation
`users.locale` (`en` | `bn`) is stored and selectable in the profile. Strings are currently
English; a BN dictionary can be layered in without schema changes.
