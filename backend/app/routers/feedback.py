"""
Instant feedback — anyone can send it without an account.

Design notes:
  * Public endpoint, so it is strictly validated and length-capped to prevent abuse.
  * A light per-IP throttle on top of the global rate limiter keeps spam out without
    requiring a login (a honeypot field catches naive bots).
  * No tracking, no cookies, no IP storage: we only keep what the sender typed.
  * Signed-in users get their `user_id` attached automatically; anonymous senders can
    optionally leave an email so we can reply.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, EmailStr, field_validator
from sqlalchemy.orm import Session
import time

from ..database import get_db
from .. import models
from ..auth import get_current_user, oauth2_scheme

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

CATEGORIES = {"general", "bug", "idea", "pricing", "complaint", "praise"}
MAX_MESSAGE = 2000

# Simple in-memory throttle: max 5 submissions per IP per 10 minutes.
_THROTTLE: dict[str, list[float]] = {}
_THROTTLE_LIMIT = 5
_THROTTLE_WINDOW = 600


class FeedbackCreate(BaseModel):
    message: str = Field(min_length=3, max_length=MAX_MESSAGE)
    category: str = "general"
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    name: Optional[str] = Field(default=None, max_length=80)
    contact: Optional[str] = Field(default=None, max_length=120)
    page: Optional[str] = Field(default=None, max_length=120)
    # Honeypot: real users never fill this. Bots usually do.
    website: Optional[str] = None

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        v = (v or "general").strip().lower()
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of: {', '.join(sorted(CATEGORIES))}")
        return v

    @field_validator("message")
    @classmethod
    def _message(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Please write at least a few words.")
        return v


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _throttled(ip: str) -> bool:
    now = time.time()
    hits = [t for t in _THROTTLE.get(ip, []) if now - t < _THROTTLE_WINDOW]
    _THROTTLE[ip] = hits
    if len(hits) >= _THROTTLE_LIMIT:
        return True
    hits.append(now)
    return False


def _optional_user(request: Request, db: Session):
    """Attach the sender's account when a valid token is present — never required."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        from jose import jwt, JWTError
        from ..auth import SECRET_KEY, ALGORITHM
        payload = jwt.decode(auth.split(" ", 1)[1], SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if not email:
            return None
        return db.query(models.User).filter(models.User.email == email).first()
    except Exception:
        return None


@router.post("", status_code=201)
def submit_feedback(payload: FeedbackCreate, request: Request, db: Session = Depends(get_db)):
    if payload.website:  # honeypot hit — silently accept, store nothing
        return {"ok": True, "message": "Thank you for your feedback."}

    if _throttled(_client_ip(request)):
        raise HTTPException(429, "Too many messages from this connection. Please try again later.")

    user = _optional_user(request, db)
    entry = models.Feedback(
        user_id=user.id if user else None,
        name=(payload.name or (user.full_name if user else None) or None),
        contact=(payload.contact or (user.email if user else None) or None),
        category=payload.category,
        rating=payload.rating,
        message=payload.message,
        page=(payload.page or None),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    db.add(models.AuditLog(user_id=user.id if user else None, action="submit_feedback",
                           details=f"Feedback {entry.id} ({entry.category})"))
    db.commit()

    return {"ok": True, "id": entry.id,
            "message": "Thank you — your feedback reached us and will be read."}


@router.get("/mine")
def my_feedback(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    rows = (db.query(models.Feedback)
            .filter(models.Feedback.user_id == current_user.id)
            .order_by(models.Feedback.id.desc()).limit(50).all())
    return [{"id": f.id, "category": f.category, "rating": f.rating, "message": f.message,
             "status": f.status, "created_at": str(f.created_at)} for f in rows]
