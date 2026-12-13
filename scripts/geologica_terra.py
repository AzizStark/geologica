"""
Build "Geologica Terra", our version of Geologica: static instances whose size, stroke weight,
character widths, and vertical metrics match a reference font's, so text set in it runs as long as
in the reference (with kerning off) and wraps in the same places. Only the space around each
letter changes; the letter and symbol shapes are Geologica's own.

For each output weight (the reference's Regular, Medium, SemiBold, and Bold):
  1. Instance the variable font (Blunt, Roman, upright) at the weight whose stems, after scaling,
     match the reference's: the first vertical stroke of "n" (at 40% of the x-height) and "H" (at
     25% of the cap height).
  2. Scale every outline and metric so the x-height equals the reference's, keeping 1000 units
     per em.
  3. Replace the digits with Urbanist's (OFL), fitted to the reference's figures by measurement:
     weight, height, each digit's width, and each side's optical space (see terra_digits.py).
  4. Make the symbols Geologica draws lighter than its letters as heavy as the reference's, in
     proportion to the o: the @'s ring and inner a from two heavier Geologica weights, blended
     (see terra_at.py), and the brackets, braces, parentheses, bar, $, and & each from one
     (see terra_symbols.py).
  5. Give every character the reference also has the same advance width as there, splitting the
     difference between its side bearings in proportion to the existing ones (evenly where ink
     already reaches past an edge), and move accent composites and mark anchors with their base
     glyphs.
  6. Space the digits and the common punctuation and symbols (SYMBOLS) by the reference's optical
     space on each side instead, keeping their own ink width, so a figure or symbol drawn wider or
     narrower than the reference's (an @, a hyphen, an ellipsis) isn't crowded or spread out.
     Take the digits out of the kerning, which was tuned for Geologica's own figures.
  7. Take on the reference's vertical metrics (ascender, descender, and line gap), so text sits at
     the same height in its line box.
  8. Name the family "Geologica Terra", add Urbanist's copyright, and save TTF and WOFF2, with
     the license (OFL.txt) beside them.

The reference font is only read, from the paths given: the output takes its advance widths and
vertical metrics as numbers, and nothing else from it.

Usage:
  python scripts/geologica_terra.py --reference-dir /path/to/fonts --reference-name Name \
      [--out fonts/geologica-terra]
where the folder holds Name-Regular, Name-Medium, Name-SemiBold, and Name-Bold (.woff2, .ttf,
or .otf).
"""

import argparse
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.varLib.instancer import instantiateVariableFont

import terra_at
import terra_digits
import terra_symbols
from terra_outlines import LOCATION, crossings, optical_sides, polygons, search

