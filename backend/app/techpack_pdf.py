"""Reference-style technical pack PDF.

The layout follows the tech pack a buyer's technical team actually circulates:

    page 1  cover - style identity, reference image / flat, design signatures,
                    colourway and print direction, order summary
    page 2  technical sketch - front and back flat with numbered callouts and the
                    construction notes those numbers refer to
    page 3  bill of materials and trim schedule
    page 4  construction and stitch specification
    page 5  measurement chart (point of measure x size, with tolerance)
    page 6+ finishing, packing, inspection, approval and sign-off

The page count is not fixed: a section is only emitted when it has content, and
missing values print as "not provided" instead of being invented or left blank.
The footer on every page shows the style, the style number and "Page n of N".
"""
from __future__ import annotations

import base64
import io
import os
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, KeepTogether, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

from . import flats

# --------------------------------------------------------------------------- palette
NAVY = colors.HexColor("#16233a")
NAVY_SOFT = colors.HexColor("#e8ecf3")
RULE = colors.HexColor("#c3ccd9")
GREY = colors.HexColor("#5b6779")
INK = colors.HexColor("#1f2937")
ZEBRA = colors.HexColor("#f6f8fa")
ACCENT = colors.HexColor("#8a6a3f")

PAGE_W, PAGE_H = A4
MARGIN_L = MARGIN_R = 16 * mm
MARGIN_T = 20 * mm
MARGIN_B = 18 * mm
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R
FOOTER_Y = 11 * mm


def _page_label(page: int, total: int) -> str:
    """Placeholder during layout; the canvas pass overwrites it with the real total."""
    return f"Page {page} of {total}"


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%d %b %Y")


def _qty_label(qty: int, explicit: bool) -> str:
    """Order quantity, or an honest gap when only the placeholder of 1 exists."""
    return f"{qty:,} pcs" if explicit else "not provided"


def _has(*values: Any) -> bool:
    """True when at least one real value was supplied (0 counts as real, '' does not)."""
    return any(v is not None and v != "" and v != [] for v in values)


def _val(value: Any) -> str:
    """Print a real value, or an explicit gap. Never a guess."""
    if value is None or value == "" or value == [] or value == {}:
        return "not provided"
    if isinstance(value, float):
        if value == 0:
            return "0"
        if abs(value) < 1:
            return f"{value:.4g}"
        return f"{value:,.4g}" if abs(value) < 1000 else f"{value:,.0f}"
    return str(value)


def _text(value: Any, blank_ok: bool = False) -> str:
    """Escape a value for a table cell; blank_ok leaves an empty cell for hand-entry."""
    if blank_ok and (value is None or value == ""):
        return ""
    return _esc(value)


def _esc(value: Any) -> str:
    text = _val(value)
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- styles
def _styles() -> Dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "Kicker": ParagraphStyle("Kicker", parent=base["Normal"], fontName="Helvetica-Bold",
                                 fontSize=7.2, leading=9, textColor=ACCENT, spaceAfter=2.6),
        "CoverTitle": ParagraphStyle("CoverTitle", parent=base["Normal"], fontName="Helvetica-Bold",
                                     fontSize=25, leading=28, textColor=NAVY, spaceAfter=3),
        "CoverSub": ParagraphStyle("CoverSub", parent=base["Normal"], fontName="Helvetica",
                                   fontSize=10.5, leading=14, textColor=GREY),
        "PageTitle": ParagraphStyle("PageTitle", parent=base["Normal"], fontName="Helvetica-Bold",
                                    fontSize=15, leading=18, textColor=NAVY, spaceAfter=1),
        "PageSub": ParagraphStyle("PageSub", parent=base["Normal"], fontName="Helvetica",
                                  fontSize=8.4, leading=11.4, textColor=GREY),
        "Heading": ParagraphStyle("Heading", parent=base["Normal"], fontName="Helvetica-Bold",
                                  fontSize=9.2, leading=11.5, textColor=NAVY, spaceBefore=7, spaceAfter=3.5),
        "Body": ParagraphStyle("Body", parent=base["Normal"], fontName="Helvetica", fontSize=8.2,
                               leading=11.4, textColor=INK, alignment=TA_LEFT),
        "Small": ParagraphStyle("Small", parent=base["Normal"], fontName="Helvetica", fontSize=7.2,
                                leading=9.8, textColor=GREY),
        "Cell": ParagraphStyle("Cell", parent=base["Normal"], fontName="Helvetica", fontSize=7.1,
                               leading=9.2, textColor=INK),
        "CellB": ParagraphStyle("CellB", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.1,
                                leading=9.2, textColor=INK),
        "CellHead": ParagraphStyle("CellHead", parent=base["Normal"], fontName="Helvetica-Bold",
                                   fontSize=6.9, leading=8.8, textColor=colors.white),
        "Signature": ParagraphStyle("Signature", parent=base["Normal"], fontName="Helvetica",
                                    fontSize=7.4, leading=10.4, textColor=GREY),
    }


# --------------------------------------------------------------------------- flowables
class Rule(Flowable):
    """Thin hairline used under section titles and above the footer."""

    def __init__(self, width: float, thickness: float = 0.6, colour=RULE, space: float = 2.0):
        super().__init__()
        self.width, self.thickness, self.colour, self.space = width, thickness, colour, space
        self.height = thickness + space * 2

    def draw(self):
        self.canv.setStrokeColor(self.colour)
        self.canv.setLineWidth(self.thickness)
        self.canv.line(0, self.space, self.width, self.space)


class SectionTitle(Flowable):
    """Numbered section header: '02  TECHNICAL SKETCH' over a hairline rule."""

    def __init__(self, number: str, title: str, width: float, note: str = ""):
        super().__init__()
        self.number, self.title, self.width, self.note = number, title, width, note
        self.height = (26 if note else 23)

    def draw(self):
        c = self.canv
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 7.4)
        c.drawString(0, 7, self.number)
        c.setFont("Helvetica-Bold", 11.6)
        c.drawString(16, 7, self.title.upper())
        if self.note:
            c.setFillColor(GREY)
            c.setFont("Helvetica", 7.2)
            c.drawRightString(self.width, 8, self.note)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.7)
        c.line(0, 3, self.width, 3)


def _renumber(story: Sequence[Any]) -> None:
    """Give every section a sequential number, so optional sections leave no gaps."""
    index = 0
    for item in story:
        if isinstance(item, SectionTitle):
            index += 1
            item.number = f"{index:02d}"


