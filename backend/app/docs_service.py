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


def _table(rows: List[List[str]], col_widths=None, font_size=8):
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
