"""Tech pack content engine.

A technical pack is only useful if it carries the three things a factory floor
actually works from:

* **cutting**   - what to spread, how many plies, marker length and efficiency,
                  cut plan per colour, bundling and fusing controls
* **sewing**    - every operation with machine, stitch class, SPI, seam allowance,
                  thread ticket, SAM minutes and target output
* **materials** - the complete production requirement (body fabric + every trim)
                  grossed up to the order quantity with wastage, so purchasing
                  and the store can buy and issue against it

The starter templates below are realistic export values for a mid-weight knit
polo, a basic jersey tee, a woven shirt and a woven trouser in a Bangladesh
factory. They are an editable starting point: every figure is shown with its
basis, nothing is presented as a certified standard.

Nothing here invents data behind the user's back. Template values are only
written when the user explicitly loads a template, and a generated document
always states which fields are still unconfirmed.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# --------------------------------------------------------------------------- helpers

SIZES = ["XS", "S", "M", "L", "XL", "XXL"]

CATEGORY_LABELS = {
    "fabric": "Body & component fabric",
    "trim": "Trims & accessories",
    "thread": "Sewing consumables",
    "label": "Labels, tags & branding",
    "packaging": "Packing & shipping",
}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _round(value: float, digits: int = 3) -> float:
    return round(_num(value), digits)


def total_pieces(spec: Dict[str, Any]) -> int:
    """Order quantity: the size matrix wins over the header number when present."""
    breakdown = spec.get("size_breakdown") or []
    matrix_total = sum(int(_num(row.get("qty"))) for row in breakdown if _num(row.get("qty")))
    if matrix_total:
        return matrix_total
    summary = spec.get("summary") or {}
    return max(1, int(_num(summary.get("order_qty"), 1)))


# --------------------------------------------------------------------------- compute

def material_plan(spec: Dict[str, Any], quantity: Optional[int] = None) -> Dict[str, Any]:
    """Gross material requirement for the whole order.

    gross_total = qty_per_pc x order_qty x (1 + wastage%)
    Everything is recomputed on read so a document can never carry stale totals.
    """
    qty = quantity or total_pieces(spec)
    rows: List[Dict[str, Any]] = []
    for item in spec.get("materials") or []:
        per_pc = _num(item.get("qty_per_pc"))
        wastage = _num(item.get("wastage_pct"))
        price = _num(item.get("unit_price_usd"))
        net = per_pc * qty
        gross = net * (1 + wastage / 100.0)
        rows.append({
            "category": item.get("category") or "trim",
            "category_label": CATEGORY_LABELS.get(item.get("category") or "trim", "Other"),
            "item": item.get("item") or "Unnamed item",
            "specification": item.get("specification"),
            "supplier": item.get("supplier"),
            "unit": item.get("unit") or "pcs",
            "qty_per_pc": _round(per_pc, 4),
            "wastage_pct": _round(wastage, 2),
            "net_total": _round(net, 3),
            "gross_total": _round(gross, 3),
            "unit_price_usd": _round(price, 4),
            "cost_per_pc_usd": _round(per_pc * price, 4),
            "cost_total_usd": _round(gross * price, 2),
        })

    by_category: Dict[str, float] = {}
    for row in rows:
        by_category[row["category_label"]] = round(
            by_category.get(row["category_label"], 0.0) + row["cost_total_usd"], 2)

    material_cost_total = round(sum(r["cost_total_usd"] for r in rows), 2)
    fabric_cost = round(sum(r["cost_total_usd"] for r in rows if r["category"] == "fabric"), 2)
    return {
        "quantity": qty,
        "rows": rows,
        "by_category_usd": by_category,
        "material_cost_total_usd": material_cost_total,
        "material_cost_per_pc_usd": _round(material_cost_total / qty, 4) if qty else 0.0,
        "fabric_cost_total_usd": fabric_cost,
        "fabric_cost_per_pc_usd": _round(fabric_cost / qty, 4) if qty else 0.0,
    }


def _section_minutes(section: Dict[str, Any], key: str = "sam_min") -> float:
    return round(sum(_num(op.get(key)) for op in (section or {}).get("operations") or []), 2)


def production_summary(spec: Dict[str, Any], quantity: Optional[int] = None) -> Dict[str, Any]:
    """Minutes, capacity and cost per minute view of the operation bulletin."""
    qty = quantity or total_pieces(spec)
    cutting = spec.get("cutting") or {}
    # Cutting standards are per LAY, so the per-garment cost of cutting is
    # lay minutes / pieces produced by that lay. Summing lay minutes directly
    # would triple-count the spread over every ply.
    cut_lay_min = _section_minutes(cutting, "standard_time_min")
    pcs_per_lay = max(1.0, _num(cutting.get("cut_qty_per_lay"), 1))
    cutting_min = round(cut_lay_min / pcs_per_lay, 2)
    sewing_min = _section_minutes(spec.get("sewing") or {})
    finishing_min = _section_minutes(spec.get("finishing") or {})
    total_min = round(cutting_min + sewing_min + finishing_min, 2)

    sewing = spec.get("sewing") or {}
    operators = max(1, int(_num(sewing.get("operators"), 20)))
    efficiency = max(1.0, min(100.0, _num(sewing.get("line_efficiency_pct"), 65)))
    # One operator works 60 min/hour. A line of N operators at E% efficiency
    # completes 60 / sewing_SAM * N * E/100 garments per clock hour.
    per_hour = round(60.0 / sewing_min * operators * (efficiency / 100.0), 1) if sewing_min else 0.0
    line_hours = round(qty / per_hour, 1) if per_hour else 0.0

    return {
        "quantity": qty,
        "cutting_minutes_per_lay": cut_lay_min,
        "cutting_minutes_per_pc": cutting_min,
        "sewing_sam_minutes": sewing_min,
        "finishing_minutes_per_pc": finishing_min,
        "total_minutes_per_pc": total_min,
        "total_operator_minutes": round(total_min * qty, 0),
        "operators": operators,
        "line_efficiency_pct": efficiency,
        "pieces_per_hour": per_hour,
        "pieces_per_day_8h": round(per_hour * 8, 0),
        "line_hours_required": line_hours,
        "working_days_8h_single_line": round(line_hours / 8.0, 1),
    }


def normalise(spec: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep the shape predictable for the renderers without dropping user data."""
    spec = dict(spec or {})
    spec.setdefault("summary", {})
    for key in ("size_breakdown", "colorways", "materials"):
        if not isinstance(spec.get(key), list):
            spec[key] = []
    for section in ("cutting", "sewing", "finishing", "packing", "qc"):
        if not isinstance(spec.get(section), dict):
            spec[section] = {}
    return spec


