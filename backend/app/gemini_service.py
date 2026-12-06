"""Gemini-backed tech pack drafting.

The model reads the design reference (photo or sketch) plus whatever style brief
the merchandiser typed, and proposes a *complete* structured pack: summary,
colourways, material requirement, cutting plan, sewing bulletin, finishing and
quality plan. Measurements are deliberately excluded - a model cannot measure a
garment, so the measurement chart stays human-entered.

Honesty contract (the same one the rest of the app keeps):

* The draft is never written to the product by the model. It comes back as a
  proposal, is merged against the deterministic starter template in
  ``techpack_service.template`` (so structural keys the model omits survive), and
  is only persisted when a human presses "Use this draft".
* Every proposal carries ``ai_generated`` markers: a provenance block in the
  pack itself and the unconfirmed flag the PDF renders, so a factory never reads
  a guessed value as a buyer standard.
* No key, no network, or a refused/blocked response -> ``state: "unavailable"``
  with the reason. Numbers are never invented locally to fill the gap.

Only the Gemini REST API is used (no SDK), because the deployed function is a
slim Lambda where every extra dependency costs cold-start time.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

import httpx

DEFAULT_MODEL = "gemini-3.5-flash-lite"
# Google retires models out from under API keys ("no longer available to new users").
# When the configured model answers 404 we retry down this list instead of failing the
# user's drafting request, and report which model actually answered.
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest")
API_ROOT = (os.getenv("GEMINI_API_BASE") or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
DEFAULT_TIMEOUT = 60.0

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                "webp": "image/webp", "gif": "image/gif"}

GARMENTS = ("polo", "tshirt", "shirt", "trouser")

# What the model is allowed to return. Anything else is dropped before the draft
# reaches the app, so a hallucinated key cannot leak into the renderer.
_PACK_KEYS = ("summary", "colorways", "materials", "cutting", "sewing", "finishing",
              "packing", "qc", "size_breakdown")

SYSTEM_PROMPT = """You are a senior garment technical designer and merchandiser in Bangladesh
preparing a factory-ready technical pack. You work from a design reference image and the
merchandiser's brief.

Return ONE JSON object and nothing else, with these keys:

{
  "garment_type": "polo" | "tshirt" | "shirt" | "trouser" | null,
  "summary": {
    "style_name": string, "buyer": string|null, "season": string|null,
    "fabric_main": string, "gsm": number|null, "wash": string|null,
    "packing_method": string|null, "size_range": string|null,
    "remarks": string
  },
  "design_signatures": [{"detail": string, "specification": string}],
  "colorways": [{"name": string, "code": string, "hex": "#RRGGBB",
                 "notes": string}],
  "materials": [{"category": "fabric"|"trim"|"thread"|"label"|"packaging",
                 "item": string, "specification": string, "unit": string,
                 "qty_per_pc": number, "wastage_pct": number}],
  "cutting": {"operations": [{"operation": string, "equipment": string,
                              "standard_time_min": number,
                              "control_point": string}]},
  "sewing": {"operators": number, "line_efficiency_pct": number,
             "operations": [{"operation": string, "machine": string,
                             "stitch_class": string, "spi": string,
                             "seam_allowance_mm": string, "thread": string,
                             "sam_min": number, "remarks": string}]},
  "finishing": {"operations": [{"operation": string, "machine": string,
                                "sam_min": number}]},
  "qc": {"inline_aql": string, "final_aql": string, "critical_defects": string,
         "points": [string]},
  "cannot_determine": [string],
  "confidence": number
}

Hard rules:
1. NEVER output measurements, point-of-measure values, tolerances or size grading. That
   table is filled in by a human who measured the sample. If the brief asks for them, list
   them under cannot_determine instead.
2. Read the image for garment type, silhouette, collar/cuff/pocket/placket details, visible
   prints or embroidery, and fabric hand. Do not describe details you cannot see.
3. Quantities are per garment and must be realistic for the garment in the image.
   qty_per_pc x order quantity is computed by the app, not by you.
