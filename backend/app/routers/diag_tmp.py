"""TEMPORARY self-test - deleted immediately after the live check."""
import os
import tempfile
import traceback

from fastapi import APIRouter

router = APIRouter(prefix="/api/_diag", tags=["diag"])


@router.get("/pdf")
def pdf_selftest():
    out = os.path.join(tempfile.gettempdir(), "diag_pack.pdf")
    try:
        import reportlab  # noqa: F401
        import PIL  # noqa: F401
        import pypdf
        from .. import techpack_service as tp
        from ..techpack_pdf import build_technical_pack

        spec = tp.template("polo", 1200)
        build_technical_pack(out, {"name": "Diag polo", "garment_type": "polo", "revision": 3},
                             [], [], spec)
        reader = pypdf.PdfReader(out)
        first = reader.pages[0].extract_text() or ""
        return {"verdict": "ok", "bytes": os.path.getsize(out), "pages": len(reader.pages),
                "title_ok": "TECHNICAL PACK" in first,
                "last_footer": (reader.pages[-1].extract_text() or "")[-30:]}
    except Exception as exc:  # report, never raise: a non-2xx body is unreadable
        return {"verdict": "failed", "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc()[-1200:]}