ROOT = Path(__file__).resolve().parent.parent
VARIABLE = ROOT / "fonts" / "variable" / "Geologica[CRSV,SHRP,slnt,wght].ttf"
FAMILY = "Geologica Terra"
STYLES = [("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)]
# The weight whose x-height sets the size for every style, so all of them share one size.
SIZE_STYLE = "Medium"
# The common punctuation and symbols: ASCII's and the typographic ones in everyday use.
SYMBOLS = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~\u2018\u2019\u201c\u201d\u2013\u2014\u2022\u2026\u00b7\u00d7"


# --- Measuring ---------------------------------------------------------------------------------

def first_stroke(font, char, y):
    """Width of the first filled span crossing height y in a character's glyph."""
    glyph_set = font.getGlyphSet()
    xs = crossings(polygons(glyph_set[font.getBestCmap()[ord(char)]], glyph_set, steps=24), y)
    return xs[1] - xs[0] if len(xs) >= 2 else 0.0


def height(font, char):
    """Top of a character's glyph: the x-height for "x", the cap height for "H"."""
    glyf = font["glyf"]
    glyph = glyf[font.getBestCmap()[ord(char)]]
    glyph.recalcBounds(glyf)
    return glyph.yMax


def stem(font):
    """Average stem width of n and H, in the font's units."""
    return (first_stroke(font, "n", height(font, "x") * 0.4) + first_stroke(font, "H", height(font, "H") * 0.25)) / 2


def instance(weight):
    varfont = TTFont(VARIABLE)
    return instantiateVariableFont(varfont, {"wght": weight, **LOCATION})


def weight_for(target_stem, scale):
    """The wght whose stem, after scaling to 1000 units at `scale`, equals the target."""
    # /2: Geologica's 2000 units per em to 1000.
    return round(search(lambda w: stem(instance(w)) * scale / 2, target_stem, 100.0, 900.0, 14), 1)


# --- Building ----------------------------------------------------------------------------------

def shift_glyphs(font, shifts):
    """
    Moves each glyph's drawing right by shifts[name]. A composite's components move with their base
    glyphs, so its offsets are corrected: by its own shift less each base's, or for composites
    that aren't re-spaced, by minus each base's shift, so they stay where they were.
    """
    glyf = font["glyf"]
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        dx = shifts.get(name, 0)
        if glyph.isComposite():
            for component in glyph.components:
                component.x += dx - shifts.get(component.glyphName, 0)
        elif dx and glyph.numberOfContours > 0:
            glyph.coordinates.translate((dx, 0))
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        advance, _ = font["hmtx"][name]
        font["hmtx"][name] = (advance, getattr(glyph, "xMin", 0))


def shift_anchors(font, shifts):
    """Moves GPOS anchors (marks, bases, ligatures, cursive) with their glyphs."""
    if "GPOS" not in font:
        return

    def move(anchor, name):
        if anchor is not None and shifts.get(name):
            anchor.XCoordinate += shifts[name]

    for lookup in font["GPOS"].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            kind = lookup.LookupType
            if kind == 9:  # extension: the real subtable is wrapped
                kind = sub.ExtensionLookupType
                sub = sub.ExtSubTable
            if kind == 3:  # cursive
                for name, record in zip(sub.Coverage.glyphs, sub.EntryExitRecord):
                    move(record.EntryAnchor, name)
                    move(record.ExitAnchor, name)
            elif kind in (4, 5, 6):
                # Mark-to-mark positioning names its first set of marks Mark1.
                marks = (sub.Mark1Coverage, sub.Mark1Array) if kind == 6 else (sub.MarkCoverage, sub.MarkArray)
                for name, record in zip(marks[0].glyphs, marks[1].MarkRecord):
                    move(record.MarkAnchor, name)
                if kind == 4:
                    for name, record in zip(sub.BaseCoverage.glyphs, sub.BaseArray.BaseRecord):
                        for anchor in record.BaseAnchor:
                            move(anchor, name)
                elif kind == 5:
                    for name, attach in zip(sub.LigatureCoverage.glyphs, sub.LigatureArray.LigatureAttach):
                        for component in attach.ComponentRecord:
                            for anchor in component.LigatureAnchor:
                                move(anchor, name)
                else:
                    for name, record in zip(sub.Mark2Coverage.glyphs, sub.Mark2Array.Mark2Record):
                        for anchor in record.Mark2Anchor:
                            move(anchor, name)


def match_widths(font, reference):
    """Gives every character the reference has the reference's advance, re-spacing around the ink."""
    ours, theirs = font.getBestCmap(), reference.getBestCmap()
    hmtx, reference_hmtx, glyf = font["hmtx"], reference["hmtx"], font["glyf"]
    shifts, matched = {}, 0
    for codepoint, name in ours.items():
        reference_name = theirs.get(codepoint)
        if reference_name is None:
            continue
        target = reference_hmtx[reference_name][0]
        advance, _ = hmtx[name]
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        if getattr(glyph, "numberOfContours", 0) == 0 and not glyph.isComposite():
            # Spaces and other empty glyphs: just the advance.
            hmtx[name] = (target, 0)
            matched += 1
            continue
        left = glyph.xMin
        right = advance - glyph.xMax
        delta = target - advance
        total = left + right
        # Split in proportion to the side bearings, or evenly when ink already reaches past an edge
        # (a j's hook, a ď's caron), where a proportional split would push the glyph off its place.
        share = left / total if left >= 0 and right >= 0 and total > 0 else 0.5
        shifts[name] = round(delta * share)
        hmtx[name] = (target, left)
        matched += 1
    shift_glyphs(font, shifts)
    shift_anchors(font, shifts)
    return matched


def space_symbols(font, reference):
    """
    Keeps each common symbol's own shape and gives each side the reference symbol's optical space
    (see terra_outlines.optical_sides), measured over the heights where either one has ink. The
    advance becomes the ink plus those sides, so a symbol drawn wider or narrower than the
    reference's isn't squeezed or spread out to the reference's advance.
    """
    ours, theirs = font.getBestCmap(), reference.getBestCmap()
    glyf, reference_glyf = font["glyf"], reference["glyf"]
    shifts, advances = {}, {}
    for char in SYMBOLS:
        name, reference_name = ours.get(ord(char)), theirs.get(ord(char))
        if name is None or reference_name is None:
            continue
        glyph, reference_glyph = glyf[name], reference_glyf[reference_name]
        glyph.recalcBounds(glyf)
        reference_glyph.recalcBounds(reference_glyf)
        bottom = min(glyph.yMin, reference_glyph.yMin) - 2
        top = max(glyph.yMax, reference_glyph.yMax) + 2
        want_left, want_right, _, _ = optical_sides(reference, reference_name, top, bottom=bottom)
        _, _, depth_left, depth_right = optical_sides(font, name, top, bottom=bottom)
        left, right = round(want_left - depth_left), round(want_right - depth_right)
        shifts[name] = left - glyph.xMin
        advances[name] = left + (glyph.xMax - glyph.xMin) + right
    shift_glyphs(font, shifts)
    shift_anchors(font, shifts)
    for name, advance in advances.items():
        font["hmtx"][name] = (advance, font["hmtx"][name][1])
    return len(advances)


def write_license(out):
    """
    The output's license: Geologica's, with Urbanist's copyright added below Geologica's, as the
    SIL Open Font License asks of fonts that include Urbanist's digits.
    """
    geologica = (ROOT / "OFL.txt").read_text().splitlines(keepends=True)
    urbanist = (terra_digits.URBANIST.parent / "OFL.txt").read_text().splitlines(keepends=True)[0]
    (out / "OFL.txt").write_text(geologica[0] + urbanist + "".join(geologica[1:]))


def set_vertical_metrics(font, reference):
    hhea, os2 = font["hhea"], font["OS/2"]
    g_os2 = reference["OS/2"]
    hhea.ascent, hhea.descent, hhea.lineGap = g_os2.sTypoAscender, g_os2.sTypoDescender, g_os2.sTypoLineGap
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = hhea.ascent, hhea.descent, hhea.lineGap
    # Keep the clipping box (usWin*) at least as large as the glyphs need.
    os2.usWinAscent = max(os2.usWinAscent, hhea.ascent)
    os2.usWinDescent = max(os2.usWinDescent, -hhea.descent)


def rename(font, style, weight):
    full = f"{FAMILY} {style}"
    postscript = f"{FAMILY.replace(' ', '')}-{style}"
    name = font["name"]
    for record in list(name.names):
        if record.nameID in (1, 2, 3, 4, 6, 16, 17, 25):
            name.removeNames(nameID=record.nameID)
    name.setName(FAMILY if style in ("Regular", "Bold") else f"{FAMILY} {style}", 1, 3, 1, 0x409)
    name.setName("Regular" if style not in ("Regular", "Bold") else style, 2, 3, 1, 0x409)
    name.setName(f"{postscript};geologica-terra", 3, 3, 1, 0x409)
    name.setName(full, 4, 3, 1, 0x409)
    name.setName(postscript, 6, 3, 1, 0x409)
    name.setName(FAMILY, 16, 3, 1, 0x409)
    name.setName(style, 17, 3, 1, 0x409)
    font["OS/2"].usWeightClass = weight
    fs = font["OS/2"].fsSelection & ~0b1100001  # clear italic, bold, regular
    font["OS/2"].fsSelection = fs | (0b100000 if style == "Bold" else 0b1000000 if style == "Regular" else 0)
    font["head"].macStyle = 1 if style == "Bold" else 0
    for table in ("STAT",):
        if table in font:
            del font[table]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference-dir", required=True, type=Path)
    parser.add_argument("--reference-name", required=True, help="file name prefix, as in Name-Regular.woff2")
    parser.add_argument("--out", type=Path, default=ROOT / "fonts" / "geologica-terra")
    args = parser.parse_args()

    def reference_file(style):
        for suffix in (".woff2", ".ttf", ".otf"):
            path = args.reference_dir / f"{args.reference_name}-{style}{suffix}"
            if path.exists():
                return TTFont(path)
        raise SystemExit(f"{args.reference_name}-{style} not found in {args.reference_dir}")

    references = {style: reference_file(style) for style, _ in STYLES}
    reference_stems = {style: stem(font) for style, font in references.items()}

    # One size for every style: the scale that brings the Medium instance's x-height to the reference's.
    scale = 1.0
    for _ in range(3):
        medium_weight = weight_for(reference_stems[SIZE_STYLE], scale)
        medium = instance(medium_weight)
        scale = height(references[SIZE_STYLE], "x") / (height(medium, "x") / 2)
    print(f"scale {scale:.4f} (x-height to the reference's {height(references[SIZE_STYLE], 'x')})")

    args.out.mkdir(parents=True, exist_ok=True)
    write_license(args.out)
    for style, weight in STYLES:
        wght = weight_for(reference_stems[style], scale)
        font = instance(wght)
        # Scale outlines and metrics by `scale`, ending at 1000 units per em.
        scale_upem(font, round(1000 * scale))
        font["head"].unitsPerEm = 1000
        digit_weight, digit_scale, digit_fit = terra_digits.fit(font, references[style], stem, reference_stems[style])
        at_weights = terra_at.fit(font, references[style], VARIABLE, scale / 2)
        symbol_weights = terra_symbols.fit(font, references[style], VARIABLE, scale / 2)
        matched = match_widths(font, references[style])
        digit_sides = terra_digits.space(font, references[style])
        terra_digits.unkern(font)
        symbols = space_symbols(font, references[style])
        terra_digits.tabular(font)
        set_vertical_metrics(font, references[style])
        rename(font, style, weight)
        terra_digits.credit(font)
        base = args.out / f"GeologicaTerra-{style}"
        font.save(f"{base}.ttf")
        font.flavor = "woff2"
        font.save(f"{base}.woff2")
        print(f"{style}: wght {wght}, stem {stem(font):.1f} (reference {reference_stems[style]:.1f}), {matched} characters matched")
        print(f"  digits: Urbanist wght {digit_weight} at scale {digit_scale}; per digit (x weight, width factor): {digit_fit}")
        print(f"  digit side bearings: {digit_sides}; {symbols} symbols spaced")
        print(f"  @: ring at wght {at_weights[0]}, inner a at wght {at_weights[1]}")
        print(f"  symbols (wght, stroke, target): {symbol_weights}")


if __name__ == "__main__":
    main()