4. Mark anything uncertain in cannot_determine. Set confidence 0-1 for your overall reading.
5. Use plain, precise garment-industry English. Units: kg or m for fabric, pcs for trims,
   m for thread, set for hang tags.
6. Colourways: at most 6. A hex value is only a screen approximation for a chip.
"""


class GeminiError(RuntimeError):
    """Raised with a user-safe message when the model cannot be used."""


def _api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def _model() -> str:
    return (os.getenv("GEMINI_MODEL") or DEFAULT_MODEL).strip()


def _model_chain() -> List[str]:
    chain = [_model()]
    for candidate in FALLBACK_MODELS:
        if candidate not in chain:
            chain.append(candidate)
    return chain


_ANSWERED_WITH: Optional[str] = None


def answered_model() -> str:
    """The model that actually served the last successful call."""
    return _ANSWERED_WITH or _model()


def _record_model(candidate: str) -> None:  # pragma: no cover - trivial state
    global _ANSWERED_WITH
    _ANSWERED_WITH = candidate


def configured() -> bool:
    return bool(_api_key())


def _status(reason: str, *, error: Optional[str] = None, detail: Optional[str] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"state": "unavailable", "model": _model(), "reason": reason}
    if error:
        payload["error"] = error
    if detail:
        payload["detail"] = detail[:400]
    return payload


# --------------------------------------------------------------------------- parsing

def _strip_fences(text: str) -> str:
    """Models sometimes wrap JSON in a markdown fence even when told not to."""
    text = (text or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.+?)\s*```$", text, re.S)
    if fence:
        return fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start:end + 1]
    return text


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _text(value: Any, limit: int = 400) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _str_list(value: Any, limit: int = 40) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item.strip()[:200])
        if len(out) >= limit:
            break
    return out


_CATEGORY = {"fabric": "fabric", "trims": "trim", "trim": "trim", "thread": "thread",
             "threads": "thread", "label": "label", "labels": "label",
             "packaging": "packaging", "packing": "packaging"}


def _clean_hex(value: Any) -> str:
    text = str(value or "").strip()
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", text):
        return "#" + text.lstrip("#").upper()
    return ""


def _clean_colourways(raw: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for row in raw if isinstance(raw, list) else []:
        if not isinstance(row, dict):
            continue
        name = _text(row.get("name"), 60)
        if not name:
            continue
        out.append({"name": name, "code": _text(row.get("code"), 60),
                    "hex": _clean_hex(row.get("hex")), "qty": 0,
                    "notes": _text(row.get("notes"), 160)})
        if len(out) >= 6:
            break
    return out


def _clean_materials(raw: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for row in raw if isinstance(raw, list) else []:
        if not isinstance(row, dict):
            continue
        item = _text(row.get("item"), 80)
        if not item:
            continue
        category = _CATEGORY.get(_text(row.get("category"), 20).lower(), "trim")
        qty = _num(row.get("qty_per_pc"))
        if qty <= 0:
            continue                      # a line without consumption cannot be bought
        out.append({
            "category": category,
            "item": item,
            "specification": _text(row.get("specification"), 240),
            "supplier": "",
            "unit": _text(row.get("unit"), 12) or "pcs",
            "qty_per_pc": round(qty, 4),
            "wastage_pct": round(max(0.0, min(50.0, _num(row.get("wastage_pct")))), 2),
            "unit_price_usd": 0.0,
        })
        if len(out) >= 40:
            break
    return out


def _clean_cutting(raw: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    ops = []
    for row in (raw or {}).get("operations") or []:
        if not isinstance(row, dict) or not _text(row.get("operation")):
            continue
        ops.append({"seq": len(ops) + 1,
                    "operation": _text(row.get("operation"), 140),
                    "equipment": _text(row.get("equipment"), 100),
                    "standard_time_min": round(max(0.0, _num(row.get("standard_time_min"))), 2),
                    "control_point": _text(row.get("control_point"), 160)})
    if ops:
        out["operations"] = ops[:30]
    return out


def _clean_sewing(raw: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    ops = []
    for row in (raw or {}).get("operations") or []:
        if not isinstance(row, dict) or not _text(row.get("operation")):
            continue
        ops.append({"seq": len(ops) + 1,
                    "operation": _text(row.get("operation"), 140),
                    "machine": _text(row.get("machine"), 80),
                    "stitch_class": _text(row.get("stitch_class"), 20),
                    "spi": _text(row.get("spi"), 20),
                    "seam_allowance_mm": _text(row.get("seam_allowance_mm"), 20),
                    "thread": _text(row.get("thread"), 30),
                    "sam_min": round(max(0.0, _num(row.get("sam_min"))), 3),
                    "remarks": _text(row.get("remarks"), 140)})
    if ops:
        out["operations"] = ops[:60]
    operators = int(_num((raw or {}).get("operators")))
    if operators:
        out["operators"] = max(1, min(300, operators))
    efficiency = _num((raw or {}).get("line_efficiency_pct"))
    if efficiency:
        out["line_efficiency_pct"] = max(1.0, min(100.0, efficiency))
    return out


def _clean_finishing(raw: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    ops = []
    for row in (raw or {}).get("operations") or []:
        if not isinstance(row, dict) or not _text(row.get("operation")):
            continue
        ops.append({"seq": len(ops) + 1,
                    "operation": _text(row.get("operation"), 140),
                    "machine": _text(row.get("machine"), 80),
                    "sam_min": round(max(0.0, _num(row.get("sam_min"))), 3)})
    if ops:
        out["operations"] = ops[:30]
    return out


def _clean_qc(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out = {key: _text(raw.get(key), 240) for key in
           ("inline_aql", "final_aql", "critical_defects") if _text(raw.get(key))}
    points = _str_list(raw.get("points"))
    if points:
        out["points"] = points
    return out


def normalise(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Whitelist and clamp whatever the model returned."""
    raw = raw if isinstance(raw, dict) else {}
    garment = _text(raw.get("garment_type"), 40).lower().replace("t-shirt", "tshirt")
    if garment not in GARMENTS:
        garment = ""

    summary_in = raw.get("summary") if isinstance(raw.get("summary"), dict) else {}
    gsm = _num(summary_in.get("gsm"))
    summary = {key: _text(summary_in.get(key), 200) for key in
               ("style_name", "buyer", "season", "fabric_main", "wash",
                "packing_method", "size_range", "remarks") if _text(summary_in.get(key))}
    if gsm > 0:
        summary["gsm"] = round(gsm, 1)

    signatures = []
    for row in raw.get("design_signatures") or []:
        if not isinstance(row, dict):
            continue
        detail = _text(row.get("detail"), 60)
        specification = _text(row.get("specification"), 300)
        if detail and specification:
            signatures.append({"detail": detail, "specification": specification})
        if len(signatures) >= 14:
            break

    confidence = max(0.0, min(1.0, _num(raw.get("confidence"))))
    return {
        "garment_type": garment or None,
        "summary": summary,
        "design_signatures": signatures,
        "colorways": _clean_colourways(raw.get("colorways")),
        "materials": _clean_materials(raw.get("materials")),
        "cutting": _clean_cutting(raw.get("cutting")),
        "sewing": _clean_sewing(raw.get("sewing")),
        "finishing": _clean_finishing(raw.get("finishing")),
        "qc": _clean_qc(raw.get("qc")),
        "cannot_determine": _str_list(raw.get("cannot_determine")) or
                            ["measurements", "tolerances", "fabric composition by test",
                             "consumption after marker", "cost and FOB"],
        "confidence": round(confidence, 3),
    }


