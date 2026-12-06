"""TEMPORARY self-test - deleted immediately after the live check.

Renders the tech pack inside the deployed function so we can prove reportlab,
Pillow and the drawing code all work in the Lambda runtime.
"""
import os
import tempfile

from fastapi import APIRouter

from .. import techpack_service as tp
from ..techpack_pdf import build_technical_pack

router = APIRouter(prefix="/api/_diag", tags=["diag"])


@router.get("/pdf")
def pdf_selftest():
    out = os.path.join(tempfile.gettempdir(), "diag_pack.pdf")
    spec = tp.template("polo", 1200)
    product = {"name": "Diag polo", "garment_type": "polo", "revision": 3}
    build_technical_pack(out, product, [], [], spec)
    import pypdf
    reader = pypdf.PdfReader(out)
    first = reader.pages[0].extract_text() or ""
    return {"bytes": os.path.getsize(out), "pages": len(reader.pages),
            "page1_has_title": "TECHNICAL PACK" in first,
            "last_footer": (reader.pages[-1].extract_text() or "")[-40:]}
