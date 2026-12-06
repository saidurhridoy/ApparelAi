"""TEMPORARY self-test - deleted immediately after the live check."""
import os
import tempfile
import traceback

from fastapi import APIRouter

router = APIRouter(prefix="/api/_diag", tags=["diag"])


@router.get("/pdf")
def pdf_selftest():
    out = os.path.join(tempfile.gettempdir(), "diag_pack.pdf")
    steps = []
    try:
        import PIL
        steps.append(f"pillow {PIL.__version__}")
        import reportlab
        steps.append(f"reportlab {reportlab.Version}")
        from .. import techpack_service as tp
        from ..techpack_pdf import build_technical_pack
        steps.append("import techpack_pdf")
        spec = tp.template("polo", 1200)
        steps.append("template")
        build_technical_pack(out, {"name": "Diag polo", "garment_type": "polo", "revision": 3},
                             [], [], spec)
        steps.append("built")
        with open(out, "rb") as fh:
            data = fh.read()
        return {"verdict": "ok", "steps": steps, "bytes": len(data),
                "pages": data.count(b"/Type /Page\n") + data.count(b"/Type /Page "),
                "starts_pdf": data[:5] == b"%PDF-"}
    except Exception as exc:
        return {"verdict": "failed", "steps": steps,
                "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc()[-1200:]}