# --------------------------------------------------------------------------- transport

def _describe_http_error(status: int, body: str) -> str:
    """Short, safe message - never echo the key or the whole upstream body."""
    try:
        payload = json.loads(body)
        message = str((payload.get("error") or {}).get("message") or "")[:300]
    except Exception:
        message = body[:200]
    if status == 400:
        return f"Gemini rejected the request: {message or 'bad request'}"
    if status in (401, 403):
        return ("Gemini refused the API key. Check GEMINI_API_KEY is a Google AI Studio key "
                f"for this project. {message}".strip())
    if status == 404:
        return f"Model or endpoint not found: {message or 'check GEMINI_MODEL'}"
    if status == 429:
        return "Gemini quota exceeded for this key. Try again later or raise the quota."
    if status >= 500:
        return f"Gemini is unavailable right now (HTTP {status})."
    return f"Gemini call failed (HTTP {status}). {message}".strip()


def _generate(parts: List[Dict[str, Any]], *, temperature: float = 0.2,
              max_tokens: int = 8192, want_json: bool = True) -> Dict[str, Any]:
    """One generateContent round trip (with model fallback). Returns parsed JSON."""
    global _ANSWERED_WITH
    _ANSWERED_WITH = None
    key = _api_key()
    if not key:
        raise GeminiError("no key configured")
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": temperature,
            "topP": 0.95,
            "maxOutputTokens": max_tokens,
            **({"responseMimeType": "application/json"} if want_json else {}),
        },
        "safetySettings": [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_ONLY_HIGH"},
        ],
    }
    timeout = float(os.getenv("GEMINI_TIMEOUT_SECONDS") or DEFAULT_TIMEOUT)
    resp = None
    last_error: Optional[GeminiError] = None
    for candidate in _model_chain():
        url = f"{API_ROOT}/models/{candidate}:generateContent"
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, params={"key": key}, json=body,
                                   headers={"Content-Type": "application/json"})
        except httpx.TimeoutException:
            raise GeminiError(f"Gemini did not answer within {timeout:.0f}s")
        except httpx.HTTPError as exc:
            raise GeminiError(f"Could not reach Gemini ({type(exc).__name__})")
        if resp.status_code == 404 and candidate != _model_chain()[-1]:
            # retired model name: remember why and try the next one in the chain
            last_error = GeminiError(_describe_http_error(404, resp.text))
            continue
        if resp.status_code != 200:
            raise GeminiError(_describe_http_error(resp.status_code, resp.text))
        _record_model(candidate)
        break
    else:  # pragma: no cover - the loop always ends on break or raise
        raise last_error or GeminiError("No Gemini model could be reached")

    try:
        payload = resp.json()
    except ValueError:
        raise GeminiError("Gemini returned a non-JSON envelope")

    candidates = payload.get("candidates") or []
    if not candidates:
        blocked = (payload.get("promptFeedback") or {}).get("blockReason")
        raise GeminiError(f"Gemini returned no answer{'' if not blocked else f' ({blocked})'}")
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    text = "".join(part.get("text", "") for part in
                   (candidate.get("content") or {}).get("parts") or [])
    if not text.strip():
        raise GeminiError(f"Gemini returned an empty answer (finishReason={finish or 'unknown'})")
    if not want_json:
        return {"text": text.strip()}
    try:
        return json.loads(_strip_fences(text))
    except json.JSONDecodeError:
        raise GeminiError("Gemini's answer was not valid JSON")


