"""
Document generation — Tech Pack PDF (reportlab) and Excel exports (openpyxl).

Design rules:
  * Every document states who/what produced it and which revision it belongs to.
  * Calculation documents always carry the formula list and input assumptions so a
    merchandiser can audit the number.
  * Missing data is shown as "not provided" rather than invented.
"""
import os
import tempfile
from datetime import datetime, timezone
from typing import Dict, Any, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)
from xml.sax.saxutils import escape as _xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

def _default_documents_dir() -> str:
    """Pick a writable directory.

    Vercel (and most serverless hosts) mount the project read-only and only allow
    writes under /tmp, so we fall back there. Files are additionally persisted in the
    database by the documents router, so /tmp being ephemeral does not lose them.
    """
    if os.getenv("DOCUMENTS_DIR"):
        return os.environ["DOCUMENTS_DIR"]
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return "/tmp/generated_docs"
    return "./generated_docs"


OUTPUT_DIR = _default_documents_dir()
try:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
except OSError:
    # Last resort: never crash the app because the disk is read-only.
    OUTPUT_DIR = tempfile.mkdtemp(prefix="merchandiser-docs-")

TEAL = colors.HexColor("#0f766e")
LIGHT = colors.HexColor("#e6f4f1")
GREY = colors.HexColor("#64748b")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def _cell(value: Any) -> str:
    if value is None or value == "":
        return "—"
    return str(value)


# --------------------------------------------------------------------------- PDF

def _styles():
    base = getSampleStyleSheet()
    base.add(ParagraphStyle("Brand", parent=base["Normal"], fontName="Helvetica-Bold",
                            fontSize=9, textColor=TEAL, spaceAfter=2))
    base.add(ParagraphStyle("Title2", parent=base["Title"], fontSize=19, spaceAfter=4))
    base.add(ParagraphStyle("Meta", parent=base["Normal"], fontSize=8.5, textColor=GREY))
    base.add(ParagraphStyle("Body8", parent=base["Normal"], fontSize=8.5, leading=11))
    base.add(ParagraphStyle("Warn", parent=base["Normal"], fontSize=8.5, textColor=colors.HexColor("#92400e"),
                            backColor=colors.HexColor("#fef3c7"), borderPadding=5, leading=11))
    return base


_CELL_STYLES: Dict[float, ParagraphStyle] = {}


def _cell_style(font_size: float) -> ParagraphStyle:
    """Small wrapping style so long specifications do not bleed into the next column."""
    if font_size not in _CELL_STYLES:
        _CELL_STYLES[font_size] = ParagraphStyle(
            f"Cell{font_size}", fontName="Helvetica", fontSize=font_size,
            leading=font_size * 1.22, spaceBefore=0, spaceAfter=0, splitLongWords=1)
    return _CELL_STYLES[font_size]


def _wrap(value: Any, font_size: float) -> Any:
    """Escape user text for reportlab, but keep the deliberate <i> emphasis."""
    if value is None:
        return ""
    text = str(value)
    text = text.replace("<i>", "\x00").replace("</i>", "\x01")
    text = _xml_escape(text)
    text = text.replace("\x00", "<i>").replace("\x01", "</i>")
    return Paragraph(text, _cell_style(font_size))


