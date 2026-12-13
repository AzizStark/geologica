"""
Outline helpers shared by the Geologica Terra build: flattening glyphs to measure strokes and
spacing, finding the weight where a measure reaches a target, and drawing glyphs from a variable
font at any weight.
"""

from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen, replayRecording

# Geologica's Blunt, Roman, upright design: its axes other than weight.
LOCATION = {"SHRP": 0, "CRSV": 0, "slnt": 0}


class FlattenPen(BasePen):
    """Collects a glyph's outline as closed polygons, each curve split into `steps` lines."""

    def __init__(self, glyph_set, steps=12):
        super().__init__(glyph_set)
        self.steps, self.polygons, self.current = steps, [], []

    def _moveTo(self, pt):
        self.current = [pt]

    def _lineTo(self, pt):
        self.current.append(pt)

    def _qCurveToOne(self, pt1, pt2):
        x0, y0 = self.current[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            self.current.append((u * u * x0 + 2 * u * t * pt1[0] + t * t * pt2[0], u * u * y0 + 2 * u * t * pt1[1] + t * t * pt2[1]))

    def _curveToOne(self, pt1, pt2, pt3):
        x0, y0 = self.current[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            self.current.append((
                u ** 3 * x0 + 3 * u * u * t * pt1[0] + 3 * u * t * t * pt2[0] + t ** 3 * pt3[0],
                u ** 3 * y0 + 3 * u * u * t * pt1[1] + 3 * u * t * t * pt2[1] + t ** 3 * pt3[1],
            ))

    def _closePath(self):
        if self.current:
            self.polygons.append(self.current)
        self.current = []

    _endPath = _closePath


def polygons(glyph, glyph_set=None, steps=12):
    """A glyph's outline as closed polygons."""
    pen = FlattenPen(glyph_set, steps)
    glyph.draw(pen)
    return pen.polygons


def crossings(outline, y):
    """Where an outline (as polygons) crosses height y, left to right."""
    return sorted(
        x0 + (y - y0) * (x1 - x0) / (y1 - y0)
        for polygon in outline
        for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1])
        if (y0 <= y < y1) or (y1 <= y < y0)
    )


def spans(outline, y):
    """The filled spans across an outline (as polygons) at height y, left to right."""
    xs = crossings(outline, y)
    return list(zip(xs[::2], xs[1::2]))


def bounds(glyph, glyph_set=None):
    pen = BoundsPen(glyph_set)
    glyph.draw(pen)
    return pen.bounds


def optical_sides(font, name, top, depth=90, step=4, bottom=0):
    """
    A glyph's optical left and right space: at each height from `bottom` to `top`, the gap from
    the advance edge to the ink, with the depth past the ink's outermost point capped at `depth`
    (and heights without ink counting the full depth), averaged over the heights. Returns those
    two, then the two average depths alone.
    """
    glyph_set = font.getGlyphSet()
    outline = polygons(glyph_set[name], glyph_set)
    rows = []
    for y in range(round(bottom) + step // 2, round(top), step):
        xs = crossings(outline, y)
        rows.append((xs[0], xs[-1]) if xs else None)
    inked = [row for row in rows if row]
    x_min, x_max = min(row[0] for row in inked), max(row[1] for row in inked)
    left = sum(min(row[0] - x_min, depth) if row else depth for row in rows) / len(rows)
    right = sum(min(x_max - row[1], depth) if row else depth for row in rows) / len(rows)
    advance = font["hmtx"][name][0]
    return x_min + left, advance - x_max + right, left, right


def search(measure, target, lo, hi, steps):
    """The value in lo..hi where measure(value), rising with it, reaches the target (bisection)."""
    for _ in range(steps):
        mid = (lo + hi) / 2
        if measure(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


class Recorded:
    """A recorded drawing that draws like a glyph."""

    def __init__(self, value):
        self.value = value

    def draw(self, pen):
        replayRecording(self.value, pen)


def drawing_at(varfont, weight, name):
    """
    A glyph's drawing from Geologica's variable font at a weight. Past the axis end, the outline is
    continued along the axis's last 100 units.
    """
    top = next(a for a in varfont["fvar"].axes if a.axisTag == "wght").maxValue

    def at(w):
        pen = RecordingPen()
        varfont.getGlyphSet(location={"wght": w, **LOCATION})[name].draw(pen)
        return pen.value

    if weight <= top:
        return at(weight)
    heavy, lighter, k = at(top), at(top - 100), (weight - top) / 100
    return [
        (op, tuple((h[0] + k * (h[0] - l[0]), h[1] + k * (h[1] - l[1])) for h, l in zip(ph, pl)))
        for (op, ph), (_, pl) in zip(heavy, lighter)
    ]


def replace(font, name, glyph):
    """
    Puts a new glyph in place of the font's, keeping its advance and its overlap flag, which marks
    outlines drawn as overlapping pieces (Geologica's $ is an S with a bar over it) so renderers
    join them cleanly.
    """
    old = font["glyf"][name]
    if getattr(old, "numberOfContours", 0) > 0 and old.flags[0] & 0x40 and glyph.numberOfContours > 0:
        glyph.flags[0] |= 0x40
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (font["hmtx"][name][0], glyph.xMin)