# --------------------------------------------------------------------------- templates

def _op(seq: int, operation: str, machine: str, stitch: str, spi: str,
        sa_mm: str, thread: str, sam: float, remarks: str = "") -> Dict[str, Any]:
    return {"seq": seq, "operation": operation, "machine": machine, "stitch_class": stitch,
            "spi": spi, "seam_allowance_mm": sa_mm, "thread": thread,
            "sam_min": sam, "remarks": remarks}


def _cut(seq: int, operation: str, equipment: str, minutes: float, control: str) -> Dict[str, Any]:
    return {"seq": seq, "operation": operation, "equipment": equipment,
            "standard_time_min": minutes, "control_point": control}


def _mat(category: str, item: str, specification: str, unit: str, qty_per_pc: float,
         wastage_pct: float, unit_price_usd: float, supplier: str = "") -> Dict[str, Any]:
    return {"category": category, "item": item, "specification": specification,
            "supplier": supplier, "unit": unit, "qty_per_pc": qty_per_pc,
            "wastage_pct": wastage_pct, "unit_price_usd": unit_price_usd}


def _common_packing(pcs_per_carton: int, carton: str, poly: str) -> Dict[str, Any]:
    return {
        "poly_bag": poly,
        "carton": carton,
        "pcs_per_carton": pcs_per_carton,
        "carton_gross_weight_kg": 0.0,
        "shipping_marks": "Buyer style no., colour, size, quantity, carton serial, made in Bangladesh",
        "operations": [
            _cut(1, "Press and set (final ironing to buyer spec)", "Steam iron + vacuum table", 0.45,
                 "No shine, no seam impression"),
            _cut(2, "Fold to buyer folding board, insert tissue", "Folding table", 0.30, "Fold dimensions per fit sheet"),
            _cut(3, "Insert poly bag, seal, size sticker", "Impulse sealer", 0.25, "Bag must be vented / pinhole"),
            _cut(4, "Metal detection pass (needle + ferrous)", "Conveyor metal detector", 0.10, "Calibrate hourly, record"),
            _cut(5, "Carton packing and marking", "Packing station", 0.35, "Size ratio per carton plan"),
        ],
    }


def _common_qc() -> Dict[str, Any]:
    return {
        "inline_aql": "AQL 2.5 inline, 100% at critical operations",
        "final_aql": "AQL 2.5 major / 4.0 minor (ISO 2859-1, level II, normal)",
        "critical_defects": "Needle damage, holes, contamination, wrong label or size, metal fragment",
        "points": [
            "Fabric 4-point inspection before spreading; record score per roll",
            "Shade check against approved swatch under D65 light, per roll and per bundle",
            "In-process check after collar/placket and after side seam",
            "Measurement check every 20 pcs against the chart with stated tolerance",
            "Sewing thread shade and SPI verified at each machine start",
            "Needle control policy: broken needle log, metal detection on 100% of pieces",
            "Packing check: label position, poly seal, size sticker, carton mark",
        ],
    }


