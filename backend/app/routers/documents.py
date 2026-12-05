import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas
from ..auth import get_current_user
from ..calculators import calculate_fabric_consumption, calculate_costing
from ..docs_service import (OUTPUT_DIR, generate_techpack_pdf, generate_costing_excel,
                            generate_bom_excel, generate_measurement_excel,
                            generate_techpack_doc_pdf, generate_techpack_workbook)

router = APIRouter(prefix="/api/documents", tags=["documents"])

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _persist_bytes(db: Session, doc: models.Document, path: str, ext: str) -> None:
    """Store the generated file in the database.

    Needed on serverless hosts where the filesystem is ephemeral: the disk copy is a
    convenience, the database row is the durable record.
    """
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return
    db.add(models.DocumentFile(
        document_id=doc.id,
        content_type=CONTENT_TYPES.get(ext, "application/octet-stream"),
        size_bytes=len(data),
        data=data,
    ))
    db.commit()


def _serve(db: Session, doc: models.Document):
    """Serve from disk when present, otherwise from the database copy."""
    if doc.file_path and os.path.exists(doc.file_path):
        return FileResponse(doc.file_path, filename=doc.title)
    stored = db.query(models.DocumentFile).filter(models.DocumentFile.document_id == doc.id).first()
    if stored:
        return Response(content=stored.data, media_type=stored.content_type,
                        headers={"Content-Disposition": f'attachment; filename="{doc.title}"'})
    raise HTTPException(404, "File content is no longer available — please regenerate the document.")

ALLOWED_TYPES = {"techpack_pdf", "techpack_excel", "costing_excel", "bom_excel",
                 "measurement_excel"}

# Guardrails so a user cannot request an arbitrarily large export/report.
MAX_FILENAME_LEN = 80


def _visible_docs(db: Session, user):
    """Org isolation: super_admin -> all, org member -> own + org product docs, individual -> own."""
    q = db.query(models.Document)
    if user.role == "super_admin":
        return q
    if user.organization_id:
        org_product_ids = [r[0] for r in db.query(models.Product.id)
                           .filter(models.Product.organization_id == user.organization_id).all()]
        return q.filter((models.Document.owner_id == user.id) |
                        (models.Document.product_id.in_(org_product_ids or [-1])))
    return q.filter(models.Document.owner_id == user.id)


def _get_product_scoped(db: Session, user, product_id: int):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(404, "Product not found")
    if user.role != "super_admin":
        if user.organization_id:
            if product.organization_id != user.organization_id:
                raise HTTPException(403, "Forbidden")
        elif product.owner_id != user.id:
            raise HTTPException(403, "Forbidden")
    return product


def _safe_stem(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (name or "product"))
    cleaned = "_".join(part for part in cleaned.split("_") if part) or "product"
    return cleaned[:MAX_FILENAME_LEN]


