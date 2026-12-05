from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from ..database import get_db
from .. import models, schemas
from ..auth import get_password_hash, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

# super_admin can never be self-assigned through public registration
SELF_SIGNUP_ROLES = {"individual", "factory_admin", "merchandiser", "designer", "team_member"}
MIN_PASSWORD_LENGTH = 8


@router.post("/register", response_model=schemas.UserOut, status_code=201)
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)):
    if payload.role not in SELF_SIGNUP_ROLES:
        raise HTTPException(400, f"Role must be one of: {', '.join(sorted(SELF_SIGNUP_ROLES))}")
    if len(payload.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(400, f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(400, "Email already registered")

    org_id = None
    if payload.organization_name:
        # Joining an existing organization requires an invite from a factory admin —
        # self-service creates a brand new organization only.
        org = models.Organization(name=payload.organization_name, type=payload.organization_type)
        db.add(org); db.commit(); db.refresh(org)
        org_id = org.id

    user = models.User(
        email=payload.email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        organization_id=org_id,
        locale="en",
    )
    db.add(user); db.commit(); db.refresh(user)
    db.add(models.Subscription(user_id=user.id, plan="free", status="active"))
    db.add(models.AuditLog(user_id=user.id, action="register", details=f"Registered as {payload.role}"))
    db.commit()
    return user


@router.post("/login")
def login(payload: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(401, "Invalid credentials")
    if not user.is_active:
        raise HTTPException(403, "Account is deactivated — contact your administrator")
    db.add(models.AuditLog(user_id=user.id, action="login", details="Success"))
    db.commit()
    token = create_access_token({"sub": user.email})
    return {"access_token": token, "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "role": user.role, "full_name": user.full_name,
                     "organization_id": user.organization_id}}


@router.get("/me", response_model=schemas.UserOut)
def me(current_user = Depends(get_current_user)):
    return current_user


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(payload: PasswordChange, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(400, f"New password must be at least {MIN_PASSWORD_LENGTH} characters")
    current_user.hashed_password = get_password_hash(payload.new_password)
    db.add(models.AuditLog(user_id=current_user.id, action="change_password", details="Password updated"))
    db.commit()
    return {"ok": True}
