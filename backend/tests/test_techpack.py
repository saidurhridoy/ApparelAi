"""Tech pack: template, save, material gross-up, production maths and exports."""
from app import techpack_service as tp

# conftest.py owns the single in-memory DB and the DB dependency override.
from tests.conftest import client  # noqa: F401


def _auth(email):
    client.post("/api/auth/register", json={"email": email, "password": "secret123"})
    tok = client.post("/api/auth/login", json={"email": email, "password": "secret123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _product(h, garment="polo"):
    return client.post("/api/products", json={"name": f"Polo {garment}", "garment_type": garment},
                       headers=h).json()["id"]


# ---------------------------------------------------------------- unit level

def test_every_garment_template_covers_cutting_sewing_and_materials():
    for garment in ("polo", "tshirt", "shirt", "trouser"):
        spec = tp.template(garment, 1000)
        assert spec["cutting"]["operations"], garment
        assert spec["sewing"]["operations"], garment
        assert spec["finishing"]["operations"], garment
        cats = {m["category"] for m in spec["materials"]}
        # the pack must cover fabric + trims + thread + labels + packing
        assert {"fabric", "trim", "thread", "label", "packaging"} <= cats, (garment, cats)
        assert any(m["unit"] == "kg" or m["unit"] == "m" for m in spec["materials"])


def test_material_gross_up_applies_order_qty_and_wastage():
    spec = {
        "summary": {"order_qty": 500},
        "materials": [{"category": "fabric", "item": "Pique", "unit": "kg",
                       "qty_per_pc": 0.3, "wastage_pct": 10, "unit_price_usd": 5.0}],
    }
    plan = tp.material_plan(spec)
    row = plan["rows"][0]
    assert row["net_total"] == 150.0            # 0.3 x 500
    assert row["gross_total"] == 165.0          # +10%
    assert row["cost_total_usd"] == 825.0       # 165 x 5
    assert plan["material_cost_per_pc_usd"] == 1.65


def test_size_matrix_overrides_header_quantity():
    spec = {"summary": {"order_qty": 10},
            "size_breakdown": [{"size": "M", "qty": 300}, {"size": "L", "qty": 200}]}
    assert tp.total_pieces(spec) == 500


def test_cutting_time_is_per_lay_not_per_garment():
    spec = tp.template("polo", 1000)
    prod = tp.production_summary(spec)
    per_lay = sum(o["standard_time_min"] for o in spec["cutting"]["operations"])
    assert prod["cutting_minutes_per_lay"] == round(per_lay, 2)
    assert prod["cutting_minutes_per_pc"] < prod["cutting_minutes_per_lay"]
    assert prod["total_minutes_per_pc"] < 30  # a polo does not take an hour a piece


def test_sam_drives_line_output():
    spec = tp.template("tshirt", 1000)
    prod = tp.production_summary(spec)
    assert prod["sewing_sam_minutes"] > 0
    assert prod["pieces_per_hour"] > 0
    assert prod["line_hours_required"] == round(1000 / prod["pieces_per_hour"], 1)


# ---------------------------------------------------------------- API level

def test_techpack_requires_auth():
    assert client.get("/api/products/1/techpack").status_code == 401


def test_load_save_and_reload_techpack():
    h = _auth("tp_flow@example.com")
    pid = _product(h)

    r = client.get(f"/api/products/{pid}/techpack", headers=h)
    assert r.status_code == 200 and r.json()["techpack"]["materials"] == []

    r = client.post(f"/api/products/{pid}/techpack/template",
                    json={"garment_type": "polo", "quantity": 2000}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["quantity"] == 2000
    assert len(body["materials"]["rows"]) >= 10
    assert body["production"]["sewing_sam_minutes"] > 0

    # loading again must not silently wipe edits
    assert client.post(f"/api/products/{pid}/techpack/template", json={}, headers=h).status_code == 409

    spec = body["techpack"]
    spec["summary"]["buyer"] = "Test Buyer Ltd"
    spec["materials"] = spec["materials"][:3]
    r = client.put(f"/api/products/{pid}/techpack", json={"techpack": spec}, headers=h)
    assert r.status_code == 200
    assert r.json()["techpack"]["summary"]["buyer"] == "Test Buyer Ltd"

    # persisted for the next reader
    again = client.get(f"/api/products/{pid}/techpack", headers=h).json()
    assert again["techpack"]["summary"]["buyer"] == "Test Buyer Ltd"
    assert len(again["materials"]["rows"]) == 3


def test_material_plan_endpoint_uses_override_quantity():
    h = _auth("tp_plan@example.com")
    pid = _product(h, "shirt")
    client.post(f"/api/products/{pid}/techpack/template", json={"quantity": 1000}, headers=h)
    r = client.get(f"/api/products/{pid}/techpack/material-plan?quantity=5000", headers=h)
    assert r.status_code == 200
    assert r.json()["quantity"] == 5000
    assert r.json()["rows"]


def test_export_full_techpack_pdf_and_excel():
    h = _auth("tp_export@example.com")
    pid = _product(h, "polo")
    client.post(f"/api/products/{pid}/techpack/template", json={"quantity": 1000}, headers=h)
    for size in ("S", "M", "L"):
        client.post(f"/api/products/{pid}/measurements",
                    json={"point_of_measure": "Chest", "size": size, "value_cm": 52, "tolerance_cm": 1},
                    headers=h)

    r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": "techpack_pdf"}, headers=h)
    assert r.status_code == 200, r.text
    pdf = client.get(f"/api/documents/{r.json()['id']}/download", headers=h)
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    # must be a real multi-section pack, not a one-page stub
    assert pdf.content.count(b"/Type /Page") >= 3

    r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": "techpack_excel"}, headers=h)
    assert r.status_code == 200, r.text
    xl = client.get(f"/api/documents/{r.json()['id']}/download", headers=h)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"


def test_techpack_excel_requires_a_pack():
    h = _auth("tp_nopack@example.com")
    pid = _product(h, "tshirt")
    r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": "techpack_excel"}, headers=h)
    assert r.status_code == 400
