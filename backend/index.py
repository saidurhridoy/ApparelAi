"""Serverless (ASGI) entrypoint for the AI Merchandiser BD API.

A serverless Python runtime detects an ASGI application exposed at module level (`app`).
We re-export the real FastAPI app from `app/main.py`, so the exact same code runs under
uvicorn locally and as a serverless function in the cloud.

Deployment: the API service's root directory must be `backend`.
"""
from app.main import app  # noqa: F401  (re-exported for the platform)
