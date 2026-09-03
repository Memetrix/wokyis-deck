# The look, and why it holds together

The panel is one idea carried through without exception: **a small screen across
a desk is read at a glance and clicked without aiming.** The screen is not a
touchscreen — it is pointed at with the Mac's own cursor, from a distance, often
while looking at something else. Everything below follows from that, and the
places where the rules were broken are marked, because those are the ones worth
arguing about later.

## Palette

```
ink     #FFFFFF   everything drawn
face    #393737   window and tile faces
desk    #2C2A2A   the desktop behind the window
shadow  #1E1C1C   hard offset shadows, never blurred
```

Four values, no gradients, no translucency, no blur. A tile is a face, a 2 px
white border, and a 3 px shadow offset down-right with no softness at all. When
a tile is pressed it **inverts** and moves into its own shadow — that is exactly
what System 6 did, and it is why the panel feels physical without any animation.

Colour is not part of the language. If you add any, use it as a filled area
behind white text, never as coloured text: at this size and viewing distance
coloured glyphs lose against a white one every time.

## Type

**ChiKareGo2**, a pixel face, at whole-pixel sizes with
`-webkit-font-smoothing: none`. Antialiasing it turns it to mush; it must land
on the pixel grid.

Sizes in use, at the default 16 px root: 24 px tile labels, 20 px track title,
20 px times, 16 px artist and subtitles. Below 15 px the face stops being legible across a desk, which
is the only reason those numbers are what they are.

The face has no Cyrillic and no extended Latin. Text outside its range falls
back to a system font. Mixing two faces in one line is ugly, and it is still the
right answer: the alternative is transliterating somebody's name into an
alphabet they did not choose.

## Icons

1-bit, white ink on transparency, drawn or converted at 512 px and displayed
with `image-rendering: pixelated` and `object-fit: contain` — the art is cropped
to its own bounding box, so forcing it into a square box would stretch it. Never smoothed — a smooth icon beside this
typeface reads as a mistake.

Icons are **line art**: a stroke of one or two pixels, with the shape left open
rather than filled. That is what survives being shrunk to 46 px on a panel seen
from two feet away, and it is the one style that keeps a converted icon in the
same family as a drawn one.

It also decides how conversion works, because the three kinds of source are not
alike:

- **An app icon is a filled coloured tile.** Its silhouette says nothing — every
  app is the same rounded square — so thresholding one gives a white blob. These
  are traced to their outline: threshold at 128 px, subtract an eroded copy, keep
  what is left. The border of the tile and the border of the glyph punched out of
  it both survive, which is exactly the drawing a person would have made.
- **An SF Symbol** is already a monochrome glyph designed for a screen. It is
  kept as it is. macOS ships eight thousand of them and they are the best source
  of icons on the machine — better than the app's own artwork, most of the time.
- **A picture someone made** is their artwork and is left solid too.

Dithering is deliberately *not* used here. Error diffusion is right for the photo
frame and the album covers, where the grey is the content; on an icon drawn at
86 px it turns a shape into speckle. The choice is offered per icon in the
builder, and the default is a hard split.

## Layout

Everything is measured in `rem`, and the root size follows the window: the
smaller of *width ÷ 1280* and *height ÷ 720*, snapped to a multiple of four
pixels. The snapping is not fussiness — every measurement on the page is a
quarter-rem multiple, so a root of 12, 16 or 24 lands each of them on a whole
pixel, and the pixel typeface stays crisp instead of dissolving at 13.5 px. The
same panel at 960×540, 1280×720 and 1920×1080 is the same picture at three
scales, which is what a small screen with a user-chosen display mode needs.


- Half a rem between tiles and around the grid — 8 px at the default root. One
  rhythm everywhere.
- Tiles fill their row, and the column count follows the tile count (1, 2, 3 or
  4), so a panel of one tile and a panel of nine both look deliberate instead of
  leaving holes in a fixed three-column grid.
- The window keeps its 26 px title bar with the striped pattern and the empty
  close box. It costs a little height and it is what makes the thing read as a
  Macintosh rather than as a web page.

## The media card

The one place with more than tiles, and the rules bend for it:

- **The cover takes whatever height is left** and the picture is *contained*
  inside it. Video thumbnails are 16:9 and album art is square; cropping to
  either shape throws away half of the other. Empty strips at the sides are the
  honest cost.
- **Position and volume are cells, not bars.** A filled square is countable at a
  glance; a smooth bar has to be estimated.
- **The cover is a button** — play and pause. It is where a hand goes first when
  a video is on screen, and it inverts when pressed like everything else.
- **Transport arrows are drawn shapes, not pixel icons.** This is the one place
  the icon rule is broken on purpose: at 26 px a drawn triangle is exact on
  every machine, while a pixel glyph would be guesswork.
- A title too long to fit scrolls; one that fits stays still, because moving
  text is harder to read and there is no reason to pay that cost twice.
- A long artist name is trimmed with **two dots**, not an ellipsis — the face may
  not carry `…` and would draw an empty box.

## What was tried and dropped

- **Ordered (Bayer) and threshold dithering** for cover art, alongside
  Floyd–Steinberg, switchable from the card. Floyd won every comparison and the
  buttons cost more room than the choice was worth.
- **A narrow escape route** in an earlier layout: making a gap smaller to stop
  the cursor slipping through it also made it nearly impossible to get back out.
  Where something can be fallen into, make the way out *wider*, not narrower.
- **Coloured status text.** Three attempts, unreadable each time. Colour became a
  filled area behind white text instead.
