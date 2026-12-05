"""Feedback API: public submission, validation, honeypot, admin inbox, isolation."""
import os
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.setdefault("RATE_LIMIT_REQUESTS", "100000")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.routers import feedback as feedback_router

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


def _reset_throttle():
    feedback_router._THROTTLE.clear()


def _register_and_login(email, role="individual"):
    """super_admin cannot be self-assigned, so promote directly in the DB."""
    client.post("/api/auth/register", json={"email": email, "password": "secret123"})
    if role != "individual":
        from app import models
        db = TestingSession()
        try:
            u = db.query(models.User).filter(models.User.email == email).first()
            u.role = role
            db.commit()
        finally:
            db.close()
    r = client.post("/api/auth/login", json={"email": email, "password": "secret123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_anonymous_feedback_accepted():
    _reset_throttle()
    r = client.post("/api/feedback", json={
        "message": "Fabric calculator matched our marker, thank you.",
        "category": "praise", "rating": 5, "page": "/calculators/fabric",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["ok"] is True and body["id"] > 0
    # stored without any account
    me = client.get("/api/feedback/mine")
    assert me.status_code == 401


def test_feedback_validation():
    _reset_throttle()
    assert client.post("/api/feedback", json={"message": "x"}).status_code == 422
    assert client.post("/api/feedback", json={"message": "ok message", "category": "spam"}).status_code == 422
    assert client.post("/api/feedback", json={"message": "ok message", "rating": 9}).status_code == 422
    long_message = "a" * 2001
    assert client.post("/api/feedback", json={"message": long_message}).status_code == 422


def test_honeypot_is_silently_dropped():
    _reset_throttle()
    admin_h = _register_and_login("fb_admin1@example.com", role="super_admin")
    before = client.get("/api/admin/feedback", headers=admin_h).json()
    r = client.post("/api/feedback", json={"message": "buy my product", "website": "http://spam.example"})
    assert r.status_code == 201 and r.json()["ok"] is True
    after = client.get("/api/admin/feedback", headers=admin_h).json()
    assert len(after) == len(before), "honeypot submissions must not be stored"


def test_signed_in_feedback_links_account():
    _reset_throttle()
    h = _register_and_login("fb_user@example.com")
    r = client.post("/api/feedback", json={"message": "Please add hoodie consumption."}, headers=h)
    assert r.status_code == 201
    mine = client.get("/api/feedback/mine", headers=h)
    assert mine.status_code == 200
    assert any("hoodie" in f["message"] for f in mine.json())


def test_throttle_blocks_burst():
    _reset_throttle()
    codes = [client.post("/api/feedback", json={"message": f"message number {i}"}).status_code
             for i in range(feedback_router._THROTTLE_LIMIT + 3)]
    assert 201 in codes
    assert 429 in codes
    _reset_throttle()


def test_admin_inbox_and_status_flow():
    _reset_throttle()
    admin_h = _register_and_login("fb_admin2@example.com", role="super_admin")
    client.post("/api/feedback", json={"message": "Costing sheet rounding looks off by a cent.", "category": "bug"})

    inbox = client.get("/api/admin/feedback", headers=admin_h)
    assert inbox.status_code == 200
    target = next(f for f in inbox.json() if f["category"] == "bug")

    r = client.put(f"/api/admin/feedback/{target['id']}/status", json={"status": "resolved"}, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    assert client.put(f"/api/admin/feedback/{target['id']}/status", json={"status": "bogus"}, headers=admin_h).status_code == 400

    summary = client.get("/api/admin/feedback/summary", headers=admin_h).json()
    assert summary["total"] >= 1
    assert summary["by_status"]["resolved"] >= 1


def test_feedback_inbox_is_admin_only():
    _reset_throttle()
    h = _register_and_login("fb_normal@example.com")
    assert client.get("/api/admin/feedback", headers=h).status_code == 403
    assert client.get("/api/admin/feedback/summary", headers=h).status_code == 403
