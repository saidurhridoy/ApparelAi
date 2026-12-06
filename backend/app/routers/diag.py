"""Temporary self-test routes.

Mounted only when DIAG_TOKEN is set, and every route must present that token.
Used to prove a deployment can actually reach Gemini from inside the function
(the build sandbox cannot), then removed again.
"""
import hmac
import os

import httpx
from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["diag"], prefix="/_diag")


def _token() -> str:
    return os.getenv("DIAG_TOKEN") or ""


@router.get("/gemini")
def gemini_probe(request: Request):
    expected = _token()
    if not expected:
        raise HTTPException(404, "Not found")
    if not hmac.compare_digest(request.query_params.get("token", ""), expected):
        raise HTTPException(404, "Not found")

    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (request.query_params.get("model") or os.getenv("GEMINI_MODEL")
             or "gemini-3.5-flash-lite").strip()
    out = {"configured": bool(key), "model": model, "key_shape": None,
           "reachable": False, "status": None, "message": None}
    if key:
        # shape only: a valid AI Studio key starts with AIza (or AQ. for OAuth-style keys)
        out["key_shape"] = {"length": len(key), "prefix": key[:3]}
    if not key:
        return out
    if request.query_params.get("full"):
        # end-to-end: the real drafting path, including JSON mode and clamping
        from .. import gemini_service
        try:
            raw = gemini_service.draft_tech_pack(
                {"name": "Probe overshirt", "garment_type": "shirt"},
                brief="Men's cotton poplin overshirt, camp collar, two chest patch pockets, "
                      "garment wash, 1200 pcs.", quantity=1200)
            out["draft_state"] = raw.get("state")
            out["draft_model"] = raw.get("model")
            out["draft_reason"] = raw.get("reason")
            out["materials"] = len(raw.get("materials") or [])
            out["sewing_ops"] = len((raw.get("sewing") or {}).get("operations") or [])
            out["colourways"] = len(raw.get("colorways") or [])
            out["signatures"] = len(raw.get("design_signatures") or [])
            out["confidence"] = raw.get("confidence")
            out["summary_style"] = (raw.get("summary") or {}).get("style_name")
        except Exception as exc:
            out["draft_reason"] = f"{type(exc).__name__}: {exc}"[:300]
        return out

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": "Reply with the single word: ready"}]}],
            "generationConfig": {"maxOutputTokens": 16, "temperature": 0}}
    try:
        with httpx.Client(timeout=25) as client:
            r = client.post(url, params={"key": key}, json=body)
        out["status"] = r.status_code
        out["reachable"] = True
        if r.status_code == 200:
            cand = (r.json().get("candidates") or [{}])[0]
            text = "".join(p.get("text", "") for p in
                           (cand.get("content") or {}).get("parts") or [])
            out["reply"] = text.strip()[:80]
        else:
            try:
                out["message"] = str(((r.json().get("error") or {}).get("message") or ""))[:300]
            except Exception:
                out["message"] = r.text[:200]
    except Exception as exc:
        out["message"] = f"{type(exc).__name__}: {exc}"[:300]
    return out
