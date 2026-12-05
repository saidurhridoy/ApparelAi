# Changelog

## [0.2.0] — Completed technical pack

### Added
- **Structured tech pack on the product** (`products.techpack`): style summary, size matrix,
  colourways, cutting plan, sewing operation bulletin, finishing/packing, quality plan and
  the production material requirement — editable in the app at `/techpack?id=…`.
- **Cutting section**: marker length/efficiency, plies per lay, lays, spreading method,
  relaxation, bundling, fusing, and a per-lay operation list with control points.
  Cutting time is converted to a per-garment figure (lay minutes ÷ pieces per lay).
- **Sewing operation bulletin**: each operation with machine, ISO 4915 stitch class, SPI,
  seam allowance, thread ticket and SAM, plus total SAM, operators, line efficiency,
  pcs/hour, pcs/day and the line hours the order needs.
- **Production material requirement**: fabric, trims, thread, labels and packing with
  qty/garment, wastage %, *gross order quantity*, unit price, cost per pc and cost for the
  order, subtotalled by category.
- **Starter templates** for polo, t-shirt, woven shirt and trouser (9 cutting ops,
  10–22 sewing ops, 5 finishing ops, 10–16 material lines), explicitly labelled as editable
  industry-typical values, never as a buyer standard. Loading over an existing pack needs
  `overwrite: true`.
- **Exports**: full 10-section `techpack_pdf` (with approval/sign-off block) and a
  7-sheet `techpack_excel` workbook.

### Fixed
- Test suite was order-dependent: each module built its own in-memory DB while overriding
  the shared FastAPI dependency, so the last-imported module served every test. All modules
  now share `backend/tests/conftest.py` (42 tests, deterministic).

## [0.1.0] — MVP

### Added
- **Auth**: bcrypt hashing, JWT sessions, login/register/me, password change, inactive
  account blocking, `super_admin` bootstrap script (not self-assignable).
- **Roles & isolation**: individual, factory_admin, merchandiser, designer, team_member,
  super_admin with organisation-scoped product and document access.
- **Tech Pack module**: product CRUD, revisions, duplication, design-reference upload with
  validated image types (≤10 MB), AI draft + human review endpoint, measurements CRUD,
  BOM CRUD.
- **Fabric consumption engine**: knit weight method and woven marker-length method with
  per-size breakdown, pieces-per-width, yards/lbs output, published assumptions and
  formulas, input validation.
- **Costing/FOB engine**: deterministic chain in BDT or USD with cross-currency output,
  direct-CM override, formula disclosure.
- **Documents**: Tech Pack PDF (measurements, BOM, optional fabric and costing sections),
  BOM Excel, measurement Excel, costing Excel with formula sheet and per-size sheet;
  library list/download/duplicate/delete.
- **Frontend**: landing, register, login, dashboard, create product, product spec edit,
  tech pack workspace, fabric calculator (prefill from product measurements), costing
  calculator, library, documents, pricing, profile/settings, admin dashboard, 404/error
  boundaries, responsive navbar.
- **Plans**: all tiers labelled **Free** with no prices shown; plan selection recorded, no
  payment path exists in the app.
- **Security**: per-IP rate limiting, upload validation, audit log, env-only secrets,
  whitelisted AI-apply payloads, safe document filenames.
- **Docs & CI**: README, architecture, API reference, feature docs, deployment guide, test
  plan, roadmap, `.env.example`, PostgreSQL schema, GitHub Actions (pytest + typecheck +
  build).
- **Tests**: 23 pytest cases covering formulas, API flows, AI development-mode guarantees,
  organisation isolation, plan handling and admin guards.

### Added (post-MVP increment)
- **Instant feedback**: public `POST /api/feedback` (no account needed), floating widget on
  every screen with category chips, 1–5 rating and optional contact; honeypot + per-IP
  throttle; admin inbox at `/admin/feedback` with summary counts and status flow.
- **FOB always shown in `$`** with a BDT reference line; costing inputs can still be typed
  in USD or BDT.

### Known limitations
- AI runs in development mode without `OPENAI_API_KEY`.
- Bangla UI strings not yet translated (locale field and selector exist).
- Documents stored on local disk; no object storage yet.
- Plain `create_all` schema creation; Alembic not yet introduced.
- Billing/payment gateway not implemented; no public deployment performed.
