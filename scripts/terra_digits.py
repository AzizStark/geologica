"""
Geologica Terra's digits: Urbanist's figures (SIL Open Font License 1.1, see
sources/urbanist/OFL.txt), fitted to a reference font's figures by measurement only:

  - Weight: cut from Urbanist's variable font at the weight whose stems, at the fitted size,
    equal the reference's stem for that style.
  - Height: scaled so the 7's flat top sits at the reference 7's height.
  - Width: each digit narrowed or widened to the reference digit's ink width. The vertical
    strokes come from a lighter or heavier Urbanist instance so they keep the stem weight after
    the change, while the horizontal strokes keep the base instance's thickness.
  - Spacing: each side of each digit gets the reference digit's optical space: the gap from the
    edge to the ink averaged over the figure height, with depth into open shapes capped, so a
    digit whose ink reaches out at one height (the 5's bowl, the 3's lower curve) isn't spaced by
    that point alone.

The outlines are Urbanist's; nothing of the reference's drawings is used, only its measurements.
Tabular figures (zero.tf to nine.tf) become the new digits centered in their fixed width.
"""

from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphComponent
from fontTools.varLib.instancer import instantiateVariableFont

from terra_outlines import optical_sides, search

ROOT = Path(__file__).resolve().parent.parent
URBANIST = ROOT / "sources" / "urbanist" / "Urbanist[wght].ttf"
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
CREDIT = "Digits from Urbanist, Copyright 2021 The Urbanist Project Authors (https://github.com/coreyhu/Urbanist)"

_instances = {}


def urbanist(weight):
    """A cached static instance of Urbanist at a weight (rounded to 0.5)."""
    key = round(weight * 2) / 2
    if key not in _instances:
        _instances[key] = instantiateVariableFont(TTFont(URBANIST), {"wght": key})
    return _instances[key]


def outline(font, name):
    """A glyph's points (components resolved), contour ends, and on-curve flags."""
    glyf = font["glyf"]
    coords, ends, flags = glyf[name].getCoordinates(glyf)
    return list(coords), list(ends), list(flags)


def ink(font, name):
    """A glyph's ink bounds: x min, y min, x max, y max."""
    glyf = font["glyf"]
    glyph = glyf[name]
    glyph.recalcBounds(glyf)
    return glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax


def draw_points(pen, coords, ends, flags):
    """Draws TrueType contours from points, contour ends, and on-curve flags."""
    start = 0
    for end in ends:
        points = [(coords[i], flags[i] & 1) for i in range(start, end + 1)]
        first = next(i for i, (_, on) in enumerate(points) if on)
        points = points[first:] + points[:first]
        pen.moveTo(points[0][0])
        offs = []
        for pt, on in points[1:] + [points[0]]:
            if on:
                if offs:
                    pen.qCurveTo(*offs, pt)
                    offs = []
                else:
                    pen.lineTo(pt)
            else:
                offs.append(pt)
        pen.closePath()
        start = end + 1


def fit(font, reference, stem, target_stem):
    """
    Replaces the font's digits with Urbanist's, fitted to the reference's figures. `stem(font)`
    measures a font's stem in its own units; `target_stem` is the reference's, in 1000 units per em.
    """
    ref_cmap = reference.getBestCmap()
    ref_ink = {d: ink(reference, ref_cmap[ord(str(i))]) for i, d in enumerate(DIGITS)}
    seven_top = ref_ink["seven"][3]

    def scale_at(weight):
        return seven_top / ink(urbanist(weight), "seven")[3]

    # The base weight: stems at the fitted size equal the reference's.
    base = search(lambda w: stem(urbanist(w)) * scale_at(w), target_stem, 100.0, 900.0, 16)
    scale = scale_at(base)
    base_font = urbanist(base)
    glyf = font["glyf"]
    report = {}
    for name in DIGITS:
        x0, _, x1, _ = ink(base_font, name)
        target_width = ref_ink[name][2] - ref_ink[name][0]
        squeeze = target_width / ((x1 - x0) * scale)
        # The x weight: its stems, squeezed, come back to the target.
        x_weight = search(lambda w: stem(urbanist(w)) * scale * squeeze, target_stem, 100.0, 900.0, 16)
        x_font = urbanist(x_weight)
        x_coords, ends, flags = outline(x_font, name)
        y_coords, ends_y, _ = outline(base_font, name)
        assert ends == ends_y, f"{name}: instances not point-compatible"
        xs0, _, xs1, _ = ink(x_font, name)
        center = (xs0 + xs1) / 2
        coords = [((x - center) * scale * squeeze, y * scale) for (x, _), (_, y) in zip(x_coords, y_coords)]
        pen = TTGlyphPen(None)
        draw_points(pen, [(round(x), round(y)) for x, y in coords], ends, flags)
        glyph = pen.glyph()
        glyf[name] = glyph
        glyph.recalcBounds(glyf)
        advance = font["hmtx"][name][0]
        # Split the space around the ink as Urbanist does for this digit (its 1 and 5, for one,
        # sit well left of center); the total is set afterwards, keeping this balance.
        base_left = x0
        base_right = base_font["hmtx"][name][0] - x1
        share = base_left / (base_left + base_right) if base_left >= 0 and base_right >= 0 else 0.5
        offset = round((advance - (glyph.xMax - glyph.xMin)) * share - glyph.xMin)
        glyph.coordinates.translate((offset, 0))
        glyph.recalcBounds(glyf)
        font["hmtx"][name] = (advance, glyph.xMin)
        report[name] = (round(x_weight), round(squeeze, 3))
    return round(base, 1), round(scale, 4), report


