"""TEMPORARY deployment smoke check (removed after verification).

Runs inside the deployed serverless function, so it exercises exactly the code and the
database the public URL uses: register -> login -> product -> measurement -> BOM ->
fabric -> costing -> document generate/download/duplicate -> feedback -> admin inbox.

It is gated behind the SMOKE_KEY environment variable; without that variable set the
route does not exist at all.
"""
from __future__ import annotations

import os
import secrets
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from fastapi.testclient import TestClient

router = APIRouter(prefix="/api/_smoke", tags=["internal"])

ADMIN_EMAIL = "admin@aimerchandiserbd.com"
ADMIN_PASSWORD = "AdminPass123!"


def _report() -> dict[str, Any]:
    from app.main import app as application

    steps: list[dict[str, Any]] = []
    state: dict[str, Any] = {}

    def step(name: str, ok: bool, detail: Any = None) -> bool:
        entry: dict[str, Any] = {"step": name, "ok": bool(ok)}
        if detail is not None:
            entry["detail"] = detail
        steps.append(entry)
        return ok

    client = TestClient(application)
    suffix = secrets.token_hex(4)
    email = f"qa.{suffix}@aimerchandiserbd.com"
    password = "QaPass123!"

    # --- health ---------------------------------------------------------
    r = client.get("/api/health")
    step("health", r.status_code == 200 and r.json().get("status") == "ok", r.json())

    # --- plans: every tier free, no BDT amounts ------------------------
    r = client.get("/api/users/plans")
    plans = r.json() if r.status_code == 200 else []
    step(
        "plans_all_free",
        r.status_code == 200 and bool(plans) and all(p.get("price_bdt") == 0 for p in plans),
        [(p.get("name"), p.get("price_label")) for p in plans],
    )

    # --- register / login ----------------------------------------------
    r = client.post("/api/auth/register", json={"email": email, "password": password,
                                                "full_name": "QA Robot",
                                                "role": "individual"})
    step("register", r.status_code in (200, 201), r.status_code)

    r = client.post("/api/auth/login", json={"email": email, "password": password})
    token = None
    if r.status_code == 200:
        body = r.json()
        token = body.get("access_token") or body.get("token")
    step("login", bool(token))
    if not token:
        return {"steps": steps, "state": state}
    h = {"Authorization": f"Bearer {token}"}

    r = client.get("/api/auth/me", headers=h)
    step("me", r.status_code == 200, r.json().get("email") if r.status_code == 200 else r.text[:200])

    # --- product --------------------------------------------------------
    r = client.post("/api/products", json={"name": f"QA Polo {suffix}", "garment_type": "polo",
                                           "description": "smoke test"}, headers=h)
    pid = r.json().get("id") if r.status_code in (200, 201) else None
    step("create_product", pid is not None, r.status_code)
    if pid is None:
        return {"steps": steps, "state": state}
    state["product_id"] = pid

    r = client.post(f"/api/products/{pid}/measurements",
                    json={"point_of_measure": "Chest", "size": "M", "value_cm": 52.0,
                          "tolerance_cm": 1.0}, headers=h)
    step("add_measurement", r.status_code in (200, 201), r.status_code)

    r = client.post(f"/api/products/{pid}/bom",
                    json={"item_type": "trim", "name": "Main label",
                          "specification": "woven, 30x50mm",
                          "quantity_per_unit": 1, "unit": "pcs"}, headers=h)
    step("add_bom", r.status_code in (200, 201), r.status_code)

    r = client.get(f"/api/products/{pid}", headers=h)
    step("get_product", r.status_code == 200)

    # --- calculators ----------------------------------------------------
    fabric_payload = {
        "garment_type": "polo", "workflow": "knit", "gsm": 180, "fabric_width_cm": 160,
        "size_breakdown": [{"size": "M", "quantity": 1000}],
        "marker_efficiency_pct": 85, "wastage_pct": 3,
        "body_length_cm": 72, "chest_width_cm": 52, "sleeve_length_cm": 22,
        "sleeve_width_cm": 19,
    }
    r = client.post("/api/calculators/fabric", json=fabric_payload, headers=h)
    step("fabric_calc", r.status_code == 200, r.text[:160])

    r = client.post("/api/calculators/costing", json={
        "fabric_cost_per_kg": 3.2, "fabric_kg": 0.35,
        "trims_cost": 0.45, "cm_cost": 1.10, "commercial_pct": 5,
        "wastage_pct": 3, "profit_pct": 10, "quantity": 1000,
        "currency": "USD", "exchange_rate_bdt_per_usd": 120,
    }, headers=h)
    costing = r.json() if r.status_code == 200 else {}
    usd = costing.get("fob_per_pc_usd") or costing.get("fob_per_piece_usd")
    step("costing_calc_usd", r.status_code == 200 and usd is not None, costing or r.text[:160])

    # --- documents (Postgres durable copy) ------------------------------
    r = client.post("/api/documents/generate", json={
        "product_id": pid, "doc_type": "techpack_pdf",
        "fabric": fabric_payload,
    }, headers=h)
    doc = r.json() if r.status_code in (200, 201) else {}
    did = doc.get("id")
    step("generate_pdf", did is not None, r.status_code)
    if did:
        state["document_id"] = did
        d = client.get(f"/api/documents/{did}/download", headers=h)
        step("download_pdf", d.status_code == 200 and d.content[:5] == b"%PDF-",
             f"{d.status_code} {len(d.content)} bytes")
        d2 = client.get(f"/api/documents/{did}/download", headers=h)
        step("download_pdf_repeat_identical", d2.content == d.content, len(d2.content))
        dup = client.post(f"/api/documents/{did}/duplicate", headers=h)
        step("duplicate_document", dup.status_code in (200, 201), dup.status_code)

    r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": "costing_excel",
                                              "costing": {
                                                  "fabric_cost_per_kg": 3.2, "fabric_kg": 0.35,
                                                  "trims_cost": 0.45, "cm_cost": 1.10,
                                                  "commercial_pct": 5, "wastage_pct": 3,
                                                  "profit_pct": 10, "quantity": 1000,
                                                  "currency": "USD",
                                                  "exchange_rate_bdt_per_usd": 120}},
                    headers=h)
    xid = r.json().get("id") if r.status_code in (200, 201) else None
    step("generate_excel", xid is not None, r.status_code)
    if xid:
        x = client.get(f"/api/documents/{xid}/download", headers=h)
        step("download_excel", x.status_code == 200 and x.content[:2] == b"PK", len(x.content))

    r = client.get("/api/documents", headers=h)
    step("list_documents", r.status_code == 200 and len(r.json()) >= 1, r.status_code)

    # --- anonymous feedback (no login) ---------------------------------
    anon = TestClient(application)
    r = anon.post("/api/feedback", json={"message": f"Smoke test feedback {suffix}",
                                         "category": "praise", "rating": 5,
                                         "name": "QA Robot"})
    fb_id = r.json().get("id") if r.status_code in (200, 201) else None
    step("feedback_anonymous", fb_id is not None, r.status_code)
    state["feedback_id"] = fb_id

    # --- isolation: another user must not see this product --------------
    other = f"qa2.{suffix}@aimerchandiserbd.com"
    client.post("/api/auth/register", json={"email": other, "password": password,
                                            "full_name": "QA Two", "role": "individual"})
    r2 = client.post("/api/auth/login", json={"email": other, "password": password})
    other_token = None
    if r2.status_code == 200:
        b = r2.json()
        other_token = b.get("access_token") or b.get("token")
    if other_token:
        h2 = {"Authorization": f"Bearer {other_token}"}
        r = client.get(f"/api/products/{pid}", headers=h2)
        step("org_isolation", r.status_code in (403, 404), r.status_code)
        r = client.get("/api/admin/stats", headers=h2)
        step("non_admin_blocked", r.status_code == 403, r.status_code)

    # --- admin inbox sees the feedback ---------------------------------
    r = client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    admin_token = None
    if r.status_code == 200:
        b = r.json()
        admin_token = b.get("access_token") or b.get("token")
    step("admin_login", bool(admin_token), r.status_code)
    if admin_token:
        ha = {"Authorization": f"Bearer {admin_token}"}
        r = client.get("/api/admin/stats", headers=ha)
        step("admin_stats", r.status_code == 200, r.json() if r.status_code == 200 else r.status_code)
        r = client.get("/api/admin/feedback/summary", headers=ha)
        step("feedback_summary", r.status_code == 200, r.json() if r.status_code == 200 else r.status_code)
        r = client.get("/api/admin/users", headers=ha)
        step("admin_users", r.status_code == 200)

    state["email"] = email
    return {"steps": steps, "state": state,
            "summary": {"total": len(steps), "failed": [s["step"] for s in steps if not s["ok"]]}}


@router.get("")
def smoke(x_smoke_key: str = Header(default="")):
    expected = os.getenv("SMOKE_KEY", "")
    if not expected or not secrets.compare_digest(x_smoke_key, expected):
        raise HTTPException(status_code=404, detail="Not Found")
    return _report()
