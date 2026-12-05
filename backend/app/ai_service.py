"""
AI image interpretation for the Tech Pack Generator.

Honesty contract:
  * The model only reports what is visually observable (garment type, visible
    components, styling notes). It is explicitly forbidden from inventing
    measurements, fabric composition, GSM or costing inputs.
  * Every response is normalised and validated server-side: unknown keys are
    dropped, types are coerced, confidence is clamped to 0..1.
  * Without OPENAI_API_KEY the service returns a clearly labelled development
    template that contains no inferred garment data at all.

The structured output is stored as a *draft* on the product and must be
confirmed by a human (`/api/products/{id}/analyze/apply`).
"""
import base64
import json
import os
from typing import Any, Dict, List

ALLOWED_MIME = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "gif"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024

COMPONENT_VOCAB = [
    "collar", "cuff", "sleeve", "placket", "button", "buttonhole", "pocket", "hem",
    "yoke", "waistband", "zipper", "fly", "drawcord", "hood", "rib", "epaulette",
    "label", "embroidery", "print", "patch", "pleat", "dart", "vent",
]

SYSTEM_PROMPT = """You are a senior garment technical designer assisting a Bangladesh
merchandising team. You look at a design sketch or reference photo and describe ONLY what
is visibly present.

Hard rules:
1. NEVER invent or estimate measurements, sizes, tolerances, GSM, fabric composition, yarn
   count, prices, or consumption figures. If asked implicitly, state that they cannot be
   determined from an image.
2. Only list components you can actually see. Put anything ambiguous in needs_review.
3. Use plain, precise garment-industry English.
4. Return ONLY a JSON object with exactly these keys:
   {
     "garment_type": string|null,
     "components_detected": string[],
     "components_needs_review": string[],
     "styling_notes": string,
     "observations": string[],
     "cannot_determine": string[],
     "confidence": number
   }
   "confidence" is your confidence in the overall reading (0-1), not in measurements."""


def _dev_mode(filename: str, reason: str | None = None) -> Dict[str, Any]:
    payload = {
        "mode": "development",
        "warning": "AI is not configured — no garment data was inferred from this image. "
                   "Enter the garment type, components and measurements yourself.",
        "garment_type_guess": None,
        "components_detected": [],
        "components_needs_review": COMPONENT_VOCAB[:10],
        "styling_notes": "",
        "observations": [],
        "cannot_determine": ["measurements", "fabric composition", "GSM", "consumption", "cost"],
        "suggested_measurements": [],
        "confidence": 0,
        "requires_human_review": True,
    }
    if reason:
        payload["error"] = reason
    return payload


def _normalise(raw: Dict[str, Any]) -> Dict[str, Any]:
    def str_list(value: Any, limit: int = 40) -> List[str]:
        if not isinstance(value, list):
            return []
        out = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip()[:80])
            if len(out) >= limit:
                break
        return out

    garment = raw.get("garment_type")
    if not isinstance(garment, str) or garment.strip().lower() in ("", "null", "unknown", "none"):
        garment = None
    else:
        garment = garment.strip()[:60]

    try:
        confidence = float(raw.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    notes = raw.get("styling_notes") or raw.get("notes") or ""
    if not isinstance(notes, str):
        notes = ""

    return {
        "mode": "openai",
        "warning": "AI reading is a draft. Confirm every component and enter measurements manually — "
                   "an image cannot establish measurements, fabric or cost.",
        "garment_type_guess": garment,
        "components_detected": str_list(raw.get("components_detected")),
        "components_needs_review": str_list(raw.get("components_needs_review")),
        "styling_notes": notes.strip()[:1000],
        "observations": str_list(raw.get("observations")),
        "cannot_determine": str_list(raw.get("cannot_determine")) or
                            ["measurements", "fabric composition", "GSM", "consumption", "cost"],
        "suggested_measurements": [],
        "confidence": round(confidence, 3),
        "requires_human_review": True,
    }


def _call_openai(image_bytes: bytes, filename: str) -> Dict[str, Any]:
    import openai

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpeg"
    mime = ALLOWED_MIME.get(ext, "jpeg")
    b64 = base64.b64encode(image_bytes).decode()

    client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": "Describe this garment design reference."},
                {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{b64}", "detail": "low"}},
            ]},
        ],
        response_format={"type": "json_object"},
        max_tokens=700,
        temperature=0.1,
    )
    return _normalise(json.loads(resp.choices[0].message.content))


def analyze_image(image_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Analyse an uploaded garment image and return a validated draft structure."""
    if not image_bytes:
        return _dev_mode(filename, "Empty file uploaded.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        return _dev_mode(filename, "Image exceeds the 10 MB limit.")
    if not os.getenv("OPENAI_API_KEY"):
        return _dev_mode(filename)
    try:
        return _call_openai(image_bytes, filename)
    except Exception as exc:  # network/auth/quota — never fake a result
        return _dev_mode(filename, f"AI call failed ({type(exc).__name__}); manual entry required.")