def _table(rows: List[List[str]], col_widths=None, font_size=8):
    rows = [[_wrap(cell, font_size) for cell in row] for row in rows]
    t = Table(rows, repeatRows=1, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def generate_techpack_pdf(product: Dict[str, Any], measurements: List[Dict], bom: List[Dict],
                          output_path: str, ai_analysis: Dict[str, Any] = None,
                          fabric: Dict[str, Any] = None, costing: Dict[str, Any] = None):
    styles = _styles()
    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=16 * mm, bottomMargin=16 * mm,
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            title=f"Tech Pack - {product.get('name', 'Untitled')}",
                            author="AI Merchandiser BD")
    story: List[Any] = []
    story.append(Paragraph("AI MERCHANDISER BD · TECHNICAL PACK", styles["Brand"]))
    story.append(Paragraph(_cell(product.get("name", "Untitled")), styles["Title2"]))
    story.append(Paragraph(
        f"Garment type: {_cell(product.get('garment_type'))} &nbsp;·&nbsp; "
        f"Revision: {_cell(product.get('revision', 1))} &nbsp;·&nbsp; "
        f"Status: {_cell(product.get('status', 'draft'))} &nbsp;·&nbsp; Generated: {_now()}",
        styles["Meta"]))
    story.append(Spacer(1, 5 * mm))

    description = product.get("description")
    if description:
        story.append(Paragraph("Construction notes", styles["Heading3"]))
        story.append(Paragraph(str(description), styles["Body8"]))
        story.append(Spacer(1, 4 * mm))

    if ai_analysis:
        story.append(Paragraph("Design reference analysis (human-verified)", styles["Heading3"]))
        detected = ai_analysis.get("components_detected") or []
        review = ai_analysis.get("components_needs_review") or []
        story.append(Paragraph(
            f"Detected components: {_cell(', '.join(detected) if detected else 'not identified')}<br/>"
            f"Awaiting confirmation: {_cell(', '.join(review) if review else 'none')}<br/>"
            f"AI mode: {_cell(ai_analysis.get('mode'))} · reviewed by user: "
            f"{'yes' if ai_analysis.get('reviewed_by_user') else 'no'}", styles["Body8"]))
        story.append(Spacer(1, 4 * mm))

    # --- Measurement chart
    story.append(Paragraph("Measurement chart (cm)", styles["Heading3"]))
    if measurements:
        rows = [["Point of measure", "Size", "Value", "Tolerance ±", "Notes"]]
        for m in measurements:
            rows.append([_cell(m.get("point_of_measure")), _cell(m.get("size")),
                         _cell(m.get("value_cm")), _cell(m.get("tolerance_cm")), _cell(m.get("notes"))])
        story.append(_table(rows, col_widths=[62 * mm, 20 * mm, 22 * mm, 24 * mm, 52 * mm]))
    else:
        story.append(Paragraph(
            "No measurements recorded yet. Measurements must be taken from an approved sample or buyer spec "
            "sheet and entered by the merchandiser — they are never inferred from an image.", styles["Warn"]))
    story.append(Spacer(1, 5 * mm))

    # --- BOM
    story.append(Paragraph("Bill of materials", styles["Heading3"]))
    if bom:
        rows = [["Type", "Item", "Specification", "Qty / garment", "Unit"]]
        for b in bom:
            rows.append([_cell(b.get("item_type")), _cell(b.get("name")), _cell(b.get("specification")),
                         _cell(b.get("quantity_per_unit")), _cell(b.get("unit"))])
        story.append(_table(rows, col_widths=[24 * mm, 42 * mm, 62 * mm, 28 * mm, 24 * mm]))
    else:
        story.append(Paragraph("No bill of materials items recorded yet.", styles["Warn"]))
    story.append(Spacer(1, 5 * mm))

    # --- Fabric consumption (optional)
    if fabric:
        story.append(Paragraph("Fabric consumption", styles["Heading3"]))
        rows = [["Item", "Value"],
                ["Method", _cell(fabric.get("method"))],
                ["Total pieces", _cell(fabric.get("total_pieces"))],
                ["Net fabric", f"{_cell(fabric.get('net_kg'))} kg / {_cell(fabric.get('net_m'))} m"],
                ["Required with wastage", f"{_cell(fabric.get('required_kg'))} kg / {_cell(fabric.get('required_m'))} m"],
                ["Required yards", _cell(fabric.get("required_yards"))],
                ["Required lbs", _cell(fabric.get("required_lbs"))]]
        story.append(_table(rows, col_widths=[70 * mm, 110 * mm]))
        if fabric.get("assumptions"):
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph("Assumptions", styles["Heading4"]))
            for a in fabric["assumptions"]:
                story.append(Paragraph(f"- {a}", styles["Body8"]))
        story.append(Spacer(1, 5 * mm))

    # --- Costing (optional)
    if costing:
        story.append(Paragraph("Costing summary", styles["Heading3"]))
        cur = costing.get("currency", "")
        rows = [["Cost element", f"Amount ({cur})"]]
        for label, key in [("Fabric", "fabric_total"), ("Trims & accessories", "trims_total"),
                           ("CM", "cm_total"), ("Printing", "printing_total"),
                           ("Embroidery", "embroidery_total"), ("Washing", "washing_total"),
                           ("Finishing", "finishing_total"), ("Packing", "packing_total"),
                           ("Subtotal", "subtotal"), ("Commercial", "commercial_amount"),
                           ("Wastage", "wastage_amount"), ("Profit", "profit_amount"),
                           ("FOB total", "fob_total")]:
            rows.append([label, _cell(costing.get(key))])
        rows.append(["FOB per piece", _cell(costing.get("fob_per_piece"))])
        story.append(_table(rows, col_widths=[90 * mm, 90 * mm]))
        if costing.get("formulas"):
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph("Formulas applied", styles["Heading4"]))
            for f in costing["formulas"]:
                story.append(Paragraph(f"- {f}", styles["Body8"]))
        story.append(Spacer(1, 4 * mm))

    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(
        "This tech pack was produced from data entered by the user. Verify all measurements, fabric quality and "
        "costing against an approved sample before bulk production. AI Merchandiser BD does not certify "
        "compliance with any buyer or regulatory standard.", styles["Meta"]))

    def _footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(15 * mm, 9 * mm, f"AI Merchandiser BD · {_cell(product.get('name'))} · Rev {_cell(product.get('revision', 1))}")
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_path


# ------------------------------------------------------------------------- Excel

_HDR_FILL = PatternFill("solid", fgColor="0F766E")
_HDR_FONT = Font(bold=True, color="FFFFFF", size=11)
_TITLE_FONT = Font(bold=True, size=14, color="0F766E")
_THIN = Side(style="thin", color="CBD5E1")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _sheet_header(ws, title: str, subtitle: str = None):
    ws["A1"] = title
    ws["A1"].font = _TITLE_FONT
    ws["A2"] = subtitle or f"AI Merchandiser BD · generated {_now()}"
    ws["A2"].font = Font(size=9, color="64748B")
    ws.freeze_panes = "A5"