# --------------------------------------------------------------------------- public API

def generate_json(parts: List[Dict[str, Any]], *, temperature: float = 0.2,
                  max_tokens: int = 8192) -> Dict[str, Any]:
    """Public wrapper: one generateContent call, already parsed to a dict."""
    return _generate(parts, temperature=temperature, max_tokens=max_tokens)


def _image_part(content: bytes, filename: str) -> Dict[str, Any]:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpeg"
    mime = ALLOWED_MIME.get(ext, "image/jpeg")
    import base64
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(content).decode("ascii")}}


def draft_tech_pack(product: Dict[str, Any], *, brief: str = "", quantity: int = 1000,
                    image: Optional[bytes] = None, image_name: str = "reference.jpg",
                    model: Optional[str] = None) -> Dict[str, Any]:
    """Ask Gemini for a complete pack proposal. Never persists anything."""
    if model:
        os.environ["GEMINI_MODEL"] = model          # per-request override, process-local
    if not configured():
        return _status("GEMINI_API_KEY is not set on the server. The starter template is "
                       "still available, but nothing is AI-drafted.",
                       error="AI drafting is not configured")
    if image is not None:
        if not image:
            return _status("empty image", error="The uploaded file was empty.")
        if len(image) > MAX_IMAGE_BYTES:
            return _status("image too large", error="The design reference exceeds 10 MB.")

    context = {
        "style_name": product.get("name"),
        "garment_type": product.get("garment_type"),
        "existing_notes": product.get("description"),
        "order_quantity_pcs": max(1, int(quantity or 1000)),
        "merchandiser_brief": (brief or "").strip()[:4000],
    }
    instruction = (
        "Build the technical pack for this style.\n"
        f"STYLE CONTEXT (JSON):\n{json.dumps(context, ensure_ascii=False)}\n\n"
        + ("A design reference image is attached. Read it before deciding construction.\n"
           if image is not None else
           "No image is attached: draft from the brief alone and put anything you had to "
           "guess in cannot_determine.\n")
        + "Remember: no measurements, no tolerances, no size grading."
    )

    parts: List[Dict[str, Any]] = [{"text": instruction}]
    if image is not None:
        parts.insert(0, _image_part(image, image_name))

    try:
        raw = generate_json(parts)
    except GeminiError as exc:
        return _status(str(exc), error="AI draft unavailable — enter the pack manually "
                                      "or load the starter template.")

    draft = normalise(raw)
    if not (draft["materials"] or draft["summary"] or draft["sewing"].get("operations")):
        return _status("model returned nothing usable",
                       error="Gemini answered, but with no pack content. Try a clearer "
                             "image or a longer brief.")
    draft.update({
        "state": "draft",
        "model": answered_model(),
        "has_image": image is not None,
        "image_name": image_name if image is not None else None,
        "brief": (brief or "").strip()[:4000],
        "unconfirmed": True,
        "warning": ("AI draft, not a buyer standard. Every quantity, stitch, seam allowance and "
                    "AQL below is a proposal from a model reading a picture — check it against "
                    "the approved sample before anyone cuts fabric. The measurement chart is "
                    "never drafted."),
    })
    return draft


