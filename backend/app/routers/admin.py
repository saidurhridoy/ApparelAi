from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from .. import models
from ..auth import get_current_user

router = APIRouter(prefix="/api/admin", tags=["admin"])

def _super(user):
    if user.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    return user

@router.get("/stats")
def stats(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    return {
        "users": db.query(models.User).count(),
        "products": db.query(models.Product).count(),
        "documents": db.query(models.Document).count(),
        "organizations": db.query(models.Organization).count(),
    }

@router.get("/users")
def users(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    return [{"id": u.id, "email": u.email, "role": u.role, "organization_id": u.organization_id, "is_active": u.is_active} for u in db.query(models.User).all()]

@router.get("/audit")
def audit(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "details": a.details, "created_at": str(a.created_at)} for a in db.query(models.AuditLog).order_by(models.AuditLog.id.desc()).limit(100).all()]


@router.put("/users/{user_id}/role")
def set_role(user_id: int, payload: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    role = payload.get("role")
    allowed = {"individual", "factory_admin", "merchandiser", "designer", "team_member", "super_admin"}
    if role not in allowed:
        raise HTTPException(400, "Invalid role")
    u = db.query(models.User).filter(models.User.id == user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    u.role = role
    db.add(models.AuditLog(user_id=current_user.id, action="set_role", details=f"User {user_id} -> {role}"))
    db.commit()
    return {"id": u.id, "email": u.email, "role": u.role}


@router.put("/users/{user_id}/active")
def set_active(user_id: int, payload: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    u = db.query(models.User).filter(models.User.id == user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    u.is_active = bool(payload.get("is_active", True))
    db.add(models.AuditLog(user_id=current_user.id, action="set_active", details=f"User {user_id} active={u.is_active}"))
    db.commit()
    return {"id": u.id, "is_active": u.is_active}


@router.get("/organizations")
def organizations(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    rows = db.query(models.Organization).all()
    return [{"id": o.id, "name": o.name, "type": o.type} for o in rows]


@router.get("/feedback")
def feedback_inbox(status: str = None, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    q = db.query(models.Feedback)
    if status:
        q = q.filter(models.Feedback.status == status)
    rows = q.order_by(models.Feedback.id.desc()).limit(200).all()
    return [{"id": f.id, "name": f.name, "contact": f.contact, "category": f.category,
             "rating": f.rating, "message": f.message, "page": f.page, "status": f.status,
             "user_id": f.user_id, "created_at": str(f.created_at)} for f in rows]


@router.get("/feedback/summary")
def feedback_summary(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    rows = db.query(models.Feedback).all()
    by_cat: dict = {}
    by_status: dict = {}
    ratings = []
    for f in rows:
        by_cat[f.category] = by_cat.get(f.category, 0) + 1
        by_status[f.status] = by_status.get(f.status, 0) + 1
        if f.rating:
            ratings.append(f.rating)
    return {"total": len(rows), "unread": by_status.get("new", 0), "by_category": by_cat,
            "by_status": by_status,
            "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None}


@router.put("/feedback/{feedback_id}/status")
def feedback_status(feedback_id: int, payload: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    _super(current_user)
    status = payload.get("status")
    if status not in {"new", "read", "resolved"}:
        raise HTTPException(400, "status must be new, read or resolved")
    f = db.query(models.Feedback).filter(models.Feedback.id == feedback_id).first()
    if not f:
        raise HTTPException(404, "Feedback not found")
    f.status = status
    db.add(models.AuditLog(user_id=current_user.id, action="feedback_status",
                           details=f"Feedback {feedback_id} -> {status}"))
    db.commit()
    return {"id": f.id, "status": f.status}
