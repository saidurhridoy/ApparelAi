# API reference

Base URL: `http://localhost:8000` (frontend proxies `/api/*` to it).
Interactive docs: `/docs` · OpenAPI JSON: `/openapi.json`.

All endpoints except `/health`, `/api/health`, `/api/auth/register`, `/api/auth/login` and
`GET /api/users/plans` require `Authorization: Bearer <jwt>`.

## Auth
| Method | Path | Body / notes |
|---|---|---|
| POST | `/api/auth/register` | `{email, password(≥8), full_name?, role?, organization_name?, organization_type?}` → 201 `UserOut`. Roles allowed: individual, factory_admin, merchandiser, designer, team_member. |
| POST | `/api/auth/login` | `{email, password}` → `{access_token, token_type, user}`; 401 invalid, 403 deactivated. |
| GET | `/api/auth/me` | → `UserOut` |
| POST | `/api/auth/change-password` | `{current_password, new_password(≥8)}` |

## Products
| Method | Path | Notes |
|---|---|---|
| GET | `/api/products` | org-scoped list, newest first |
| POST | `/api/products` | `{name, garment_type?, description?, status?}` → 201 |
| GET/PUT/DELETE | `/api/products/{id}` | PUT accepts name, garment_type, description, status |
| POST | `/api/products/{id}/duplicate` | copies measurements + BOM, revision 1, "(copy)" suffix |
| POST | `/api/products/{id}/revise` | revision +1, status → `review` |
| POST | `/api/products/{id}/analyze` | multipart `file` (jpg/png/webp/gif ≤10 MB) → Gemini or dev-mode draft. A downscaled JPEG of the upload is stored as `ai_analysis.reference_image` (with `reference_image_name`) for the tech pack cover |
| POST | `/api/products/{id}/analyze/apply` | reviewed draft; whitelisted keys; sets `reviewed_by_user` |

Analyze response (both modes):
```json
{
  "mode": "openai" | "development",
  "warning": "string",
  "garment_type_guess": "polo shirt" | null,
  "components_detected": ["collar", "placket", "buttons"],
  "components_needs_review": ["pocket"],
  "styling_notes": "string",
  "observations": ["string"],
  "cannot_determine": ["measurements", "fabric composition", "GSM", "consumption", "cost"],
  "suggested_measurements": [],
  "confidence": 0.0,
  "requires_human_review": true
}
```
Development mode always returns `garment_type_guess: null`, empty `components_detected`
and empty `suggested_measurements`.

## Measurements & BOM
| Method | Path |
|---|---|
| GET/POST | `/api/products/{id}/measurements` |
| PUT/DELETE | `/api/products/{id}/measurements/{measurement_id}` |
| GET/POST | `/api/products/{id}/bom` |
| PUT/DELETE | `/api/products/{id}/bom/{bom_id}` |

`Measurement`: `{point_of_measure, size, value_cm, tolerance_cm, notes}`
`BOM item`: `{item_type, name, specification, quantity_per_unit, unit}`

## Calculators
`POST /api/calculators/fabric`
```json
{
  "garment_type": "polo", "workflow": "knit|woven",
  "gsm": 200, "fabric_width_cm": 150,
  "body_length_cm": 70, "chest_width_cm": 50,
  "sleeve_length_cm": 20, "sleeve_width_cm": 18,
  "marker_efficiency_pct": 85, "wastage_pct": 3,
  "size_breakdown": [{"size": "M", "quantity": 1000,
                      "body_length_cm": null, "chest_width_cm": null,
                      "sleeve_length_cm": null, "sleeve_width_cm": null}]
}
```
Response includes `method`, `net_kg`, `net_m`, `required_kg`, `required_m`,
`required_yards`, `required_lbs`, `per_piece`, `per_piece_unit`, `per_size[]`,
`pieces_per_width`, `assumptions[]`, `formulas[]`. Invalid input → 400 with the engine message.

`POST /api/calculators/costing`
```json
{
  "fabric_kg": 220, "fabric_cost_per_kg": 4.8,
  "fabric_meters": 0, "fabric_cost_per_meter": 0,
  "trims_cost": 180, "cutting_cost": 90, "sewing_cost": 260, "cm_cost": 0,
  "printing_cost": 0, "embroidery_cost": 0, "washing_cost": 0,
  "finishing_cost": 0, "packing_cost": 40,
  "commercial_pct": 5, "wastage_pct": 2, "profit_pct": 12,
  "quantity": 1000, "currency": "USD", "exchange_rate_bdt_per_usd": 122
}
```
Response adds `fob_per_piece`, `fob_per_piece_bdt`, `fob_per_piece_usd`,
`fob_total_bdt`, `fob_total_usd`, `fabric_basis`, `formulas[]`.