class FlatFigure(Flowable):
    """Front + back technical flat drawn with the vector engine."""

    def __init__(self, garment: str, width: float, height: float, show_callouts: bool = True):
        super().__init__()
        self.garment, self.width, self.height = garment, width, height
        self.show_callouts = show_callouts
        self.height = height

    def draw(self):
        flats.draw_pair_on(self.canv, 0, 0, self.width, self.height,
                           self.garment, show_callouts=self.show_callouts)


class Swatch(Flowable):
    """Colour chip: a filled square with the code printed under it."""

    # The chip always sits this far above the baseline, whether or not a caption
    # is printed under it, so the declared height must include it too - otherwise
    # the square overflows its cell and paints over the table header.
    CAPTION_H = 10.0

    def __init__(self, size: float, hex_value: str = "", label: str = ""):
        super().__init__()
        self.size, self.hex_value, self.label = size, hex_value, label
        self.width = size
        self.height = size + self.CAPTION_H

    def draw(self):
        c = self.canv
        fill = NAVY_SOFT
        if self.hex_value:
            try:
                fill = colors.HexColor(self.hex_value if self.hex_value.startswith("#")
                                       else "#" + self.hex_value)
            except Exception:
                fill = NAVY_SOFT
        c.setFillColor(fill)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.rect(0, self.CAPTION_H, self.size, self.size, stroke=1, fill=1)
        if not self.hex_value:
            c.setFillColor(GREY)
            c.setFont("Helvetica", 5.4)
            c.drawCentredString(self.size / 2, self.CAPTION_H + self.size / 2 - 2, "n/a")
        if self.label:
            c.setFillColor(GREY)
            c.setFont("Helvetica", 5.8)
            c.drawCentredString(self.size / 2, 2.5, self.label[:12])


class ReferenceImage(Flowable):
    """The uploaded design reference, cropped to a card; a drawn placeholder if none."""

    def __init__(self, data_url: str | None, width: float, height: float, garment: str,
                 caption: str = "Design reference"):
        super().__init__()
        self.data_url, self.width, self.height = data_url, width, height
        self.garment, self.caption = garment, caption
        self.height = height

    def draw(self):
        c = self.canv
        c.saveState()
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.setFillColor(colors.HexColor("#fbfcfd"))
        c.rect(0, 0, self.width, self.height, stroke=1, fill=1)

        image = _decode_image(self.data_url)
        if image is not None:
            (img_w, img_h), reader = image
            inner_w, inner_h = self.width - 10, self.height - 22
            scale = min(inner_w / max(img_w, 1), inner_h / max(img_h, 1))
            draw_w, draw_h = img_w * scale, img_h * scale
            try:
                c.drawImage(reader, (self.width - draw_w) / 2, 16 + (inner_h - draw_h) / 2,
                            draw_w, draw_h, mask="auto")
            except Exception:
                self._placeholder(c)
        else:
            self._placeholder(c)

        c.setFillColor(GREY)
        c.setFont("Helvetica", 6.2)
        c.drawCentredString(self.width / 2, 6.5, self.caption)
        c.restoreState()

    def _placeholder(self, c):
        m = flats.MODELS[flats.model_for(self.garment)]
        f = flats.Flat(c, 8, 20, self.width - 16, self.height - 34, m)
        flats.draw_front(f, self.garment, show_callouts=False)
        c.setFillColor(GREY)
        c.setFont("Helvetica-Oblique", 6)
        pass


def _decode_image(data_url: str | None):
    """(width, height) plus an ImageReader for a stored data URL, else None."""
    if not data_url or not isinstance(data_url, str) or "," not in data_url:
        return None
    try:
        from reportlab.lib.utils import ImageReader
        raw = base64.b64decode(data_url.split(",", 1)[1])
        reader = ImageReader(io.BytesIO(raw))
        w, h = reader.getSize()
        return (w, h), reader
    except Exception:
        return None


# --------------------------------------------------------------------------- tables
def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]], widths: Sequence[float],
           font: float = 7.1, zebra: bool = True, align_right_from: Optional[int] = None,
           styles: Dict[str, ParagraphStyle] | None = None, blank_ok: bool = False):
    """Navy header, zebra body, hairline grid - the pack's only table style."""
    st = styles or _styles()
    cell = ParagraphStyle("CellX", parent=st["Cell"], fontSize=font, leading=font * 1.32)
    head = ParagraphStyle("HeadX", parent=st["CellHead"], fontSize=font - 0.2,
                          leading=(font - 0.2) * 1.3)
    data = [[Paragraph(str(h), head) for h in headers]]
    for row in rows:
        data.append([Paragraph(_text(v, blank_ok), cell) for v in row])

    table = Table(data, colWidths=list(widths), repeatRows=1, hAlign="LEFT")
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
    ]
    if zebra:
        for i in range(1, len(data)):
            if i % 2 == 0:
                commands.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    if align_right_from is not None:
        commands.append(("ALIGN", (align_right_from, 1), (-1, -1), "RIGHT"))
    table.setStyle(TableStyle(commands))
    return table


