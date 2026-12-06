"""The API must fail loudly and diagnosably, never as a bare platform crash.

A serverless function that raises before FastAPI can handle it answers with
`FUNCTION_INVOCATION_FAILED` and an HTML page. The user sees "A server error has
occurred" with no idea which call broke, and we cannot reproduce it from outside.
These tests pin the behaviour that replaced it.
"""
import pytest

from tests.conftest import client


def test_unhandled_error_returns_json_not_platform_crash():
    from app.main import app
    from fastapi import APIRouter

    probe = APIRouter(prefix="/api/_boom", tags=["test"])

    @probe.get("")
    def boom():
        raise RuntimeError("deliberate explosion")

    app.include_router(probe)
    try:
        r = client.get("/api/_boom")
        assert r.status_code == 500
        body = r.json()
        # A JSON body the UI can show, with a reference the logs can be matched to.
        assert "ref" in body["detail"]
        assert body["error_ref"] and len(body["error_ref"]) == 8
        assert body["path"] == "/api/_boom"
        assert "deliberate explosion" not in r.text  # internals stay in the logs
    finally:
        app.router.routes = [rt for rt in app.router.routes
                             if getattr(rt, "path", "") != "/api/_boom"]


def test_health_reports_build_and_database():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"]["ok"] is True
    assert body["db"]["driver"].startswith("sqlite")  # tests run on sqlite
    assert "build" in body


def test_db_health_endpoint_is_public_and_honest():
    r = client.get("/api/health/db")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_selfcheck_is_hidden_without_a_key():
    assert client.get("/api/health/selfcheck").status_code == 404
    assert client.get("/api/health/selfcheck?key=wrong").status_code == 404


def test_selfcheck_runs_the_real_flow_when_enabled(monkeypatch):
    monkeypatch.setenv("DIAGNOSTIC_KEY", "test-key")
    r = client.get("/api/health/selfcheck?key=test-key")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    steps = [s["step"] for s in body["steps"]]
    assert steps == ["db_connect", "create_user", "create_token", "create_product",
                     "write_audit_log", "cleanup"]

    # the throwaway data must not be left behind
    from app import models
    from tests.conftest import TestingSession
    db = TestingSession()
    try:
        assert db.query(models.User).filter(models.User.email.like("selfcheck+%")).count() == 0
    finally:
        db.close()


def test_feedback_router_is_still_wired():
    """Regression guard: a bad edit once silently dropped the feedback router."""
    assert client.post("/api/feedback", json={"message": "still wired"}).status_code == 201


def test_import_does_no_database_io(monkeypatch):
    """Importing the app must not touch the database.

    A connect or a DDL statement during module init makes the whole function fail
    to load on a serverless platform, and every request it was meant to serve -
    including create-product - comes back as FUNCTION_INVOCATION_FAILED with no
    JSON. That is the crash this suite exists for, so pin the import path: no
    engine.connect(), no metadata.create_all() while modules are being imported.
    """
    import importlib
    import sys

    from sqlalchemy.engine import Engine

    calls = []
    original_connect = Engine.connect

    def tracking_connect(self, *args, **kwargs):
        calls.append("connect")
        return original_connect(self, *args, **kwargs)

    monkeypatch.setattr(Engine, "connect", tracking_connect)
    # Same environment a deployed function sees: serverless, schema managed
    # outside the request path.
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("AUTO_CREATE_SCHEMA", raising=False)

    # Re-import the package the way a cold serverless start would.
    for name in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        sys.modules.pop(name, None)

    importlib.import_module("app.main")

    assert calls == [], f"import opened a database connection: {calls}"


def test_schema_creation_failure_does_not_raise():
    """ensure_schema swallows a broken database; /health reports it instead."""
    from app import database

    class BrokenEngine:
        def connect(self, *a, **k):
            raise RuntimeError("database is down")

    original = database.engine
    try:
        database.engine = BrokenEngine()
        database._schema_checked = False
        assert database.ensure_schema(force=True) is False
    finally:
        database.engine = original
        database._schema_checked = False
