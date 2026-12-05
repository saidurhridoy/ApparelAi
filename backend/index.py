"""Vercel Python entrypoint for the AI Merchandiser BD API.

Vercel's Python runtime detects an ASGI application exposed at module level (`app`).
We re-export the real FastAPI app from `app/main.py`, so the exact same code runs under
uvicorn locally and as a serverless function on Vercel.

Deployment: this Vercel project's Root Directory is `backend`.
"""
from app.main import app  # noqa: F401  (re-exported for the platform)