@router.get("")
def list_docs(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    docs = _visible_docs(db, current_user).order_by(models.Document.id.desc()).all()
    return [{"id": d.id, "product_id": d.product_id, "doc_type": d.doc_type, "title": d.title,
             "created_at": str(d.created_at)} for d in docs]


@router.post("/generate")
def generate(payload: schemas.DocumentGenerateRequest, db: Session = Depends(get_db),
             current_user=Depends(get_current_user)):
    doc_type = payload.doc_type
    if doc_type not in ALLOWED_TYPES:
        raise HTTPException(400, f"Unknown doc_type. Allowed: {', '.join(sorted(ALLOWED_TYPES))}")

    product = _get_product_scoped(db, current_user, payload.product_id) if payload.product_id else None
    needs_product = doc_type in {"techpack_pdf", "techpack_excel", "bom_excel", "measurement_excel"}
    if needs_product and not product:
        raise HTTPException(400, "product_id is required for this document type")

    measurements, bom = [], []
    if product:
        measurements = [{"point_of_measure": m.point_of_measure, "size": m.size, "value_cm": m.value_cm,
                         "tolerance_cm": m.tolerance_cm, "notes": m.notes}
                        for m in db.query(models.Measurement)
                        .filter(models.Measurement.product_id == product.id).all()]
        bom = [{"item_type": b.item_type, "name": b.name, "specification": b.specification,
                "quantity_per_unit": b.quantity_per_unit, "unit": b.unit}
               for b in db.query(models.BOMItem)
               .filter(models.BOMItem.product_id == product.id).all()]

    product_dict = None
    if product:
        product_dict = {"name": product.name, "garment_type": product.garment_type,
                        "description": product.description, "revision": product.revision,
                        "status": product.status, "id": product.id}

    # Optional calc blocks — validated by the deterministic engine, never trusted blindly.
    fabric_result = costing_result = None
    if payload.fabric:
        try:
            fabric_result = calculate_fabric_consumption(**payload.fabric.model_dump())
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, f"Fabric inputs rejected: {exc}")
    if payload.costing:
        try:
            costing_result = calculate_costing(**payload.costing.model_dump())
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, f"Costing inputs rejected: {exc}")

    stem = _safe_stem(product.name if product else "general")
    ext = "pdf" if doc_type.endswith("_pdf") else "xlsx"
    fname = f"{stem}_{doc_type}_r{product.revision if product else 1}_{current_user.id}.{ext}"
    path = os.path.join(OUTPUT_DIR, fname)

    try:
        if doc_type == "techpack_pdf":
            # The structured pack (cutting + sewing + materials) is the real
            # document. Products created before the pack existed fall back to the
            # older summary PDF rather than exporting an empty shell.
            if product.techpack:
                generate_techpack_doc_pdf(product_dict, measurements, bom, product.techpack, path,
                                          ai_analysis=product.ai_analysis,
                                          fabric=fabric_result, costing=costing_result)
            else:
                generate_techpack_pdf(product_dict, measurements, bom, path,
                                      ai_analysis=product.ai_analysis,
                                      fabric=fabric_result, costing=costing_result)
        elif doc_type == "techpack_excel":
            if not product.techpack:
                raise HTTPException(400, "This product has no tech pack yet - load the starter "
                                         "template on the tech pack page first.")
            generate_techpack_workbook(product_dict, measurements, product.techpack, path)
        elif doc_type == "costing_excel":
            if not costing_result:
                raise HTTPException(400, "Costing inputs are required to generate a costing sheet")
            generate_costing_excel(costing_result, fabric_result, path, product=product_dict)
        elif doc_type == "bom_excel":
            generate_bom_excel(bom, path, product=product_dict)
        elif doc_type == "measurement_excel":
            generate_measurement_excel(measurements, path, product=product_dict)
    except HTTPException:
        raise
    except Exception as exc:  # generation failure should not leak internals
        raise HTTPException(500, f"Document generation failed: {type(exc).__name__}")

    doc = models.Document(product_id=payload.product_id, owner_id=current_user.id,
                          doc_type=doc_type, title=fname, file_path=path)
    db.add(doc)
    db.add(models.AuditLog(user_id=current_user.id, action="generate_document",
                           details=f"{doc_type} for product {payload.product_id or '-'}"))
    db.commit()
    db.refresh(doc)
    _persist_bytes(db, doc, path, ext)
    return {"id": doc.id, "title": doc.title, "doc_type": doc.doc_type,
            "download_url": f"/api/documents/{doc.id}/download"}


@router.get("/{doc_id}/download")
def download(doc_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    doc = _visible_docs(db, current_user).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    if current_user.role != "super_admin" and doc.owner_id != current_user.id:
        allowed = False
        if current_user.organization_id and doc.product_id:
            prod = db.query(models.Product).filter(models.Product.id == doc.product_id).first()
            allowed = bool(prod and prod.organization_id == current_user.organization_id)
        if not allowed:
            raise HTTPException(403, "Forbidden")
    return _serve(db, doc)


@router.post("/{doc_id}/duplicate", status_code=201)
def duplicate_doc(doc_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Save-as: copy an existing generated file into a new document record."""
    import shutil
    doc = _visible_docs(db, current_user).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")

    base, ext = os.path.splitext(doc.title or "document.xlsx")
    ext = ext or ".xlsx"
    new_name = f"{base}_copy{ext}"

    source_bytes = None
    if doc.file_path and os.path.exists(doc.file_path):
        with open(doc.file_path, "rb") as fh:
            source_bytes = fh.read()
    else:
        stored = db.query(models.DocumentFile).filter(models.DocumentFile.document_id == doc.id).first()
        if not stored:
            raise HTTPException(404, "File content is no longer available — please regenerate the document.")
        source_bytes = stored.data

    new_path = os.path.join(OUTPUT_DIR, new_name)
    try:
        with open(new_path, "wb") as fh:
            fh.write(source_bytes)
    except OSError:
        new_path = None

    copy = models.Document(product_id=doc.product_id, owner_id=current_user.id,
                           doc_type=doc.doc_type, title=new_name, file_path=new_path)
    db.add(copy)
    db.add(models.AuditLog(user_id=current_user.id, action="duplicate_document",
                           details=f"Document {doc.id} -> copy"))
    db.commit()
    db.refresh(copy)
    db.add(models.DocumentFile(
        document_id=copy.id,
        content_type=CONTENT_TYPES.get(ext.lstrip("."), "application/octet-stream"),
        size_bytes=len(source_bytes),
        data=source_bytes,
    ))
    db.commit()
    return {"id": copy.id, "title": copy.title, "doc_type": copy.doc_type,
            "download_url": f"/api/documents/{copy.id}/download"}


@router.delete("/{doc_id}", status_code=204)
def delete_doc(doc_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    doc = _visible_docs(db, current_user).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    if current_user.role != "super_admin" and doc.owner_id != current_user.id:
        raise HTTPException(403, "Only the document owner can delete it")
    if doc.file_path and os.path.exists(doc.file_path):
        try:
            os.remove(doc.file_path)
        except OSError:
            pass
    db.delete(doc)
    db.add(models.AuditLog(user_id=current_user.id, action="delete_document", details=f"Document {doc_id}"))
    db.commit()