def _write_table(ws, start_row: int, headers: List[str], rows: List[List[Any]]):
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=c, value=h)
        cell.fill = _HDR_FILL
        cell.font = _HDR_FONT
        cell.border = _BORDER
        cell.alignment = Alignment(vertical="center")
    for r, row in enumerate(rows, start=start_row + 1):
        for c, val in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = _BORDER
    for i, h in enumerate(headers, start=1):
        longest = max([len(str(h))] + [len(str(row[i - 1])) for row in rows if i - 1 < len(row)])
        ws.column_dimensions[get_column_letter(i)].width = min(max(12, longest + 3), 48)
    return start_row + len(rows) + 1


def generate_costing_excel(costing: Dict[str, Any], fabric: Dict[str, Any] = None,
                           output_path: str = None, product: Dict[str, Any] = None):
    if not output_path:
        raise ValueError("output_path is required")
    wb = Workbook()
    ws = wb.active
    ws.title = "Costing"
    title = "Costing & FOB Sheet"
    if product and product.get("name"):
        title += f" — {product['name']}"
    _sheet_header(ws, title)

    cur = costing.get("currency", "")
    qty = costing.get("quantity")
    rows = [
        ("Fabric", costing.get("fabric_total"), costing.get("fabric_basis")),
        ("Trims & accessories", costing.get("trims_total"), ""),
        ("CM (cutting + sewing or direct)", costing.get("cm_total"), ""),
        ("Printing", costing.get("printing_total"), ""),
        ("Embroidery", costing.get("embroidery_total"), ""),
        ("Washing", costing.get("washing_total"), ""),
        ("Finishing", costing.get("finishing_total"), ""),
        ("Packing", costing.get("packing_total"), ""),
        ("Subtotal", costing.get("subtotal"), ""),
        ("Commercial expenses", costing.get("commercial_amount"), ""),
        ("Wastage", costing.get("wastage_amount"), ""),
        ("Profit", costing.get("profit_amount"), ""),
        ("FOB total (order)", costing.get("fob_total"), ""),
        ("FOB per piece", costing.get("fob_per_piece"), ""),
    ]
    if costing.get("fob_per_piece_bdt") is not None:
        rows.append(("FOB per piece (BDT)", costing.get("fob_per_piece_bdt"), "converted"))
    if costing.get("fob_per_piece_usd") is not None:
        rows.append(("FOB per piece (USD)", costing.get("fob_per_piece_usd"), "converted"))

    next_row = _write_table(ws, 4, ["Cost element", f"Amount ({cur})", "Basis"], rows)
    ws.cell(row=next_row + 1, column=1, value="Quantity").font = Font(bold=True)
    ws.cell(row=next_row + 1, column=2, value=qty)
    ws.cell(row=next_row + 2, column=1, value="Exchange rate (BDT per USD)").font = Font(bold=True)
    ws.cell(row=next_row + 2, column=2, value=costing.get("exchange_rate_bdt_per_usd"))

    r = next_row + 4
    ws.cell(row=r, column=1, value="Formulas applied").font = Font(bold=True, size=12)
    for i, f in enumerate(costing.get("formulas", []), start=r + 1):
        ws.cell(row=i, column=1, value=f)
    ws.cell(row=r + len(costing.get("formulas", [])) + 2, column=1,
            value="Figures are produced by a deterministic engine from the inputs above. Verify before quoting.")

    if fabric:
        fs = wb.create_sheet("Fabric")
        _sheet_header(fs, "Fabric Consumption", f"Method: {fabric.get('method')}")
        frows = [
            ("Total pieces", fabric.get("total_pieces")),
            ("Net fabric (kg)", fabric.get("net_kg")),
            ("Net fabric (m)", fabric.get("net_m")),
            ("Required kg (efficiency + wastage)", fabric.get("required_kg")),
            ("Required meters", fabric.get("required_m") or fabric.get("required_meters")),
            ("Required yards", fabric.get("required_yards")),
            ("Required lbs", fabric.get("required_lbs")),
            ("Pieces per fabric width", fabric.get("pieces_per_width")),
        ]
        nxt = _write_table(fs, 4, ["Item", "Value"], frows)
        fs.cell(row=nxt + 1, column=1, value="Assumptions").font = Font(bold=True, size=12)
        for i, a in enumerate(fabric.get("assumptions", []), start=nxt + 2):
            fs.cell(row=i, column=1, value=a)

        if fabric.get("per_size"):
            ps = wb.create_sheet("Per size")
            _sheet_header(ps, "Consumption by size")
            unit = fabric.get("per_piece_unit", "")
            hdrs = ["Size", "Quantity", "Area m²/pc", "Net / pc", "Gross / pc", f"Gross total ({unit})"]
            srows = [[s.get("size"), s.get("quantity"), s.get("area_per_piece_m2"),
                      s.get("net_per_piece"), s.get("gross_per_piece"), s.get("gross_total")]
                     for s in fabric["per_size"]]
            _write_table(ps, 4, hdrs, srows)

    wb.save(output_path)
    return output_path


def generate_bom_excel(bom: List[Dict], output_path: str, product: Dict[str, Any] = None):
    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"
    title = "Bill of Materials"
    if product and product.get("name"):
        title += f" — {product['name']} (Rev {product.get('revision', 1)})"
    _sheet_header(ws, title)
    rows = [[b.get("item_type"), b.get("name"), b.get("specification"),
             b.get("quantity_per_unit"), b.get("unit")] for b in bom]
    next_row = _write_table(ws, 4, ["Type", "Item", "Specification", "Qty / garment", "Unit"], rows)
    if not rows:
        ws.cell(row=next_row, column=1, value="No BOM items recorded yet.")
    wb.save(output_path)
    return output_path


