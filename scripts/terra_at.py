"""
Geologica Terra's @: Geologica's own @, made as heavy as the letters.

Geologica draws its @ about a third lighter than its letters, and its ring hardly thickens with
weight, so no single weight gives both an even ring and an even inner a. Every Geologica weight
has the same points, so the @ takes its ring from one weight and its inner a from another, each
the weight whose stroke matches a reference @'s, in proportion to the o. The two blend smoothly
across the gap between ring and a. Where the ring needs more than the heaviest weight, the
outline is continued past it (see terra_outlines.drawing_at).
"""

import math

from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from terra_outlines import Recorded, bounds, drawing_at, polygons, replace, search, spans

CEILING = 1100  # the heaviest weight the ring may be continued to


def middle_spans(glyph, glyph_set=None):
    """The filled spans across a glyph's middle height, left to right, and its bounds."""
    box = bounds(glyph, glyph_set)
    return spans(polygons(glyph, glyph_set), (box[1] + box[3]) / 2), box


def ring_and_inner(glyph, glyph_set=None):
    """An @'s ring stroke (outermost spans) and inner a stroke (the two middle spans)."""
    width = [end - start for start, end in middle_spans(glyph, glyph_set)[0]]
    return (width[0] + width[-1]) / 2, (width[1] + width[2]) / 2


def targets(reference, font):
    """Ring and inner-a strokes for the font's @, in the reference @'s proportion to its o."""
    def o_side(f):
        glyph_set = f.getGlyphSet()
        start, end = middle_spans(glyph_set[f.getBestCmap()[ord("o")]], glyph_set)[0][0]
        return end - start

    glyph_set = reference.getGlyphSet()
    ring, inner = ring_and_inner(glyph_set[reference.getBestCmap()[ord("@")]], glyph_set)
    ratio = o_side(font) / o_side(reference)
    return ring * ratio, inner * ratio


def fit(font, reference, variable_path, to_ours):
    """
    Replaces the font's @ with Geologica's, its ring and inner a each at the reference's weight
    in proportion. `to_ours` scales Geologica's units to the font's. Returns the two weights.
    """
    varfont = TTFont(variable_path)
    name = font.getBestCmap()[ord("@")]
    ring_target, inner_target = targets(reference, font)

    def stroke(part):
        return lambda w: ring_and_inner(Recorded(drawing_at(varfont, w, name)))[part] * to_ours

    axis = next(a for a in varfont["fvar"].axes if a.axisTag == "wght")
    ring_weight = search(stroke(0), ring_target, axis.minValue, CEILING, 14)
    inner_weight = search(stroke(1), inner_target, axis.minValue, axis.maxValue, 14)
    light = drawing_at(varfont, inner_weight, name)
    heavy = drawing_at(varfont, ring_weight, name)

    # Blend by elliptical radius, from the inner a's outer edge to the ring's inner edge.
    across, (x0, y0, x1, y1) = middle_spans(Recorded(light))
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2

    def radius(x, y):
        return math.hypot((x - cx) / rx, (y - cy) / ry)

    inner_edge = (radius(across[1][0], cy) + radius(across[2][1], cy)) / 2
    ring_edge = (radius(across[0][1], cy) + radius(across[-1][0], cy)) / 2

    def share(x, y):
        u = min(1.0, max(0.0, (radius(x, y) - inner_edge) / (ring_edge - inner_edge)))
        return u * u * (3 - 2 * u)

    blended = []
    for (op, light_points), (_, heavy_points) in zip(light, heavy):
        points = []
        for (lx, ly), (hx, hy) in zip(light_points, heavy_points):
            k = share(lx, ly)
            points.append((lx + k * (hx - lx), ly + k * (hy - ly)))
        blended.append((op, tuple(points)))

    pen = TTGlyphPen(None)
    Recorded(blended).draw(TransformPen(pen, (to_ours, 0, 0, to_ours, 0, 0)))
    replace(font, name, pen.glyph())
    return round(ring_weight, 1), round(inner_weight, 1)
