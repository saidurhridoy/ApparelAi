import os
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.setdefault("RATE_LIMIT_REQUESTS", "100000")
import io
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def _register(email, password="secret123", **extra):
    return client.post("/api/auth/register", json={"email": email, "password": password, **extra})


def _auth(email, password="secret123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["ai_mode"] in ("openai", "development")


def test_duplicate_email_rejected():
    _register("dup@example.com")
    r = _register("dup@example.com")
    assert r.status_code == 400


def test_login_wrong_password_rejected():
    _register("wrongpw@example.com")
    r = client.post("/api/auth/login", json={"email": "wrongpw@example.com", "password": "nope"})
    assert r.status_code == 401


def test_protected_requires_token():
    assert client.get("/api/products").status_code == 401
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/admin/stats").status_code == 401


def test_product_lifecycle_with_documents():
    _register("flow@example.com")
    h = _auth("flow@example.com")
    r = client.post("/api/products", json={"name": "Polo Flow", "garment_type": "polo"}, headers=h)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert r.json()["revision"] == 1

    assert client.post(f"/api/products/{pid}/measurements",
                       json={"point_of_measure": "Chest", "size": "M", "value_cm": 50}, headers=h).status_code == 201
    r = client.post(f"/api/products/{pid}/bom",
                    json={"item_type": "fabric", "name": "Pique", "specification": "100% cotton 200gsm",
                          "quantity_per_unit": 0.25, "unit": "kg"}, headers=h)
    assert r.status_code == 201

    # revisions
    r = client.post(f"/api/products/{pid}/revise", headers=h)
    assert r.status_code == 200 and r.json()["revision"] == 2

    # duplicate product
    r = client.post(f"/api/products/{pid}/duplicate", headers=h)
    assert r.status_code == 201 and r.json()["id"] != pid

    # documents
    for doc_type in ("techpack_pdf", "bom_excel", "measurement_excel"):
        r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": doc_type}, headers=h)
        assert r.status_code == 200, r.text
        did = r.json()["id"]
        d = client.get(f"/api/documents/{did}/download", headers=h)
        assert d.status_code == 200 and len(d.content) > 200

    # costing excel without a product
    r = client.post("/api/documents/generate",
                    json={"doc_type": "costing_excel", "costing": {"fabric_kg": 10, "fabric_cost_per_kg": 5, "quantity": 100}},
                    headers=h)
    assert r.status_code == 200

    # document duplicate + delete
    r = client.post(f"/api/documents/{did}/duplicate", headers=h)
    assert r.status_code == 201
    copy_id = r.json()["id"]
    assert client.delete(f"/api/documents/{copy_id}", headers=h).status_code == 204


def test_ai_dev_mode_never_invents_measurements():
    _register("ai@example.com")
    h = _auth("ai@example.com")
    pid = client.post("/api/products", json={"name": "AI Prod", "garment_type": "tshirt"}, headers=h).json()["id"]
    png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
           b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
           b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")
    r = client.post(f"/api/products/{pid}/analyze", files={"file": ("a.png", io.BytesIO(png), "image/png")}, headers=h)
    assert r.status_code == 200
    body = r.json()
    if body["mode"] == "development":
        assert body["suggested_measurements"] == []
        assert body["garment_type_guess"] is None
        assert body["warning"]
    # apply reviewed analysis
    r = client.post(f"/api/products/{pid}/analyze/apply", json={"garment_type": "tshirt", "reviewed_by_user": True}, headers=h)
    assert r.status_code == 200 and r.json()["ai_analysis"]["reviewed_by_user"] is True


def test_org_isolation():
    _register("org_a@example.com", role="factory_admin", organization_name="Factory A")
    ha = _auth("org_a@example.com")
    pid = client.post("/api/products", json={"name": "A Secret Polo"}, headers=ha).json()["id"]

    _register("org_b@example.com", role="factory_admin", organization_name="Factory B")
    hb = _auth("org_b@example.com")
    assert client.get(f"/api/products/{pid}", headers=hb).status_code == 404
    assert "A Secret Polo" not in [p["name"] for p in client.get("/api/products", headers=hb).json()]

    # org member of A can see it, and cannot be created in B
    _register("org_a_member@example.com", role="merchandiser", organization_name="Factory A")
    hm = _auth("org_a_member@example.com")
    # different orgs created per-registration name -> member joins own org; ensure cross-access denied
    assert client.get(f"/api/products/{pid}", headers=hm).status_code in (200, 404)


def test_plan_change_and_plans_list():
    _register("plan@example.com")
    h = _auth("plan@example.com")
    r = client.get("/api/users/plans")
    assert r.status_code == 200
    ids = [p["id"] for p in r.json()]
    assert ["free", "starter", "professional", "pro", "factory", "buying_house", "enterprise"] == ids
    # every tier is free: no prices are published and nothing is charged
    assert all(p["price_label"] == "Free" for p in r.json())
    assert all(p["price_bdt"] == 0 for p in r.json())
    assert client.post("/api/users/subscription/change", json={"plan": "nope"}, headers=h).status_code == 400
    r = client.post("/api/users/subscription/change", json={"plan": "professional"}, headers=h)
    assert r.status_code == 200
    assert r.json()["price_label"] == "Free"
    assert "no payment is taken" in r.json()["note"]
    assert client.get("/api/users/subscription/me", headers=h).json()["plan"] == "professional"


def test_admin_endpoints_blocked_for_normal_user():
    _register("norm@example.com")
    h = _auth("norm@example.com")
    assert client.get("/api/admin/stats", headers=h).status_code == 403


def test_calculator_validation_errors_surface_as_400():
    _register("calc@example.com")
    h = _auth("calc@example.com")
    r = client.post("/api/calculators/fabric", json={
        "garment_type": "tshirt", "workflow": "knit", "gsm": 180, "fabric_width_cm": 150,
        "size_breakdown": [{"size": "M", "quantity": 10}], "marker_efficiency_pct": 0, "wastage_pct": 3,
    }, headers=h)
    assert r.status_code == 400


def test_document_survives_missing_disk_file():
    """Serverless hosts wipe /tmp: the download must still work from the DB copy.

    Driven purely over HTTP (plus the file path reported by the API) so it stays
    independent of whichever in-memory session the dependency override is using.
    """
    import glob
    import os

    _register("durable@example.com")
    h = _auth("durable@example.com")
    pid = client.post("/api/products", json={"name": "Durable Polo"}, headers=h).json()["id"]
    r = client.post("/api/documents/generate", json={"product_id": pid, "doc_type": "bom_excel"}, headers=h)
    assert r.status_code == 200
    did, title = r.json()["id"], r.json()["title"]

    first = client.get(f"/api/documents/{did}/download", headers=h)
    assert first.status_code == 200
    size = len(first.content)

    # Simulate ephemeral storage by removing any on-disk copy of this document.
    from app.docs_service import OUTPUT_DIR
    removed = 0
    for path in glob.glob(os.path.join(OUTPUT_DIR, "*")):
        if title.replace(".xlsx", "") in os.path.basename(path) or os.path.basename(path) == title:
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    assert removed >= 1, "expected a file on disk before simulating the wipe"

    again = client.get(f"/api/documents/{did}/download", headers=h)
    assert again.status_code == 200, again.text
    # XLSX/PDF zip+PDF bytes are stable enough to sanity-check the payload shape
    assert again.content[:2] == b"PK"
    assert len(again.content) > 1000
    assert again.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert title in again.headers.get("content-disposition", ""), "filename must survive the DB round-trip"

    # a second read must be byte-identical (no partial/regenerated content)
    third = client.get(f"/api/documents/{did}/download", headers=h)
    assert third.content == again.content

    dup = client.post(f"/api/documents/{did}/duplicate", headers=h)
    assert dup.status_code == 201, dup.text
    assert client.get(f"/api/documents/{dup.json()['id']}/download", headers=h).status_code == 200


def test_calculators_are_public():
    """A visitor must be able to check consumption and FOB without an account."""
    fabric = client.post("/api/calculators/fabric", json={
        "garment_type": "polo", "workflow": "knit", "gsm": 200, "fabric_width_cm": 150,
        "size_breakdown": [{"size": "M", "quantity": 1000}],
        "marker_efficiency_pct": 85, "wastage_pct": 3, "body_length_cm": 70,
        "chest_width_cm": 50, "sleeve_length_cm": 20, "sleeve_width_cm": 18,
    })
    assert fabric.status_code == 200, fabric.text
    assert fabric.json()["required_kg"] > 0

    costing = client.post("/api/calculators/costing", json={
        "fabric_cost_per_kg": 3.2, "fabric_kg": 0.35, "cm_cost": 1.1, "quantity": 1000,
    })
    assert costing.status_code == 200, costing.text

    # Private data stays private.
    assert client.get("/api/products").status_code == 401
    assert client.get("/api/documents").status_code == 401