## Documents
| Method | Path | Notes |
|---|---|---|
| GET | `/api/documents` | visible to user/org |
| POST | `/api/documents/generate` | `{product_id?, doc_type, costing?, fabric?}`; raw inputs are re-run server-side |
| GET | `/api/products/{id}/techpack` | structured pack + computed material plan and production summary |
| PUT | `/api/products/{id}/techpack` | save the full pack (`{techpack: {...}}`) |
| POST | `/api/products/{id}/techpack/template` | seed a complete starter pack (`{garment_type, quantity, overwrite?}`); 409 if one exists |
| POST | `/api/products/{id}/techpack/ai-draft` | multipart `brief`, `quantity`, optional `file` + `model` → **proposal only** (nothing saved). Returns `state: draft` with `techpack`, `materials_plan`, `production`, `design_signatures`, `cannot_determine`, `confidence`; or `state: unavailable` with `reason` when Gemini cannot be used |
| POST | `/api/products/{id}/techpack/ai-draft/confirm` | `{techpack}` → persists a reviewed draft, stamps `ai_provenance.reviewed_by_user` / `reviewed_at` / `reviewed_by`; 400 if the payload has no Gemini provenance |
| GET | `/api/products/{id}/techpack/material-plan?quantity=` | gross material requirement for a given order quantity |
| GET | `/api/documents/{id}/download` | file stream, auth required |
| POST | `/api/documents/{id}/duplicate` | save-as copy |
| DELETE | `/api/documents/{id}` | owner only |

`doc_type`: `techpack_pdf` | `techpack_excel` | `bom_excel` | `measurement_excel` | `costing_excel`.
`techpack_pdf` renders the full pack (cover, front/back flats with numbered callouts, BOM,
construction bulletin, measurement chart with sample check record, packing/QC and sign-off; the
page count adapts to which sections have data); `techpack_excel` returns the same pack as a 7-sheet workbook and
requires the product to have a saved pack (`400` otherwise).
`costing_excel` requires a `costing` object; `bom_excel`/`measurement_excel` require
`product_id`; `techpack_pdf` accepts optional `fabric` and `costing` blocks to embed.

## Users, plans, admin
| Method | Path | Notes |
|---|---|---|
| GET / PUT | `/api/users/me` | PUT: `{full_name?, locale?}` |
| GET | `/api/users/plans` | public plan catalogue |
| GET | `/api/users/subscription/me` | current plan |
| POST | `/api/users/subscription/change` | `{plan}` → 400 invalid; note states billing inactive |
| GET | `/api/users/organization` | org summary for the caller |
| GET | `/api/users/organization/members` | members of caller's org |
| GET | `/api/admin/stats` · `/users` · `/audit` · `/organizations` | super_admin |
| PUT | `/api/admin/users/{id}/role` · `/active` | super_admin |

## Feedback (public)
| Method | Path | Notes |
|---|---|---|
| POST | `/api/feedback` | **no auth required.** `{message(3-2000), category?, rating?(1-5), name?, contact?, page?, website?(honeypot)}` → 201 `{ok, id, message}` |
| GET | `/api/feedback/mine` | signed-in user's own submissions |
| GET | `/api/admin/feedback?status=` | super_admin inbox |
| GET | `/api/admin/feedback/summary` | totals, unread, per-category counts, average rating |
| PUT | `/api/admin/feedback/{id}/status` | `{status: new\|read\|resolved}` |

Throttle: 5 submissions per IP per 10 minutes. `category` must be one of
`general, bug, idea, pricing, complaint, praise`.

## Health
`GET /health` and `GET /api/health` → `{"status","service","ai_mode","ai_model","cors":{"origins","preview_regex"},"build","db":{"ok","driver","latency_ms"}}`. Hostnames and origins are never echoed.
`build` is the deployed commit, so a stale deployment is visible at a glance.

`GET /api/health/db` → the `db` object on its own.

Diagnostics are off unless `DIAGNOSTIC_KEY` is set (they answer "Not found" without
a matching `?key=`):
| Method | Path | What it proves |
|---|---|---|
| GET | `/api/health/selfcheck?key=` | database connect, user + token creation, product creation, audit log - inside the deployed function |
| POST | `/api/health/schema?key=` | applies `CREATE TABLE IF NOT EXISTS` deliberately and reports failure as JSON |

Unhandled errors answer **JSON** `{detail, error_ref, path}` with status 500 - never
an HTML platform crash page. Quote `error_ref` when reporting a problem.
