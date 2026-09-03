# Deck

A control panel for a small second screen on a Mac. It looks like System 6, it
is made of tiles you assemble yourself, and it runs entirely on the machine it
controls — one Python process, no account, no cloud, nothing listening for
instructions from outside.

![The panel](docs/screenshots/panel.png)

It is built for the Wokyis M5's screen and reads the same at whatever logical
resolution macOS picks for it — 960×540, 1280×720 or 1920×1080 — because every
size on the page follows the window. It is driven by the Mac's own mouse and
keyboard, which is why everything on it is a target big enough to hit without
aiming: no sliders, no drop-downs, no small hit areas.

---

## Install

```sh
./install.sh
```

That builds `~/Applications/Deck.app`, starts it, and registers a login agent so
it comes back after a reboot. Nothing needs an administrator — the app, the
agent and your panel all live in your own home folder. `./uninstall.sh` removes
all of it; add `--all` to delete the panel you built as well.

Requirements: macOS 12 or newer and the Python that ships with it (on a Mac
that has never had developer tools, the first run asks to install them — accept).
The panel and the media card work as they are; converting icons needs **Pillow**:

```sh
/usr/bin/python3 -m pip install --user pillow
```

Use that exact interpreter — the app runs `/usr/bin/python3`, and a Homebrew
`python3` installs into a different place where the app will not find it.
Without Pillow everything still starts; the builder simply says it cannot
convert an icon. The media card
works out of the box — the small tool it relies on, `nowplaying-cli`, ships
inside the package. One optional tool unlocks one optional feature:

| tool | what it adds | install |
| --- | --- | --- |
| `blueutil` | the *Connect a Bluetooth device* action | `brew install blueutil` |

Without it the panel simply does not offer that tile.

### Putting it on the small screen

Open `http://localhost:8730/` in a browser on the second screen and add it to
the Dock (Safari 17 on macOS 14 or newer: **File → Add to Dock**), then drag that
window onto the small screen and full-screen it. On older systems just leave a
window open there.

The server listens on **loopback only** — the screen it draws on is attached to
this same Mac, so nothing needs to leave it.

---

## Build your panel

![The builder](docs/screenshots/builder.png)

Open `http://localhost:8730/build` on the Mac.

**You start with a panel, not a blank screen.** On first run the deck offers a
suggested layout built from what is actually on your Mac — Finder, Terminal,
Music, your Downloads folder, the photo frame, screenshot, Do Not Disturb, lock
and the builder — and anything that is not installed is left out, so no tile is
dead. Change it, or throw it away and build your own.

**Drag an application or a folder out of Finder and drop it on the builder.**
Its icon is pulled out of the bundle and reduced to one bit on the spot, and it
becomes a tile. Drag tiles to reorder them, rename them in place, change what
they do, remove them with the ✕. Add pages with **+ page** and give a tile the
*Go to page* action to reach them.

Everything you assemble is one file:

```
~/Library/Application Support/WokyisDeck/config.json
```

Copy that file and the `icons` folder beside it to another Mac and you have the
same panel there. That is the whole persistence story — there is no database and
no hidden state.

### What a tile can do

| action | needs | notes |
| --- | --- | --- |
| Photo frame | Pillow, a folder of photos | fills the panel with one photograph, dithered to 1-bit |
| Open app / file / folder | a path | anything `open` accepts, including a URL |
| Run a command | a shell line | never written by the builder itself |
| Go to page | a page name | how multi-page panels are navigated |
| Back to the main page | — | |
| Screenshot | Accessibility | sends the system shortcut, so the capture stays the OS's own |
| Lock the screen | — | blanks the display; locks if your Mac locks immediately |
| Toggle Do Not Disturb | two Shortcuts | see below |
| Connect a Bluetooth device | an address, `blueutil` | e.g. earbuds: `2c-76-00-e4-84-4f` |
| Play / pause, next, previous | — | any player, browsers included; on a lone video ⏪ ⏩ skip 10 s — see below |
| Volume up / down | — | real system volume, in steps of six — see below |

**Back and forward** mean two things depending on what is playing. In a music
app or a playlist they are the previous and next track. On a lone video — most
of YouTube — there is no next track, so the same buttons skip ten seconds back
or forward, which is what those glyphs mean on a video. The panel tries the
track command first and only falls back to the skip when nothing moved.

**The photo frame** turns the panel into what the screen was probably bought
for. It reads `~/Pictures` by default, shows one photograph at a time dithered to
one bit, and moves on every 20 seconds or whenever you click it; the arrow in the
corner goes back. Nothing is copied or altered — the folder is read and the
result is held in memory. Change the folder or the interval in `config.json`:

