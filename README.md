# AI Merchandiser BD

**Project home / public URL:** <https://github.com/saidurhridoy/ApparelAi>

A functional, organisation-aware web application for the Bangladesh garment industry:
AI-assisted tech pack generation, deterministic fabric consumption, deterministic FOB
costing, and professional PDF/Excel document exports.

> **Status:** MVP completed and tested locally. The Python test suite passes
> (`pytest backend/tests` → 23 passed) and the Next.js production build succeeds.
> The public URL for this project is the GitHub repository above — no hosted
> deployment exists yet, and no payment or billing has been activated.

---

## Table of contents
1. [What it does](#what-it-does)
2. [Feature status](#feature-status)
3. [Quick start](#quick-start)
4. [Configuration](#configuration)
5. [Architecture](#architecture)
6. [Calculation methods](#calculation-methods)
7. [API](#api)
8. [Roles & data isolation](#roles--data-isolation)
9. [Testing](#testing)
10. [Deployment](#deployment)
11. [Roadmap](#roadmap)
12. [Honesty & limitations](#honesty--limitations)

---

## What it does

| Module | Capability |
|---|---|
| **1 · AI Tech Pack Generator** | Upload sketch/photo → AI draft of *visible* components → human review → measurement chart → BOM → revision tracking → PDF |
| **2 · Fabric Consumption** | Knit weight method & woven marker-length method for polo, t-shirt, shirt, trouser; GSM, width, size breakdown, marker efficiency, wastage |
| **3 · Costing & FOB** | Fabric, trims, CM, print, embroidery, wash, finishing, packing, commercial, wastage, profit → FOB per piece in BDT **and** USD |
| **4 · Document Generator** | Tech Pack PDF, BOM Excel, measurement Excel, costing Excel — saved, downloadable, duplicable, deletable |

Pages: landing, register, login, dashboard, create product, product spec edit, tech pack,
fabric calculator, costing calculator, product library, documents, pricing, profile/settings,
admin dashboard, 404 and error boundaries. Responsive down to 360 px.

## Feature status

| Area | State |
|---|---|
| Auth (bcrypt + JWT), roles, org isolation | ✅ working |
| Products, measurements, BOM, revisions, duplication | ✅ working |
| Fabric consumption engine (knit + woven) | ✅ working, unit-tested against hand calculations |
| Costing/FOB engine (BDT + USD) | ✅ working, unit-tested |
| Tech Pack PDF / BOM / measurement / costing Excel | ✅ working, verified by opening generated files |
| Document library (list/download/duplicate/delete) | ✅ working |
| AI vision (Gemini) | ✅ working when `GEMINI_API_KEY` is set; otherwise clearly-labelled development mode |
| AI tech-pack drafting (Gemini) | ✅ Gemini proposes summary / BOM / cutting / sewing from a photo + brief; human confirms, measurements never drafted |
| Plans & pricing screens | ✅ working; every tier shows **Free**, no payment path exists |
| Admin dashboard (stats, roles, deactivate, audit) | ✅ working (super_admin) |
| Rate limiting | ✅ basic in-memory per-IP limiter |
| Instant feedback (public, no account) | ✅ floating widget + admin inbox |
| Bangla UI | ⚠️ `locale` field + language selector; BN strings not yet translated |
| Public deployment | ❌ not done (needs your hosting approval) |
| Payment gateway | ❌ not done (needs credentials + business authorisation) |

## Quick start

Requirements: Python 3.10+, Node 18+.

```bash
# 1. Backend
cd backend
pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# API docs: http://localhost:8000/docs

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev          # http://localhost:3000
```

The frontend proxies `/api/*` to `http://localhost:8000` (see `next.config.js`), so no CORS
setup is needed for local development.

Create an administrator:

```bash
cd backend
python create_super_admin.py you@example.com 'a-strong-password' "Your Name"
```

## Configuration

Copy `.env.example`. Nothing is required except `SECRET_KEY` in production.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing key (**must** be changed in production) |
| `DATABASE_URL` | `sqlite:///./app.db` by default; PostgreSQL URL in production |
| `CORS_ORIGINS` | comma-separated allowed origins |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | token lifetime (default 1440) |
| `DOCUMENTS_DIR` | where generated files are written |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | per-IP limiter |
| `GEMINI_API_KEY` | Google AI Studio key — enables vision reading **and** tech-pack drafting |
| `GEMINI_MODEL` / `GEMINI_TIMEOUT_SECONDS` | model (default `gemini-3.5-flash-lite`) and per-call timeout |
| `BACKEND_URL` | frontend → backend proxy target |
| `NEXT_PUBLIC_API_URL` | only if the API is served from a different public domain |

No secrets are committed; `.env` files are git-ignored.

## Architecture

```
frontend/            Next.js 14 (App Router) + React 18 + TypeScript + Tailwind
  app/               pages (landing, auth, dashboard, techpack, calculators, library, docs…)
  components/        Navbar, AuthProvider
  lib/api.ts         fetch wrapper, token handling, document download
backend/
  app/main.py        FastAPI app, CORS, rate limiter
  app/models.py      SQLAlchemy models (organizations, users, products, measurements,
                     bom_items, documents, subscriptions, audit_logs)
  app/schemas.py     Pydantic v2 request/response models
  app/auth.py        bcrypt hashing, JWT, role guard
  app/calculators.py deterministic textile engine (pure functions)
  app/ai_service.py  Gemini vision reading + validated normalisation + dev mode
  app/gemini_service.py  full tech-pack drafting (prompt, clamp, merge, provenance)
  app/docs_service.py reportlab PDF + openpyxl Excel
  app/routers/       auth, products, calculators, documents, users, admin
  tests/             pytest suite (23 tests)
database/schema.sql  PostgreSQL DDL
docs/                architecture, API, features, deployment, test plan, roadmap
.github/workflows/ci.yml  pytest + Next.js build on push/PR
```

**Why this stack (requested stack, kept):** Next.js + FastAPI + PostgreSQL + Gemini vision
+ reportlab/openpyxl. Deviations and additions:
* JWT in `localStorage` instead of cookies — simplest cross-origin setup for an SPA; revisit
  with httpOnly cookies + CSRF tokens before public launch.
* In-memory rate limiting instead of Redis — zero-cost for a single instance; swap for Redis
  when scaling horizontally.
* Documents stored on local disk (`DOCUMENTS_DIR`) rather than object storage — free tier
  friendly; migrate to S3-compatible storage for production durability (see deployment doc).

## Calculation methods

### Fabric — knit (t-shirt, polo)
```
area/pc (m²)  = body_len × (chest_flat×2) + 2 × (sleeve_len × sleeve_flat×2)
net kg        = Σ quantity × area × GSM / 1000
required kg   = net kg / (efficiency/100) × (1 + wastage/100)
required m    = required kg × 1000 / (GSM × width_m)
```
### Fabric — woven (shirt, trouser)
```
pieces/width  = floor(fabric_width / (max chest_flat × 2))
length/pc (m) = (body_len × 2 + sleeve_len × 2) / pieces_per_width
net m         = Σ quantity × length/pc
required m    = net m / (efficiency/100) × (1 + wastage/100)
required kg   = required m × width_m × GSM / 1000
```
Both return yards (`×1.09361`) and lbs (`×2.20462`), per-size breakdown, assumptions and
formulas. Shrinkage is **not** included — the UI and the PDF say so explicitly.

### Costing / FOB
```
subtotal = fabric + trims + CM + printing + embroidery + washing + finishing + packing
FOB      = subtotal × (1+commercial%) × (1+wastage%) × (1+profit%)
per piece = FOB / quantity          BDT ⇄ USD via exchange_rate_bdt_per_usd
```
`cm_cost` (direct CM) overrides cutting + sewing when greater than zero.
FOB is always presented in **USD ($)** — the industry quoting currency — with a BDT
reference line for local checking.

## API

Interactive OpenAPI docs at `/docs` on the backend. Summary:

```
POST /api/auth/register | login | change-password      GET /api/auth/me
GET|POST /api/products                                  GET|PUT|DELETE /api/products/{id}
POST /api/products/{id}/duplicate | revise | analyze | analyze/apply
GET|POST /api/products/{id}/measurements                PUT|DELETE …/measurements/{mid}
GET|POST /api/products/{id}/bom                         PUT|DELETE …/bom/{bid}
POST /api/calculators/fabric | costing
GET  /api/documents      POST /api/documents/generate
GET  /api/documents/{id}/download   POST /api/documents/{id}/duplicate   DELETE /api/documents/{id}
GET|PUT /api/users/me    GET /api/users/plans   GET|POST /api/users/subscription/…
GET /api/users/organization | organization/members
GET /api/admin/stats | users | audit | organizations   PUT /api/admin/users/{id}/role | active
POST /api/feedback   GET /api/feedback/mine
GET /api/admin/feedback | feedback/summary   PUT /api/admin/feedback/{id}/status
GET /health
```

Full request/response notes: [`docs/api.md`](docs/api.md).

## Roles & data isolation

`individual`, `factory_admin`, `merchandiser`, `designer`, `team_member`, `super_admin`.
`super_admin` cannot be self-assigned at registration — create it with
`backend/create_super_admin.py`.

Visibility: super_admin → all; organisation member → organisation products; individual →
own products. Unauthorised product access returns 404/403, and document downloads verify
the product's organisation before serving the file.

## Testing

```bash
pip install -r backend/requirements.txt
pytest backend/tests -v        # 23 tests
cd frontend && npm run build   # production build must succeed
```

Coverage: formula correctness against hand calculations, validation errors, auth,
duplicate registration, unauthenticated access, product lifecycle, revisions, document
generation/download/duplicate/delete, AI development mode guarantees, organisation
isolation, plan handling, admin guard. Details in [`docs/test-plan.md`](docs/test-plan.md).

## Deployment

See [`docs/deployment.md`](docs/deployment.md) — Render/Railway (backend) + Vercel
(frontend) + Neon/Supabase (PostgreSQL), all on free tiers. **Nothing has been deployed.**

## Roadmap

See [`docs/roadmap.md`](docs/roadmap.md). Next: approval to deploy, Bangla translations,
payment gateway (SSLCommerz/bKash), object storage for documents, Alembic migrations,
httpOnly-cookie auth + CSRF, email verification and password reset.

## Feedback
A floating **Feedback** button on every screen lets anyone (no account required) send a
message, a bug report, an idea or a rating instantly. It goes to the maintainer's inbox at
`/admin/feedback`. Privacy: no tracking, no cookies, no IP storage — only the text sent.

## Honesty & limitations

* AI runs in **development mode** unless `OPENAI_API_KEY` is set, and the UI states this.
  In development mode no garment type, components or measurements are inferred.
* AI never supplies measurements, fabric composition, GSM, consumption or cost. The API's
  normaliser drops unverifiable fields and always flags the draft for human review.
* Costing and consumption figures come from pure functions with published formulas; no
  language model touches numbers.
* Generated documents carry the revision number and a verification notice, and state that
  the platform does not certify buyer or regulatory compliance.
* All subscription tiers are labelled **Free**. No prices are shown, no card details are
  collected, no charges are made, and no paid feature is locked or unlocked by plan yet.
* This MVP has not had an external security audit. Before a public launch: rotate
  `SECRET_KEY`, use PostgreSQL with backups, move documents to durable storage, add
  httpOnly-cookie sessions, and add email verification / password reset.

## License

See [`LICENSE`](LICENSE).
