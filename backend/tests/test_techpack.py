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


# ---------------------------------------------------------------- PDF layout
def _pdf_pages(path):
    import pypdf
    return [p.extract_text() or "" for p in pypdf.PdfReader(path).pages]


def test_techpack_pdf_is_a_multi_page_reference_document(tmp_path):
    """The exported pack must be the full document, not a one-line summary."""
    from app.techpack_pdf import build_technical_pack

    spec = tp.template("polo", 1000)
    measurements = [{"point_of_measure": "Chest", "size": s, "value_cm": 52 + i,
                     "tolerance_cm": 1.0} for i, s in enumerate(["S", "M", "L"])]
    out = tmp_path / "pack.pdf"
    build_technical_pack(str(out), {"name": "Polo", "garment_type": "polo", "revision": 2},
                         measurements, [], spec)

    pages = _pdf_pages(str(out))
    assert len(pages) >= 5, "cover + sketch + BOM + construction + measurements expected"
    text = "\n".join(pages)
    for needle in ("TECHNICAL PACK", "FRONT", "BACK", "BILL OF MATERIALS",
                   "MEASUREMENT CHART", "APPROVAL AND SIGN-OFF"):
        assert needle in text, needle
    # page numbering must show the real total, not "of 1"
    assert f"Page 1 of {len(pages)}" in pages[0]
    assert f"Page {len(pages)} of {len(pages)}" in pages[-1]


def test_techpack_pdf_says_not_provided_instead_of_inventing(tmp_path):
    from app.techpack_pdf import build_technical_pack

    out = tmp_path / "blank.pdf"
    build_technical_pack(str(out), {"name": "Blank", "garment_type": "shirt", "revision": 1},
                         [], [], {})
    text = "\n".join(_pdf_pages(str(out)))
    assert "not provided" in text
    assert "No measurements entered" in text
    # nothing may be presented as a measured value
    assert "0.0 ±" not in text


def test_techpack_pdf_embeds_the_uploaded_reference_image(tmp_path):
    import base64
    import io

    from PIL import Image

    from app.techpack_pdf import build_technical_pack

    buf = io.BytesIO()
    Image.new("RGB", (120, 90), (200, 40, 40)).save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    out = tmp_path / "with_image.pdf"
    build_technical_pack(str(out), {"name": "Shirt", "garment_type": "shirt", "revision": 1},
                         [], [], tp.template("shirt", 200),
                         ai_analysis={"reference_image": data_url,
                                      "reference_image_name": "front.png",
                                      "mode": "development"})
    reader_pages = _pdf_pages(str(out))
    assert "front.png" in reader_pages[0]
    # an embedded image means the cover page is heavier than a text-only one
    assert len(open(out, "rb").read()) > 20_000


def test_cover_falls_back_to_a_drawn_flat_without_an_upload(tmp_path):
    from app.techpack_pdf import build_technical_pack

    out = tmp_path / "no_image.pdf"
    build_technical_pack(str(out), {"name": "Shirt", "garment_type": "shirt", "revision": 1},
                         [], [], {})
    first = _pdf_pages(str(out))[0]
    assert "Drawn flat" in first


# ---------------------------------------------------------------- API end to end
def test_upload_stores_a_downscaled_reference_image():
    import io

    from PIL import Image

    from tests.conftest import client

    h = _auth("uploader@example.com")
    pid = _product(h, "tshirt")
    buf = io.BytesIO()
    Image.new("RGB", (2400, 1600), (20, 120, 200)).save(buf, format="JPEG")
    resp = client.post(f"/api/products/{pid}/analyze",
                       files={"file": ("ref.jpg", buf.getvalue(), "image/jpeg")}, headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["reference_image"].startswith("data:image/jpeg;base64,")
    # downscaled, not the original multi-MB upload
    assert len(body["reference_image"]) < 900_000

    product = client.get(f"/api/products/{pid}", headers=h).json()
    assert product["ai_analysis"]["reference_image"] == body["reference_image"]


def test_apply_analysis_keeps_the_stored_reference_image():
    from tests.conftest import client

    h = _auth("keeper@example.com")
    pid = _product(h, "polo")
    stored = client.get(f"/api/products/{pid}", headers=h).json()
    # simulate a saved reference from an earlier upload
    from tests.conftest import TestingSession
    from app import models

    db = TestingSession()
    row = db.query(models.Product).filter(models.Product.id == pid).first()
    row.ai_analysis = {"mode": "vision", "reference_image": "data:image/jpeg;base64,AAAA"}
    db.commit()
    db.close()

    resp = client.post(f"/api/products/{pid}/analyze/apply",
                       json={"mode": "vision", "components_detected": ["collar"]}, headers=h)
    assert resp.status_code == 200, resp.text
    assert resp.json()["ai_analysis"]["reference_image"] == "data:image/jpeg;base64,AAAA"
    assert resp.json()["ai_analysis"]["reviewed_by_user"] is True


def test_generated_techpack_download_is_the_multi_page_pdf():
    from tests.conftest import client

    h = _auth("exporter@example.com")
    pid = _product(h, "trouser")
    template = client.post(f"/api/products/{pid}/techpack/template", json={"quantity": 800}, headers=h)
    assert template.status_code == 200, template.text
    body = template.json()
    spec = body.get("techpack") or body
    saved = client.put(f"/api/products/{pid}/techpack", json={"techpack": spec}, headers=h)
    assert saved.status_code in (200, 201), saved.text

    gen = client.post("/api/documents/generate",
                      json={"doc_type": "techpack_pdf", "product_id": pid}, headers=h)
    assert gen.status_code == 200, gen.text
    doc_id = gen.json()["id"]

    pdf = client.get(f"/api/documents/{doc_id}/download", headers=h)
    assert pdf.status_code == 200
    import io

    import pypdf
    reader = pypdf.PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) >= 5
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "TECHNICAL PACK" in text and "FRONT" in text and "BACK" in text
    assert "Page 1 of" in text


