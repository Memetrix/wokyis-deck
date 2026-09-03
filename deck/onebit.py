"""Turn any macOS icon into a 1-bit one that belongs on this panel.

App icons are glossy, rounded, full-colour and full of gradients; the panel is
white ink on grey and nothing else. Naively thresholding a colourful icon gives
mush, so the pipeline is deliberate:

    shrink first, then decide  — reducing to 64 px averages the gradients away
                                 before any thresholding, which is what keeps
                                 the result readable
    stretch the contrast      — app icons rarely use the full range
    pick the cut automatically — Otsu's method, so one setting fits every icon
    grow back with NEAREST    — the pixels stay square, which is the whole look

macOS already ships eight thousand monochrome glyphs — the SF Symbols the
system draws its own interface with — and they need almost none of that work:
they arrive as black line art on transparency, which is one threshold away from
a panel icon. They are the better source whenever one exists.

Run it directly to convert one icon:

    python3 -m deck.onebit /Applications/Safari.app --name safari
    python3 -m deck.onebit --symbol moon.fill --name quiet
"""

import os
import plistlib
import subprocess
import sys
import tempfile

# Imported where it is used, not here: Pillow is needed to *convert* an icon,
# and the panel itself must still start and draw on a Mac without it.

GENERIC = ("/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/"
           "{}.icns")
GLYPHS = ("/System/Library/CoreServices/CoreGlyphs.bundle/Contents/Resources/"
          "symbol_order.plist")

# AppKit draws the symbol; JavaScript for Automation is the way to reach AppKit
# on a stock Mac, with no developer tools installed and nothing to download.
SYMBOL_JS = r"""
ObjC.import('Cocoa');
var a = $.NSProcessInfo.processInfo.arguments.js;
var name = a[4].js, px = parseInt(a[5].js), out = a[6].js;
var img = $.NSImage.imageWithSystemSymbolNameAccessibilityDescription($(name),
                                                                     $(name));
if (!img.js) { throw new Error('no such symbol: ' + name); }
var cfg = $.NSImageSymbolConfiguration.configurationWithPointSizeWeightScale(
    px * 0.8, 6, 3);
img = img.imageWithSymbolConfiguration(cfg);
var rep = $.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation);
var png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG,
                                                $({}));
png.writeToFileAtomically($(out), true);
'ok';
"""
WORK = 64          # decide light-or-dark at this size
OUTLINE_WORK = 128  # an outline needs finer ground than a silhouette
STROKE = 2          # measured at tile size: 1 loses detail, 3 clogs it
OUT = 512          # then grow back, square pixels intact


def icns_for(path):
    """The .icns a Finder item shows, without needing PyObjC installed."""
    path = os.path.abspath(os.path.expanduser(path))
    if path.endswith(".app") or os.path.isdir(os.path.join(path, "Contents")):
        info = os.path.join(path, "Contents", "Info.plist")
        res = os.path.join(path, "Contents", "Resources")
        name = None
        try:
            with open(info, "rb") as fh:
                d = plistlib.load(fh)
            name = d.get("CFBundleIconFile") or d.get("CFBundleIconName")
        except Exception:
            pass
        if name:
            cand = os.path.join(res, name)
            for c in (cand, cand + ".icns"):
                if os.path.exists(c):
                    return c
        if os.path.isdir(res):                      # some bundles just have one
            for f in sorted(os.listdir(res)):
                if f.endswith(".icns"):
                    return os.path.join(res, f)
        return GENERIC.format("GenericApplicationIcon")
    if os.path.isdir(path):
        return GENERIC.format("GenericFolderIcon")
    return GENERIC.format("GenericDocumentIcon")


def symbol_names():
    """Every SF Symbol this Mac knows, in Apple's own order. Read from the
    system, so a newer macOS simply offers more."""
    try:
        with open(GLYPHS, "rb") as fh:
            names = plistlib.load(fh)
    except Exception:
        return []
    return [n for n in names if isinstance(n, str)]


def render_symbol(name, px=512):
    """One SF Symbol as black art on transparency — the shape `to_1bit` wants."""
    from PIL import Image
    if not name or any(c in name for c in "\"'\n\\/"):
        raise ValueError("that is not a symbol name")
    # Checked against the system's own list first: a typo is the common case,
    # and AppKit's answer to one is a stack trace nobody can act on.
    known = symbol_names()
    if known and name not in known:
        near = [n for n in known if name in n][:3]
        raise ValueError(f"macOS has no symbol called {name}" +
                         (". Did you mean " + ", ".join(near) + "?" if near else ""))
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "symbol.js")
        png = os.path.join(tmp, "symbol.png")
        with open(js, "w") as fh:
            fh.write(SYMBOL_JS)
        subprocess.run(["osascript", "-l", "JavaScript", js,
                        name, str(px), png],
                       capture_output=True, text=True, timeout=30)
        if not os.path.exists(png):
            raise ValueError(f"macOS could not draw {name}")
        return Image.open(png).convert("RGBA")


def have_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def source_kind(path):
    """An app, a folder or a document is drawn by macOS as a filled coloured
    tile, and thresholding one gives a white blob with a hole in it. A picture
    someone made is their own artwork and is left alone. The two need different
    treatment, and only the source says which is which."""
    p = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(p) and not p.endswith(".icns"):
        try:
            from PIL import Image
            Image.open(p).verify()
            return "image"
        except Exception:
            pass
    return "icon"