def _polo(qty: int) -> Dict[str, Any]:
    return {
        "summary": {
            "style_no": "MB-POLO-2601", "style_name": "Men's Pique Polo, Short Sleeve",
            "buyer": "Buyer name (enter)", "season": "SS26",
            "order_qty": qty, "ship_date": "enter ship date", "factory": "Factory / unit (enter)",
            "merchandiser": "Merchandiser name (enter)",
            "fabric_main": "100% cotton pique, 200 gsm, 180 cm open width, bio-washed",
            "gsm": 200, "size_range": "S - XXL", "wash": "Garment wash, silicone softener",
            "packing_method": "1 pc / poly bag, 60 pcs / carton",
            "country_of_origin": "Made in Bangladesh",
            "remarks": "Knit polo with rib collar and cuffs, 3-button placket, side vents, "
                       "double-needle bottom hem. Confirm collar shape, placket width and "
                       "button colour against the approved sample before bulk.",
        },
        "materials": [
            _mat("fabric", "Body fabric", "100% cotton pique 200 gsm, bio-washed, pre-shrunk", "kg", 0.300, 5, 6.20, "Knit composite (enter)"),
            _mat("fabric", "Collar", "Matching pique, knit-to-shape, 1x1 rib back neck tape", "pcs", 1, 2, 0.420, "Same as body"),
            _mat("fabric", "Cuff", "2x2 rib 220 gsm, dyed to match body", "pcs", 2, 2, 0.180, "Same as body"),
            _mat("trim", "Placket interlining", "Fusible knit interlining 30 gsm", "m", 0.060, 5, 0.650, "Enter supplier"),
            _mat("trim", "Button", "18L 4-hole polyester, dyed to match, 3 + 1 spare", "pcs", 3.5, 2, 0.012, "Enter supplier"),
            _mat("trim", "Back neck tape", "10 mm twill tape, dyed to match", "m", 0.160, 5, 0.080, "Enter supplier"),
            _mat("trim", "Side vent bartack thread", "Polyester 40/2, matching", "m", 2.0, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Overlock thread", "Polyester 40/2, shade matched", "m", 85, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Lockstitch thread", "Polyester 50/2, shade matched", "m", 45, 5, 0.0012, "Enter supplier"),
            _mat("label", "Main label", "Woven, 30 x 50 mm, centre back neck", "pcs", 1, 2, 0.020, "Enter supplier"),
            _mat("label", "Care & composition label", "Printed satin, 20 x 40 mm, side seam", "pcs", 1.5, 2, 0.008, "Enter supplier"),
            _mat("label", "Size label", "Printed, inside back neck", "pcs", 1, 2, 0.006, "Enter supplier"),
            _mat("label", "Hang tag + string", "300 gsm board, 45 x 90 mm, with string", "set", 1, 2, 0.015, "Enter supplier"),
            _mat("packaging", "Poly bag", "LDPE 12 x 16 in, 40 micron, recycled, vented", "pcs", 1, 3, 0.012, "Enter supplier"),
            _mat("packaging", "Carton", "5-ply, 60 x 40 x 40 cm, 60 pcs", "pcs", 1 / 60, 2, 0.850, "Enter supplier"),
            _mat("packaging", "Carton tape & desiccant", "48 mm gum tape, 1 g silica gel", "set", 1 / 60, 3, 0.030, "Enter supplier"),
        ],
        "cutting": {
            "fabric_width_cm": 180, "marker_length_m": 7.20, "marker_efficiency_pct": 85,
            "lay_plies": 40, "lay_count": 12, "cut_qty_per_lay": 40,
            "spreading_method": "Manual spreading, face-up, one way, 12 lays per colour",
            "relaxation_hours": 24,
            "bundling": "Size-wise bundle, 20 pcs, ticket with style / colour / size / ply no.",
            "fusing": "Placket interlining fused at 150 C, 2 bar, 12 s; peel test every shift",
            "notes": [
                "Relax roll goods 24 h before spreading; record roll width and shade per roll.",
                "Marker made in CAD at 85% efficiency; do not hand-adjust without re-checking consumption.",
                "Cut panels per colour and shade group; never mix shade lots in one bundle.",
                "Fabric utilisation = net panel area / (marker length x fabric width).",
            ],
            "operations": [
                _cut(1, "Roll receiving and 4-point fabric inspection", "Inspection frame + light box", 12.0, "Score <= 20 points / 100 sq yd"),
                _cut(2, "Shrinkage and shade grouping", "Lab wash + D65 light box", 8.0, "Shade lots segregated and labelled"),
                _cut(3, "Relaxation / resting of roll goods", "Resting rack", 0.0, "Minimum 24 h recorded"),
                _cut(4, "Marker making (CAD) and marker check", "CAD workstation + plotter", 6.0, "Efficiency >= 85%, grain line correct"),
                _cut(5, "Spreading", "Manual spreader, 7.2 m table", 18.0, "Tension even, no bowing, plies counted"),
                _cut(6, "Cutting", "Straight knife, 8 in", 14.0, "Notch depth max 3 mm, no fused edges"),
                _cut(7, "Fusing placket interlining", "Fusing press", 5.0, "Peel strength, no bubble"),
                _cut(8, "Numbering, bundling and ticketing", "Bundling table", 9.0, "Bundle qty 20, ticket matches lay"),
                _cut(9, "Cut panel audit before issue to line", "Cut inspection table", 4.0, "100% panel count, 10% dimension check"),
            ],
        },
        "sewing": {
            "operators": 22, "line_efficiency_pct": 65, "target_per_hour": 160,
            "layout": "Progressive bundle system, single line, 22 workstations",
            "operations": [
                _op(1, "Back neck tape join to back neck", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.30),
                _op(2, "Shoulder join (both sides)", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.35, "Match notch, no puckering"),
                _op(3, "Collar make - join collar ends", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.45),
                _op(4, "Collar topstitch / edge stitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.50),
                _op(5, "Collar attach to neck", "4-thread overlock", "504", "12-14", "8", "Poly 40/2", 0.75, "Even fullness, front notch aligned"),
                _op(6, "Collar attach topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.40),
                _op(7, "Placket make and press", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.55),
                _op(8, "Placket attach to front panel", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.50),
                _op(9, "Placket box stitch / bartack", "Bartack machine", "304", "16-18", "n/a", "Poly 40/2", 0.20),
                _op(10, "Cuff make - join and fold", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.40),
                _op(11, "Cuff attach to sleeve", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.45),
                _op(12, "Cuff attach topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.35),
                _op(13, "Sleeve attach to armhole", "4-thread overlock", "504", "12-14", "8", "Poly 40/2", 0.60, "Ease evenly, no pleat"),
                _op(14, "Side seam join (with vents)", "4-thread overlock", "504", "12-14", "8", "Poly 40/2", 0.70),
                _op(15, "Side vent bartack", "Bartack machine", "304", "16-18", "n/a", "Poly 40/2", 0.18),
                _op(16, "Bottom hem", "Coverstitch 3-needle", "602", "10-12", "15", "Poly 40/2", 0.50, "Hem depth 25 mm"),
                _op(17, "Sleeve opening finish check / thread trim", "Thread trimmer", "n/a", "n/a", "n/a", "n/a", 0.30),
                _op(18, "Buttonhole (3)", "Buttonhole machine", "304", "16-18", "n/a", "Poly 40/2", 0.28),
                _op(19, "Button attach (3 + spare)", "Button sewer", "301", "16-18", "n/a", "Poly 40/2", 0.32),
                _op(20, "Main label attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.18),
                _op(21, "Care and size label attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.15),
                _op(22, "Inside trimming and 100% inspection", "Inspection table", "n/a", "n/a", "n/a", "n/a", 0.85),
            ],
        },
        "finishing": {
            "operations": [
                _op(1, "Stain / spot removal", "Spotting table", "n/a", "n/a", "n/a", "n/a", 0.20),
                _op(2, "Steam press - body, collar, cuffs", "Vacuum ironing table", "n/a", "n/a", "n/a", "n/a", 0.55),
                _op(3, "Fold and measurement check", "Folding board", "n/a", "n/a", "n/a", "n/a", 0.30),
                _op(4, "Hang tag and poly bag", "Packing station", "n/a", "n/a", "n/a", "n/a", 0.28),
                _op(5, "Metal detection", "Conveyor detector", "n/a", "n/a", "n/a", "n/a", 0.10),
            ],
        },
        "packing": _common_packing(60, "5-ply, 60 x 40 x 40 cm, 60 pcs, gross weight per buyer spec",
                                   "LDPE 12 x 16 in, 40 micron, recycled, vented, size sticker"),
        "qc": _common_qc(),
    }


def _tshirt(qty: int) -> Dict[str, Any]:
    return {
        "summary": {
            "style_no": "MB-TEE-2601", "style_name": "Unisex Crew Neck T-shirt",
            "buyer": "Buyer name (enter)", "season": "SS26", "order_qty": qty,
            "ship_date": "enter ship date", "factory": "Factory / unit (enter)",
            "merchandiser": "Merchandiser name (enter)",
            "fabric_main": "100% cotton single jersey, 160 gsm, 180 cm open width",
            "gsm": 160, "size_range": "S - XXL", "wash": "Enzyme wash, silicone softener",
            "packing_method": "1 pc / poly bag, 100 pcs / carton",
            "country_of_origin": "Made in Bangladesh",
            "remarks": "Crew neck with 1x1 rib collar, set-in sleeve, double-needle sleeve and "
                       "bottom hem, shoulder-to-shoulder tape. Confirm body length and neck "
                       "drop against the approved sample.",
        },
        "materials": [
            _mat("fabric", "Body fabric", "100% cotton single jersey 160 gsm, pre-shrunk", "kg", 0.190, 5, 4.80, "Knit composite (enter)"),
            _mat("fabric", "Neck rib", "1x1 rib 180 gsm, dyed to match", "m", 0.045, 5, 1.20, "Same as body"),
            _mat("trim", "Shoulder tape", "10 mm twill tape", "m", 0.30, 5, 0.060, "Enter supplier"),
            _mat("thread", "Overlock thread", "Polyester 40/2, shade matched", "m", 60, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Lockstitch / coverstitch thread", "Polyester 50/2 and 40/2", "m", 30, 5, 0.0012, "Enter supplier"),
            _mat("label", "Main label", "Woven, 20 x 40 mm, inside back neck", "pcs", 1, 2, 0.016, "Enter supplier"),
            _mat("label", "Care & size label", "Printed satin, combined", "pcs", 1, 2, 0.010, "Enter supplier"),
            _mat("label", "Hang tag + string", "300 gsm board", "set", 1, 2, 0.013, "Enter supplier"),
            _mat("packaging", "Poly bag", "LDPE 12 x 16 in, 40 micron, vented", "pcs", 1, 3, 0.011, "Enter supplier"),
            _mat("packaging", "Carton", "5-ply, 60 x 40 x 35 cm, 100 pcs", "pcs", 1 / 100, 2, 0.800, "Enter supplier"),
        ],
        "cutting": {
            "fabric_width_cm": 180, "marker_length_m": 5.60, "marker_efficiency_pct": 88,
            "lay_plies": 60, "lay_count": 10, "cut_qty_per_lay": 60,
            "spreading_method": "Manual spreading, face-up, one way",
            "relaxation_hours": 24,
            "bundling": "Size-wise bundle, 30 pcs",
            "fusing": "Not applicable - knit tee has no fused parts",
            "notes": [
                "Body fabric relaxed 24 h; shade grouped before spreading.",
                "Neck rib cut on the cross grain, do not stretch while attaching.",
                "Cut panels counted 100% and matched to the marker plan.",
            ],
            "operations": [
                _cut(1, "Fabric inspection (4-point)", "Inspection frame + light box", 9.0, "Score <= 20 points / 100 sq yd"),
                _cut(2, "Relaxation and shade grouping", "Resting rack + D65 light box", 6.0, "Shade lots labelled"),
                _cut(3, "Marker making and check", "CAD workstation", 5.0, "Efficiency >= 88%, grain correct"),
                _cut(4, "Spreading", "Manual spreader, 5.6 m table", 14.0, "Even tension, plies counted"),
                _cut(5, "Cutting", "Straight knife", 11.0, "No fused edges, notch depth max 3 mm"),
                _cut(6, "Numbering, bundling and ticketing", "Bundling table", 7.0, "Bundle qty 30"),
                _cut(7, "Cut panel audit", "Cut inspection table", 3.0, "100% count, 10% dimension"),
            ],
        },
        "sewing": {
            "operators": 18, "line_efficiency_pct": 70, "target_per_hour": 220,
            "layout": "Progressive bundle system, single line, 18 workstations",
            "operations": [
                _op(1, "Shoulder join with tape", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.32),
                _op(2, "Neck rib make and mark", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.28),
                _op(3, "Collar attach", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.55, "Quarter marks matched"),
                _op(4, "Collar topstitch", "Coverstitch 2-needle", "602", "10-12", "6", "Poly 40/2", 0.40),
                _op(5, "Sleeve attach", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.50),
                _op(6, "Side seam and sleeve underarm", "4-thread overlock", "504", "12-14", "6", "Poly 40/2", 0.62),
                _op(7, "Sleeve hem", "Coverstitch 3-needle", "602", "10-12", "15", "Poly 40/2", 0.35),
                _op(8, "Bottom hem", "Coverstitch 3-needle", "602", "10-12", "20", "Poly 40/2", 0.42),
                _op(9, "Main and care label attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.22),
                _op(10, "Trimming and inspection", "Inspection table", "n/a", "n/a", "n/a", "n/a", 0.60),
            ],
        },
        "finishing": {
            "operations": [
                _op(1, "Spot removal", "Spotting table", "n/a", "n/a", "n/a", "n/a", 0.15),
                _op(2, "Press", "Vacuum ironing table", "n/a", "n/a", "n/a", "n/a", 0.38),
                _op(3, "Fold and measurement check", "Folding board", "n/a", "n/a", "n/a", "n/a", 0.25),
                _op(4, "Hang tag and poly bag", "Packing station", "n/a", "n/a", "n/a", "n/a", 0.22),
                _op(5, "Metal detection", "Conveyor detector", "n/a", "n/a", "n/a", "n/a", 0.08),
            ],
        },
        "packing": _common_packing(100, "5-ply, 60 x 40 x 35 cm, 100 pcs",
                                   "LDPE 12 x 16 in, 40 micron, vented"),
        "qc": _common_qc(),
    }


def _shirt(qty: int) -> Dict[str, Any]:
    return {
        "summary": {
            "style_no": "MB-SHIRT-2601", "style_name": "Men's Long Sleeve Woven Shirt",
            "buyer": "Buyer name (enter)", "season": "SS26", "order_qty": qty,
            "ship_date": "enter ship date", "factory": "Factory / unit (enter)",
            "merchandiser": "Merchandiser name (enter)",
            "fabric_main": "100% cotton poplin, 120 gsm, 57/58 in width, mercerised",
            "gsm": 120, "size_range": "S - XXL", "wash": "Garment wash, soft finish",
            "packing_method": "1 pc / poly bag, 40 pcs / carton",
            "country_of_origin": "Made in Bangladesh",
            "remarks": "Woven shirt with two-piece collar and stand, back yoke, single chest "
                       "pocket, 7-button placket, two-button barrel cuff. Confirm collar point "
                       "length and pocket placement against the approved sample.",
        },
        "materials": [
            _mat("fabric", "Body fabric", "100% cotton poplin 120 gsm, 57/58 in", "m", 1.55, 4, 1.85, "Woven mill (enter)"),
            _mat("fabric", "Collar, cuff and placket interlining", "Fusible woven interlining 40 gsm", "m", 0.45, 5, 0.55, "Enter supplier"),
            _mat("trim", "Button", "18L 4-hole polyester, 7 front + 2 cuff + 1 spare", "pcs", 10, 2, 0.010, "Enter supplier"),
            _mat("trim", "Fusing thread", "Polyester 50/2", "m", 6, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Overlock thread", "Polyester 40/2, shade matched", "m", 70, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Lockstitch thread", "Polyester 50/2, shade matched", "m", 110, 5, 0.0012, "Enter supplier"),
            _mat("label", "Main label", "Woven, 25 x 50 mm, inside back neck", "pcs", 1, 2, 0.020, "Enter supplier"),
            _mat("label", "Care & composition label", "Printed satin, 25 x 50 mm", "pcs", 1, 2, 0.010, "Enter supplier"),
            _mat("label", "Size label", "Printed, inside back neck", "pcs", 1, 2, 0.006, "Enter supplier"),
            _mat("label", "Hang tag + string", "300 gsm board", "set", 1, 2, 0.015, "Enter supplier"),
            _mat("packaging", "Poly bag", "LDPE 12 x 18 in, 40 micron, vented", "pcs", 1, 3, 0.013, "Enter supplier"),
            _mat("packaging", "Collar board and clip", "Recycled board, 1 per pc", "pcs", 1, 2, 0.020, "Enter supplier"),
            _mat("packaging", "Carton", "5-ply, 60 x 40 x 40 cm, 40 pcs", "pcs", 1 / 40, 2, 0.880, "Enter supplier"),
        ],
        "cutting": {
            "fabric_width_cm": 148, "marker_length_m": 9.40, "marker_efficiency_pct": 84,
            "lay_plies": 30, "lay_count": 14, "cut_qty_per_lay": 30,
            "spreading_method": "Machine spreading, face-to-face, 30 plies per lay",
            "relaxation_hours": 24,
            "bundling": "Shade and size-wise bundle, 15 pcs",
            "fusing": "Collar / cuff / placket interlining at 145 C, 2.5 bar, 14 s; peel test every shift",
            "notes": [
                "Woven fabric: confirm shrinkage after wash before finalising the marker.",
                "Match checks and stripes at centre front, yoke and pocket if the fabric is checked.",
                "Cut panels per shade lot; the front placket and collar must come from the same lot.",
            ],
            "operations": [
                _cut(1, "Fabric inspection and shrinkage test", "Inspection frame + lab wash", 14.0, "Score <= 20 points / 100 sq yd"),
                _cut(2, "Relaxation and shade grouping", "Resting rack + D65 light box", 8.0, "Shade lots labelled"),
                _cut(3, "Marker making (CAD) and check", "CAD workstation + plotter", 7.0, "Efficiency >= 84%, grain and nap correct"),
                _cut(4, "Spreading", "Machine spreader, 9.4 m table", 20.0, "Ply count, no bowing"),
                _cut(5, "Cutting", "Straight knife + band knife", 16.0, "No notch over 3 mm, clean edges"),
                _cut(6, "Fusing collar, cuff, placket", "Fusing press", 6.0, "No bubble, peel strength pass"),
                _cut(7, "Numbering, bundling and ticketing", "Bundling table", 10.0, "Bundle qty 15, shade matched"),
                _cut(8, "Cut panel audit", "Cut inspection table", 5.0, "100% count, 10% dimension"),
            ],
        },
        "sewing": {
            "operators": 26, "line_efficiency_pct": 60, "target_per_hour": 100,
            "layout": "Progressive bundle system, single line, 26 workstations",
            "operations": [
                _op(1, "Collar leaf make and turn", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.70),
                _op(2, "Collar leaf topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.55),
                _op(3, "Collar stand make and attach", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.75),
                _op(4, "Collar attach to neck", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.65),
                _op(5, "Yoke make and attach", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.60),
                _op(6, "Back yoke topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.35),
                _op(7, "Pocket make, fold and topstitch", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.50),
                _op(8, "Pocket attach to front", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.45),
                _op(9, "Front placket make and attach", "Single needle lockstitch", "301", "12-14", "12", "Poly 50/2", 0.95),
                _op(10, "Placket topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.45),
                _op(11, "Sleeve placket make and attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.60),
                _op(12, "Cuff make and attach", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.75),
                _op(13, "Cuff topstitch", "Single needle lockstitch", "301", "12-14", "6", "Poly 50/2", 0.40),
                _op(14, "Sleeve attach to armhole", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.65),
                _op(15, "Side seam and sleeve underarm", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.75),
                _op(16, "Bottom hem", "Single needle lockstitch", "301", "12-14", "15", "Poly 50/2", 0.50),
                _op(17, "Buttonhole (9)", "Buttonhole machine", "304", "16-18", "n/a", "Poly 40/2", 0.60),
                _op(18, "Button attach (9 + spare)", "Button sewer", "301", "16-18", "n/a", "Poly 40/2", 0.70),
                _op(19, "Main, care and size label attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.30),
                _op(20, "Bartack at pocket corners and vents", "Bartack machine", "304", "16-18", "n/a", "Poly 40/2", 0.25),
                _op(21, "Thread trim and 100% inspection", "Inspection table", "n/a", "n/a", "n/a", "n/a", 0.90),
            ],
        },
        "finishing": {
            "operations": [
                _op(1, "Spot removal", "Spotting table", "n/a", "n/a", "n/a", "n/a", 0.20),
                _op(2, "Press - collar, cuff, body", "Vacuum ironing table", "n/a", "n/a", "n/a", "n/a", 0.60),
                _op(3, "Fold with collar board, measurement check", "Folding board", "n/a", "n/a", "n/a", "n/a", 0.35),
                _op(4, "Hang tag and poly bag", "Packing station", "n/a", "n/a", "n/a", "n/a", 0.28),
                _op(5, "Metal detection", "Conveyor detector", "n/a", "n/a", "n/a", "n/a", 0.10),
            ],
        },
        "packing": _common_packing(40, "5-ply, 60 x 40 x 40 cm, 40 pcs",
                                   "LDPE 12 x 18 in, 40 micron, vented, collar board"),
        "qc": _common_qc(),
    }


def _trouser(qty: int) -> Dict[str, Any]:
    return {
        "summary": {
            "style_no": "MB-TRS-2601", "style_name": "Men's 5-Pocket Woven Trouser",
            "buyer": "Buyer name (enter)", "season": "SS26", "order_qty": qty,
            "ship_date": "enter ship date", "factory": "Factory / unit (enter)",
            "merchandiser": "Merchandiser name (enter)",
            "fabric_main": "98% cotton / 2% elastane twill, 260 gsm, 57/58 in",
            "gsm": 260, "size_range": "30 - 40", "wash": "Garment wash, enzyme + softener",
            "packing_method": "1 pc / poly bag, 30 pcs / carton",
            "country_of_origin": "Made in Bangladesh",
            "remarks": "5-pocket trouser with zip fly, button waistband, front scoop pockets, "
                       "coin pocket, two back patch pockets, bartacks at stress points. "
                       "Confirm rise, leg opening and wash shade against the approved sample.",
        },
        "materials": [
            _mat("fabric", "Body fabric", "98% cotton / 2% elastane twill 260 gsm, 57/58 in", "m", 1.45, 4, 2.60, "Woven mill (enter)"),
            _mat("fabric", "Pocketing", "100% cotton twill pocketing 120 gsm", "m", 0.25, 5, 1.10, "Enter supplier"),
            _mat("fabric", "Interlining", "Fusible woven 40 gsm (waistband, fly)", "m", 0.30, 5, 0.55, "Enter supplier"),
            _mat("trim", "Zip", "Metal zip 4.5 mm, YKK or approved equivalent", "pcs", 1, 2, 0.130, "Enter supplier"),
            _mat("trim", "Waistband button", "17 mm shank button, dyed to match", "pcs", 1, 2, 0.025, "Enter supplier"),
            _mat("trim", "Rivet", "9 mm metal rivet, 6 per pair", "pcs", 6, 3, 0.008, "Enter supplier"),
            _mat("trim", "Bartack / elastic", "Polyester bartack thread", "m", 4, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Overlock thread", "Polyester 40/2, shade matched", "m", 80, 5, 0.0012, "Enter supplier"),
            _mat("thread", "Lockstitch / topstitch thread", "Polyester 30/2 topstitch + 50/2", "m", 130, 5, 0.0015, "Enter supplier"),
            _mat("label", "Main label", "Woven, 30 x 50 mm, inside back waistband", "pcs", 1, 2, 0.020, "Enter supplier"),
            _mat("label", "Care & size label", "Printed satin, waistband and side seam", "pcs", 2, 2, 0.008, "Enter supplier"),
            _mat("label", "Hang tag + string", "300 gsm board", "set", 1, 2, 0.015, "Enter supplier"),
            _mat("packaging", "Poly bag", "LDPE 14 x 20 in, 40 micron, vented", "pcs", 1, 3, 0.015, "Enter supplier"),
            _mat("packaging", "Carton", "5-ply, 60 x 40 x 40 cm, 30 pcs", "pcs", 1 / 30, 2, 0.880, "Enter supplier"),
        ],
        "cutting": {
            "fabric_width_cm": 148, "marker_length_m": 7.80, "marker_efficiency_pct": 86,
            "lay_plies": 40, "lay_count": 15, "cut_qty_per_lay": 40,
            "spreading_method": "Machine spreading, face-to-face, 40 plies",
            "relaxation_hours": 24,
            "bundling": "Size-wise bundle, 10 pairs",
            "fusing": "Waistband and fly interlining at 145 C, 2.5 bar, 14 s",
            "notes": [
                "Twill has a nap/leg twist: all panels must be cut in the same direction.",
                "Front and back panels from the same shade lot; pocketing matched per pair.",
                "Pre-shrink check mandatory before marker finalisation on stretch twill.",
            ],
            "operations": [
                _cut(1, "Fabric inspection and shrinkage test", "Inspection frame + lab wash", 15.0, "Score <= 20 points / 100 sq yd"),
                _cut(2, "Relaxation and shade grouping", "Resting rack + D65 light box", 8.0, "Shade lots labelled"),
                _cut(3, "Marker making (CAD) with nap constraint", "CAD workstation + plotter", 8.0, "Efficiency >= 86%, all panels one direction"),
                _cut(4, "Spreading", "Machine spreader, 7.8 m table", 22.0, "No tension, ply count verified"),
                _cut(5, "Cutting", "Straight knife + band knife", 18.0, "Clean edges, no fused twill"),
                _cut(6, "Fusing waistband and fly", "Fusing press", 7.0, "Peel test pass, no bubble"),
                _cut(7, "Numbering, bundling and ticketing", "Bundling table", 11.0, "Bundle qty 10 pairs, shade matched"),
                _cut(8, "Cut panel audit", "Cut inspection table", 6.0, "100% count, 10% dimension"),
            ],
        },
        "sewing": {
            "operators": 30, "line_efficiency_pct": 55, "target_per_hour": 80,
            "layout": "Progressive bundle system, two sub-lines (front assembly / back assembly)",
            "operations": [
                _op(1, "Back pocket make - hem and stitch", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.55),
                _op(2, "Back pocket attach and bartack", "Single needle lockstitch + bartack", "301/304", "12-14", "8", "Poly 50/2", 0.60),
                _op(3, "Coin pocket make and attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.45),
                _op(4, "Front pocket bag attach", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.55),
                _op(5, "Fly zip attach", "Single needle lockstitch", "301", "12-14", "10", "Poly 50/2", 0.95),
                _op(6, "Fly topstitch / J-stitch", "Single needle lockstitch", "301", "10-12", "6", "Poly 30/2", 0.70),
                _op(7, "Front rise join", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.45),
                _op(8, "Back rise join", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.50),
                _op(9, "Inseam join", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.60),
                _op(10, "Side seam join", "5-thread overlock", "516", "12-14", "10", "Poly 40/2", 0.70),
                _op(11, "Waistband make and attach", "Single needle lockstitch", "301", "12-14", "12", "Poly 50/2", 0.90),
                _op(12, "Waistband topstitch", "Single needle lockstitch", "301", "10-12", "6", "Poly 30/2", 0.55),
                _op(13, "Belt loop make and attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.75),
                _op(14, "Buttonhole and button attach", "Buttonhole + button sewer", "304/301", "16-18", "n/a", "Poly 40/2", 0.40),
                _op(15, "Rivet attach", "Rivet machine", "n/a", "n/a", "n/a", "n/a", 0.35),
                _op(16, "Bartack at fly, pocket corners, loops", "Bartack machine", "304", "16-18", "n/a", "Poly 40/2", 0.55),
                _op(17, "Bottom hem", "Single needle lockstitch", "301", "12-14", "15", "Poly 50/2", 0.55),
                _op(18, "Main, care and size label attach", "Single needle lockstitch", "301", "12-14", "8", "Poly 50/2", 0.35),
                _op(19, "Thread trim and 100% inspection", "Inspection table", "n/a", "n/a", "n/a", "n/a", 0.95),
            ],
        },
        "finishing": {
            "operations": [
                _op(1, "Spot removal", "Spotting table", "n/a", "n/a", "n/a", "n/a", 0.20),
                _op(2, "Press - waistband, leg, crease", "Vacuum ironing table", "n/a", "n/a", "n/a", "n/a", 0.65),
                _op(3, "Fold and measurement check", "Folding board", "n/a", "n/a", "n/a", "n/a", 0.35),
                _op(4, "Hang tag and poly bag", "Packing station", "n/a", "n/a", "n/a", "n/a", 0.30),
                _op(5, "Metal detection", "Conveyor detector", "n/a", "n/a", "n/a", "n/a", 0.10),
            ],
        },
        "packing": _common_packing(30, "5-ply, 60 x 40 x 40 cm, 30 pcs",
                                   "LDPE 14 x 20 in, 40 micron, vented"),
        "qc": _common_qc(),
    }


BUILDERS = {"polo": _polo, "tshirt": _tshirt, "shirt": _shirt, "trouser": _trouser}


def template(garment_type: Optional[str], quantity: int = 1000) -> Dict[str, Any]:
    """A complete starting pack for the given garment type.

    Unknown types fall back to the t-shirt structure so the user still gets a
    full, editable skeleton rather than an empty page.
    """
    key = (garment_type or "").strip().lower()
    builder = BUILDERS.get(key, _tshirt)
    spec = builder(max(1, int(quantity or 1000)))
    spec["template_garment_type"] = key or "tshirt"
    spec["template_source"] = "AI Merchandiser BD starter template - review and confirm every value"
    return normalise(spec)


def spec_intro(spec: Dict[str, Any]) -> str:
    summary = spec.get("summary") or {}
    return (f"{summary.get('style_name') or 'Tech pack'} - style {summary.get('style_no') or 'not set'}, "
            f"order {total_pieces(spec)} pcs")
