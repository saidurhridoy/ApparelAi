# Roadmap

## Phase 1 — Planning ✅
Architecture, database models, API contract, user journeys, roadmap.

## Phase 2 — Foundation ✅
Repository, FastAPI + Next.js skeleton, SQLite/PostgreSQL configuration, JWT auth,
six roles, organisation workspaces, dashboard.

## Phase 3 — Core development ✅
Tech Pack Generator (measurements, BOM, revisions, duplication), fabric consumption
(knit + woven), costing & FOB engine, PDF/Excel exports, document library.

## Phase 4 — AI integration ✅ (development mode)
OpenAI vision with a strict JSON contract, server-side normalisation, human review and
approval endpoint, clear development-mode fallback. **Live AI needs an API key** (#2).

## Phase 5 — Testing ✅
23 pytest cases: formulas vs hand calculations, validation, auth, product lifecycle,
document generation, AI dev-mode guarantees, organisation isolation, plans, admin guard.
Manual QA checklist in `docs/test-plan.md`. CI workflow runs tests + typecheck + build.

## Phase 6 — Deployment ⛔ blocked on approval (#1)
Render/Railway + Vercel + Neon free tier, production `SECRET_KEY`, persistent storage
for documents, custom domain, post-deploy smoke test.

## Post-MVP backlog (GitHub issues)
| # | Item |
|---|---|
| 1 | Deploy MVP: backend + frontend + PostgreSQL (needs approval) |
| 2 | ~~Enable AI vision in production~~ — done: Gemini vision + full pack drafting (`GEMINI_API_KEY`) |
| 3 | Billing: SSLCommerz / bKash (needs merchant account + authorisation) |
| 4 | Bangla interface localisation |
| 5 | Durable S3-compatible document storage |
| 6 | Production hardening: Alembic, cookie sessions, email verification, Redis limits, Sentry |
| 7 | Expand fabric engine (hoodie, jacket, kids, shrinkage input, marker import) |
| 8 | Tech pack depth: construction details, colourways, size grading |
| 9 | Admin & team management: invitations, org settings, usage analytics |

Explicitly out of scope for v1: 3D sampling, CAD pattern generation, ERP integrations.