def test_garment_aliases_map_to_a_drawable_flat_and_its_callouts():
    from app import flats

    for alias, expected in (("tee", "tshirt"), ("polo shirt", "polo"), ("pants", "trouser"),
                            ("denim", "trouser"), ("jacket", "jacket"), ("tank", "tshirt")):
        assert flats.model_for(alias) == expected, alias
        assert flats.callouts_for(alias), alias
    # every drawable garment must render without raising
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas("/tmp/_flats_smoke.pdf", pagesize=A4)
    for garment in flats.MODELS:
        flats.draw_pair_on(c, 20, 300, 500, 400, garment)
        c.showPage()
    c.save()


def test_swatch_chip_never_overflows_its_own_box():
    """The chip is drawn above the baseline, so the flowable height must cover it.

    It used to declare `size` when there was no caption, and the square then painted
    over the colourway table's header row.
    """
    from app.techpack_pdf import Swatch

    for label in ("", "EN-6320"):
        for size in (9, 11, 20):
            w = Swatch(size, "#4e6b52", label)
            assert w.height >= size + Swatch.CAPTION_H, (size, label, w.height)
            assert w.width == size


def test_no_page_is_left_mostly_empty(tmp_path):
    """A page that holds one small table and 250 mm of white space is not acceptable.

    The order/measurement coverage block used to overflow the cover onto a page of its
    own; this walks the text of every page and fails if one is a sliver.
    """
    import pypdf

    from app.techpack_pdf import build_technical_pack

    spec = tp.template("shirt", 1500)
    spec["colorways"] = [{"name": "Sage", "code": "PANTONE 16-0110", "hex": "#8A9A86",
                          "qty": 900, "notes": "Solid"}]
    spec["size_breakdown"] = [{"size": s, "qty": q} for s, q in
                              zip(["S", "M", "L", "XL"], [300, 500, 400, 300])]
    measurements = [{"point_of_measure": "Chest", "size": s, "value_cm": 55 + i,
                     "tolerance_cm": 1.0} for i, s in enumerate(["S", "M", "L", "XL"])]
    out = tmp_path / "pack.pdf"
    build_technical_pack(str(out), {"name": "Shirt", "garment_type": "shirt", "revision": 1},
                         measurements, [], spec)

    reader = pypdf.PdfReader(str(out))
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        # strip the repeating header + footer so only body content is measured
        body = [ln for ln in text.splitlines()
                if ln.strip() and not ln.startswith("TECH PACK |") and not ln.startswith("Page ")]
        chars = sum(len(ln) for ln in body)
        assert chars > 400, f"page {i} looks empty ({chars} chars of body text): {body[:6]}"


def test_a_pack_with_no_measurements_still_fills_its_pages(tmp_path):
    """A freshly AI-drafted pack has no measurements yet; that must not create slivers."""
    import pypdf

    from app.techpack_pdf import build_technical_pack

    spec = tp.template("shirt", 1200)
    spec["size_breakdown"] = []
    spec["colorways"] = [{"name": "Ecru", "code": "PANTONE 11-0105", "hex": "#EFE6D3",
                          "qty": 0, "notes": "Solid"}]
    out = tmp_path / "no_measurements.pdf"
    build_technical_pack(str(out), {"name": "Shirt", "garment_type": "shirt", "revision": 1},
                         [], [], spec)

    reader = pypdf.PdfReader(str(out))
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        body = [ln for ln in text.splitlines()
                if ln.strip() and not ln.startswith("TECH PACK |") and not ln.startswith("Page ")]
        chars = sum(len(ln) for ln in body)
        assert chars > 400, f"page {i} looks empty ({chars} chars): {body[:5]}"
    # and the honest blanks are still there
    joined = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "Not entered" in joined or "No measurements entered" in joined
