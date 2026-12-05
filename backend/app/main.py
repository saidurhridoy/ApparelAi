import json
import os
import re
import time
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from .database import engine, Base, DATABASE_URL
from .routers import auth, products, calculators, documents, users, admin, feedback

Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI Merchandiser BD API", version="0.1.0", description="Bangladesh garment merchandising SaaS — tech packs, fabric consumption, costing.")

def db_status() -> dict:
    """Cheap connectivity probe used by /health so a broken DATABASE_URL is obvious."""
    import time as _time
    started = _time.time()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"ok": True, "driver": DATABASE_URL.split("://", 1)[0],
                "latency_ms": round((_time.time() - started) * 1000, 1)}
    except Exception as exc:  # never leak the password that may sit in the message
        msg = str(exc).split("\n")[0][:200]
        for secret in ("password", "postgresql://", "postgres://"):
            msg = msg.replace(secret, "[redacted]")
        return {"ok": False, "driver": DATABASE_URL.split("://", 1)[0],
                "error": f"{type(exc).__name__}: {msg}"}


# --- CORS ---------------------------------------------------------------
# Browser traffic normally goes same-origin through the Next.js /api proxy, so CORS
# is a safety net rather than the main path. Sandbox preview hosts
# (https://<port>-<sandbox>.e2b.app) and localhost are allowed out of the box;
# add production domains to CORS_ORIGINS.
PREVIEW_ORIGIN_REGEX = r"^https://[a-z0-9-]+\.e2b\.app$"
_configured_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
allow_origins = list(dict.fromkeys([
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    *_configured_origins,
]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_origin_regex=PREVIEW_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

# --- Lightweight in-memory rate limiting (per IP, sliding window) ---
# Suitable for a single instance. For multi-instance deployments swap for Redis.
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "120"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
_rate_buckets: dict = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.url.path in ("/health", "/api/health", "/docs", "/openapi.json"):
        return await call_next(request)
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = _rate_buckets[ip]
    while bucket and now - bucket[0] > RATE_LIMIT_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_REQUESTS:
        return JSONResponse(status_code=429, content={"detail": "Too many requests — please slow down."})
    bucket.append(now)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(products.router)
app.include_router(calculators.router)
app.include_router(documents.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(feedback.router)


class ErrorShieldMiddleware:
    """Turn any uncaught exception into a JSON 500 instead of a platform crash.

    Starlette's Exception handler sends a response and then re-raises, which on a
    serverless platform can still surface as FUNCTION_INVOCATION_FAILED. This pure
    ASGI middleware catches the error before that, logs the traceback for the
    function logs, and returns a short message with a correlation id the user can
    quote. It must be the outermost middleware (added last).
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        response_started = False

        async def send_wrapper(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:  # noqa: BLE001 - this is the last line of defence
            import logging
            import uuid
            ref = uuid.uuid4().hex[:8]
            path = scope.get("path", "")
            logging.getLogger("ai-merchandiser-bd").exception(
                "Unhandled error ref=%s %s %s", ref, scope.get("method"), path)
            if response_started:
                raise
            body = json.dumps({
                "detail": f"Something went wrong on our side (ref {ref}). "
                          f"Nothing you entered was lost - please try again.",
                "error_ref": ref,
                "path": path,
            }).encode()
            await send({
                "type": "http.response.start",
                "status": 500,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})


app.add_middleware(ErrorShieldMiddleware)


@app.get("/api/health")
@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "ai-merchandiser-bd",
        "ai_mode": "openai" if os.getenv("OPENAI_API_KEY") else "development",
        "cors_origins": allow_origins,
        "cors_preview_regex": PREVIEW_ORIGIN_REGEX,
        "build": os.getenv("VERCEL_GIT_COMMIT_SHA", "local")[:7],
        "db": db_status(),
    }

@app.get("/api/health/db")
def db_health():
    """Direct database probe - answers 'is Postgres reachable with these settings'."""
    return db_status()


@app.get("/api/health/selfcheck")
def selfcheck(key: str = ""):
    """Run the exact flow the browser uses, inside the deployed function.

    This exists because a platform-level crash (FUNCTION_INVOCATION_FAILED) reaches
    the browser as an HTML page with no detail, which makes a live incident
    impossible to diagnose from the outside. Disabled unless DIAGNOSTIC_KEY is set,
    and it cleans up the throwaway user it creates.
    """
    import traceback as _tb

    expected = os.getenv("DIAGNOSTIC_KEY")
    if not expected or key != expected:
        raise HTTPException(status_code=404, detail="Not found")

    from .database import SessionLocal
    from . import models
    from .auth import get_password_hash, create_access_token
    import uuid

    steps = []
    email = f"selfcheck+{uuid.uuid4().hex[:8]}@example.com"
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        steps.append({"step": "db_connect", "ok": True})

        user = models.User(email=email, hashed_password=get_password_hash("SelfCheck123"),
                           role="individual", is_active=True, locale="en")
        db.add(user); db.commit(); db.refresh(user)
        steps.append({"step": "create_user", "ok": True})

        token = create_access_token({"sub": email})
        steps.append({"step": "create_token", "ok": bool(token)})

        product = models.Product(name="Self check", garment_type="polo", owner_id=user.id, revision=1,
                                 status="draft", techpack={"summary": {"style_no": "SELF"}})
        db.add(product); db.commit(); db.refresh(product)
        steps.append({"step": "create_product", "ok": True, "id": product.id})

        db.add(models.AuditLog(user_id=user.id, action="selfcheck", details="api self check"))
        db.commit()
        steps.append({"step": "write_audit_log", "ok": True})

        db.query(models.Product).filter(models.Product.id == product.id).delete()
        db.query(models.AuditLog).filter(models.AuditLog.user_id == user.id).delete()
        db.query(models.User).filter(models.User.id == user.id).delete()
        db.commit()
        steps.append({"step": "cleanup", "ok": True})
        return {"ok": True, "build": os.getenv("VERCEL_GIT_COMMIT_SHA", "local")[:7], "steps": steps}
    except Exception as exc:
        db.rollback()
        return JSONResponse(status_code=500, content={
            "ok": False,
            "build": os.getenv("VERCEL_GIT_COMMIT_SHA", "local")[:7],
            "steps": steps,
            "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            "traceback": _tb.format_exc()[-1500:],
        })
    finally:
        db.close()


@app.get("/")
def root():
    return {"message": "AI Merchandiser BD API", "docs": "/docs", "health": "/health"}