def merge_into_template(draft: Dict[str, Any], template: Dict[str, Any],
                        product: Dict[str, Any], quantity: int) -> Dict[str, Any]:
    """Lay the model's proposal over the deterministic starter template.

    The template supplies the structure the model did not think to include (packing,
    shipping marks, cutting notes, QC points), so the resulting pack never has an empty
    page. The model's values win wherever it spoke.
    """
    import copy

    from . import techpack_service as tp

    spec = copy.deepcopy(tp.normalise(template))
    summary = spec.setdefault("summary", {})
    summary.update(draft.get("summary") or {})
    summary.setdefault("style_name", product.get("name") or "Untitled style")
    summary.setdefault("style_no", product.get("name") or "not provided")
    summary["order_qty"] = int(quantity or summary.get("order_qty") or 1000)
    summary.pop("remarks", None) if not (draft.get("summary") or {}).get("remarks") else None

    if draft.get("colorways"):
        spec["colorways"] = draft["colorways"]
    if draft.get("materials"):
        spec["materials"] = draft["materials"]
    if (draft.get("cutting") or {}).get("operations"):
        spec["cutting"] = {**spec.get("cutting", {}), **draft["cutting"]}
    if (draft.get("sewing") or {}).get("operations"):
        spec["sewing"] = {**spec.get("sewing", {}), **draft["sewing"]}
    if (draft.get("finishing") or {}).get("operations"):
        spec["finishing"] = {**spec.get("finishing", {}), **draft["finishing"]}
    if draft.get("qc"):
        spec["qc"] = {**spec.get("qc", {}), **draft["qc"]}
    if draft.get("design_signatures"):
        spec["design_signatures"] = draft["design_signatures"]

    spec["ai_provenance"] = {
        "source": "gemini",
        "model": draft.get("model"),
        "generated_at": _now_iso(),
        "has_image": draft.get("has_image", False),
        "confidence": draft.get("confidence"),
        "cannot_determine": draft.get("cannot_determine") or [],
        "brief": draft.get("brief") or "",
        "reviewed_by_user": False,
    }
    return tp.normalise(spec)


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