```json
"photos": { "folder": "~/Pictures/Frame", "seconds": 60 }
```

**Volume** moves the real system volume, and the panel always shows what the
system reports rather than what it last asked for. Note that some Bluetooth
headphones take their volume from the device instead of the Mac: with AirPods
Pro connected, `set volume` is accepted and quietly does nothing, and the panel
will honestly keep showing the unchanged number. Built-in speakers and wired
output behave normally.

A tile whose state the machine actually knows — Do Not Disturb, a Bluetooth
device — stays pressed in while that state holds.

**Do Not Disturb** has no public API on macOS and no command-line switch. Make
two Shortcuts once, named exactly `Focus On` and `Focus Off`: *new shortcut →
Set Focus → Do Not Disturb → On* (and *Off*). The tile runs whichever one is the
opposite of what it reads. It reads the state from Control Center's own
preference, which reveals its Focus menu-bar item exactly while a Focus is
active.

---

## The icon converter

The same converter the builder uses is also a command-line tool:

```sh
python3 -m deck.onebit /Applications/Safari.app --name safari
python3 -m deck.onebit ~/Pictures/logo.png --name logo --mode dither
python3 -m deck.onebit ~/Documents --name docs --invert
```

It writes into `~/Library/Application Support/WokyisDeck/icons/`, which takes
precedence over what ships in `assets/icons` — so replacing any built-in icon is
a matter of writing a file with the same name.

It works on `.app` bundles, folders, and ordinary image files. Given a bundle it
finds the `.icns` the Finder would show; given a folder or an unknown file it
falls back to the system's generic icon.

**Why it looks the way it does.** App icons are glossy, rounded and full of
gradients; the panel is white ink on grey and nothing else. Thresholding a
colourful icon directly gives mush, so the picture is shrunk to 64 px *first* —
which averages the gradients away — then contrast-stretched, then split with
Otsu's method so no threshold has to be tuned by hand, and finally grown back
with nearest-neighbour so the pixels stay square. Transparency is treated as
background, or an icon with a clear corner would come out a solid block.

`--mode dither` uses Floyd–Steinberg instead of a hard split, which suits
photographs. `--invert` is for artwork that is light on a dark field.

---

## What is in here

```
deck/config.py      the panel is data: where it lives, what a tile is
deck/server.py      serves the panel, performs the verbs
deck/builder.py     the builder page, and the only writer of the config
deck/onebit.py      the icon converter, shared by the builder and the CLI
deck/media.py       what is playing, and the cover art
deck/photos.py      the photo frame
deck/templates.py   the panel's markup, styles and script
assets/             the shipped icons and the font
build.sh            builds Deck.app
install.sh          installs it and the login agent
docs/DESIGN.md      the visual language, and the constraints behind it
```

### How it is put together

The page never sends a command — only the name of a tile, like `main:3`. The
server looks that up in the config and performs the verb written there, so a
page cannot ask for anything its owner did not put on the panel.

Two gates guard everything that acts. The server listens on **loopback only** —
the screen it draws on is attached to this same Mac — and every acting request
must carry a secret minted at start-up and handed only to the pages this server
serves. Being on 127.0.0.1 proves nothing by itself: every browser on the Mac is
127.0.0.1 too, so without the secret any page you happened to visit could post a
new panel and press its tiles.

**A config file is still code you are trusting.** A `shell` tile runs what it
says, and an `open` tile accepts anything `open` does, including URL schemes.
Read a config before you use someone else's.

The server runs a thread per connection. This matters more than it sounds: with
a single-threaded server, one browser holding an idle keep-alive socket blocks
every other request behind it, and the panel goes dead while the process still
looks perfectly healthy.

The page polls for state every two seconds and reloads itself when the config
changes, so editing in the builder updates the small screen without touching it.
Anything slow — deciding between "next track" and "skip ten seconds" costs about
three seconds of asking the player — runs on its own thread, so a press is
acknowledged at once.

---

## Credits

The typeface is **ChiKareGo2** by Giles Booth, a recreation of Chicago, used
under CC-BY. It carries no Cyrillic and no extended Latin; text outside its
range falls back to a system font rather than being transliterated, which keeps
names honest even when the two faces do not match.

The shipped icons were drawn for this project. Icons you make from your own
applications belong to whoever drew the originals — they are derived artwork,
fine on your own panel, worth redrawing before shipping a product with them.
