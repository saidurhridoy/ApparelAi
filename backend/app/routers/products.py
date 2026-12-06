from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List
from ..database import get_db
from .. import models, schemas
from ..auth import get_current_user
from ..ai_service import analyze_image
from .. import techpack_service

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


def _reference_thumbnail(content: bytes, max_side: int = 900) -> str | None:
    """Small JPEG data URL kept on the product so the tech pack cover can show the
    uploaded design reference. Downscaled on purpose: the pack is a document, and a
    multi-MB phone photo would bloat every export. Returns None if the file cannot
    be read as an image - the pack then falls back to the drawn flat."""
    try:
        import base64
        import io
        from PIL import Image

        img = Image.open(io.BytesIO(content))
        img = img.convert("RGB")
        img.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{data}"
    except Exception:
        return None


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
    thumb = _reference_thumbnail(content)
    if thumb:
        # kept outside the AI result so a later "apply" cannot drop it
        result["reference_image"] = thumb
        result["reference_image_name"] = (file.filename or "design reference")[:120]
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
    previous = p.ai_analysis or {}
    if previous.get("reference_image") and "reference_image" not in clean:
        clean["reference_image"] = previous["reference_image"]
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


# --------------------------------------------------------------------- tech pack
# The structured tech pack lives on the product so cutting, sewing and material
# planning survive a page reload and land in the exported PDF / Excel.


def _techpack_payload(product):
    spec = techpack_service.normalise(product.techpack)
    qty = techpack_service.total_pieces(spec)
    return {
        "product_id": product.id,
        "name": product.name,
        "garment_type": product.garment_type,
        "revision": product.revision,
        "techpack": spec,
        "quantity": qty,
        "materials": techpack_service.material_plan(spec, qty),
        "production": techpack_service.production_summary(spec, qty),
    }


@router.get("/{product_id}/techpack")
def get_techpack(product_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return _techpack_payload(p)


@router.put("/{product_id}/techpack")
def save_techpack(product_id: int, payload: schemas.TechpackSave, db: Session = Depends(get_db),
                  current_user=Depends(get_current_user)):
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    spec = techpack_service.normalise(payload.techpack)
    p.techpack = spec
    db.add(models.AuditLog(user_id=current_user.id, action="save_techpack",
                           details=f"Product {p.id}: {len(spec.get('materials') or [])} materials"))
    db.commit(); db.refresh(p)
    return _techpack_payload(p)


@router.post("/{product_id}/techpack/template")
def load_template(product_id: int, payload: schemas.TechpackTemplateRequest = None,
                  db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Seed a complete starter pack (cutting, sewing, materials) for the garment type."""
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    if p.techpack and not (payload and payload.overwrite):
        raise HTTPException(409, "This product already has a tech pack. Send overwrite=true to replace it.")

    qty = (payload.quantity if payload else None) or 1000
    spec = techpack_service.template(p.garment_type or (payload.garment_type if payload else None), qty)
    if p.techpack:
        # keep counters the user may have edited (revision notes etc.)
        spec["previous_revision"] = p.techpack.get("summary", {}).get("style_no")
    if not p.garment_type and spec.get("template_garment_type"):
        p.garment_type = spec["template_garment_type"]
    p.techpack = spec
    db.add(models.AuditLog(user_id=current_user.id, action="load_techpack_template",
                           details=f"Product {p.id}: template {spec.get('template_garment_type')}"))
    db.commit(); db.refresh(p)
    return _techpack_payload(p)


@router.post("/{product_id}/techpack/ai-draft")
async def ai_draft_tech_pack(product_id: int, brief: str = Form(""), quantity: int = Form(1000),
                             model: str = Form(""), file: UploadFile = File(None),
                             db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Ask Gemini for a complete pack proposal. Nothing is persisted.

    The proposal is merged over the deterministic starter template so the pack keeps a
    full structure, and it comes back unconfirmed - the user must save it explicitly
    through ``PUT /techpack`` or the AI-draft confirm route below.
    """
    from .. import gemini_service

    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")

    image = None
    image_name = ""
    if file is not None:
        fname = (file.filename or "reference.jpg").lower()
        ext = fname.rsplit(".", 1)[-1] if "." in fname else ""
        if file.content_type not in ALLOWED_IMAGE_TYPES and ext not in ALLOWED_IMAGE_EXT:
            raise HTTPException(400, "Only JPG, PNG, WEBP or GIF images are accepted")
        image = await file.read()
        if not image:
            raise HTTPException(400, "Uploaded file is empty")
        if len(image) > MAX_UPLOAD_BYTES:
            raise HTTPException(400, "File too large (max 10 MB)")
        image_name = file.filename or "design reference"

    qty = max(1, int(quantity or 1000))
    draft = gemini_service.draft_tech_pack(
        {"name": p.name, "garment_type": p.garment_type, "description": p.description},
        brief=brief, quantity=qty, image=image, image_name=image_name,
        model=(model or "").strip() or None)

    if draft.get("state") != "draft":
        db.add(models.AuditLog(user_id=current_user.id, action="techpack_ai_draft_failed",
                               details=f"Product {p.id}: {draft.get('reason', '')[:150]}"))
        db.commit()
        return draft

    garment = draft.get("garment_type") or p.garment_type or "tshirt"
    template = techpack_service.template(p.garment_type or garment, qty)
    spec = gemini_service.merge_into_template(draft, template,
                                              {"name": p.name}, qty)
    db.add(models.AuditLog(user_id=current_user.id, action="techpack_ai_draft",
                           details=f"Product {p.id}: {draft.get('model')} "
                                   f"{len(spec.get('materials') or [])} materials"))
    db.commit()

    return {**draft, "garment_type": garment, "techpack": spec,
            "quantity": qty,
            "materials_plan": techpack_service.material_plan(spec, qty),
            "production": techpack_service.production_summary(spec, qty)}


@router.post("/{product_id}/techpack/ai-draft/confirm")
def confirm_ai_draft(product_id: int, payload: schemas.TechpackSave,
                     db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Persist the reviewed draft and stamp it as human-confirmed."""
    from .. import gemini_service

    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    spec = techpack_service.normalise(payload.techpack)
    provenance = spec.get("ai_provenance")
    if not isinstance(provenance, dict) or provenance.get("source") != "gemini":
        raise HTTPException(400, "This draft carries no AI provenance; save it with PUT /techpack.")
    provenance["reviewed_by_user"] = True
    provenance["reviewed_at"] = gemini_service._now_iso()
    provenance["reviewed_by"] = current_user.id
    spec["ai_provenance"] = provenance
    if spec.get("template_garment_type") is None:
        spec["template_garment_type"] = gemini_service.normalise({}).get("garment_type") or p.garment_type
    p.techpack = spec
    if not p.garment_type:
        p.garment_type = spec.get("template_garment_type") or p.garment_type
    db.add(models.AuditLog(user_id=current_user.id, action="techpack_ai_confirm",
                           details=f"Product {p.id}: model {provenance.get('model')}"))
    db.commit(); db.refresh(p)
    return _techpack_payload(p)


@router.get("/{product_id}/techpack/material-plan")
def material_plan(product_id: int, quantity: int = None, db: Session = Depends(get_db),
                  current_user=Depends(get_current_user)):
    """Gross material requirement for the order (per-piece x qty x wastage)."""
    p = _scope(db, current_user).filter(models.Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    spec = techpack_service.normalise(p.techpack)
    return techpack_service.material_plan(spec, quantity or techpack_service.total_pieces(spec))