def generate_measurement_excel(measurements: List[Dict], output_path: str, product: Dict[str, Any] = None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Measurements"
    title = "Measurement Chart (cm)"
    if product and product.get("name"):
        title += f" — {product['name']} (Rev {product.get('revision', 1)})"
    _sheet_header(ws, title)
    rows = [[m.get("point_of_measure"), m.get("size"), m.get("value_cm"),
             m.get("tolerance_cm"), m.get("notes")] for m in measurements]
    next_row = _write_table(ws, 4, ["Point of measure", "Size", "Value (cm)", "Tolerance ±", "Notes"], rows)
    if not rows:
        ws.cell(row=next_row, column=1,
                value="No measurements recorded yet — enter values from an approved sample or buyer spec sheet.")
    wb.save(output_path)
    return output_path


# ===================================================================== Tech pack
# A complete technical pack: cover + summary, measurement chart with grading,
# colourways, cutting plan, sewing operation bulletin, finishing / packing,
# quality plan and the grossed-up production material requirement.
#
# Every table is generated from the saved tech pack, and every missing value is
# printed as "not provided" rather than left blank or guessed.

TECHPACK_FIELDS = [
    ("style_no", "Style no."), ("style_name", "Style name"), ("buyer", "Buyer"),
    ("season", "Season"), ("factory", "Factory / unit"), ("merchandiser", "Merchandiser"),
    ("order_qty", "Order quantity (pcs)"), ("ship_date", "Ship date"),
    ("fabric_main", "Main fabric"), ("gsm", "Fabric weight (gsm)"),
    ("size_range", "Size range"), ("wash", "Wash / finish"),
    ("packing_method", "Packing"), ("country_of_origin", "Country of origin"),
]


def _nv(value: Any) -> str:
    """'not provided' instead of an empty cell, so gaps are visible in print."""
    if value is None or value == "" or value == []:
        return "<i>not provided</i>"
    return str(value)


def _techpack_story(story: List[Any], styles, product: Dict[str, Any], techpack: Dict[str, Any],
                    measurements: List[Dict]) -> None:
    from . import techpack_service as tp  # local import keeps module load order simple

    spec = tp.normalise(techpack)
    summary = spec.get("summary") or {}
    qty = tp.total_pieces(spec)
    mats = tp.material_plan(spec, qty)
    prod = tp.production_summary(spec, qty)

    # ---------------- cover block
    story.append(Paragraph(_cell(summary.get("style_name") or product.get("name", "Untitled")), styles["Title2"]))
    story.append(Paragraph(
        f"Style {_cell(summary.get('style_no'))} &nbsp;·&nbsp; Rev {_cell(product.get('revision', 1))} "
        f"&nbsp;·&nbsp; {_cell(product.get('garment_type'))} &nbsp;·&nbsp; Order {qty:,} pcs "
        f"&nbsp;·&nbsp; Generated {_now()}", styles["Meta"]))
    story.append(Spacer(1, 4 * mm))

    if summary.get("remarks"):
        story.append(Paragraph(str(summary["remarks"]), styles["Body8"]))
        story.append(Spacer(1, 3 * mm))

    rows = [["Field", "Value", "Field", "Value"]]
    pairs = [(k, label) for k, label in TECHPACK_FIELDS]
    for i in range(0, len(pairs), 2):
        left = pairs[i]
        right = pairs[i + 1] if i + 1 < len(pairs) else ("", "")
        rows.append([left[1], _nv(summary.get(left[0])),
                     right[1], _nv(summary.get(right[0])) if right[0] else ""])
    story.append(Paragraph("1 · Style summary", styles["Heading3"]))
    story.append(_table(rows, col_widths=[28 * mm, 52 * mm, 28 * mm, 52 * mm], font_size=7.5))
    story.append(Spacer(1, 4 * mm))

    # ---------------- production at a glance
    story.append(Paragraph("2 · Production at a glance", styles["Heading3"]))
    glance = [["Measure", "Value", "Measure", "Value"],
              ["Total SAM / pc", f"{prod['total_minutes_per_pc']} min", "Operators (sewing line)", prod["operators"]],
              ["Cutting min / pc", prod["cutting_minutes_per_pc"], "Line efficiency", f"{prod['line_efficiency_pct']}%"],
              ["Sewing SAM / pc", prod["sewing_sam_minutes"], "Output per hour", prod["pieces_per_hour"]],
              ["Finishing min / pc", prod["finishing_minutes_per_pc"], "Output per 8 h day", prod["pieces_per_day_8h"]],
              ["Total operator minutes", f"{prod['total_operator_minutes']:,.0f}", "Line hours for the order",
               prod["line_hours_required"]],
              ["Working days (8 h, one line)", prod["working_days_8h_single_line"], "Material cost / pc (USD)",
               f"${mats['material_cost_per_pc_usd']}"]]
    story.append(_table(glance, col_widths=[42 * mm, 38 * mm, 42 * mm, 38 * mm], font_size=7.5))
    story.append(Spacer(1, 4 * mm))

    # ---------------- size matrix + colourways
    story.append(Paragraph("3 · Size matrix and colourways", styles["Heading3"]))
    breakdown = spec.get("size_breakdown") or []
    if breakdown:
        head = ["Colour / style", *[r.get("size") or "" for r in breakdown], "Total"]
        body = [[_cell(b.get("color") or "All"), *[f"{b.get('qty'):,}" for b in breakdown],
                 f"{sum(int(b.get('qty') or 0) for b in breakdown):,}"]]
        story.append(_table([head, *body], font_size=7.5))
    else:
        story.append(Paragraph(f"Order quantity: {qty:,} pcs. No size matrix entered - add one to plan "
                               f"cutting per size.", styles["Body8"]))
    colorways = spec.get("colorways") or []
    if colorways:
        story.append(Spacer(1, 2 * mm))
        story.append(_table([["Colour", "Code / Pantone", "Qty (pcs)", "Notes"],
                             *[[_cell(c.get("name")), _cell(c.get("code")), _cell(c.get("qty")),
                                _cell(c.get("notes"))] for c in colorways]],
                            col_widths=[40 * mm, 45 * mm, 25 * mm, 50 * mm], font_size=7.5))
    story.append(Spacer(1, 4 * mm))

    # ---------------- measurement chart
    story.append(Paragraph("4 · Measurement chart (cm)", styles["Heading3"]))
    if measurements:
        sizes = []
        for m in measurements:
            if m.get("size") and m["size"] not in sizes:
                sizes.append(m["size"])
        pom_order: List[str] = []
        values: Dict[tuple, Dict[str, Any]] = {}
        for m in measurements:
            key = m.get("point_of_measure")
            if key not in pom_order:
                pom_order.append(key)
            values[(key, m.get("size"))] = m
        head = ["Point of measure", *sizes, "Tol ±"]
        body = []
        for pom in pom_order:
            tol = next((values[(pom, s)].get("tolerance_cm") for s in sizes
                        if values.get((pom, s)) and values[(pom, s)].get("tolerance_cm") is not None), None)
            body.append([pom, *[_cell((values.get((pom, s)) or {}).get("value_cm")) for s in sizes],
                         _cell(tol)])
        story.append(_table([head, *body], font_size=7.5))
        story.append(Paragraph("Values are the measured / approved figures entered by the merchandiser. "
                               "Tolerance is the allowed deviation at inspection.", styles["Meta"]))
    else:
        story.append(Paragraph("No measurements entered. Points of measure must come from the buyer spec "
                               "sheet or an approved sample - they are never inferred.", styles["Warn"]))
    story.append(Spacer(1, 4 * mm))

    # ---------------- cutting
    cutting = spec.get("cutting") or {}
    story.append(Paragraph("5 · Cutting plan", styles["Heading3"]))
    cut_head = [["Parameter", "Value", "Parameter", "Value"],
                ["Fabric width", f"{_cell(cutting.get('fabric_width_cm'))} cm",
                 "Marker length", f"{_cell(cutting.get('marker_length_m'))} m"],
                ["Marker efficiency", f"{_cell(cutting.get('marker_efficiency_pct'))}%",
                 "Plies per lay", _cell(cutting.get("lay_plies"))],
                ["Lays planned", _cell(cutting.get("lay_count")),
                 "Pcs per lay", _cell(cutting.get("cut_qty_per_lay"))],
                ["Spreading", _nv(cutting.get("spreading_method")),
                 "Relaxation", f"{_cell(cutting.get('relaxation_hours'))} h"],
                ["Bundling", _nv(cutting.get("bundling")), "Fusing", _nv(cutting.get("fusing"))]]
    story.append(_table(cut_head, col_widths=[30 * mm, 50 * mm, 30 * mm, 50 * mm], font_size=7.5))
    if cutting.get("operations"):
        story.append(Spacer(1, 2 * mm))
        rows = [["#", "Cutting operation", "Equipment", "Std min / lay", "Control point"]]
        for op in cutting["operations"]:
            rows.append([str(op.get("seq") or ""), _cell(op.get("operation")), _cell(op.get("equipment")),
                         _cell(op.get("standard_time_min")), _cell(op.get("control_point"))])
        story.append(_table(rows, col_widths=[8 * mm, 55 * mm, 42 * mm, 22 * mm, 53 * mm], font_size=7))
    if cutting.get("notes"):
        story.append(Spacer(1, 2 * mm))
        for n in cutting["notes"]:
            story.append(Paragraph(f"• {n}", styles["Body8"]))
    story.append(Spacer(1, 4 * mm))

    # ---------------- sewing
    sewing = spec.get("sewing") or {}
    story.append(Paragraph("6 · Sewing operation bulletin", styles["Heading3"]))
    story.append(Paragraph(
        f"Layout: {_nv(sewing.get('layout'))} &nbsp;·&nbsp; Operators: {_cell(sewing.get('operators'))} "
        f"&nbsp;·&nbsp; Line efficiency: {_cell(sewing.get('line_efficiency_pct'))}% &nbsp;·&nbsp; "
        f"Total SAM: {prod['sewing_sam_minutes']} min &nbsp;·&nbsp; Target: {prod['pieces_per_hour']} pcs/h",
        styles["Meta"]))
    if sewing.get("operations"):
        rows = [["#", "Operation", "Machine", "Stitch", "SPI", "S/A mm", "Thread", "SAM", "Remarks"]]
        for op in sewing["operations"]:
            rows.append([str(op.get("seq") or ""), _cell(op.get("operation")), _cell(op.get("machine")),
                         _cell(op.get("stitch_class")), _cell(op.get("spi")), _cell(op.get("seam_allowance_mm")),
                         _cell(op.get("thread")), _cell(op.get("sam_min")), _cell(op.get("remarks"))])
        rows.append(["", "Total SAM", "", "", "", "", "", f"{prod['sewing_sam_minutes']}", ""])
        story.append(_table(rows, col_widths=[7 * mm, 45 * mm, 32 * mm, 12 * mm, 11 * mm, 11 * mm,
                                              18 * mm, 11 * mm, 33 * mm], font_size=6.6))
        story.append(Paragraph("Stitch class per ISO 4915 (301 lockstitch, 504 4-thread overlock, "
                               "516 5-thread overlock, 602 coverstitch, 304 bartack).", styles["Meta"]))
    else:
        story.append(Paragraph("No sewing operations entered yet - load the starter template in the app "
                               "and edit it for this style.", styles["Warn"]))
    story.append(Spacer(1, 4 * mm))

    # ---------------- finishing, packing, QC
    finishing = spec.get("finishing") or {}
    packing = spec.get("packing") or {}
    qc = spec.get("qc") or {}
    story.append(Paragraph("7 · Finishing and packing", styles["Heading3"]))
    if finishing.get("operations"):
        rows = [["#", "Finishing operation", "Machine / station", "Min / pc"]]
        for op in finishing["operations"]:
            rows.append([str(op.get("seq") or ""), _cell(op.get("operation")), _cell(op.get("machine")),
                         _cell(op.get("sam_min"))])
        story.append(_table(rows, col_widths=[8 * mm, 80 * mm, 60 * mm, 32 * mm], font_size=7))
        story.append(Spacer(1, 2 * mm))
    pack_rows = [["Packing item", "Specification"],
                 ["Poly bag", _nv(packing.get("poly_bag"))],
                 ["Carton", _nv(packing.get("carton"))],
                 ["Pcs / carton", _cell(packing.get("pcs_per_carton"))],
                 ["Shipping marks", _nv(packing.get("shipping_marks"))]]
    story.append(_table(pack_rows, col_widths=[45 * mm, 135 * mm], font_size=7.5))
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("8 · Quality plan", styles["Heading3"]))
    story.append(_table([["Control", "Standard"],
                         ["Inline inspection", _nv(qc.get("inline_aql"))],
                         ["Final inspection", _nv(qc.get("final_aql"))],
                         ["Critical defects", _nv(qc.get("critical_defects"))]],
                        col_widths=[45 * mm, 135 * mm], font_size=7.5))
    if qc.get("points"):
        story.append(Spacer(1, 2 * mm))
        for p in qc["points"]:
            story.append(Paragraph(f"• {p}", styles["Body8"]))
    story.append(Spacer(1, 4 * mm))

    # ---------------- materials
    story.append(KeepTogether([Paragraph("9 · Production material requirement", styles["Heading3"]),
                               Paragraph(
        f"For {qty:,} pcs: gross qty = qty per garment x order quantity x (1 + wastage %). "
        f"Material cost for the order: <b>${mats['material_cost_total_usd']:,.2f}</b> "
        f"(${mats['material_cost_per_pc_usd']} per pc).", styles["Meta"])]))
    if mats["rows"]:
        rows = [["Category", "Item", "Specification", "Unit", "Qty / pc", "Waste %",
                 "Gross qty", "Price USD", "Cost USD"]]
        for r in mats["rows"]:
            rows.append([r["category_label"], r["item"], _cell(r["specification"]), r["unit"],
                         _cell(r["qty_per_pc"]), _cell(r["wastage_pct"]),
                         f"{r['gross_total']:,}", _cell(r["unit_price_usd"]),
                         f"{r['cost_total_usd']:,.2f}"])
        story.append(_table(rows, col_widths=[27 * mm, 27 * mm, 40 * mm, 10 * mm, 14 * mm,
                                              12 * mm, 18 * mm, 15 * mm, 17 * mm], font_size=6.4))
        story.append(Spacer(1, 2 * mm))
        story.append(_table([["Category", "Cost for the order (USD)"],
                             *[[k, f"${v:,.2f}"] for k, v in mats["by_category_usd"].items()],
                             ["Total material cost", f"${mats['material_cost_total_usd']:,.2f}"]],
                            col_widths=[90 * mm, 90 * mm], font_size=7.5))
    else:
        story.append(Paragraph("No material list yet. Load the starter template in the app to get the full "
                               "fabric, trim, thread, label and packing breakdown for this garment.", styles["Warn"]))
    story.append(Spacer(1, 5 * mm))

    # ---------------- sign-off (a pack is not released until this is signed)
    story.append(KeepTogether([
        Paragraph("10 · Approval and sign-off", styles["Heading3"]),
        Paragraph("This revision is released for sampling / bulk only when the three signatures below are "
                  "in place. Any change to fabric, trim, measurement or construction raises a new revision.",
                  styles["Meta"]),
        Spacer(1, 2 * mm),
        _table([["Role", "Name", "Signature", "Date"],
                ["Merchandiser (prepared)", "", "", ""],
                ["Technical / QA (checked)", "", "", ""],
                ["Production head (approved)", "", "", ""],
                ["Buyer / buying house", "", "", ""]],
               col_widths=[52 * mm, 48 * mm, 50 * mm, 30 * mm], font_size=7.5),
        Spacer(1, 4 * mm),
        Paragraph(
            "Starter templates are industry-typical values supplied as an editable starting point, not a buyer "
            "standard. Confirm every quantity, stitch, seam allowance and AQL against the approved sample and "
            "the buyer's own specification before bulk production.", styles["Meta"]),
    ]))


