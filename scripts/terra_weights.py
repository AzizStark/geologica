"""
Cut in-between weights of Geologica Terra from its four static styles, so a page can thicken or
thin its text in small steps while keeping static fonts (which print as whole words in a PDF,
where a variable font splits them apart).

Each new weight is a straight blend of the two styles on either side of it (Regular and Medium
for 440, SemiBold and Bold for 660): every outline point, composite offset, and advance width.
Weights below Regular or above Bold continue the nearest pair's line. This is what a variable font
does between two of its masters, and the four styles share one glyph structure, having been built
from the same sources (see geologica_terra.py). Kerning and mark positions are taken from the
nearer style as they are.

Usage:
  python scripts/terra_weights.py [--from 360] [--to 800] [--step 20] [--out fonts/geologica-terra]
writes GeologicaTerra-W<weight>.woff2 for each weight in the range that isn't one of the four
styles' own.
"""

import argparse
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "fonts" / "geologica-terra"
FAMILY = "Geologica Terra"
STYLES = [("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)]


def pair_for(weight):
    """The two neighbouring styles to blend, and how far from the first to the second."""
    for (low_style, low), (high_style, high) in zip(STYLES, STYLES[1:]):
        if weight <= high or high == STYLES[-1][1]:
            return low_style, high_style, (weight - low) / (high - low)
    raise ValueError(weight)


def blend(low, high, t):
    """A copy of the nearer font with outlines and advances `t` of the way from low to high."""
    font, other, share = (low, high, t) if t <= 0.5 else (high, low, 1 - t)
    glyf, other_glyf = font["glyf"], other["glyf"]
    hmtx, other_hmtx = font["hmtx"], other["hmtx"]

    def mix(a, b):
        return round(a + (b - a) * share)

    for name in font.getGlyphOrder():
        glyph, other_glyph = glyf[name], other_glyf[name]
        if glyph.isComposite():
            for component, other_component in zip(glyph.components, other_glyph.components):
                if component.glyphName != other_component.glyphName:
                    raise SystemExit(f"{name}: the styles' components differ")
                component.x = mix(component.x, other_component.x)
                component.y = mix(component.y, other_component.y)
        elif glyph.numberOfContours > 0:
            if list(glyph.endPtsOfContours) != list(other_glyph.endPtsOfContours):
                raise SystemExit(f"{name}: the styles' outlines differ in structure")
            for index, ((x, y), (other_x, other_y)) in enumerate(zip(glyph.coordinates, other_glyph.coordinates)):
                glyph.coordinates[index] = (mix(x, other_x), mix(y, other_y))
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        glyph.recalcBounds(glyf)
        hmtx[name] = (mix(hmtx[name][0], other_hmtx[name][0]), getattr(glyph, "xMin", 0))
    os2, other_os2 = font["OS/2"], other["OS/2"]
    os2.sxHeight = mix(os2.sxHeight, other_os2.sxHeight)
    os2.xAvgCharWidth = mix(os2.xAvgCharWidth, other_os2.xAvgCharWidth)
    return font


def rename(font, weight):
    style = f"W{weight}"
    postscript = f"{FAMILY.replace(' ', '')}-{style}"
    name = font["name"]
    for record in list(name.names):
        if record.nameID in (1, 2, 3, 4, 6, 16, 17, 25):
            name.removeNames(nameID=record.nameID)
    name.setName(f"{FAMILY} {style}", 1, 3, 1, 0x409)
    name.setName("Regular", 2, 3, 1, 0x409)
    name.setName(f"{postscript};geologica-terra", 3, 3, 1, 0x409)
    name.setName(f"{FAMILY} {style}", 4, 3, 1, 0x409)
    name.setName(postscript, 6, 3, 1, 0x409)
    name.setName(FAMILY, 16, 3, 1, 0x409)
    name.setName(style, 17, 3, 1, 0x409)
    font["OS/2"].usWeightClass = weight
    font["OS/2"].fsSelection &= ~0b1100001  # neither italic, bold, nor regular
    font["head"].macStyle = 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="start", type=int, default=360)
    parser.add_argument("--to", dest="end", type=int, default=800)
    parser.add_argument("--step", type=int, default=20)
    parser.add_argument("--out", type=Path, default=SOURCE)
    args = parser.parse_args()

    own = {weight for _, weight in STYLES}
    args.out.mkdir(parents=True, exist_ok=True)
    for weight in range(args.start, args.end + 1, args.step):
        if weight in own:
            continue
        low_style, high_style, t = pair_for(weight)
        low = TTFont(SOURCE / f"GeologicaTerra-{low_style}.ttf")
        high = TTFont(SOURCE / f"GeologicaTerra-{high_style}.ttf")
        font = blend(low, high, t)
        rename(font, weight)
        font.flavor = "woff2"
        font.save(args.out / f"GeologicaTerra-W{weight}.woff2")
        print(f"W{weight}: {low_style} to {high_style} at {t:.2f}")


if __name__ == "__main__":
    main()
