"""
Deterministic textile calculation engine.
All formulas are transparent and documented. No AI fabrication.
"""
from typing import List, Dict, Any

def calculate_fabric_consumption(
    garment_type: str,
    workflow: str,  # knit or woven
    gsm: float,
    fabric_width_cm: float,
    size_breakdown: List[Dict[str, Any]],
    marker_efficiency_pct: float,
    wastage_pct: float,
    body_length_cm: float = 70.0,
    chest_width_cm: float = 50.0,
    sleeve_length_cm: float = 20.0,
    sleeve_width_cm: float = 18.0,
) -> Dict[str, Any]:
    """
    Fabric consumption calculator — deterministic, transparent formulas.

    KNIT (t-shirt, polo) — weight method:
      area/pc (m2)   = body_len_m x full_chest_width_m + 2 x (sleeve_len_m x sleeve_width_m)
      weight/pc (kg) = area_m2 x GSM / 1000
      net_kg         = SUM(pieces x weight/pc)
      required_kg    = net_kg / (efficiency/100) x (1 + wastage/100)
      required_m     = required_kg x 1000 / (GSM x width_m)

    WOVEN (shirt, trouser) — marker length method:
      panels/pc      = 2 (front+back) — approximated through body length x 2
      pieces/width   = floor(fabric_width / full_garment_width), min 1
      length/pc (m)  = body_len_m x 2 (front+back) + 2 x sleeve_len_m
      net_m          = SUM(pieces x length/pc) / pieces_per_width
      required_m     = net_m / (efficiency/100) x (1 + wastage/100)
      required_kg    = required_m x width_m x GSM / 1000

    All intermediate values are returned so the user can audit the number.
    """
    if marker_efficiency_pct <= 0 or marker_efficiency_pct > 100:
        raise ValueError("Marker efficiency must be between 1 and 100")
    if wastage_pct < 0 or wastage_pct > 50:
        raise ValueError("Wastage must be between 0 and 50")
    if gsm <= 0:
        raise ValueError("GSM must be positive")
    if fabric_width_cm <= 0:
        raise ValueError("Fabric width must be positive")
    if body_length_cm <= 0 or chest_width_cm <= 0:
        raise ValueError("Body length and chest width must be positive")
    workflow = (workflow or "knit").lower()
    if workflow not in ("knit", "woven"):
        raise ValueError("Workflow must be 'knit' or 'woven'")

    fabric_width_m = fabric_width_cm / 100.0
    total_pieces = sum(int(s.get("quantity") or 0) for s in size_breakdown)
    if total_pieces <= 0:
        raise ValueError("Total quantity must be > 0")

    efficiency_factor = marker_efficiency_pct / 100.0
    wastage_factor = 1 + (wastage_pct / 100.0)

    # pieces per fabric width (woven marker) — based on the largest chest in the order
    max_full_width_cm = max(
        [float(s.get("chest_width_cm") or chest_width_cm) * 2 for s in size_breakdown] or [chest_width_cm * 2]
    )
    pieces_per_width = max(1, int(fabric_width_cm // max_full_width_cm)) if max_full_width_cm > 0 else 1

    per_size = []
    total_net_kg = 0.0
    total_net_m = 0.0

    for s in size_breakdown:
        qty = int(s.get("quantity") or 0)
        if qty <= 0:
            continue
        bl = float(s.get("body_length_cm") or body_length_cm) / 100.0
        cw = float(s.get("chest_width_cm") or chest_width_cm) * 2 / 100.0   # flat -> full
        sl = float(s.get("sleeve_length_cm") or sleeve_length_cm) / 100.0
        sw = float(s.get("sleeve_width_cm") or sleeve_width_cm) * 2 / 100.0  # flat -> full

        area_m2 = (bl * cw) + (sl * sw * 2)          # body panel + 2 sleeves
        weight_per_piece_kg = area_m2 * gsm / 1000.0

        if workflow == "knit":
            net_per_piece = weight_per_piece_kg
        else:
            # front + back body panels + 2 sleeves, divided by marker pieces per width
            net_per_piece = ((bl * 2) + (sl * 2)) / pieces_per_width

        net_total = net_per_piece * qty
        total_net_kg += weight_per_piece_kg * qty
        total_net_m += (((bl * 2) + (sl * 2)) / pieces_per_width) * qty if workflow == "woven" else 0.0
        gross_per_piece = (net_per_piece / efficiency_factor) * wastage_factor

        per_size.append({
            "size": s.get("size", "M"),
            "quantity": qty,
            "area_per_piece_m2": round(area_m2, 4),
            "weight_per_piece_kg": round(weight_per_piece_kg, 4),
            "net_per_piece": round(net_per_piece, 4),
            "gross_per_piece": round(gross_per_piece, 4),
            "net_total": round(net_total, 3),
            "gross_total": round(gross_per_piece * qty, 3),
            "unit": "kg" if workflow == "knit" else "m",
        })

    if workflow == "knit":
        required_kg = (total_net_kg / efficiency_factor) * wastage_factor
        required_m = required_kg * 1000 / (gsm * fabric_width_m)
        net_kg = total_net_kg
        net_m = net_kg * 1000 / (gsm * fabric_width_m)
        method = "knit_weight_method"
        per_piece_unit = "kg"
        per_piece = required_kg / total_pieces
    else:
        required_m = (total_net_m / efficiency_factor) * wastage_factor
        required_kg = required_m * fabric_width_m * gsm / 1000.0
        net_m = total_net_m
        net_kg = net_m * fabric_width_m * gsm / 1000.0
        method = "woven_marker_length_method"
        per_piece_unit = "m"
        per_piece = required_m / total_pieces

    assumptions = [
        f"Garment: {garment_type}, workflow: {workflow}. {total_pieces} pcs total.",
        f"GSM {gsm:g} g/m2, fabric width {fabric_width_cm:g} cm ({fabric_width_m:.2f} m).",
        f"Marker efficiency {marker_efficiency_pct:g}%, wastage allowance {wastage_pct:g}%.",
        f"Body length {body_length_cm:g} cm, chest {chest_width_cm:g} cm flat (x2 = full), sleeve {sleeve_length_cm:g} x {sleeve_width_cm:g} cm flat.",
    ] + ([f"Woven marker: {pieces_per_width} garment width(s) fit across {fabric_width_cm:g} cm."] if workflow == "woven" else []) + [
        "Flat measurements are doubled to full garment width/circumference for area.",
        "Excludes shrinkage — add 2-3% if fabric is not pre-shrunk. Confirm with an actual marker before bulk booking.",
    ]
    formulas = (
        ["net_kg = SUM(qty x area_m2 x GSM / 1000)",
         "required_kg = net_kg / (efficiency/100) x (1 + wastage/100)",
         "required_m = required_kg x 1000 / (GSM x width_m)"]
        if workflow == "knit" else
        ["length/pc = (body_len x 2 + sleeve_len x 2) / pieces_per_width",
         "net_m = SUM(qty x length/pc)",
         "required_m = net_m / (efficiency/100) x (1 + wastage/100)",
         "required_kg = required_m x width_m x GSM / 1000"]
    )

    required_yards = required_m * 1.09361
    required_lbs = required_kg * 2.20462

    return {
        "method": method,
        "workflow": workflow,
        "garment_type": garment_type,
        "total_pieces": total_pieces,
        "net_kg": round(net_kg, 3),
        "net_m": round(net_m, 3),
        "required_kg": round(required_kg, 3),
        "required_m": round(required_m, 3),
        "required_meters": round(required_m, 3),
        "required_yards": round(required_yards, 3),
        "required_lbs": round(required_lbs, 3),
        "per_piece": round(per_piece, 4),
        "per_piece_unit": per_piece_unit,
        "per_size": per_size,
        "assumptions": assumptions,
        "formulas": formulas,
        "pieces_per_width": pieces_per_width,
    }


def calculate_costing(
    fabric_cost_per_kg: float = 0,
    fabric_cost_per_meter: float = 0,
    fabric_kg: float = 0,
    fabric_meters: float = 0,
    trims_cost: float = 0,
    cutting_cost: float = 0,
    sewing_cost: float = 0,
    cm_cost: float = 0,  # if provided overrides cutting+sewing
    printing_cost: float = 0,
    embroidery_cost: float = 0,
    washing_cost: float = 0,
    finishing_cost: float = 0,
    packing_cost: float = 0,
    commercial_pct: float = 5.0,
    wastage_pct: float = 3.0,
    profit_pct: float = 10.0,
    quantity: int = 1,
    currency: str = "USD",
    exchange_rate_bdt_per_usd: float = 120.0,
) -> Dict[str, Any]:
    """
    Deterministic costing engine. All inputs editable, formulas transparent.
    Fabric cost = max(kg-based, meter-based) or sum if both given? We take: if fabric_kg>0 use kg, elif meters>0 use meters.
    Per-piece costs = total / quantity.
    FOB = (fabric + trims + CM + printing + embroidery + washing + finishing + packing) * (1+commercial%) * (1+wastage%) * (1+profit%)
    """
    if quantity <= 0:
        raise ValueError("Quantity must be > 0")
    if exchange_rate_bdt_per_usd <= 0:
        raise ValueError("Exchange rate must be positive")

    if fabric_kg > 0 and fabric_cost_per_kg > 0:
        fabric_total = fabric_kg * fabric_cost_per_kg
        fabric_basis = f"{fabric_kg} kg x {fabric_cost_per_kg}/kg"
    elif fabric_meters > 0 and fabric_cost_per_meter > 0:
        fabric_total = fabric_meters * fabric_cost_per_meter
        fabric_basis = f"{fabric_meters} m x {fabric_cost_per_meter}/m"
    elif fabric_kg > 0 or fabric_meters > 0:
        fabric_total = 0
        fabric_basis = "Fabric quantity given but rate missing — enter rate to compute"
    else:
        fabric_total = 0
        fabric_basis = "No fabric input"

    cm_total = cm_cost if cm_cost > 0 else (cutting_cost + sewing_cost)

    subtotal = fabric_total + trims_cost + cm_total + printing_cost + embroidery_cost + washing_cost + finishing_cost + packing_cost
    commercial = subtotal * (commercial_pct / 100.0)
    after_commercial = subtotal + commercial
    wastage = after_commercial * (wastage_pct / 100.0)
    after_wastage = after_commercial + wastage
    profit = after_wastage * (profit_pct / 100.0)
    fob_total = after_wastage + profit

    fob_per_piece = fob_total / quantity

    # Currency conversion — figures are computed in the entered currency and
    # cross-converted for display so both BDT and USD are always available.
    if currency.upper() == "BDT":
        bdt_per_piece = fob_per_piece
        usd_per_piece = fob_per_piece / exchange_rate_bdt_per_usd
        currency_code = "BDT"
    else:
        usd_per_piece = fob_per_piece
        bdt_per_piece = fob_per_piece * exchange_rate_bdt_per_usd
        currency_code = "USD"

    return {
        "fabric_total": round(fabric_total, 4),
        "fabric_basis": fabric_basis,
        "trims_total": round(trims_cost, 4),
        "cm_total": round(cm_total, 4),
        "printing_total": round(printing_cost, 4),
        "embroidery_total": round(embroidery_cost, 4),
        "washing_total": round(washing_cost, 4),
        "finishing_total": round(finishing_cost, 4),
        "packing_total": round(packing_cost, 4),
        "subtotal": round(subtotal, 4),
        "commercial_amount": round(commercial, 4),
        "wastage_amount": round(wastage, 4),
        "profit_amount": round(profit, 4),
        "fob_total": round(fob_total, 4),
        "fob_per_piece": round(fob_per_piece, 4),
        "fob_per_piece_display": round(fob_per_piece, 4),
        "currency": currency_code,
        "fob_per_piece_bdt": round(bdt_per_piece, 2),
        "fob_per_piece_usd": round(usd_per_piece, 4),
        "fob_total_bdt": round(fob_total if currency_code == "BDT" else fob_total * exchange_rate_bdt_per_usd, 2),
        "fob_total_usd": round(fob_total if currency_code == "USD" else fob_total / exchange_rate_bdt_per_usd, 2),
        "quantity": quantity,
        "exchange_rate_bdt_per_usd": exchange_rate_bdt_per_usd,
        "formulas": [
            "Fabric = kg x rate/kg OR meters x rate/m",
            "CM = cutting + sewing (or direct CM if given)",
            "Subtotal = fabric + trims + CM + print + embroidery + wash + finish + pack",
            "FOB = Subtotal x (1+commercial%) x (1+wastage%) x (1+profit%)",
            "FOB per piece = FOB total / order quantity",
            f"Exchange: 1 USD = {exchange_rate_bdt_per_usd} BDT",
        ],
    }