def generate_techpack_doc_pdf(product: Dict[str, Any], measurements: List[Dict], bom: List[Dict],
                              techpack: Dict[str, Any], output_path: str,
                              ai_analysis: Dict[str, Any] = None, fabric: Dict[str, Any] = None,
                              costing: Dict[str, Any] = None):
    """Full technical pack PDF (cover, cutting, sewing, finishing, materials)."""
    from . import techpack_service as tp

    styles = _styles()
    spec = tp.normalise(techpack)
    summary = spec.get("summary") or {}
    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=15 * mm, bottomMargin=16 * mm,
                            leftMargin=13 * mm, rightMargin=13 * mm,
                            title=f"Tech Pack - {summary.get('style_name') or product.get('name', 'Untitled')}",
                            author="AI Merchandiser BD")
    story: List[Any] = []
    story.append(Paragraph("AI MERCHANDISER BD · TECHNICAL PACK", styles["Brand"]))
    _techpack_story(story, styles, product, techpack, measurements)

    # optional calculation blocks, appended only when the caller supplies them
    if fabric:
        story.append(Paragraph("10 · Fabric consumption check", styles["Heading3"]))
        story.append(_table([["Item", "Value"],
                             ["Method", _cell(fabric.get("method"))],
                             ["Total pieces", _cell(fabric.get("total_pieces"))],
                             ["Required with wastage",
                              f"{_cell(fabric.get('required_kg'))} kg / {_cell(fabric.get('required_m'))} m"],
                             ["Required yards", _cell(fabric.get("required_yards"))]],
                            col_widths=[70 * mm, 110 * mm], font_size=7.5))
        story.append(Spacer(1, 3 * mm))
    if costing:
        story.append(Paragraph("11 · Costing summary", styles["Heading3"]))
        cur = costing.get("currency", "")
        story.append(_table([["Cost element", f"Amount ({cur})"],
                             ["FOB per piece", _cell(costing.get("fob_per_piece"))],
                             ["FOB total (order)", _cell(costing.get("fob_total"))]],
                            col_widths=[90 * mm, 90 * mm], font_size=7.5))
        story.append(Spacer(1, 3 * mm))

    story.append(Paragraph(
        "This tech pack was produced from data entered in AI Merchandiser BD. Verify all measurements, "
        "fabric quality, stitch densities and costing against an approved sample before bulk production.",
        styles["Meta"]))

    def _footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(13 * mm, 9 * mm,
                          f"AI Merchandiser BD · {_cell(summary.get('style_no') or product.get('name'))} "
                          f"· Rev {_cell(product.get('revision', 1))}")
        canvas.drawRightString(A4[0] - 13 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_path


def generate_techpack_workbook(product: Dict[str, Any], measurements: List[Dict], techpack: Dict[str, Any],
                               output_path: str):
    """One sheet per section so the factory can work the numbers, not read a PDF."""
    from . import techpack_service as tp

    spec = tp.normalise(techpack)
    summary = spec.get("summary") or {}
    qty = tp.total_pieces(spec)
    mats = tp.material_plan(spec, qty)
    prod = tp.production_summary(spec, qty)

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    _sheet_header(ws, f"Tech Pack — {summary.get('style_name') or product.get('name')}",
                  f"Style {summary.get('style_no') or '—'} · Rev {product.get('revision', 1)} · "
                  f"Order {qty} pcs · generated {_now()}")

    rows = [(label, summary.get(key)) for key, label in TECHPACK_FIELDS]
    rows += [("Total SAM / pc (min)", prod["total_minutes_per_pc"]),
             ("Sewing SAM / pc (min)", prod["sewing_sam_minutes"]),
             ("Operators", prod["operators"]),
             ("Line efficiency (%)", prod["line_efficiency_pct"]),
             ("Output per hour (pcs)", prod["pieces_per_hour"]),
             ("Line hours for the order", prod["line_hours_required"]),
             ("Material cost total (USD)", mats["material_cost_total_usd"]),
             ("Material cost / pc (USD)", mats["material_cost_per_pc_usd"])]
    _write_table(ws, 4, ["Field", "Value"], rows)

    # measurement chart, graded by size
    ms = wb.create_sheet("Measurements")
    _sheet_header(ms, "Measurement chart (cm)")
    sizes: List[str] = []
    poms: List[str] = []
    for m in measurements:
        if m.get("size") and m["size"] not in sizes:
            sizes.append(m["size"])
        if m.get("point_of_measure") and m["point_of_measure"] not in poms:
            poms.append(m["point_of_measure"])
    if measurements:
        grid = {((m.get("point_of_measure")), m.get("size")): m for m in measurements}
        table = [[pom, *[ (grid.get((pom, s)) or {}).get("value_cm") for s in sizes],
                  next((v.get("tolerance_cm") for k, v in grid.items()
                        if k[0] == pom and v.get("tolerance_cm") is not None), None)] for pom in poms]
        _write_table(ms, 4, ["Point of measure", *sizes, "Tol ±"], table)
    else:
        ms.cell(row=5, column=1, value="No measurements entered yet.")

    # cutting
    cs = wb.create_sheet("Cutting")
    _sheet_header(cs, "Cutting plan")
    cutting = spec.get("cutting") or {}
    cut_rows = [("Fabric width (cm)", cutting.get("fabric_width_cm")),
                ("Marker length (m)", cutting.get("marker_length_m")),
                ("Marker efficiency (%)", cutting.get("marker_efficiency_pct")),
                ("Plies per lay", cutting.get("lay_plies")),
                ("Lays planned", cutting.get("lay_count")),
                ("Pieces per lay", cutting.get("cut_qty_per_lay")),
                ("Spreading method", cutting.get("spreading_method")),
                ("Relaxation (h)", cutting.get("relaxation_hours")),
                ("Bundling", cutting.get("bundling")),
                ("Fusing", cutting.get("fusing"))]
    nxt = _write_table(cs, 4, ["Parameter", "Value"], cut_rows)
    if cutting.get("operations"):
        ops = [[o.get("seq"), o.get("operation"), o.get("equipment"),
                o.get("standard_time_min"), o.get("control_point")] for o in cutting["operations"]]
        _write_table(cs, nxt + 1, ["#", "Operation", "Equipment", "Std min / lay", "Control point"], ops)
    for note in cutting.get("notes") or []:
        cs.cell(row=cs.max_row + 1, column=1, value=f"• {note}")

    # sewing
    ss = wb.create_sheet("Sewing")
    _sheet_header(ss, "Sewing operation bulletin",
                  f"Operators {prod['operators']} · efficiency {prod['line_efficiency_pct']}% · "
                  f"SAM {prod['sewing_sam_minutes']} min · target {prod['pieces_per_hour']} pcs/h")
    sewing = spec.get("sewing") or {}
    if sewing.get("operations"):
        ops = [[o.get("seq"), o.get("operation"), o.get("machine"), o.get("stitch_class"), o.get("spi"),
                o.get("seam_allowance_mm"), o.get("thread"), o.get("sam_min"), o.get("remarks")]
               for o in sewing["operations"]]
        ops.append([None, "Total SAM", None, None, None, None, None, prod["sewing_sam_minutes"], None])
        _write_table(ss, 4, ["#", "Operation", "Machine", "Stitch", "SPI", "S/A mm", "Thread", "SAM min",
                             "Remarks"], ops)
    else:
        ss.cell(row=5, column=1, value="No sewing operations entered yet.")

    # finishing
    fs = wb.create_sheet("Finishing")
    _sheet_header(fs, "Finishing and packing")
    fin = spec.get("finishing") or {}
    if fin.get("operations"):
        _write_table(fs, 4, ["#", "Operation", "Machine / station", "Min / pc"],
                     [[o.get("seq"), o.get("operation"), o.get("machine"), o.get("sam_min")]
                      for o in fin["operations"]])
    packing = spec.get("packing") or {}
    _write_table(fs, fs.max_row + 2, ["Packing item", "Specification"],
                 [("Poly bag", packing.get("poly_bag")), ("Carton", packing.get("carton")),
                  ("Pcs / carton", packing.get("pcs_per_carton")),
                  ("Shipping marks", packing.get("shipping_marks"))])

    # materials
    ms2 = wb.create_sheet("Materials")
    _sheet_header(ms2, "Production material requirement",
                  f"Order {qty} pcs · gross = qty/pc × order qty × (1 + wastage %) · "
                  f"total ${mats['material_cost_total_usd']:,.2f}")
    if mats["rows"]:
        _write_table(ms2, 4,
                     ["Category", "Item", "Specification", "Supplier", "Unit", "Qty / pc", "Waste %",
                      "Net qty", "Gross qty", "Price USD", "Cost / pc USD", "Cost total USD"],
                     [[r["category_label"], r["item"], r["specification"], r["supplier"], r["unit"],
                       r["qty_per_pc"], r["wastage_pct"], r["net_total"], r["gross_total"],
                       r["unit_price_usd"], r["cost_per_pc_usd"], r["cost_total_usd"]] for r in mats["rows"]])
        _write_table(ms2, ms2.max_row + 2, ["Category", "Cost for the order (USD)"],
                     [[k, v] for k, v in mats["by_category_usd"].items()]
                     + [["Total material cost", mats["material_cost_total_usd"]]])
    else:
        ms2.cell(row=5, column=1, value="No material list yet.")

    # QC
    qs = wb.create_sheet("Quality")
    _sheet_header(qs, "Quality plan")
    qc = spec.get("qc") or {}
    _write_table(qs, 4, ["Control", "Standard"],
                 [("Inline inspection", qc.get("inline_aql")), ("Final inspection", qc.get("final_aql")),
                  ("Critical defects", qc.get("critical_defects"))])
    for point in qc.get("points") or []:
        qs.cell(row=qs.max_row + 1, column=1, value=f"• {point}")

    wb.save(output_path)
    return output_path
