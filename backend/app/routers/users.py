from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from .. import models, schemas
from ..auth import get_current_user

router = APIRouter(prefix="/api/users", tags=["users"])

PLANS = [
    {"id": "free", "name": "Free", "price_bdt": 0},
    {"id": "starter", "name": "Starter", "price_bdt": 499},
    {"id": "professional", "name": "Professional", "price_bdt": 999},
    {"id": "pro", "name": "Pro", "price_bdt": 1999},
    {"id": "factory", "name": "Factory", "price_bdt": 7500},
    {"id": "buying_house", "name": "Buying House", "price_bdt": 12000},
    {"id": "enterprise", "name": "Enterprise", "price_bdt": None},
]

@router.get("/me", response_model=schemas.UserOut)
def me(current_user = Depends(get_current_user)):
    return current_user

@router.put("/me", response_model=schemas.UserOut)
def update_me(payload: schemas.UserUpdate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, k, v)
    db.commit(); db.refresh(current_user)
    return current_user

@router.get("/plans")
def plans():
    return PLANS

@router.get("/subscription/me")
def my_sub(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    sub = db.query(models.Subscription).filter(models.Subscription.user_id == current_user.id).order_by(models.Subscription.id.desc()).first()
    if not sub:
        return {"plan": "free", "status": "active"}
    return {"plan": sub.plan, "status": sub.status}

@router.get("/organization/members")
def org_members(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if not current_user.organization_id:
        return []
    members = db.query(models.User).filter(models.User.organization_id == current_user.organization_id).all()
    return [{"id": m.id, "email": m.email, "full_name": m.full_name, "role": m.role, "is_active": m.is_active} for m in members]


@router.get("/organization")
def my_organization(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if not current_user.organization_id:
        return {"organization": None}
    org = db.query(models.Organization).filter(models.Organization.id == current_user.organization_id).first()
    if not org:
        return {"organization": None}
    count = db.query(models.User).filter(models.User.organization_id == org.id).count()
    return {"organization": {"id": org.id, "name": org.name, "type": org.type, "members": count}}


@router.post("/subscription/change")
def change_sub(payload: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    plan = payload.get("plan", "free")
    valid = [p["id"] for p in PLANS]
    if plan not in valid:
        raise HTTPException(400, "Invalid plan")
    sub = models.Subscription(user_id=current_user.id, plan=plan, status="active")
    db.add(sub); db.commit()
    return {"plan": plan, "status": "active", "note": "Billing not activated — payment gateway pending. Plan recorded for testing."}
