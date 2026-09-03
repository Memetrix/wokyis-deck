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

Run it directly to convert one icon:

    python3 -m deck.onebit /Applications/Safari.app --name safari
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
WORK = 64          # decide light-or-dark at this size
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


def have_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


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


def to_1bit(im, mode="auto", level=None, invert=False):
    """Returns a hard black-on-white image at OUT x OUT."""
    from PIL import Image, ImageOps
    # Transparency reads as background, not as black — an icon with a clear
    # corner would otherwise come out as a solid square.
    flat = Image.new("RGBA", im.size, (255, 255, 255, 255))
    flat.alpha_composite(im)
    small = ImageOps.autocontrast(flat.convert("L").resize((WORK, WORK),
                                                           Image.LANCZOS))
    if mode == "dither":
        bw = small.convert("1")
    else:
        cut = level if level is not None else otsu(small.histogram())
        bw = small.point(lambda v: 255 if v > cut else 0, mode="1")
    if invert:
        bw = ImageOps.invert(bw.convert("L")).convert("1")
    return bw.convert("L").resize((OUT, OUT), Image.NEAREST)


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


def convert(src, out_dir, name, mode="auto", level=None, invert=False):
    """Writes <name>.png (white ink, what the panel uses)."""
    if not have_pillow():
        raise ValueError("Pillow is not installed, so icons cannot be converted. "
                         "Run: /usr/bin/python3 -m pip install --user pillow")
    os.makedirs(out_dir, exist_ok=True)
    bw = to_1bit(load_image(src), mode=mode, level=level, invert=invert)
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
    ap.add_argument("source", help="an .app, a folder, or an image")
    ap.add_argument("--name", help="icon name (default: from the source)")
    ap.add_argument("--out", default=config.USER_ICONS, help="output folder")
    ap.add_argument("--mode", choices=("auto", "dither"), default="auto")
    ap.add_argument("--level", type=int, help="override the automatic cut, 0-255")
    ap.add_argument("--invert", action="store_true",
                    help="for icons that are light art on a dark field")
    a = ap.parse_args()
    print(convert(a.source, a.out, a.name or _slug(a.source),
                  mode=a.mode, level=a.level, invert=a.invert))
