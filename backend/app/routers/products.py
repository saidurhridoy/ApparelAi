from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
from ..database import get_db
from .. import models, schemas
from ..auth import get_current_user
from ..ai_service import analyze_image

router = APIRouter(prefix="/api/products", tags=["products"])

def _scope(db: Session, user):
    """Org isolation: super_admin sees all; org users see org products; individuals see own."""
    q = db.query(models.Product)
    if user.role == "super_admin":
        return q
    if user.organization_id:
        return q.filter(models.Product.organization_id == user.organization_id)
    return q.filter(models.Product.owner_id == user.id)

@router.get("", response_model=List[schemas.ProductOut])
def list_products(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    return _scope(db, current_user).order_by(models.Product.id.desc()).all()

@router.post("", response_model=schemas.ProductOut, status_code=201)
def create_product(payload: schemas.ProductCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = models.Product(name=payload.name, garment_type=payload.garment_type, description=payload.description, status=payload.status, owner_id=current_user.id, organization_id=current_user.organization_id)
    db.add(p); db.commit(); db.refresh(p)
    db.add(models.AuditLog(user_id=current_user.id, action="create_product", details=f"Product {p.id}: {p.name}"))
    db.commit()
    return p

@router.get("/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return p

@router.put("/{product_id}", response_model=schemas.ProductOut)
def update_product(product_id: int, payload: schemas.ProductUpdate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    for k, v in payload.dict(exclude_unset=True).items():
        setattr(p, k, v)
    p.revision += 1
    db.commit(); db.refresh(p)
    return p

@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    db.delete(p); db.commit()
    return {"ok": True}

@router.post("/{product_id}/duplicate", response_model=schemas.ProductOut, status_code=201)
def duplicate_product(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    src = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not src:
        raise HTTPException(404, "Product not found")
    clone = models.Product(name=src.name + " (copy)", garment_type=src.garment_type, description=src.description, status="draft", owner_id=current_user.id, organization_id=current_user.organization_id, revision=1)
    db.add(clone); db.flush()
    for m in src.measurements:
        db.add(models.Measurement(product_id=clone.id, point_of_measure=m.point_of_measure, size=m.size, value_cm=m.value_cm, tolerance_cm=m.tolerance_cm, notes=m.notes))
    for b in src.bom_items:
        db.add(models.BOMItem(product_id=clone.id, item_type=b.item_type, name=b.name, specification=b.specification, quantity_per_unit=b.quantity_per_unit, unit=b.unit))
    db.commit(); db.refresh(clone)
    return clone

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post("/{product_id}/analyze")
async def analyze(product_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    """Upload a design reference. Stores the AI/dev-mode draft on the product for human review."""
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")

    fname = (file.filename or "image.jpg").lower()
    ext = fname.rsplit(".", 1)[-1] if "." in fname else ""
    if file.content_type not in ALLOWED_IMAGE_TYPES and ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(400, "Only JPG, PNG, WEBP or GIF images are accepted")

    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "File too large (max 10 MB)")

    result = analyze_image(content, fname)
    p.ai_analysis = result
    db.add(models.AuditLog(user_id=current_user.id, action="analyze_image",
                           details=f"Product {p.id}: mode={result.get('mode')}"))
    db.commit()
    return result

@router.get("/{product_id}/measurements", response_model=List[schemas.MeasurementOut])
def list_measurements(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return db.query(models.Measurement).filter(models.Measurement.product_id == product_id).all()

@router.post("/{product_id}/measurements", response_model=schemas.MeasurementOut, status_code=201)
def add_measurement(product_id: int, payload: schemas.MeasurementCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    m = models.Measurement(product_id=product_id, **payload.model_dump(exclude_unset=True))
    db.add(m); db.commit(); db.refresh(m)
    return m

@router.get("/{product_id}/bom", response_model=List[schemas.BOMOut])
def list_bom(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return db.query(models.BOMItem).filter(models.BOMItem.product_id == product_id).all()

@router.post("/{product_id}/bom", response_model=schemas.BOMOut, status_code=201)
def add_bom(product_id: int, payload: schemas.BOMCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    b = models.BOMItem(product_id=product_id, **payload.model_dump(exclude_unset=True))
    db.add(b); db.commit(); db.refresh(b)
    return b


@router.put("/{product_id}/measurements/{measurement_id}", response_model=schemas.MeasurementOut)
def update_measurement(product_id: int, measurement_id: int, payload: schemas.MeasurementCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    m = db.query(models.Measurement).filter(models.Measurement.id == measurement_id, models.Measurement.product_id == product_id).first()
    if not m:
        raise HTTPException(404, "Measurement not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    db.commit(); db.refresh(m)
    return m


@router.delete("/{product_id}/measurements/{measurement_id}", status_code=204)
def delete_measurement(product_id: int, measurement_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    m = db.query(models.Measurement).filter(models.Measurement.id == measurement_id, models.Measurement.product_id == product_id).first()
    if not m:
        raise HTTPException(404, "Measurement not found")
    db.delete(m); db.commit()


@router.put("/{product_id}/bom/{bom_id}", response_model=schemas.BOMOut)
def update_bom(product_id: int, bom_id: int, payload: schemas.BOMCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    b = db.query(models.BOMItem).filter(models.BOMItem.id == bom_id, models.BOMItem.product_id == product_id).first()
    if not b:
        raise HTTPException(404, "BOM item not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(b, k, v)
    db.commit(); db.refresh(b)
    return b


@router.delete("/{product_id}/bom/{bom_id}", status_code=204)
def delete_bom(product_id: int, bom_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    b = db.query(models.BOMItem).filter(models.BOMItem.id == bom_id, models.BOMItem.product_id == product_id).first()
    if not b:
        raise HTTPException(404, "BOM item not found")
    db.delete(b); db.commit()


@router.post("/{product_id}/analyze/apply", response_model=schemas.ProductOut)
def apply_ai_analysis(product_id: int, payload: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    """Persist human-confirmed AI results. Only values the user explicitly sends are stored."""
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    allowed = ("mode", "garment_type_guess", "components_detected", "components_needs_review",
               "styling_notes", "observations", "cannot_determine", "confidence", "warning",
               "suggested_measurements", "reviewed_by_user", "reviewed_at", "confirmed_garment_type")
    clean = {k: v for k, v in payload.items() if k in allowed}
    clean["reviewed_by_user"] = True
    if clean.get("confirmed_garment_type"):
        p.garment_type = str(clean["confirmed_garment_type"])[:60]
        p.status = "review"
    p.ai_analysis = clean
    db.commit(); db.refresh(p)
    db.add(models.AuditLog(user_id=current_user.id, action="apply_ai_analysis", details=f"Product {p.id}"))
    db.commit()
    return p


@router.post("/{product_id}/revise", response_model=schemas.ProductOut)
def revise_product(product_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    """Start a new revision: increments revision number and marks the product for review."""
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    p.revision = (p.revision or 1) + 1
    p.status = "review"
    db.add(models.AuditLog(user_id=current_user.id, action="revise_product", details=f"Product {p.id} -> revision {p.revision}"))
    db.commit(); db.refresh(p)
    return p
