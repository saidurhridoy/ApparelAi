"""Technical flats drawn as vectors for the tech pack PDF.

Why draw them in code instead of shipping artwork:

* the pack works for any style with no upload and no licensing question,
* the garment type the user picked decides the silhouette, and
* the callout numbers are placed by the same code that draws the seam, so the
  number in the table always sits next to the detail it describes.

The drawings are schematic: proportions, seam lines, placket, collar, cuff and
pocket placement. They are not graded patterns and must never be used as a
cutting template - the PDF says so under the figure.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from reportlab.lib import colors
from reportlab.pdfgen import canvas as pdfcanvas

INK = colors.HexColor("#1f2937")
PAPER = colors.HexColor("#ffffff")
SHADE = colors.HexColor("#dbe4ec")
FABRIC_FILL = colors.HexColor("#f5f8fa")
STITCH = colors.HexColor("#64748b")


# --------------------------------------------------------------------------- models
# Read off a size-M block. All lengths are relative, so the same numbers work for a
# thumbnail on the cover and a full-page drawing.
#   shoulder / chest / length : body measurements in the same unit (cm is fine)
#   sleeve                    : short, long
#   neck                      : neck opening width; neck_drop: how deep the front scoop is
MODELS: Dict[str, Dict[str, float]] = {
    "polo": {"shoulder": 45, "chest": 53, "length": 71, "neck": 17, "neck_drop": 7.5,
             "sleeve": "short", "sleeve_len": 21, "band": 3.6},
    "tshirt": {"shoulder": 46, "chest": 54, "length": 72, "neck": 18, "neck_drop": 8.5,
               "sleeve": "short", "sleeve_len": 20, "band": 2.6},
    "shirt": {"shoulder": 45, "chest": 51, "length": 76, "neck": 15, "neck_drop": 5.5,
              "sleeve": "long", "sleeve_len": 62, "band": 5.0},
    "trouser": {"shoulder": 40, "chest": 44, "length": 88, "neck": 0, "neck_drop": 0,
                "sleeve": "none", "sleeve_len": 0, "band": 5.5},
    "jacket": {"shoulder": 46, "chest": 55, "length": 68, "neck": 16, "neck_drop": 6.0,
               "sleeve": "long", "sleeve_len": 60, "band": 5.0},
}
DEFAULT_MODEL = "tshirt"

# Layout box in drawing units. Content is fitted and centred inside the Flat's box.
BOX_W = 100.0
TOP = 96.0


class Flat:
    """Draws technical flats on an open reportlab canvas.

    Coordinates are in drawing units: x grows right, y grows up, and the garment is
    fitted into the box passed to the constructor.
    """

    def __init__(self, canvas: pdfcanvas.Canvas, x: float, y: float, width: float, height: float,
                 model: Dict[str, float], content: Tuple[float, float, float, float] | None = None):
        self.c = canvas
        self.m = dict(model)
        self.w, self.h = width, height
        x0, x1, y0, y1 = content or (0.0, 100.0, 0.0, 100.0)
        content_w = max(x1 - x0, 1.0)
        content_h = max(y1 - y0, 1.0)
        self.s = min(width / content_w, height / content_h) * 0.96
        # centre the content in the box
        self.ox = x + (width - content_w * self.s) / 2.0 - x0 * self.s
        self.oy = y + (height - content_h * self.s) / 2.0 - y0 * self.s

    # ---------------------------------------------------------------- primitives
    def pt(self, x: float, y: float) -> Tuple[float, float]:
        return self.ox + x * self.s, self.oy + y * self.s

    def path(self, ops: Sequence[Tuple[str, Sequence[Tuple[float, float]]]],
             fill: colors.Color | None = None, stroke: colors.Color | None = INK,
             width: float = 0.9, dash: Tuple[float, float] | None = None, close: bool = True):
        c = self.c
        c.saveState()
        if fill is not None:
            c.setFillColor(fill)
        if stroke is not None:
            c.setStrokeColor(stroke)
            c.setLineWidth(width)
        if dash:
            c.setDash(*dash)
        p = c.beginPath()
        first = True
        for kind, pts in ops:
            if kind == "M":
                p.moveTo(*self.pt(*pts[0]))
                first = False
            elif kind == "L":
                p.lineTo(*self.pt(*pts[0]))
            elif kind == "C":
                p.curveTo(*self.pt(*pts[0]), *self.pt(*pts[1]), *self.pt(*pts[2]))
        if close:
            p.close()
        c.drawPath(p, stroke=1 if stroke is not None else 0, fill=1 if fill is not None else 0)
        c.restoreState()

    def line(self, x1, y1, x2, y2, stroke=INK, width=0.8, dash=None):
        self.path([("M", [(x1, y1)]), ("L", [(x2, y2)])],
                  stroke=stroke, width=width, dash=dash, close=False)

    def stitch(self, pts, width=0.45):
        """Dashed line: the universal "seam / topstitch" mark on a flat."""
        seq = [("M", [pts[0]])] + [("L", [p]) for p in pts[1:]]
        self.path(seq, stroke=STITCH, width=width, dash=(2.0, 1.6), close=False)

    def dot(self, x, y, r=0.85, fill=INK):
        c = self.c
        c.saveState()
        c.setFillColor(fill)
        cx, cy = self.pt(x, y)
        c.circle(cx, cy, r * self.s * 0.5, stroke=0, fill=1)
        c.restoreState()

    def ring(self, x, y, r, fill, stroke=INK, width=0.6):
        c = self.c
        c.saveState()
        c.setStrokeColor(stroke)
        c.setFillColor(fill)
        c.setLineWidth(width)
        cx, cy = self.pt(x, y)
        c.circle(cx, cy, r * self.s * 0.5, stroke=1, fill=1)
        c.restoreState()

    def callout(self, number: int, x, y, tx, ty):
        """A numbered marker with a leader line to the detail it labels."""
        self.line(x, y, tx, ty, stroke=INK, width=0.4)
        r = 2.4
        self.ring(tx, ty, r=r, fill=INK, stroke=INK)
        c = self.c
        c.saveState()
        c.setFillColor(PAPER)
        size = max(4.4, r * self.s * 0.92)
        c.setFont("Helvetica-Bold", size)
        cx, cy = self.pt(tx, ty)
        c.drawCentredString(cx, cy - size * 0.34, str(number))
        c.restoreState()


# --------------------------------------------------------------------------- geometry
class Geometry:
    """Derived body-block points for one garment in drawing units."""

    def __init__(self, m: Dict[str, float]):
        # k scales body measurements into the box; the widest part is the chest.
        self.k = 92.0 / max(m["length"] + 6, m["chest"] * 1.15)
        self.cx = 50.0
        self.top = TOP
        self.sw = m["shoulder"] * self.k / 2.0      # half shoulder width
        self.cw = m["chest"] * self.k / 2.0         # half chest width
        self.hem = self.top - m["length"] * self.k  # bottom hem
        self.neck = m["neck"] * self.k / 2.0
        self.drop = m["neck_drop"]
        self.armhole_y = self.top - min(26.0, (self.top - self.hem) * 0.33)

    # side: -1 = left, +1 = right
    def shoulder(self, side: int) -> Tuple[float, float]:
        return self.cx + side * self.sw, self.top

    def underarm(self, side: int) -> Tuple[float, float]:
        return self.cx + side * self.cw, self.armhole_y


def _outline(g: Geometry, m: Dict[str, float], back: bool = False) -> List:
    """Body shell with the neckline cut into it (never a chord across the neck)."""
    cx, top, hem, sw, cw, neck, drop = g.cx, g.top, g.hem, g.sw, g.cw, g.neck, g.drop
    hip = cw + 1.6                     # slight A-line for knits
    ops: List = [("M", [(cx - sw, top)])]

    # neckline
    if back:
        ops += [("L", [(cx - neck, top)]),
                ("C", [(cx - neck * 0.55, top - drop * 0.55), (cx + neck * 0.55, top - drop * 0.55),
                       (cx + neck, top)])]
    else:
        ops += [("L", [(cx - neck, top)]),
                ("C", [(cx - neck * 0.60, top - drop * 1.35), (cx + neck * 0.60, top - drop * 1.35),
                       (cx + neck, top)])]

    # right side, hem, left side
    ops += [("L", [(cx + sw, top)]),
            ("C", [(cx + sw + 0.6, top - 7.0), (cx + cw + 0.4, g.armhole_y + 7.0), (cx + cw, g.armhole_y)]),
            ("L", [(cx + hip, hem + (2.0 if m["sleeve"] == "long" else 0.0))])]
    if m["sleeve"] == "long":
        # shirt tail: centre drops below the sides
        ops += [("C", [(cx + hip * 0.7, hem - 1.4), (cx + 9.0, hem - 1.8), (cx, hem - 1.4)]),
                ("C", [(cx - 9.0, hem - 1.8), (cx - hip * 0.7, hem - 1.4), (cx - hip, hem + 2.0)])]
    else:
        ops += [("L", [(cx - hip, hem)])]
    ops += [("L", [(cx - cw, g.armhole_y)]),
            ("C", [(cx - cw - 0.4, g.armhole_y + 7.0), (cx - sw - 0.6, top - 7.0), (cx - sw, top)]),
            ]
    return ops


def _sleeve_path(g: Geometry, m: Dict[str, float], side: int) -> List:
    """Set-in sleeve: outer edge from the shoulder, hem, then the armhole back up."""
    sx, sy = g.shoulder(side)
    ux, uy = g.underarm(side)
    if m["sleeve"] == "long":
        # sleeve hangs down and slightly out; cuff sits near the waist
        outer_top = (g.cx + side * (g.cw + 8.6), g.top - 15.0)
        cuff_outer = (g.cx + side * (g.cw + 13.2), g.top - 52.0)
        cuff_inner = (g.cx + side * (g.cw + 3.4), g.top - 49.0)
    else:
        outer_top = (g.cx + side * (g.cw + 7.4), g.top - 12.5)
        cuff_outer = (g.cx + side * (g.cw + 10.4), g.top - 25.5)
        cuff_inner = (g.cx + side * (g.cw + 2.2), g.top - 28.5)
    return [("M", [(sx, sy)]),
            ("C", [(sx + side * 2.6, sy - 5.0), (outer_top[0] - side * 1.4, outer_top[1] + 4.0), outer_top]),
            ("L", [cuff_outer]),
            ("L", [cuff_inner]),
            ("L", [(ux, uy)]),
            ("C", [(ux - side * 1.2, uy + 9.0), (sx + side * 0.6, sy - 9.0), (sx, sy)])]


def content_bounds(garment: str, m: Dict[str, float]) -> Tuple[float, float, float, float]:
    """Bounding box of the drawing in drawing units, so the flat fills its box."""
    if garment == "trouser":
        k = 92.0 / (m["length"] + 4)
        half = m["chest"] * k / 2.0
        top = TOP
        hem = top - m["length"] * k
        return (50.0 - half - 2.0, 50.0 + half + 2.0, hem - 4.0, top + 3.0)
    g = Geometry(m)
    if m["sleeve"] == "long":
        outer = g.cw + 15.0
        top_y = g.top + 7.0
    else:
        outer = g.cw + 12.0
        top_y = g.top + 6.0
    return (g.cx - outer, g.cx + outer, g.hem - 4.5, top_y)


# --------------------------------------------------------------------------- callouts
CALLOUTS: Dict[str, List[Dict[str, str]]] = {
    "polo": [
        {"area": "Rib collar", "note": "1x1 rib or self-fabric collar with 2-needle edge stitch; "
                                       "collar depth per spec, symmetry checked against the block."},
        {"area": "Button placket", "note": "3-button placket with fused knit interlining; bar-tack at the "
                                           "bottom of the placket, buttonstand straight and even."},
        {"area": "Buttons", "note": "18L 4-hole buttons dyed to match; one spare supplied loose in the "
                                    "poly bag, not sewn on."},
        {"area": "Set-in sleeve", "note": "Short set-in sleeve, cap eased over the armhole; armhole "
                                          "4-thread overlocked with the side seam run on continuously."},
        {"area": "Rib cuff", "note": "2x2 rib cuff, 2-needle cover stitch at the turn; cuff opening "
                                     "must match the size chart after pressing."},
        {"area": "Bottom hem", "note": "Double-needle 20 mm bottom hem with side vents; bar-tack at the "
                                       "top of each vent."},
        {"area": "Back neck tape", "note": "10 mm twill tape covering the back neck seam; the tape is "
                                           "sewn in with the collar, not added afterwards."},
        {"area": "Main label", "note": "Woven main label centred on the back neck tape, 30 x 50 mm; "
                                       "size label sits alongside it."},
    ],
    "tshirt": [
        {"area": "Neckline", "note": "Self-fabric neck band with 2-needle finish; band width and "
                                     "stretch per the approved sample."},
        {"area": "Shoulder seam", "note": "4-thread overlock with back neck tape; shoulder reinforcement "
                                          "tape only if the buyer block asks for it."},
        {"area": "Short sleeve", "note": "Set-in sleeve with eased cap; sleeve hem double-needle 20 mm."},
        {"area": "Side seam", "note": "4-thread overlock pressed to the back; no puckering at the underarm."},
        {"area": "Bottom hem", "note": "Double-needle 20 mm hem with even tension across the body."},
        {"area": "Main label", "note": "Centre back neck, sewn through the neck tape."},
    ],
    "shirt": [
        {"area": "Two-piece collar", "note": "Collar leaf and stand cut separately and fused; edge stitch "
                                             "per spec, both points symmetrical."},
        {"area": "Collar stand", "note": "Stand height per spec; inner stand in contrast fabric where the "
                                         "buyer block calls for it."},
        {"area": "Centre front placket", "note": "Set-on or turn-under placket, fused, with vertical "
                                                 "buttonholes; top buttonhole horizontal when specified."},
        {"area": "Buttons", "note": "18L at the centre front, 14L at the cuff; positions from the graded "
                                    "measurement chart, not guessed."},
        {"area": "Back yoke", "note": "Two-piece yoke, burrito finish; edge stitch along the lower yoke seam."},
        {"area": "Sleeve placket", "note": "Pointed sleeve placket with bar-tack reinforcement at the top; "
                                           "clean internal finish."},
        {"area": "Barrel cuff", "note": "Cuff height per spec, fused; contrast inner cuff facing where "
                                        "specified."},
        {"area": "Chest pocket", "note": "Only when specified - omit the pocket entirely on a pocketless "
                                         "front and note the omission on the pack."},
        {"area": "Shirt-tail hem", "note": "Narrow double-turn rolled hem on the curved tail; no puckering "
                                           "at the side curves."},
    ],
    "trouser": [
        {"area": "Waistband", "note": "Fused waistband with curtain finish; button and buttonhole aligned "
                                      "to the fly."},
        {"area": "Zip fly", "note": "Metal zip with J-stitch topstitch; bar-tack at the base of the fly."},
        {"area": "Front scoop pocket", "note": "Self-fabric or twill pocket bag; bar-tacked at both ends of "
                                               "the pocket mouth."},
        {"area": "Coin pocket", "note": "Small patch pocket set inside the right front pocket."},
        {"area": "Back patch pocket", "note": "Position from the graded chart; bar-tacks at both top corners."},
        {"area": "Belt loops", "note": "Seven loops, folded and double-stitched, placed per the buyer block."},
        {"area": "Side seam", "note": "5-thread safety stitch pressed open; no twist in the leg."},
        {"area": "Bottom hem", "note": "Single-turn hem, chain stitch inside so the trouser can be shortened."},
    ],
}
DEFAULT_CALLOUTS = "tshirt"


def model_for(garment_type: str | None) -> str:
    key = (garment_type or "").strip().lower().replace(" ", "")
    alias = {"tee": "tshirt", "t-shirt": "tshirt", "t_shirt": "tshirt", "tshirts": "tshirt",
             "poloshirt": "polo", "polos": "polo", "woven": "shirt", "button-down": "shirt",
             "slacks": "trouser", "pants": "trouser", "pant": "trouser", "chino": "trouser",
             "chinos": "trouser", "jeans": "trouser", "denim": "trouser"}.get(key, key)
    return alias if alias in MODELS else DEFAULT_MODEL


def callouts_for(garment_type: str | None) -> List[Dict[str, str]]:
    """Construction points for the garment, falling back to the closest family."""
    key = model_for(garment_type)
    if key in CALLOUTS:
        return CALLOUTS[key]
    # a jacket is built like a shirt (collar, placket, cuff, yolk, hem)
    return CALLOUTS["shirt"] if key == "jacket" else CALLOUTS[DEFAULT_CALLOUTS]


# --------------------------------------------------------------------------- details
def _draw_polo_details(f: Flat, g: Geometry):
    cx, top = g.cx, g.top
    neck = g.neck
    # collar: band following the neckline, with a small stand above it
    f.path([("M", [(cx - neck - 2.6, top - 0.4)]),
            ("C", [(cx - neck - 1.4, top + 5.0), (cx + neck + 1.4, top + 5.0), (cx + neck + 2.6, top - 0.4)]),
            ("C", [(cx + neck - 0.6, top - 2.0), (cx - neck + 0.6, top - 2.0), (cx - neck - 2.6, top - 0.4)])],
           fill=SHADE, width=0.85)
    # placket
    pl_bottom = top - 13.5
    f.path([("M", [(cx - 2.4, top - g.drop * 0.55)]), ("L", [(cx - 2.4, pl_bottom)]),
            ("L", [(cx + 2.4, pl_bottom)]), ("L", [(cx + 2.4, top - g.drop * 0.55)])],
           fill=None, width=0.75, close=False)
    for i in range(3):
        f.dot(cx, top - 6.6 - i * 2.8)
    # side vents
    for side in (-1, 1):
        x = cx + side * (g.cw + 1.6)
        f.line(x, g.hem + 4.2, x - side * 2.6, g.hem + 4.2, width=0.55)
        f.stitch([(x - side * 1.0, g.hem + 0.8), (x - side * 1.0, g.hem + 3.4)], width=0.38)
    f.stitch([(cx - g.cw - 1.0, g.hem + 1.0), (cx + g.cw + 1.0, g.hem + 1.0)])


def _draw_tshirt_details(f: Flat, g: Geometry):
    cx, top = g.cx, g.top
    f.path([("M", [(cx - g.neck - 1.0, top - 0.2)]),
            ("C", [(cx - g.neck * 0.6, top + 3.0), (cx + g.neck * 0.6, top + 3.0), (cx + g.neck + 1.0, top - 0.2)])],
           stroke=INK, width=0.7, close=False)
    f.stitch([(cx - g.cw - 0.9, g.hem + 1.0), (cx + g.cw + 0.9, g.hem + 1.0)])


def _draw_shirt_details(f: Flat, g: Geometry):
    cx, top, hem = g.cx, g.top, g.hem
    neck, drop = g.neck, g.drop
    # stand
    f.path([("M", [(cx - neck - 1.6, top + 1.8)]), ("L", [(cx - neck - 1.6, top - 1.2)]),
            ("L", [(cx + neck + 1.6, top - 1.2)]), ("L", [(cx + neck + 1.6, top + 1.8)])],
           fill=None, width=0.7, close=False)
    # collar leaf pointing down from the stand
    f.path([("M", [(cx - neck - 1.4, top - 0.8)]),
            ("L", [(cx - neck - 4.2, top - 5.8)]),
            ("L", [(cx - 2.6, top - drop - 6.6)]), ("L", [(cx, top - drop - 4.2)]),
            ("L", [(cx + 2.6, top - drop - 6.6)]),
            ("L", [(cx + neck + 4.2, top - 5.8)]),
            ("L", [(cx + neck + 1.4, top - 0.8)])], fill=SHADE, width=0.85)
    # centre front placket + buttons
    f.line(cx - 2.1, top - drop - 3.4, cx - 2.1, hem + 1.6, width=0.6)
    f.line(cx + 2.1, top - drop - 3.4, cx + 2.1, hem + 1.6, width=0.6)
    n = 7
    y0, y1 = top - drop - 7.0, hem + 7.0
    for i in range(n):
        f.dot(cx, y0 + (y1 - y0) * i / (n - 1), r=0.75)
    # chest pocket
    f.path([("M", [(cx + 7.6, top - 19.0)]), ("L", [(cx + 16.2, top - 19.0)]),
            ("L", [(cx + 15.6, top - 27.6)]), ("L", [(cx + 8.2, top - 27.6)])],
           fill=PAPER, width=0.6)
    f.stitch([(cx + 8.0, top - 20.4), (cx + 15.8, top - 20.4)], width=0.35)
    # sleeve placket + cuff button (both sides)
    for side in (-1, 1):
        ox = cx + side * (g.cw + 13.2)
        cy = top - 52.0
        f.line(ox - side * 0.8, cy + 5.6, ox - side * 6.2, cy + 4.8, width=0.55)
        f.dot(ox - side * 3.4, cy + 2.2, r=0.6)
        f.stitch([(ox - side * 1.6, cy + 5.0), (ox - side * 1.6, cy - 0.6)], width=0.35)
    # tail hem
    f.stitch([(cx - g.cw - 0.8, hem + 4.4), (cx + g.cw + 0.8, hem + 4.4)], width=0.35)


def _draw_trouser(f: Flat, m: Dict[str, float], back: bool = False, show_callouts: bool = True):
    k = 92.0 / (m["length"] + 4)
    cx = 50.0
    top = TOP
    hem = top - m["length"] * k
    half = m["chest"] * k / 2.0
    crotch = top - m["length"] * k * 0.46
    out_hem = half * 0.9
    waist = top - 5.2

    outline = [("M", [(cx - half, top)]), ("L", [(cx + half, top)]),
               ("L", [(cx + half - 1.4, crotch)]), ("L", [(cx + out_hem, hem)]),
               ("L", [(cx + 2.6, hem)]), ("L", [(cx + 2.6, crotch - 2.2)]),
               ("C", [(cx + 1.4, crotch - 4.6), (cx - 1.4, crotch - 4.6), (cx - 2.6, crotch - 2.2)]),
               ("L", [(cx - 2.6, hem)]), ("L", [(cx - out_hem, hem)]),
               ("L", [(cx - half + 1.4, crotch)])]
    f.path(outline, fill=FABRIC_FILL, width=0.9)
    f.line(cx - half, waist, cx + half, waist, width=0.9)
    f.stitch([(cx - half + 1.0, waist - 1.3), (cx + half - 1.0, waist - 1.3)], width=0.35)

    if not back:
        f.line(cx, waist, cx, crotch - 2.4, width=0.75)
        f.path([("M", [(cx, top - 9.0)]),
                ("C", [(cx + 3.2, top - 12.0), (cx + 3.4, crotch - 9.0), (cx + 1.2, crotch - 3.6)])],
               stroke=INK, width=0.6, close=False)
        f.path([("M", [(cx - half + 1.4, waist - 0.4)]),
                ("C", [(cx - half + 5.4, top - 9.4), (cx - half + 7.6, top - 13.6),
                       (cx - half + 8.6, top - 16.6)])], stroke=INK, width=0.7, close=False)
        f.path([("M", [(cx - half + 2.4, waist - 1.2)]), ("L", [(cx - half + 7.8, waist - 1.2)]),
                ("L", [(cx - half + 7.8, top - 11.4)]), ("L", [(cx - half + 2.4, top - 10.2)])],
               fill=PAPER, width=0.5)
        for side in (-1, 1):
            f.stitch([(cx + side * 3.0, hem + 1.4), (cx + side * (out_hem - 1.0), hem + 1.4)], width=0.35)
        if show_callouts:
            f.callout(1, cx - 7.0, top - 2.4, cx - half - 6.0, top + 1.0)
            f.callout(2, cx + 2.4, top - 16.0, cx + half + 6.0, top - 13.0)
            f.callout(3, cx - half + 6.6, top - 12.4, cx - half - 6.0, top - 20.0)
            f.callout(4, cx - half + 5.2, top - 7.4, cx - half - 6.0, top - 6.0)
            f.callout(7, cx + half - 2.0, crotch + 7.0, cx + half + 6.0, crotch + 5.0)
            f.callout(8, cx + 10.0, hem + 1.2, cx + out_hem + 5.0, hem - 3.0)
    else:
        for side in (-1, 1):
            px = cx + side * 9.6
            f.path([("M", [(px - 6.4, top - 14.6)]), ("L", [(px + 6.4, top - 14.6)]),
                    ("L", [(px + 5.8, top - 24.0)]), ("L", [(px - 5.8, top - 24.0)])],
                   fill=PAPER, width=0.55)
            f.stitch([(px - 6.0, top - 15.9), (px + 6.0, top - 15.9)], width=0.3)
            f.stitch([(cx + side * 3.0, hem + 1.4), (cx + side * (out_hem - 1.0), hem + 1.4)], width=0.35)
        for lx in (-half + 3.4, -half / 3.0, half / 3.0, half - 3.4):
            f.line(cx + lx, top, cx + lx, waist - 2.6, width=1.5)
        f.stitch([(cx - half + 1.0, waist - 1.3), (cx + half - 1.0, waist - 1.3)], width=0.35)
        if show_callouts:
            f.callout(1, cx - 6.0, top - 2.4, cx - half - 6.0, top + 1.0)
            f.callout(5, cx - 9.6, top - 19.4, cx - half - 6.0, top - 19.0)
            f.callout(6, cx - half + 3.4, top - 3.8, cx - half - 6.0, top - 8.0)


# --------------------------------------------------------------------------- public API
def draw_front(f: Flat, garment: str, show_callouts: bool = True):
    m = f.m
    if garment == "trouser":
        _draw_trouser(f, m, back=False, show_callouts=show_callouts)
        return
    g = Geometry(m)
    long_sleeve = m["sleeve"] == "long"
    # sleeves first, so the body outline sits on top and the armhole reads as a seam
    for side in (-1, 1):
        f.path(_sleeve_path(g, m, side), fill=FABRIC_FILL, width=0.9)
    f.path(_outline(g, m, back=False), fill=FABRIC_FILL, width=0.95)
    for side in (-1, 1):
        if not long_sleeve:
            band = m["band"]
            f.path([("M", [(g.cx + side * (g.cw + 7.6), g.top - 25.0 + band)]),
                    ("L", [(g.cx + side * (g.cw + 2.2), g.top - 28.0 + band)])],
                   stroke=INK, width=0.6, close=False)
        # armhole seam
        sx, sy = g.shoulder(side)
        ux, uy = g.underarm(side)
        f.path([("M", [(sx, sy)]), ("C", [(sx + side * 0.6, sy - 7.0), (ux - side * 0.4, uy + 7.0), (ux, uy)])],
               stroke=STITCH, width=0.45, dash=(1.8, 1.4), close=False)
        if long_sleeve:
            ox = g.cx + side * (g.cw + 13.2)
            f.line(ox - side * 0.8, g.top - 46.4, ox - side * 6.4, g.top - 47.6, width=0.5)
            f.line(ox - side * 0.8, g.top - 48.8, ox - side * 6.4, g.top - 50.0, width=0.5)

    if garment == "polo":
        _draw_polo_details(f, g)
        if show_callouts:
            f.callout(1, g.cx - 4.0, g.top + 0.6, g.cx - 14.0, g.top + 6.0)
            f.callout(2, g.cx - 2.4, g.top - 10.0, g.cx - 14.0, g.top - 11.0)
            f.callout(3, g.cx, g.top - 9.4, g.cx + 13.0, g.top - 8.0)
            f.callout(4, g.cx + g.sw - 1.0, g.top - 4.0, g.cx + g.cw + 9.0, g.top + 3.0)
            f.callout(5, g.cx + g.cw + 9.0, g.top - 26.0, g.cx + g.cw + 16.0, g.top - 24.0)
            f.callout(6, g.cx + 9.0, g.hem + 0.8, g.cx + 18.0, g.hem - 4.0)
            f.callout(7, g.cx, g.top - 2.2, g.cx + 7.0, g.top + 7.0)
            f.callout(8, g.cx + 5.0, g.top - 4.0, g.cx + 18.0, g.top + 4.0)
    elif garment == "tshirt":
        _draw_tshirt_details(f, g)
        if show_callouts:
            f.callout(1, g.cx - 3.0, g.top + 0.4, g.cx - 14.0, g.top + 5.0)
            f.callout(2, g.cx - g.sw * 0.55, g.top - 2.0, g.cx - 15.0, g.top - 3.0)
            f.callout(3, g.cx + g.cw + 8.0, g.top - 20.0, g.cx + g.cw + 15.0, g.top - 18.0)
            f.callout(4, g.cx + g.cw + 1.2, g.top - 38.0, g.cx + g.cw + 12.0, g.top - 36.0)
            f.callout(5, g.cx + 8.0, g.hem + 0.8, g.cx + 16.0, g.hem - 4.0)
            f.callout(6, g.cx, g.top - 2.6, g.cx + 9.0, g.top + 4.0)
    else:
        _draw_shirt_details(f, g)
        if show_callouts:
            f.callout(1, g.cx - 5.0, g.top - 3.0, g.cx - 16.0, g.top + 5.0)
            f.callout(2, g.cx + 1.0, g.top + 1.4, g.cx + 11.0, g.top + 7.0)
            f.callout(3, g.cx - 2.1, g.top - 22.0, g.cx - 15.0, g.top - 21.0)
            f.callout(4, g.cx, g.top - 14.0, g.cx + 12.0, g.top - 14.0)
            f.callout(5, g.cx + 2.1, g.top - 3.4, g.cx + 16.0, g.top - 2.0)
            f.callout(6, g.cx + g.cw + 10.4, g.top - 46.0, g.cx + g.cw + 17.0, g.top - 44.0)
            f.callout(7, g.cx + g.cw + 11.0, g.top - 50.0, g.cx + g.cw + 17.0, g.top - 52.0)
            f.callout(8, g.cx + 12.0, g.top - 23.0, g.cx + g.cw + 14.0, g.top - 23.0)
            f.callout(9, g.cx - 10.0, g.hem - 1.0, g.cx - 18.0, g.hem - 5.0)


def draw_back(f: Flat, garment: str, show_callouts: bool = False):
    m = f.m
    if garment == "trouser":
        _draw_trouser(f, m, back=True, show_callouts=show_callouts)
        return
    g = Geometry(m)
    for side in (-1, 1):
        f.path(_sleeve_path(g, m, side), fill=FABRIC_FILL, width=0.9)
    f.path(_outline(g, m, back=True), fill=FABRIC_FILL, width=0.95)
    for side in (-1, 1):
        sx, sy = g.shoulder(side)
        ux, uy = g.underarm(side)
        f.path([("M", [(sx, sy)]), ("C", [(sx + side * 0.6, sy - 7.0), (ux - side * 0.4, uy + 7.0), (ux, uy)])],
               stroke=STITCH, width=0.45, dash=(1.8, 1.4), close=False)
    if m["sleeve"] == "long":
        f.line(g.cx - g.sw, g.top - 12.0, g.cx + g.sw, g.top - 12.0, width=0.85)
        f.stitch([(g.cx - g.sw + 0.8, g.top - 13.4), (g.cx + g.sw - 0.8, g.top - 13.4)], width=0.35)
        f.line(g.cx, g.top - 12.0, g.cx, g.hem - 1.2, stroke=STITCH, width=0.4, dash=(2.4, 2.0))
        f.stitch([(g.cx - g.cw, g.hem + 4.2), (g.cx + g.cw, g.hem + 4.2)], width=0.35)
    else:
        f.stitch([(g.cx - g.cw - 0.9, g.hem + 1.0), (g.cx + g.cw + 0.9, g.hem + 1.0)])


def aspect(garment: str, m: Dict[str, float]) -> float:
    """width / height of the front-and-back drawing, for laying out a page."""
    x0, x1, y0, y1 = content_bounds(garment, m)
    return (2.0 * (x1 - x0)) / max(y1 - y0, 1.0)


def draw_pair_on(c: pdfcanvas.Canvas, x: float, y: float, width: float, height: float,
                 garment: str, model: Dict[str, float] | None = None,
                 show_callouts: bool = True) -> None:
    """Draw FRONT and BACK side by side inside an absolute canvas rectangle."""
    m = model or MODELS[model_for(garment)]
    content = content_bounds(garment, m)
    half = width / 2.0 - 3.0
    front = Flat(c, x, y, half, height, m, content=content)
    back = Flat(c, x + width - half, y, half, height, m, content=content)
    draw_front(front, garment, show_callouts=show_callouts)
    draw_back(back, garment, show_callouts=False)
    label_y = front.oy + content[2] * front.s - 4.6
    c.saveState()
    c.setFont("Helvetica-Bold", 6.6)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawCentredString(x + half / 2.0, label_y, "FRONT")
    c.drawCentredString(x + width - half / 2.0, label_y, "BACK")
    c.restoreState()


def draw_pair(f: Flat, garment: str, show_callouts: bool = True):
    """Front and back inside an existing Flat's box (kept for convenience)."""
    draw_pair_on(f.c, f.ox, f.oy, f.w, f.h, garment, f.m, show_callouts=show_callouts)