def space(font, reference):
    """Gives each digit the reference digit's optical space on each side."""
    glyf = font["glyf"]
    ref_cmap = reference.getBestCmap()
    ref_glyf = reference["glyf"]
    seven = ref_glyf[ref_cmap[ord("7")]]
    seven.recalcBounds(ref_glyf)
    report = {}
    for i, name in enumerate(DIGITS):
        want_left, want_right, _, _ = optical_sides(reference, ref_cmap[ord(str(i))], seven.yMax)
        _, _, depth_left, depth_right = optical_sides(font, name, seven.yMax)
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        left = round(want_left - depth_left)
        right = round(want_right - depth_right)
        glyph.coordinates.translate((left - glyph.xMin, 0))
        glyph.recalcBounds(glyf)
        font["hmtx"][name] = (left + (glyph.xMax - glyph.xMin) + right, glyph.xMin)
        report[str(i)] = (left, right)
    return report


def unkern(font):
    """
    Takes the digits out of pair kerning, which was tuned for Geologica's own digits. A digit
    removed from a class definition falls into class 0, which kerns nothing (checked).
    """
    if "kern" in font:
        del font["kern"]
    digits = set(DIGITS) | {f"{name}.tf" for name in DIGITS}
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            kind = lookup.LookupType
            if kind == 9:
                kind, sub = sub.ExtensionLookupType, sub.ExtSubTable
            if kind != 2:
                continue
            if sub.Format == 1:
                keep = [(g, ps) for g, ps in zip(sub.Coverage.glyphs, sub.PairSet) if g not in digits]
                sub.Coverage.glyphs = [g for g, _ in keep]
                sub.PairSet = [ps for _, ps in keep]
                for ps in sub.PairSet:
                    ps.PairValueRecord = [r for r in ps.PairValueRecord if r.SecondGlyph not in digits]
                    ps.PairValueCount = len(ps.PairValueRecord)
                sub.PairSetCount = len(sub.PairSet)
            else:
                sub.Coverage.glyphs = [g for g in sub.Coverage.glyphs if g not in digits]
                for name in digits:
                    sub.ClassDef1.classDefs.pop(name, None)
                    sub.ClassDef2.classDefs.pop(name, None)
                for record in sub.Class1Record:
                    value = record.Class2Record[0].Value1
                    assert not (value and getattr(value, "XAdvance", 0)), "class 0 kerns"


def tabular(font):
    """Makes zero.tf to nine.tf the new digits, centered in their fixed width."""
    glyf = font["glyf"]
    for name in DIGITS:
        tf = f"{name}.tf"
        if tf not in glyf:
            continue
        advance = font["hmtx"][tf][0]
        digit = glyf[name]
        digit.recalcBounds(glyf)
        component = GlyphComponent()
        component.glyphName = name
        component.x = round((advance - (digit.xMax - digit.xMin)) / 2 - digit.xMin)
        component.y = 0
        component.flags = 0x4  # ROUND_XY_TO_GRID
        glyph = glyf[tf]
        glyph.__dict__.clear()
        glyph.numberOfContours = -1
        glyph.components = [component]
        glyph.recalcBounds(glyf)
        font["hmtx"][tf] = (advance, glyph.xMin)


def credit(font):
    """Adds Urbanist's copyright to the font's copyright notice, as its license requires."""
    name = font["name"]
    current = name.getDebugName(0) or ""
    if CREDIT not in current:
        name.setName(f"{current}. {CREDIT}" if current else CREDIT, 0, 3, 1, 0x409)
