"""
Symbols Geologica draws lighter than its letters: the brackets, braces, parentheses, bar, $, and &
are each cut instead from the Geologica weight whose stroke matches a reference symbol's, in
proportion to the o, so their shapes stay Geologica's and only their weight changes.

Each symbol's stroke is measured where it runs upright, across a horizontal line at a set share
of its height, so the measure doesn't depend on how a design angles its curves.
"""

from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from terra_outlines import Recorded, bounds, drawing_at, polygons, replace, search, spans

# For each symbol, where its upright stroke is measured: (share of its height, which span), with
# spans counted left to right across that line.
PROBES = {
    "(": [(0.5, 0)],
    ")": [(0.5, -1)],
    "[": [(0.5, 0)],
    "]": [(0.5, -1)],
    "{": [(0.3, 0), (0.7, 0)],
    "}": [(0.3, -1), (0.7, -1)],
    "|": [(0.5, 0)],
    "$": [(0.72, 0), (0.28, -1)],  # the S's upper bowl on the left, its lower bowl on the right
    "&": [(0.25, 0)],  # the lower bowl's left side
}


def spans_at(glyph, glyph_set, share):
    """The filled spans across a glyph at a share of its height, left to right."""
    box = bounds(glyph, glyph_set)
    return spans(polygons(glyph, glyph_set), box[1] + (box[3] - box[1]) * share)


def stroke(glyph, glyph_set, char):
    """The symbol's stroke: the mean width of the spans its probes pick."""
    widths = []
    for share, index in PROBES[char]:
        start, end = spans_at(glyph, glyph_set, share)[index]
        widths.append(end - start)
    return sum(widths) / len(widths)


def o_side(font):
    glyph_set = font.getGlyphSet()
    start, end = spans_at(glyph_set[font.getBestCmap()[ord("o")]], glyph_set, 0.5)[0]
    return end - start


# Pairs share one weight, fitted to the pair's mean, so they stay mirror images.
GROUPS = [("(", ")"), ("[", "]"), ("{", "}"), ("|",), ("$",), ("&",)]


def fit(font, reference, variable_path, to_ours):
    """
    Cuts each symbol in PROBES from the Geologica weight that matches the reference's proportion.
    `to_ours` scales Geologica's units to the font's. Returns {symbols: (weight, stroke, target)}.
    """
    varfont = TTFont(variable_path)
    ours, theirs = font.getBestCmap(), reference.getBestCmap()
    their_set = reference.getGlyphSet()
    ratio = o_side(font) / o_side(reference)
    report = {}
    for group in GROUPS:
        members = [(c, ours.get(ord(c)), theirs.get(ord(c))) for c in group]
        members = [(c, name, ref) for c, name, ref in members if name and ref]
        if not members:
            continue
        target = sum(stroke(their_set[ref], their_set, c) for c, _, ref in members) / len(members) * ratio

        def measure(weight):
            return sum(
                stroke(Recorded(drawing_at(varfont, weight, name)), None, c) for c, name, _ in members
            ) / len(members) * to_ours

        weight = search(measure, target, 100, 1100, 14)
        for _, name, _ in members:
            pen = TTGlyphPen(None)
            Recorded(drawing_at(varfont, weight, name)).draw(TransformPen(pen, (to_ours, 0, 0, to_ours, 0, 0)))
            replace(font, name, pen.glyph())
        report["".join(group)] = (round(weight, 1), round(measure(weight)), round(target))
    return report