def _colourway_table(colorways: Sequence[Dict[str, Any]], styles: Dict[str, ParagraphStyle]):
    """Colour rows with a real chip in the first column, so the shade sits next to its name."""
    widths = [22 * mm, 38 * mm, 42 * mm, 20 * mm, CONTENT_W - 122 * mm]
    cell = ParagraphStyle("CwCell", parent=styles["Cell"], fontSize=6.9, leading=9.2)
    head = ParagraphStyle("CwHead", parent=styles["CellHead"], fontSize=6.7, leading=8.8)
    data: List[List[Any]] = [[Paragraph(h, head) for h in
                              ("Swatch", "Colour", "Code / Pantone", "Qty (pcs)", "Placement / notes")]]
    for c in colorways:
        data.append([
            Swatch(11 * mm, str(c.get("hex") or ""), ""),
            Paragraph(_esc(c.get("name")), cell),
            Paragraph(_esc(c.get("code")), cell),
            Paragraph(_esc(c.get("qty")), cell),
            Paragraph(_esc(c.get("notes")), cell),
        ])
    table = Table(data, colWidths=widths, hAlign="LEFT", repeatRows=1)
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.0),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (3, 1), (3, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            commands.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    table.setStyle(TableStyle(commands))
    return table


def _field_grid(pairs: Sequence[Tuple[str, Any]], cols: int = 2, width: float = CONTENT_W,
                font: float = 7.2, styles: Dict[str, ParagraphStyle] | None = None):
    """Label / value grid with a tinted label column - the cover's spec block."""
    st = styles or _styles()
    label_style = ParagraphStyle("LabX", parent=st["Cell"], fontName="Helvetica-Bold",
                                 fontSize=font, leading=font * 1.3, textColor=NAVY)
    value_style = ParagraphStyle("ValX", parent=st["Cell"], fontSize=font, leading=font * 1.3)
    col_w = width / cols
    rows: List[List[Any]] = []
    for i in range(0, len(pairs), cols):
        row = []
        for label, value in pairs[i:i + cols]:
            row.append(Paragraph(str(label), label_style))
            row.append(Paragraph(_esc(value), value_style))
        while len(row) < cols * 2:
            row.append("")
        rows.append(row)

    table = Table(rows, colWidths=[col_w * 0.36, col_w * 0.64] * cols, hAlign="LEFT")
    commands = [
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
    ]
    for c in range(cols):
        commands.append(("BACKGROUND", (c * 2, 0), (c * 2, -1), NAVY_SOFT))
        commands.append(("LINEBEFORE", (c * 2, 0), (c * 2, -1), 0.35, RULE))
    table.setStyle(TableStyle(commands))
    return table


# --------------------------------------------------------------------------- page furniture
class TechPackDoc(BaseDocTemplate):
    """A4 document with a running header line and a 'Page n of N' footer."""

    def __init__(self, path: str, style_label: str, style_no: str, revision: str, **kw):
        super().__init__(path, pagesize=A4, leftMargin=MARGIN_L, rightMargin=MARGIN_R,
                         topMargin=MARGIN_T, bottomMargin=MARGIN_B, **kw)
        self.style_label = style_label
        self.style_no = style_no
        self.revision = revision
        self.total_pages = 0   # the canvas stamps the real total at save time
        frame = Frame(self.leftMargin, self.bottomMargin, CONTENT_W,
                      PAGE_H - MARGIN_T - MARGIN_B, id="body",
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([
            PageTemplate(id="cover", frames=[frame], onPage=self._cover_page),
            PageTemplate(id="inner", frames=[frame], onPage=self._inner_page),
        ])

    # -- footer / header -----------------------------------------------------
    def _footer(self, c):
        c.saveState()
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.line(MARGIN_L, FOOTER_Y + 5.5, PAGE_W - MARGIN_R, FOOTER_Y + 5.5)
        c.setFont("Helvetica-Bold", 6.4)
        c.setFillColor(NAVY)
        c.drawString(MARGIN_L, FOOTER_Y, "TECH PACK")
        c.setFont("Helvetica", 6.4)
        c.setFillColor(GREY)
        x = MARGIN_L + c.stringWidth("TECH PACK", "Helvetica-Bold", 6.4) + 4
        for part in (self.style_label, self.style_no, f"Rev {self.revision}"):
            if not part:
                continue
            c.drawString(x, FOOTER_Y, "|")
            x += c.stringWidth("|", "Helvetica", 6.4) + 4
            c.drawString(x, FOOTER_Y, part)
            x += c.stringWidth(part, "Helvetica", 6.4) + 4
        if self.total_pages:
            c.drawRightString(PAGE_W - MARGIN_R, FOOTER_Y, _page_label(c.getPageNumber(), self.total_pages))
        c.restoreState()

    def _cover_page(self, c, doc):
        self._footer(c)

    def _inner_page(self, c, doc):
        c.saveState()
        c.setFont("Helvetica", 6.2)
        c.setFillColor(GREY)
        c.drawString(MARGIN_L, PAGE_H - 13 * mm, "AI MERCHANDISER BD")
        c.drawRightString(PAGE_W - MARGIN_R, PAGE_H - 13 * mm,
                          f"{self.style_label}  |  {self.style_no}  |  Rev {self.revision}")
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(MARGIN_L, PAGE_H - 14.6 * mm, PAGE_W - MARGIN_R, PAGE_H - 14.6 * mm)
        c.restoreState()
        self._footer(c)


# --------------------------------------------------------------------------- content
def _pairs_from_summary(summary: Dict[str, Any]) -> List[Tuple[str, Any]]:
    """Cover spec block: identity first, then commercial, then fabrication."""
    groups = [
        [("Style no.", summary.get("style_no")), ("Style name", summary.get("style_name")),
         ("Buyer", summary.get("buyer")), ("Season", summary.get("season")),
         ("Factory / unit", summary.get("factory")), ("Merchandiser", summary.get("merchandiser"))],
        [("Order quantity", f"{int(_num(summary.get('order_qty')))} pcs" if summary.get("order_qty")
          else None),
         ("Ship date", summary.get("ship_date")), ("Size range", summary.get("size_range")),
         ("Country of origin", summary.get("country_of_origin")),
         ("Main fabric", summary.get("fabric_main")), ("Fabric weight", f"{_val(summary.get('gsm'))} gsm"
                                                       if summary.get("gsm") else None)],
        [("Wash / finish", summary.get("wash")), ("Packing", summary.get("packing_method"))],
    ]
    out: List[Tuple[str, Any]] = []
    for group in groups:
        out.extend(group)
    return out


def _confirmed_signatures(spec: Dict[str, Any]) -> List[Dict[str, str]]:
    """Human-confirmed AI design points, if this pack carries them."""
    provenance = spec.get("ai_provenance") or {}
    points = spec.get("design_signatures") or []
    if provenance.get("reviewed_by_user") and points:
        return [p for p in points
                if isinstance(p, dict) and p.get("detail") and p.get("specification")]
    return []


def _cover(styles, product, spec, summary, qty, measurements, reference_image,
           ai_analysis: Optional[Dict[str, Any]] = None, explicit_qty: bool = True) -> List[Any]:
    garment = product.get("garment_type") or spec.get("template_garment_type") or "tshirt"
    date = _now()
    story: List[Any] = []
    story.append(Paragraph("AI MERCHANDISER BD  ·  TECHNICAL PACK", styles["Kicker"]))
    story.append(Paragraph(_esc(summary.get("style_name") or product.get("name") or "Untitled style"),
                           styles["CoverTitle"]))
    story.append(Paragraph(
        f"Style {_esc(summary.get('style_no') or 'not provided')} &nbsp;&nbsp;·&nbsp;&nbsp; "
        f"Rev {_esc(product.get('revision', 1))} &nbsp;&nbsp;·&nbsp;&nbsp; "
        f"{_esc(garment)} &nbsp;&nbsp;·&nbsp;&nbsp; {_qty_label(qty, explicit_qty)} &nbsp;&nbsp;·&nbsp;&nbsp; "
        f"issued {date}",
        styles["CoverSub"]))
    story.append(Spacer(1, 4))
    story.append(Rule(CONTENT_W, 1.0, NAVY, 3))
    story.append(Spacer(1, 7))

    # ---- top block: reference card on the left, spec fields on the right
    card_w, card_h = 62 * mm, 74 * mm
    uploaded = (ai_analysis or {}).get("reference_image_name") if reference_image else None
    caption = f"Design reference - {uploaded}"[:52] if uploaded else (
        "Design reference" if reference_image else "Drawn flat (no photo uploaded)")
    left = ReferenceImage(reference_image, card_w, card_h, garment, caption=caption)
    fields = _pairs_from_summary(summary)
    right = _field_grid(fields, cols=1, width=CONTENT_W - card_w - 7 * mm, font=7.1, styles=styles)
    top = Table([[left, "", right]], colWidths=[card_w, 7 * mm, CONTENT_W - card_w - 7 * mm],
                hAlign="LEFT")
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                             ("TOPPADDING", (0, 0), (-1, -1), 0),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(top)

    # ---- style description / construction remarks (only when there is something to say)
    description = product.get("description") or summary.get("remarks")
    if description:
        story.append(SectionTitle("", "Style description and construction notes", CONTENT_W))
        story.append(Paragraph(_esc(description), styles["Body"]))

    # ---- design signatures (numbered to match the sketch page)
    # When the pack was drafted by the vision model and confirmed by a human, its own
    # reading of the reference replaces the generic family callouts - otherwise the
    # document would describe a stock shirt while the photos show something else.
    drafted = _confirmed_signatures(spec)
    if drafted:
        callouts = [{"area": d["detail"], "note": d["specification"]} for d in drafted]
        note = f"{len(callouts)} points read from the approved reference"
    else:
        callouts = flats.callouts_for(garment)
        note = f"{len(callouts)} construction points"
    story.append(SectionTitle("", "Key design signatures", CONTENT_W, note=note))
    sig_rows = [[f"{i + 1:02d}", c["area"], c["note"]] for i, c in enumerate(callouts)]
    story.append(_table(["#", "Detail", "Specification direction"], sig_rows,
                        widths=[9 * mm, 40 * mm, CONTENT_W - 49 * mm],
                        font=6.9, align_right_from=0, styles=styles))
    if drafted:
        story.append(Paragraph(
            "These points were read from the design reference by the AI draft and confirmed by the "
            "merchandiser. They describe the visible garment, not a buyer standard; the sketch page "
            "numbers the same points.", styles["Small"]))

    # ---- colourway
    story.append(SectionTitle("", "Colourway and print direction", CONTENT_W))
    colorways = spec.get("colorways") or []
    if colorways:
        story.append(_colourway_table(colorways, styles))
        story.append(Paragraph(
            "Colour chips are indicative; bulk shade is matched to the approved lab dip under D65 light, "
            "never to a screen rendering.", styles["Small"]))
    else:
        story.append(Paragraph(
            "No colourway entered. Add colours with Pantone / lab-dip references on the tech pack page - "
            "the pack never assigns a shade by itself.", styles["Body"]))

    return story


def _keep(title: Flowable, *flows: Any) -> KeepTogether:
    """A section header must never be separated from the table it introduces."""
    return KeepTogether([title, *flows])


def _sketch_page(styles, product, garment: str,
                 ai_analysis: Optional[Dict[str, Any]] = None,
                 spec: Optional[Dict[str, Any]] = None,
                 measurements: Optional[List[Dict[str, Any]]] = None) -> List[Any]:
    story: List[Any] = []
    story.append(PageBreak())
    story.append(SectionTitle("", "Technical sketch and construction callouts", CONTENT_W,
                              note="Not to scale - not a cutting pattern"))
    story.append(Paragraph(
        "Front and back drawn from the garment type and the construction points saved in this pack. "
        "Numbers on the sketch match the callout list below; the sewing bulletin on the construction "
        "page gives machine, stitch class and seam allowance for each.", styles["PageSub"]))
    story.append(Spacer(1, 5))

    # The sketch shares its page with the callout list, the order/measurement coverage
    # block and (when present) the AI draft observations. A fixed figure height used to
    # push the last of those onto a page of its own, so the drawing gives up space first.
    has_ai = bool(isinstance(ai_analysis, dict) and (
        ai_analysis.get("components_detected") or ai_analysis.get("components_needs_review")
        or ai_analysis.get("styling_notes") or ai_analysis.get("observations")))
    fig_h = 96 * mm if has_ai else 104 * mm
    story.append(FlatFigure(garment, CONTENT_W, fig_h, show_callouts=True))
    story.append(Spacer(1, 2))
    story.append(Paragraph(
        "Schematic flat. Seam placement, placket width and collar shape must be confirmed against the "
        "approved sample; the flat is not a graded pattern and carries no seam allowance.", styles["Small"]))

    drafted = _confirmed_signatures(spec or {})
    callouts = ([{"area": d["detail"], "note": d["specification"]} for d in drafted]
                if drafted else flats.callouts_for(garment))
    story.append(_keep(SectionTitle("", "Callout list", CONTENT_W),
                       _table(["#", "Area", "Construction / quality requirement"],
                              [[f"{i + 1:02d}", c["area"], c["note"]] for i, c in enumerate(callouts)],
                              widths=[9 * mm, 38 * mm, CONTENT_W - 47 * mm], font=6.9,
                              align_right_from=0, styles=styles)))

    # ---- colourway print direction, then the order coverage summary that follows it.
    # NOTE: this block used to sit on the cover page, where it overflowed onto a page of
    # its own holding a five-row table and nothing else. The cover ends with the
    # colourway; the production checks live on page 2 next to the sketch.
    measurements = measurements or []
    sizes: List[str] = []
    poms: List[str] = []
    missing_vals = 0
    for m in measurements:
        if m.get("size") and m["size"] not in sizes:
            sizes.append(m["size"])
        if m.get("point_of_measure") and m["point_of_measure"] not in poms:
            poms.append(m["point_of_measure"])
        if m.get("value_cm") in (None, ""):
            missing_vals += 1
    rows = [
        ["Points of measure recorded", str(len(poms))],
        ["Sizes with measurements", f"{len(sizes)} ({', '.join(sizes)})" if sizes else "not provided"],
        ["Measurement values entered", f"{len(measurements) - missing_vals} of {len(measurements)}"
         if measurements else "not provided"],
        ["Size breakdown rows", str(len(spec.get("size_breakdown") or []))],
        ["BOM / material lines", str(len(spec.get("materials") or []))],
    ]
    story.append(_keep(SectionTitle("", "Order and measurement data", CONTENT_W),
                       _table(["Item", "Status"], rows, widths=[70 * mm, CONTENT_W - 70 * mm],
                              font=7, styles=styles)))
    if missing_vals:
        story.append(Paragraph(
            f"<b>{missing_vals}</b> measurement value(s) are still blank and print as <i>not provided</i>. "
            "Fill them from the buyer spec or the approved sample before release.", styles["Small"]))

    # ---- AI draft observations: design context, unconfirmed by definition
    out: List[Any] = []
    if isinstance(ai_analysis, dict):
        detected = ai_analysis.get("components_detected") or []
        needs_review = ai_analysis.get("components_needs_review") or []
        notes = ai_analysis.get("styling_notes") or ai_analysis.get("observations") or ""
        warning = ai_analysis.get("warning")
        if detected or needs_review or notes or warning:
            out.append(SectionTitle("", "AI draft observations", CONTENT_W,
                                    note=f"mode: {_val(ai_analysis.get('mode'))}"))
            rows = []
            if detected:
                rows.append(["Components detected", ", ".join(str(d) for d in detected)])
            if needs_review:
                rows.append(["Needs human confirmation", ", ".join(str(d) for d in needs_review)])
            if notes:
                rows.append(["Styling / observations",
                             "; ".join(str(n) for n in notes) if isinstance(notes, list) else str(notes)])
            rows.append(["Reviewed by user",
                         "yes" if ai_analysis.get("reviewed_by_user") else "no - draft only"])
            if warning:
                rows.append(["Tool note", str(warning)])
            out.append(_table(["Item", "AI draft (unconfirmed)"], rows,
                              widths=[46 * mm, CONTENT_W - 46 * mm], font=6.9, styles=styles))
            out.append(Paragraph(
                "AI output is a draft. Nothing here is a measurement, standard or approval; confirm "
                "each point against the physical sample before it enters the pack.", styles["Small"]))
    if out:
        story.append(Spacer(1, 4))
        story.append(_keep(*out))
    return story


def _bom_page(styles, product, spec, bom: List[Dict[str, Any]], qty: int,
              explicit_qty: bool = True) -> List[Any]:
    story: List[Any] = []
    story.append(PageBreak())
    story.append(SectionTitle("", "Bill of materials and trim schedule", CONTENT_W,
                              note=f"Order quantity {_qty_label(qty, explicit_qty)}"))

    rows: List[List[Any]] = []
    if bom:
        for b in bom:
            per_pc = b.get("quantity_per_unit")
            gross = (f"{_num(per_pc) * qty:,.0f}" if per_pc not in (None, "") else "not provided")
            rows.append([_val(b.get("item_type")).title(), _val(b.get("name")),
                         _val(b.get("specification")), _val(b.get("unit")),
                         _val(per_pc), gross])
    materials = spec.get("materials") or []
    if not rows and materials:
        for m in materials:
            per_pc = m.get("qty_per_pc")
            gross = (f"{_num(per_pc) * qty:,.0f}"
                     if explicit_qty and per_pc not in (None, "") else "not provided")
            rows.append([_val(m.get("category")).title(), _val(m.get("item")),
                         _val(m.get("specification")), _val(m.get("unit")),
                         _val(per_pc), gross])

    if rows:
        story.append(_table(["Type", "Item", "Specification", "Unit", "Qty / pc", "Order qty"],
                            rows, widths=[22 * mm, 33 * mm, CONTENT_W - 22 * mm - 33 * mm - 16 * mm
                                          - 20 * mm - 20 * mm, 16 * mm, 20 * mm, 20 * mm],
                            font=6.7, align_right_from=4, styles=styles))
        story.append(Paragraph(
            "Order quantity = qty per garment x order quantity. Fabric wastage, shrinkage and marker "
            "loss are added by the fabric consumption calculation, not here.", styles["Small"]))
    else:
        story.append(Paragraph(
            "No bill of materials yet. Load the starter template on the tech pack page and edit the "
            "fabric, trim, thread, label and packing lines for this style.", styles["Body"]))

    # grossed-up requirement from the pack's own material plan
    if materials:
        rows = []
        for m in materials:
            per_pc = _num(m.get("qty_per_pc"))
            wastage = _num(m.get("wastage_pct"))
            gross = per_pc * qty * (1 + wastage / 100.0)
            rows.append([_val(m.get("category")).title(), _val(m.get("item")), _val(m.get("unit")),
                         f"{per_pc:g}", f"{wastage:g}%" if explicit_qty else "not provided",
                         f"{gross:,.0f}" if explicit_qty else "not provided"])
        story.append(SectionTitle("", "Grossed-up requirement for the order", CONTENT_W,
                                  note="qty/pc x order qty x (1 + wastage %)"))
        story.append(_table(["Type", "Item", "Unit", "Qty / pc", "Wastage", "Gross qty"], rows,
                            widths=[28 * mm, 62 * mm, 18 * mm, 22 * mm, 22 * mm,
                                    CONTENT_W - 152 * mm],
                            font=6.9, align_right_from=3, styles=styles))
    return story


def _construction_page(styles, product, spec) -> List[Any]:
    from . import techpack_service as tp
    sewing = spec.get("sewing") or {}
    qty = tp.total_pieces(spec)
    prod = tp.production_summary(spec, qty)
    cutting_data = spec.get("cutting") or {}
    has_cutting = _has(cutting_data.get("fabric_width_cm"), cutting_data.get("marker_length_m"),
                       cutting_data.get("marker_efficiency_pct"), cutting_data.get("lay_plies"),
                       cutting_data.get("lay_count"), cutting_data.get("spreading_method"),
                       cutting_data.get("bundling"), cutting_data.get("fusing"))
    if not sewing.get("operations") and not has_cutting:
        # nothing to specify yet: an empty page is worse than no page
        return []

    story: List[Any] = []
    story.append(PageBreak())
    target = (f"Line target {prod['pieces_per_hour']} pcs / h"
              if _num(prod.get("pieces_per_hour")) else "")
    story.append(SectionTitle("", "Construction and stitch specification", CONTENT_W, note=target))

    ops = sewing.get("operations") or []
    if ops:
        rows = [[str(o.get("seq") or i + 1), _val(o.get("operation")), _val(o.get("machine")),
                 _val(o.get("stitch_class")), _val(o.get("spi")), _val(o.get("seam_allowance_mm")),
                 _val(o.get("thread")), _val(o.get("sam_min")),
                 (o.get("remarks") or "—") if isinstance(o.get("remarks"), str) or o.get("remarks") is None
                 else _val(o.get("remarks"))]
                for i, o in enumerate(ops)]
        rows.append(["—", "Total SAM / pc", "—", "—", "—", "—", "—",
                     f"{prod['sewing_sam_minutes']}", "—"])
        story.append(_table(["#", "Operation", "Machine", "Stitch", "SPI", "S/A mm", "Thread",
                             "SAM", "Remarks"], rows,
                            widths=[7 * mm, 42 * mm, 27 * mm, 12 * mm, 10 * mm, 11 * mm, 17 * mm,
                                    11 * mm, CONTENT_W - 137 * mm],
                            font=6.4, align_right_from=4, styles=styles))
        story.append(Paragraph(
            "Stitch class per ISO 4915 - 301 lockstitch, 504 4-thread overlock, 516 5-thread safety "
            "stitch, 602 coverstitch, 304 bartack. SAM values come from the saved bulletin, not from "
            "this document.", styles["Small"]))
    else:
        story.append(Paragraph(
            "No sewing operations saved. Load the starter template to get the full operation bulletin "
            "for this garment type, then edit machine, SPI and SAM for your line.", styles["Body"]))

    cutting = spec.get("cutting") or {}
    if not _has(cutting.get("fabric_width_cm"), cutting.get("marker_length_m"),
                cutting.get("marker_efficiency_pct"), cutting.get("lay_plies"),
                cutting.get("lay_count"), cutting.get("spreading_method"),
                cutting.get("bundling"), cutting.get("fusing")):
        story.append(Paragraph(
            "No cutting data saved yet. Enter fabric width, marker length and efficiency, plies per lay "
            "and spreading method to get the lay and bundling plan for this style.", styles["Body"]))
        return story
    story.append(SectionTitle("", "Cutting and spreading", CONTENT_W))
    rows = [["Fabric width", _val(f"{cutting.get('fabric_width_cm')} cm" if cutting.get("fabric_width_cm")
                                  else None),
             "Marker length", _val(f"{cutting.get('marker_length_m')} m" if cutting.get("marker_length_m")
                                   else None)],
            ["Marker efficiency", _val(f"{cutting.get('marker_efficiency_pct')}%"
                                       if cutting.get("marker_efficiency_pct") else None),
             "Plies per lay", _val(cutting.get("lay_plies"))],
            ["Lays planned", _val(cutting.get("lay_count")), "Pcs per lay",
             _val(cutting.get("cut_qty_per_lay"))],
            ["Spreading", _val(cutting.get("spreading_method")), "Relaxation",
             _val(f"{cutting.get('relaxation_hours')} h" if cutting.get("relaxation_hours") else None)],
            ["Bundling", _val(cutting.get("bundling")), "Fusing", _val(cutting.get("fusing"))]]
    story.append(_table(["Parameter", "Value", "Parameter", "Value"], rows,
                        widths=[28 * mm, 60 * mm, 28 * mm, CONTENT_W - 116 * mm],
                        font=6.8, styles=styles))
    if cutting.get("notes"):
        story.append(Spacer(1, 3))
        for note in cutting["notes"]:
            story.append(Paragraph(f"• {_esc(note)}", styles["Small"]))
    return story


def _measurement_page(styles, measurements: List[Dict[str, Any]], spec,
                      explicit_qty: bool = True) -> List[Any]:
    story: List[Any] = []
    # With no measurements entered - the normal state of a freshly drafted pack - this
    # section is two short paragraphs and a size matrix. Forcing a page break for that
    # leaves a page that is 80% white space, so it continues after the construction
    # bulletin instead and its own page break happens naturally when it fills up.
    has_measurements = bool(measurements)
    if has_measurements:
        story.append(PageBreak())
    story.append(SectionTitle("", "Measurement chart (cm)", CONTENT_W,
                              note="approved figures · tolerance at inspection"))
    summary = spec.get("summary") or {}
    sizes: List[str] = []
    for m in measurements:
        if m.get("size") and m["size"] not in sizes:
            sizes.append(m["size"])
    if not sizes:
        declared = str(summary.get("size_range") or "").replace("–", "-").split("-")
        sizes = [s.strip() for s in declared if s.strip()]
    sizes = sizes or ["S", "M", "L", "XL"]

    pom_order: List[str] = []
    values: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for m in measurements:
        pom = m.get("point_of_measure")
        if pom and pom not in pom_order:
            pom_order.append(pom)
        values[(pom, m.get("size"))] = m

    if pom_order:
        rows = []
        for pom in pom_order:
            tol = next((values[(pom, s)].get("tolerance_cm") for s in sizes
                        if values.get((pom, s)) and values[(pom, s)].get("tolerance_cm") is not None),
                       None)
            rows.append([pom, *[(values.get((pom, s)) or {}).get("value_cm") for s in sizes], tol])
        size_col = (CONTENT_W - 52 * mm - 16 * mm) / len(sizes)
        story.append(_table(["Point of measure", *sizes, "Tol ±"], rows,
                            widths=[52 * mm, *[size_col] * len(sizes), 16 * mm],
                            font=7, align_right_from=1, styles=styles))
        story.append(Paragraph(
            "Every value is the figure entered from the buyer spec sheet or measured on the approved "
            "sample. Blank cells print as <i>not provided</i> - grading is never inferred in this "
            "document.", styles["Small"]))
    else:
        story.append(Paragraph(
            "No measurements entered. Points of measure must come from the buyer spec sheet or an "
            "approved sample; this pack does not invent sizes or graded values.", styles["Body"]))

    # ---- blank worksheet the sampling room fills in; no value is pre-filled
    if pom_order:
        story.append(SectionTitle("", "Sample measurement check record", CONTENT_W,
                                  note="complete at sample review - left blank on purpose"))
        base_size = "M" if "M" in sizes else sizes[0]
        rows = []
        for pom in pom_order:
            spec_val = (values.get((pom, base_size)) or {}).get("value_cm")
            rows.append([pom, base_size, spec_val, "", "", ""])
        story.append(_table(["Point of measure", "Base size", "Spec (cm)", "Sample (cm)",
                             "Deviation", "Result"], rows,
                            widths=[52 * mm, 16 * mm, 20 * mm, 24 * mm, 24 * mm,
                                    CONTENT_W - 136 * mm],
                            font=6.9, align_right_from=2, blank_ok=True, styles=styles))
        story.append(Paragraph(
            "Left blank for the sampling room. Measured values and deviations are recorded by hand or in "
            "the app after the sample review; this document never predicts them.", styles["Small"]))

    breakdown = spec.get("size_breakdown") or []
    story.append(SectionTitle("", "Size matrix", CONTENT_W,
                              note="cutting and packing split per size"))
    if breakdown:
        head = ["Colour / style", *[r.get("size") or "" for r in breakdown], "Total"]
        body = [[_val(breakdown[0].get("color") or "All"), *[r.get("qty") for r in breakdown],
                 sum(int(_num(r.get("qty"))) for r in breakdown)]]
        n = len(head) - 1                        # size columns
        widths = [CONTENT_W - 15 * mm * n] + [15 * mm] * n
        story.append(_table(head, body, widths=widths, font=7, align_right_from=1, styles=styles))
        total = sum(int(_num(r.get("qty"))) for r in breakdown)
        story.append(Paragraph(
            f"Size matrix total: <b>{total:,} pcs</b> across {n} size(s). Cutting, packing and the "
            f"material gross-up above use this split.", styles["Small"]))
    else:
        from . import techpack_service as tp
        qty = tp.total_pieces(spec)
        story.append(Paragraph(
            f"Order quantity {_qty_label(qty, explicit_qty)} with no size split entered. Add a size matrix "
            f"before cutting so the lay plan can be matched to the order.", styles["Body"]))
    return story


def _packing_page(styles, product, spec, qty: int, explicit_qty: bool = True) -> List[Any]:
    from . import techpack_service as tp
    packing = spec.get("packing") or {}
    qc = spec.get("qc") or {}
    finishing = spec.get("finishing") or {}
    prod = tp.production_summary(spec, qty)
    story: List[Any] = []
    story.append(PageBreak())
    story.append(SectionTitle("", "Labelling, folding and packing", CONTENT_W))
    rows = [["Poly bag", _val(packing.get("poly_bag"))],
            ["Carton", _val(packing.get("carton"))],
            ["Pcs per carton", _val(packing.get("pcs_per_carton"))],
            ["Cartons for this order",
             f"{(_num(qty) / _num(packing.get('pcs_per_carton'))):,.0f}"
             if _num(packing.get("pcs_per_carton")) and explicit_qty else "not provided"],
            ["Shipping marks", _val(packing.get("shipping_marks"))]]
    story.append(_table(["Packing item", "Specification"], rows,
                        widths=[46 * mm, CONTENT_W - 46 * mm], font=7, styles=styles))
    if finishing.get("operations"):
        story.append(Spacer(1, 3))
        f_rows = [[str(o.get("seq") or i + 1), _val(o.get("operation")), _val(o.get("machine")),
                   _val(o.get("sam_min"))] for i, o in enumerate(finishing["operations"])]
        story.append(_table(["#", "Finishing operation", "Machine / station", "Min / pc"], f_rows,
                            widths=[8 * mm, CONTENT_W - 8 * mm - 62 * mm - 22 * mm, 62 * mm, 22 * mm],
                            font=6.8, align_right_from=3, styles=styles))

    story.append(SectionTitle("", "Inspection and quality plan", CONTENT_W))
    story.append(_table(["Control", "Standard"],
                        [["Inline inspection", _val(qc.get("inline_aql"))],
                         ["Final inspection", _val(qc.get("final_aql"))],
                         ["Critical defects", _val(qc.get("critical_defects"))]],
                        widths=[46 * mm, CONTENT_W - 46 * mm], font=7, styles=styles))
    if qc.get("points"):
        story.append(Spacer(1, 3))
        for point in qc["points"]:
            story.append(Paragraph(f"• {_esc(point)}", styles["Small"]))

    if _num(prod.get("total_minutes_per_pc")) > 0:
        story.append(SectionTitle("", "Production summary", CONTENT_W))
    else:
        story.append(Paragraph(
            "No capacity data: the sewing bulletin carries no SAM values yet, so output and line hours "
            "cannot be stated for this style.", styles["Small"]))
    if _num(prod.get("total_minutes_per_pc")) > 0:
        story.append(_table(["Measure", "Value", "Measure", "Value"],
                        [["Total SAM / pc", f"{prod['total_minutes_per_pc']} min",
                          "Operators (sewing line)", prod["operators"]],
                         ["Sewing SAM / pc", f"{prod['sewing_sam_minutes']} min",
                          "Line efficiency", f"{prod['line_efficiency_pct']}%"],
                         ["Output per hour", prod["pieces_per_hour"],
                          "Output per 8 h day", prod["pieces_per_day_8h"]],
                         ["Working days (8 h, one line)", prod["working_days_8h_single_line"],
                          "Line hours for the order", prod["line_hours_required"]]],
                        widths=[38 * mm, CONTENT_W / 2 - 38 * mm, 44 * mm,
                                CONTENT_W / 2 - 44 * mm],
                        font=7, styles=styles))

    # ---- sign-off
    story.append(SectionTitle("", "Approval and sign-off", CONTENT_W))
    story.append(Paragraph(
        "This revision is released for sampling or bulk only when all four signatures below are in "
        "place. Any change to fabric, trim, measurement or construction raises a new revision number.",
        styles["Small"]))
    story.append(Spacer(1, 3))
    sign_rows = [["Merchandiser (prepared)", "", "", ""],
                 ["Technical / QA (checked)", "", "", ""],
                 ["Production head (approved)", "", "", ""],
                 ["Buyer / buying house", "", "", ""]]
    sign = _table(["Role", "Name", "Signature", "Date"], sign_rows,
                  widths=[62 * mm, 45 * mm, CONTENT_W - 137 * mm, 30 * mm], font=7, zebra=False,
                  blank_ok=True, styles=styles)
    sign.setStyle(TableStyle([("TOPPADDING", (0, 1), (-1, -1), 11),
                              ("BOTTOMPADDING", (0, 1), (-1, -1), 11)]))
    story.append(sign)
    story.append(Spacer(1, 6))

    # ---- provenance: who drafted these numbers
    provenance = (spec or {}).get("ai_provenance") or {}
    if provenance.get("source") == "gemini":
        reviewed = "confirmed by the merchandiser" if provenance.get("reviewed_by_user") \
            else "NOT yet confirmed"
        confidence = provenance.get("confidence")
        confidence_txt = f"{round(float(confidence) * 100)}% self-reported" \
            if isinstance(confidence, (int, float)) else "not stated"
        bits = [
            f"<b>Drafting provenance.</b> The construction, material, cutting and sewing values in this "
            f"pack were drafted by {_esc(provenance.get('model') or 'a language model')}"
            + (" from the uploaded design reference" if provenance.get("has_image") else
               " from the written brief only")
            + f" on {_esc(provenance.get('generated_at') or 'an unrecorded date')}, and are "
            f"{reviewed}. Model confidence was {confidence_txt}."
        ]
        missing = provenance.get("cannot_determine") or []
        if missing:
            bits.append("The model could not determine: "
                        + _esc(", ".join(str(m) for m in missing[:8])) + ".")
        story.append(Paragraph(" ".join(bits), styles["Small"]))
        story.append(Spacer(1, 4))

    story.append(Paragraph(
        "Starter templates are industry-typical values supplied as an editable starting point, not a "
        "buyer standard. Confirm every quantity, stitch, seam allowance, tolerance and AQL against the "
        "approved sample and the buyer's own specification before bulk production. Prepared with AI "
        f"Merchandiser BD on {_now()}; verify against the approved sample.", styles["Small"]))
    return story


# --------------------------------------------------------------------------- build
def build_technical_pack(path: str, product: Dict[str, Any], measurements: List[Dict[str, Any]],
                         bom: List[Dict[str, Any]], techpack: Dict[str, Any],
                         ai_analysis: Optional[Dict[str, Any]] = None,
                         fabric: Optional[Dict[str, Any]] = None,
                         costing: Optional[Dict[str, Any]] = None) -> str:
    """Render the multi-page pack and return the path."""
    from . import techpack_service as tp

    styles = _styles()
    spec = tp.normalise(techpack)
    summary = spec.get("summary") or {}
    qty = tp.total_pieces(spec)
    breakdown_qty = sum(int(_num(r.get("qty"))) for r in (spec.get("size_breakdown") or []))
    explicit_qty = bool(breakdown_qty or _num(summary.get("order_qty")))
    garment = (product.get("garment_type") or spec.get("template_garment_type") or "tshirt")
    style_label = str(summary.get("style_name") or product.get("name") or "Untitled style")[:60]
    style_no = str(summary.get("style_no") or product.get("name") or "not provided")
    revision = str(product.get("revision", 1) or 1)

    reference_image = None
    if isinstance(ai_analysis, dict):
        reference_image = ai_analysis.get("reference_image")

    story: List[Any] = []
    story += _cover(styles, product, spec, summary, qty, measurements, reference_image,
                    ai_analysis=ai_analysis, explicit_qty=explicit_qty)
    story += _sketch_page(styles, product, garment, ai_analysis=ai_analysis, spec=spec,
                         measurements=measurements)
    story += _bom_page(styles, product, spec, bom, qty, explicit_qty=explicit_qty)
    story += _construction_page(styles, product, spec)
    story += _measurement_page(styles, measurements, spec, explicit_qty=explicit_qty)
    story += _packing_page(styles, product, spec, qty, explicit_qty=explicit_qty)

    # optional calculation blocks, only when the caller passes them in
    if fabric or costing:
        extra: List[Any] = [PageBreak()]
        if fabric:
            extra.append(SectionTitle("", "Fabric consumption check", CONTENT_W))
            extra.append(_table(["Item", "Value"],
                                [["Method", _val(fabric.get("method"))],
                                 ["Total pieces", _val(fabric.get("total_pieces"))],
                                 ["Required with wastage", f"{_val(fabric.get('required_kg'))} kg / "
                                                           f"{_val(fabric.get('required_m'))} m"],
                                 ["Required yards", _val(fabric.get("required_yards"))]],
                                widths=[70 * mm, CONTENT_W - 70 * mm], font=7, styles=styles))
        if costing:
            extra.append(SectionTitle("", "Costing summary", CONTENT_W))
            cur = str(costing.get("currency") or "")
            extra.append(_table(["Cost element", f"Amount ({cur})" if cur else "Amount"],
                                [["FOB per piece", _val(costing.get("fob_per_piece"))],
                                 ["FOB total (order)", _val(costing.get("fob_total"))]],
                                widths=[90 * mm, CONTENT_W - 90 * mm], font=7, styles=styles))
        story += extra

    _renumber(story)

    # ---- pass 1: count pages so the footer can say "of N"
    with tempfile.TemporaryDirectory() as tmp:
        probe = os.path.join(tmp, "probe.pdf")
        doc = _doc(probe, style_label, style_no, revision, product)
        doc.build(list(story), canvasmaker=_canvas_factory(1))
        total = doc.page
        # ---- pass 2: real render with the true page count
        doc = _doc(path, style_label, style_no, revision, product)
        doc.build(list(story), canvasmaker=_canvas_factory(total))
    return path


def _doc(path: str, style_label: str, style_no: str, revision: str, product: Dict[str, Any]):
    return TechPackDoc(
        path, style_label, style_no, revision,
        title=f"Tech Pack - {style_label}",
        author="AI Merchandiser BD",
        subject=f"Technical pack for {style_no}",
        creator="AI Merchandiser BD",
        keywords=f"tech pack, {product.get('garment_type') or 'apparel'}, {style_no}",
    )


def _canvas_factory(total_pages: int):
    """Canvas that stamps "Page n of N" once the real page count is known."""
    from reportlab.pdfgen.canvas import Canvas

    class NumberedCanvas(Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self.saveState()
                self.setFont("Helvetica", 6.4)
                self.setFillColor(GREY)
                self.drawRightString(PAGE_W - MARGIN_R, FOOTER_Y,
                                     _page_label(self._pageNumber, total))
                self.restoreState()
                super().showPage()
            super().save()

    return NumberedCanvas