def load_image(path):
    """Anything Finder can show: a bundle, a folder, or a plain image file."""
    from PIL import Image
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(path):
        try:
            return Image.open(path).convert("RGBA")
        except Exception:
            pass                                    # not an image — use its icon
    src = icns_for(path)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "icon.png")
        subprocess.run(["sips", "-s", "format", "png", "-Z", str(OUT),
                        src, "--out", png],
                       capture_output=True, timeout=30)
        return Image.open(png).convert("RGBA")


def otsu(hist):
    """The classic between-class variance split. One number, no tuning knob."""
    total = sum(hist)
    if not total:
        return 128
    sum_all = sum(i * h for i, h in enumerate(hist))
    best, cut, w_b, sum_b = -1.0, 128, 0, 0
    for i, h in enumerate(hist):
        w_b += h
        if not w_b:
            continue
        w_f = total - w_b
        if not w_f:
            break
        sum_b += i * h
        between = w_b * w_f * ((sum_b / w_b) - ((sum_all - sum_b) / w_f)) ** 2
        if between > best:
            best, cut = between, i
    return cut


def to_1bit(im, mode="solid", level=None, invert=False):
    """Returns a hard black-on-white image at OUT x OUT.

    solid    the shape as it is — right for art that is already a glyph
    outline  only its edges — right for an app icon, which is a filled tile
             whose silhouette carries no information at all
    dither   error diffusion, for a source that is really a photograph
    """
    from PIL import Image, ImageChops, ImageFilter, ImageOps
    work = OUTLINE_WORK if mode == "outline" else WORK
    # Transparency reads as background, not as black — an icon with a clear
    # corner would otherwise come out as a solid square.
    flat = Image.new("RGBA", im.size, (255, 255, 255, 255))
    flat.alpha_composite(im)
    small = ImageOps.autocontrast(flat.convert("L").resize((work, work),
                                                           Image.LANCZOS))
    if mode == "dither":
        bw = small.convert("1").convert("L")
    else:
        cut = level if level is not None else otsu(small.histogram())
        bw = small.point(lambda v: 255 if v > cut else 0, mode="1").convert("L")
    if invert:
        bw = ImageOps.invert(bw)
    if mode == "outline":
        # What erosion removes is exactly the border — of the tile and of every
        # shape punched out of it, so the glyph inside keeps its own line.
        ink_mask = bw.point(lambda v: 255 if v < 128 else 0)
        edge = ImageChops.subtract(
            ink_mask, ink_mask.filter(ImageFilter.MinFilter(1 + 2 * STROKE)))
        bw = ImageChops.invert(edge)
    return bw.resize((OUT, OUT), Image.NEAREST)


def ink(bw, colour):
    """Black art on white becomes coloured ink on transparency: the panel draws
    the icon on its own background, so the white field has to go."""
    from PIL import Image
    mask = bw.point(lambda v: 255 if v < 128 else 0)
    box = mask.getbbox()
    if box:
        pad = max(2, min(bw.size) // 64)
        box = (max(0, box[0] - pad), max(0, box[1] - pad),
               min(bw.width, box[2] + pad), min(bw.height, box[3] + pad))
        bw, mask = bw.crop(box), mask.crop(box)
    layer = Image.new("RGBA", bw.size, colour + (0,))
    layer.putalpha(mask)
    return layer


def convert(src, out_dir, name, mode="auto", level=None, invert=False,
            symbol=False):
    """Writes <name>.png (white ink, what the panel uses)."""
    if not have_pillow():
        raise ValueError("Pillow is not installed, so icons cannot be converted. "
                         "Run: /usr/bin/python3 -m pip install --user pillow")
    os.makedirs(out_dir, exist_ok=True)
    if symbol:
        im, kind = render_symbol(src), "image"
    else:
        im, kind = load_image(src), source_kind(src)
    if mode == "auto":
        mode = "outline" if kind == "icon" else "solid"
    bw = to_1bit(im, mode=mode, level=level, invert=invert)
    dst = os.path.join(out_dir, name + ".png")
    ink(bw, (255, 255, 255)).save(dst)
    return dst


def _slug(path):
    base = os.path.basename(os.path.abspath(os.path.expanduser(path)))
    base = os.path.splitext(base)[0].lower()
    keep = [c if c.isalnum() else "-" for c in base]
    return "".join(keep).strip("-") or "icon"


if __name__ == "__main__":
    import argparse
    from . import config

    ap = argparse.ArgumentParser(description="Make a 1-bit panel icon.")
    ap.add_argument("source", nargs="?",
                    help="an .app, a folder, or an image")
    ap.add_argument("--symbol", help="an SF Symbol name, e.g. moon.fill")
    ap.add_argument("--list-symbols", metavar="TEXT", nargs="?", const="",
                    help="print the SF Symbols whose name contains TEXT")
    ap.add_argument("--name", help="icon name (default: from the source)")
    ap.add_argument("--out", default=config.USER_ICONS, help="output folder")
    ap.add_argument("--mode", default="auto",
                    choices=("auto", "solid", "outline", "dither"))
    ap.add_argument("--level", type=int, help="override the automatic cut, 0-255")
    ap.add_argument("--invert", action="store_true",
                    help="for icons that are light art on a dark field")
    a = ap.parse_args()
    if a.list_symbols is not None:
        hits = [n for n in symbol_names() if a.list_symbols in n]
        print("\n".join(hits) if hits else "no symbol matches that")
        raise SystemExit(0)
    src = a.symbol or a.source
    if not src:
        ap.error("give a path, or --symbol NAME, or --list-symbols")
    print(convert(src, a.out, a.name or _slug(src),
                  mode=a.mode, level=a.level, invert=a.invert,
                  symbol=bool(a.symbol)))
