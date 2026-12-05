import os
import re
import time
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from .database import engine, Base
from .routers import auth, products, calculators, documents, users, admin, feedback
from .utils import smoke_hook

Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI Merchandiser BD API", version="0.1.0", description="Bangladesh garment merchandising SaaS — tech packs, fabric consumption, costing.")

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
app.include_router(smoke_hook.router)

@app.get("/api/health")
@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "ai-merchandiser-bd",
        "ai_mode": "openai" if os.getenv("OPENAI_API_KEY") else "development",
        "cors_origins": allow_origins,
        "cors_preview_regex": PREVIEW_ORIGIN_REGEX,
    }

@app.get("/")
def root():
    return {"message": "AI Merchandiser BD API", "docs": "/docs", "health": "/health"}
