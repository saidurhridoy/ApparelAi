"""Gemini tech-pack drafting: parsing, clamping, failure honesty and the API flow.

No test touches the network. ``gemini_service.generate_json`` is monkeypatched with a
canned model answer (or an error) so the interesting behaviour - whitelisting, merging
over the deterministic template, never inventing measurements, and never presenting an
unconfirmed draft as approved - is what gets exercised.
"""
import json

import pytest

from app import gemini_service, techpack_service as tp
from tests.conftest import client


def _auth(email):
    client.post("/api/auth/register", json={"email": email, "password": "secret123"})
    tok = client.post("/api/auth/login", json={"email": email, "password": "secret123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _product(h, garment="shirt"):
    return client.post("/api/products", json={"name": f"Gemini {garment}", "garment_type": garment},
                       headers=h).json()["id"]


MODEL_ANSWER = {
    "garment_type": "shirt",
    "summary": {
        "style_name": "Men's Poplin Overshirt",
        "fabric_main": "100% cotton poplin, 120 gsm",
        "gsm": 120,
        "season": "SS26",
        "wash": "Garment wash, soft finish",
        "remarks": "Relaxed overshirt with patch pockets.",
    },
    "design_signatures": [
        {"detail": "Camp collar", "specification": "One-piece camp collar, fused, 8 mm edge stitch."},
        {"detail": "Patch pocket", "specification": "Two chest patch pockets, 10 mm turn, bar-tacked corners."},
    ],
    "colorways": [{"name": "Sage", "code": "PANTONE 16-0110", "hex": "#8a9a86", "notes": "Solid"}],
    "materials": [
        {"category": "fabric", "item": "Body fabric", "specification": "Cotton poplin 120 gsm",
         "unit": "m", "qty_per_pc": 1.6, "wastage_pct": 4},
        {"category": "trim", "item": "Button 18L", "specification": "4-hole polyester",
         "unit": "pcs", "qty_per_pc": 8, "wastage_pct": 2},
    ],
    "cutting": {"operations": [{"operation": "Spreading", "equipment": "Manual spreader",
                                "standard_time_min": 18, "control_point": "Even tension"}]},
    "sewing": {"operators": 20, "line_efficiency_pct": 60,
               "operations": [{"operation": "Collar attach", "machine": "Single needle lockstitch",
                               "stitch_class": "301", "spi": "12-14", "seam_allowance_mm": "10",
                               "thread": "Poly 50/2", "sam_min": 0.8, "remarks": ""}]},
    "finishing": {"operations": [{"operation": "Press", "machine": "Vacuum ironing table",
                                  "sam_min": 0.5}]},
    "qc": {"inline_aql": "AQL 2.5 inline", "points": ["Shade check under D65"]},
    "cannot_determine": ["measurements", "tolerances"],
    "confidence": 0.82,
    # keys the app must never accept:
    "measurements": [{"point_of_measure": "Chest", "size": "M", "value_cm": 58}],
    "size_breakdown": [{"size": "M", "qty": 1000}],
}

FAKE_MODEL_ID = "gemini-3.5-flash-lite"


@pytest.fixture
def fake_model(monkeypatch):
    """Pretend a key is configured and the model answered MODEL_ANSWER."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    calls = {}

    def _generate(parts, **kwargs):
        calls["parts"] = parts
        calls["kwargs"] = kwargs
        return json.loads(json.dumps(MODEL_ANSWER))

    monkeypatch.setattr(gemini_service, "generate_json", _generate)
    return calls


# ---------------------------------------------------------------- unit: parsing

def test_normalise_whitelists_and_drops_invented_measurements():
    draft = gemini_service.normalise(MODEL_ANSWER)
    assert "measurements" not in draft
    assert "size_breakdown" not in draft
    assert draft["garment_type"] == "shirt"
    assert draft["summary"]["gsm"] == 120
    assert len(draft["materials"]) == 2
    assert draft["materials"][0]["qty_per_pc"] == 1.6
    assert draft["materials"][0]["unit_price_usd"] == 0.0      # never priced by the model
    assert draft["confidence"] == 0.82
    assert [c["seq"] for c in draft["sewing"]["operations"]] == [1]


def test_normalise_rejects_impossible_values_instead_of_storing_them():
    raw = {
        "garment_type": "ballgown",
        "confidence": 4.2,
        "materials": [
            {"category": "trim", "item": "Button", "qty_per_pc": 0, "unit": "pcs"},      # no consumption
            {"category": "weird", "item": "Zip", "qty_per_pc": 1, "unit": "pcs",
             "wastage_pct": 900},                                                       # clamped
        ],
        "colorways": [{"name": "Navy", "hex": "not-a-colour"}, {"name": ""}],
    }
    draft = gemini_service.normalise(raw)
    assert draft["garment_type"] is None
    assert draft["confidence"] == 1.0
    assert len(draft["materials"]) == 1
    assert draft["materials"][0]["category"] == "trim"
    assert draft["materials"][0]["wastage_pct"] == 50.0
    assert len(draft["colorways"]) == 1 and draft["colorways"][0]["hex"] == ""


def test_fenced_json_is_still_parsed():
    fenced = "```json\n" + json.dumps(MODEL_ANSWER) + "\n```"
    assert gemini_service._strip_fences(fenced).startswith("{")
    # and a chatty preamble is trimmed to the object
    chatty = "Here you go:\n" + json.dumps({"a": 1}) + "\nHope that helps."
    assert json.loads(gemini_service._strip_fences(chatty)) == {"a": 1}


# ---------------------------------------------------------------- unit: merge

def test_draft_merges_over_the_starter_template_without_losing_structure():
    draft = gemini_service.normalise(MODEL_ANSWER)
    template = tp.template("shirt", 1200)
    spec = gemini_service.merge_into_template(draft, template, {"name": "Overshirt"}, 1200)

    assert spec["summary"]["style_name"] == "Men's Poplin Overshirt"
    assert spec["summary"]["order_qty"] == 1200
    assert spec["colorways"][0]["name"] == "Sage"
    assert len(spec["materials"]) == 2
    # template structure the model did not mention survives, so no page is empty
    assert spec["packing"].get("poly_bag")
    assert spec["cutting"].get("notes")
    assert spec["qc"].get("final_aql")
    provenance = spec["ai_provenance"]
    assert provenance["source"] == "gemini" and provenance["reviewed_by_user"] is False


# ---------------------------------------------------------------- unit: failures

def test_missing_key_is_reported_not_faked(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    draft = gemini_service.draft_tech_pack({"name": "X"}, brief="a shirt", quantity=100)
    assert draft["state"] == "unavailable"
    assert "GEMINI_API_KEY" in draft["reason"]
    assert "techpack" not in draft


def test_model_failure_returns_unavailable_without_pack_content(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def boom(parts, **kwargs):
        raise gemini_service.GeminiError("Gemini refused the API key.")

    monkeypatch.setattr(gemini_service, "generate_json", boom)
    draft = gemini_service.draft_tech_pack({"name": "X"}, brief="a shirt", quantity=100)
    assert draft["state"] == "unavailable"
    assert "refused the API key" in draft["reason"]
    assert "techpack" not in draft


# ---------------------------------------------------------------- API flow

def test_ai_draft_endpoint_returns_an_unconfirmed_pack_and_persists_nothing(fake_model):
    h = _auth("gemini_draft@example.com")
    pid = _product(h)

    r = client.post(f"/api/products/{pid}/techpack/ai-draft",
                    data={"brief": "relaxed overshirt, patch pockets", "quantity": "1500"},
                    headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "draft"
    assert body["unconfirmed"] is True
    assert body["model"] == FAKE_MODEL_ID
    assert len(body["techpack"]["materials"]) == 2
    assert body["materials_plan"]["quantity"] == 1500
    # the brief reaches the model
    assert "patch pockets" in json.dumps(fake_model["parts"])
    # nothing is written until the human confirms
    stored = client.get(f"/api/products/{pid}/techpack", headers=h).json()["techpack"]
    assert not stored.get("materials")


def test_confirming_a_draft_stamps_provenance_and_keeps_measurements_human(fake_model):
    h = _auth("gemini_confirm@example.com")
    pid = _product(h)
    draft = client.post(f"/api/products/{pid}/techpack/ai-draft",
                        data={"quantity": "800"}, headers=h).json()

    r = client.post(f"/api/products/{pid}/techpack/ai-draft/confirm",
                    json={"techpack": draft["techpack"]}, headers=h)
    assert r.status_code == 200, r.text
    spec = r.json()["techpack"]
    assert spec["ai_provenance"]["reviewed_by_user"] is True
    assert spec["ai_provenance"]["reviewed_by"] is not None
    # the measurement chart is untouched by the whole flow
    measurements = client.get(f"/api/products/{pid}/measurements", headers=h).json()
    assert measurements == []


def test_confirm_rejects_a_pack_with_no_ai_provenance(fake_model):
    h = _auth("gemini_noprov@example.com")
    pid = _product(h)
    r = client.post(f"/api/products/{pid}/techpack/ai-draft/confirm",
                    json={"techpack": tp.template("shirt", 100)}, headers=h)
    assert r.status_code == 400
    assert "provenance" in r.json()["detail"]


def test_confirming_requires_a_draft_but_requires_auth_too():
    assert client.post("/api/products/1/techpack/ai-draft").status_code == 401
    assert client.post("/api/products/1/techpack/ai-draft/confirm",
                       json={"techpack": {}}).status_code == 401


def test_ai_draft_without_a_key_tells_the_ui_why(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    h = _auth("gemini_nokey@example.com")
    pid = _product(h)
    r = client.post(f"/api/products/{pid}/techpack/ai-draft", data={"quantity": "500"}, headers=h)
    assert r.status_code == 200
    assert r.json()["state"] == "unavailable"
    assert "GEMINI_API_KEY" in r.json()["reason"]


def test_confirmed_draft_signatures_replace_the_generic_callouts(tmp_path, fake_model):
    """A confirmed AI pack must describe the garment in the photo, not a stock shirt."""
    from app.techpack_pdf import build_technical_pack

    draft = gemini_service.normalise(MODEL_ANSWER)
    draft["model"] = FAKE_MODEL_ID
    spec = gemini_service.merge_into_template(draft, tp.template("shirt", 500),
                                              {"name": "Overshirt"}, 500)
    spec["ai_provenance"]["reviewed_by_user"] = True
    out = tmp_path / "ai_pack.pdf"
    build_technical_pack(str(out), {"name": "Overshirt", "garment_type": "shirt", "revision": 1},
                         [], [], spec)
    import pypdf
    text = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(str(out)).pages)
    assert "Camp collar" in text
    assert "Patch pocket" in text
    assert "Drafting provenance" in text
    assert FAKE_MODEL_ID in text
    # the unconfirmed wording must be gone once reviewed
    assert "NOT yet confirmed" not in text


def test_unconfirmed_draft_says_so_in_the_pdf(tmp_path, fake_model):
    from app.techpack_pdf import build_technical_pack

    draft = gemini_service.normalise(MODEL_ANSWER)
    spec = gemini_service.merge_into_template(draft, tp.template("shirt", 500),
                                              {"name": "Overshirt"}, 500)
    out = tmp_path / "ai_pack_unconfirmed.pdf"
    build_technical_pack(str(out), {"name": "Overshirt", "garment_type": "shirt", "revision": 1},
                         [], [], spec)
    import pypdf
    text = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(str(out)).pages)
    assert "NOT yet confirmed" in text
    # the generic family callouts stay in place until a human signs the draft off
    assert "Two-piece collar" in text


# ---------------------------------------------------------------- model retirement

def test_a_retired_model_is_skipped_and_the_answering_model_is_reported(monkeypatch):
    """Google retires model names per key; drafting must survive that, not 404 the user."""
    import httpx

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-retired-model")
    seen = []

    class FakeResponse:
        def __init__(self, status, payload):
            self.status_code = status
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    def fake_post(self, url, params=None, json=None, headers=None):
        model = url.rsplit("/models/", 1)[-1].split(":")[0]
        seen.append(model)
        if model == "gemini-retired-model":
            return FakeResponse(404, {"error": {"message":
                "This model is no longer available to new users."}})
        return FakeResponse(200, {"candidates": [{"content": {"parts": [
            {"text": MODEL_ANSWER_JSON}]}}]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    raw = gemini_service.generate_json([{"text": "draft this shirt"}])
    assert raw["garment_type"] == "shirt"
    assert seen[0] == "gemini-retired-model"
    assert seen[-1] == gemini_service.answered_model() != "gemini-retired-model"


MODEL_ANSWER_JSON = json.dumps(MODEL_ANSWER)
