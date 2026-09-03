"""The builder: assemble a panel by dragging things onto it.

Drop an app or a folder from Finder and it becomes a tile — the icon is pulled
out of the bundle and reduced to one bit on the spot, so a panel of a dozen apps
takes about a minute and no drawing.

The builder is local-only and deliberately plain: it is a tool, not part of the
product's face. What it produces is the config file, which is the real artefact.
"""

import html
import os
import urllib.parse

from . import config, onebit
from .config import ACTIONS, SKIN

LABELS = {"open": "Open app / file / folder", "shell": "Run a command",
          "page": "Go to page", "focus": "Toggle Do Not Disturb",
          "lock": "Lock the screen", "bluetooth": "Connect a Bluetooth device",
          "screenshot": "Screenshot", "builder": "Open the builder",
          "photos": "Photo frame",
          "playpause": "Play / pause",
          "next": "Next track", "prev": "Previous track",
          "volup": "Volume up", "voldown": "Volume down",
          "back": "Back to the main page"}


def page_tiles(cfg, page):
    tiles = cfg["pages"].get(page) or []
    if not tiles:
        return ('<div class="empty">No tiles yet.<br>'
                f'Open localhost:{config.PORT}/build<br>on the Mac to add some.'
                '</div>')
    out = []
    for i, t in enumerate(cfg["pages"].get(page) or []):
        label = html.escape(t.get("label") or "")
        sub = t.get("sub")
        extra = f'<i class="sub">{html.escape(sub)}</i>' if sub else ""
        name = t.get("icon") or ""
        ico = (f'<img class="ico" src="/icon/{urllib.parse.quote(name)}.png" alt="">'
               if config.icon_path(name) else '<span class="ico"></span>')
        page_attr = ""
        if t.get("action") == "photos":
            page_attr = ' data-page="photos"'
        elif t.get("action") == "page" and t.get("target"):
            page_attr = f' data-page="{html.escape(t["target"])}"'
        elif t.get("action") == "back":
            page_attr = ' data-page="main"'
        out.append(f'<button class="key" data-t="{html.escape(page)}:{i}"'
                   f'{page_attr}>{ico}<span class="wl">{label}{extra}</span>'
                   f'</button>')
    return "".join(out)


def clean(cfg, dropped=None):
    """Whatever the builder posts is rewritten from scratch here. A config is a
    document someone might be handed by a friend, so it is never trusted to be
    shaped correctly — and an unknown verb is dropped rather than stored.

    Anything discarded is named in `dropped`, because "Saved" over a panel that
    quietly lost a tile is the worst answer this could give."""
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    pages = cfg.get("pages")
    if not isinstance(pages, dict) or "main" not in pages:
        raise ValueError("config needs a 'main' page")
    photos = cfg.get("photos") or {}
    out = {"title": str(cfg.get("title") or "DECK")[:24],
           "media": bool(cfg.get("media", True)),
           "photos": {"folder": str(photos.get("folder")
                                    or config.PHOTOS_DEFAULT["folder"])[:512],
                      "seconds": max(5, min(600, int(photos.get("seconds") or 20)))},
           "pages": {}}
    def lost(what):
        if dropped is not None and what not in dropped:
            dropped.append(what)

    for name, tiles in pages.items():
        if not isinstance(tiles, list):
            lost(f"page {name}: not a list of tiles")
            continue
        if len(tiles) > 24:
            lost(f"page {name}: only the first 24 tiles fit")
        clean_tiles = []
        for t in tiles[:24]:
            if not isinstance(t, dict):
                lost("a tile that was not an object")
                continue
            if t.get("action") not in ACTIONS:
                lost(f"{t.get('label') or 'a tile'}: unknown action "
                     f"{t.get('action')!r}")
                continue
            entry = {"label": str(t.get("label") or "")[:24],
                     "icon": str(t.get("icon") or "")[:64],
                     "action": t["action"]}
            if t.get("target"):
                entry["target"] = str(t["target"])[:512]
            # A Bluetooth address reaches a command line, so a malformed one is
            # dropped rather than stored and later run.
            if entry["action"] == "bluetooth" and not config.BT_ADDR.match(
                    entry.get("target", "")):
                lost(f"{entry['label'] or 'a tile'}: not a Bluetooth address")
                continue
            if t.get("sub"):
                entry["sub"] = str(t["sub"])[:32]
            clean_tiles.append(entry)
        out["pages"][str(name)[:24]] = clean_tiles
    return out


def slug(text):
    """A symbol name is dotted — moon.fill — and an icon name is a file name."""
    keep = [c if c.isalnum() else "-" for c in text.lower()]
    return "".join(keep).strip("-")[:48] or "icon"


def tile_from_path(path, page="main", mode="auto"):
    """Finder hands a page a file:// URL; that is enough to build a whole tile."""
    if path.startswith("file://"):
        path = urllib.parse.unquote(urllib.parse.urlparse(path).path)
    path = path.rstrip("/")
    if not path or not os.path.exists(path):
        raise ValueError("no such path")
    name = onebit._slug(path)
    if mode == "auto" and config.bundled_icon(name):
        # The deck already ships an icon drawn for this panel under exactly
        # this name. Converting over it would replace hand-made art with a
        # machine trace, and change every other tile using it as well.
        pass
    else:
        name = config.free_icon_name(
            name + ("-" + mode if mode != "auto" else ""))
        onebit.convert(path, config.USER_ICONS, name, mode=mode)
    label = os.path.splitext(os.path.basename(path))[0].upper()[:14]
    return {"label": label, "icon": name, "action": "open", "target": path}


# ── the page ─────────────────────────────────────────────────────────────────

BUILDER_CSS = f"""
 * {{ margin:0; padding:0; box-sizing:border-box; }}
 body {{ background:{SKIN['desk']}; color:{SKIN['ink']}; padding:16px;
         font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; }}
 h1 {{ font-size:18px; margin-bottom:4px; }}
 p.lede {{ opacity:.65; margin-bottom:16px; max-width:70ch; }}
 .cols {{ display:flex; gap:16px; align-items:flex-start; }}
 .panel {{ flex:1; min-width:0; background:{SKIN['face']};
           border:1px solid #555; border-radius:8px; padding:12px; }}
 .drop {{ border:2px dashed #777; border-radius:8px; padding:22px;
          text-align:center; opacity:.75; margin-bottom:12px; }}
 .drop.over {{ border-color:{SKIN['ink']}; opacity:1;
               background:rgba(255,255,255,.06); }}
 .tile {{ display:flex; gap:8px; align-items:center; padding:6px;
          border:1px solid #555; border-radius:6px; margin-bottom:6px;
          background:{SKIN['desk']}; cursor:grab; }}
 .tile.drag {{ opacity:.4; }}
 .tile img {{ width:28px; height:28px; image-rendering:pixelated; }}
 .tile input, .tile select {{ background:#222; color:#fff; border:1px solid #555;
                              border-radius:4px; padding:3px 5px; font:inherit; }}
 .tile .lab {{ width:110px; }}
 .tile .tgt {{ flex:1; min-width:0; }}
 .tile .sym {{ width:110px; }}
 .x, .dith {{ cursor:pointer; opacity:.6; padding:0 6px; }}
 .dith:hover {{ opacity:1; }}
 .x:hover {{ opacity:1; }}
 #saved.warn {{ color:#FFD479; }}
 button.act {{ background:{SKIN['ink']}; color:{SKIN['desk']}; border:0;
               border-radius:6px; padding:7px 14px; font:inherit;
               font-weight:600; cursor:pointer; }}
 button.ghost {{ background:transparent; color:{SKIN['ink']};
                 border:1px solid #666; border-radius:6px; padding:6px 12px;
                 font:inherit; cursor:pointer; }}
 .row {{ display:flex; gap:8px; align-items:center; margin-top:12px; }}
 .tabs {{ display:flex; gap:6px; margin-bottom:10px; flex-wrap:wrap; }}
 .tab {{ padding:4px 10px; border:1px solid #555; border-radius:999px;
         cursor:pointer; }}
 .tab.on {{ background:{SKIN['ink']}; color:{SKIN['desk']}; }}
 iframe {{ width:960px; height:540px; border:0; background:{SKIN['desk']};
           transform-origin:top left; }}
 /* The panel at half size. The box is sized to what the scaled frame actually
    occupies, or the bottom row is cut off — which is exactly the row a person
    checks a layout by. */
 .preview {{ width:482px; height:272px; padding:0; overflow:hidden;
             flex:none; border-radius:0; }}
 .preview iframe {{ width:960px; height:540px; border:0; display:block;
                    transform:scale(.5); transform-origin:0 0; }}
 .note {{ opacity:.55; margin-top:8px; font-size:12px; }}
"""

BUILDER_JS = r"""
var cfg = null, page = 'main', dirty = false, icons = [];

// Leaving with unsaved edits used to lose them without a word.
window.addEventListener('beforeunload', function (e) {
  if (!dirty) return;
  e.preventDefault();
  e.returnValue = '';
});

function mark() {
  dirty = true;
  var b = document.getElementById('save');
  if (b) b.textContent = 'Save *';
}

function el(tag, attrs, kids) {
  var n = document.createElement(tag);
  Object.keys(attrs || {}).forEach(function (k) {
    if (k === 'class') n.className = attrs[k]; else n.setAttribute(k, attrs[k]);
  });
  (kids || []).forEach(function (c) { n.appendChild(c); });
  return n;
}

function load() {
  var t = '?t=' + encodeURIComponent(TOKEN);
  fetch('/api/icons' + t).then(function (r) { return r.json(); })
    .then(function (d) { icons = d.icons || []; })
    .then(function () { return fetch('/api/config' + t); })
    .then(function (r) { return r.json(); })
    .then(function (c) { cfg = c; draw(); });
}

var undo = null;

function undoRemove() {
  if (!undo) return;
  if (!cfg.pages[undo.page]) cfg.pages[undo.page] = [];
  cfg.pages[undo.page].splice(undo.at, 0, undo.tile);
  page = undo.page;
  undo = null;
  mark();
  draw();
}

function addTile() {
  cfg.pages[page].push({ label: 'NEW', icon: icons[0] || '', action: 'lock' });
  mark();
  draw();
}

function draw() {
  var u = document.getElementById('undo');
  if (u) u.hidden = !undo;
  var tabs = document.getElementById('tabs');
  tabs.innerHTML = '';
  Object.keys(cfg.pages).forEach(function (name) {
    var t = el('div', { class: 'tab' + (name === page ? ' on' : '') });
    t.textContent = name;
    t.onclick = function () { page = name; draw(); };
    tabs.appendChild(t);
  });
  var add = el('div', { class: 'tab' });
  add.textContent = '+ page';
  add.onclick = function () {
    var name = prompt('Page name (lowercase, no spaces)');
    if (!name) return;
    name = name.trim().toLowerCase().replace(/[^a-z0-9-]/g, '');
    if (!name || cfg.pages[name]) return;
    // A new page needs a way off it, or the panel is a dead end.
    cfg.pages[name] = [{ label: 'BACK', icon: 'prev', action: 'back' }];
    page = name;
    mark();
    draw();
  };
  tabs.appendChild(add);

  var del = el('div', { class: 'tab' });
  del.textContent = '\u2715 ' + page;
  del.title = 'Delete this page';
  del.onclick = function () {
    if (page === 'main') { alert('The main page cannot be deleted.'); return; }
    if (!confirm('Delete the page "' + page + '" and its tiles?')) return;
    delete cfg.pages[page];
    page = 'main';
    dirty = true;
    draw();
  };
  tabs.appendChild(del);

  var list = document.getElementById('list');
  list.innerHTML = '';
  (cfg.pages[page] || []).forEach(function (t, i) {
    list.appendChild(tileRow(t, i));
  });
  document.getElementById('title').value = cfg.title || 'DECK';
  document.getElementById('media').checked = !!cfg.media;
  refreshPreview();
}

var symbolsAsked = '';

function suggestSymbols(q) {
  if (q === symbolsAsked) return;
  symbolsAsked = q;
  fetch('/api/symbols?q=' + encodeURIComponent(q) + '&t=' +
        encodeURIComponent(TOKEN))
    .then(function (r) { return r.json(); })
    .then(function (d) {
      var dl = document.getElementById('symbols');
      dl.innerHTML = '';
      (d.symbols || []).forEach(function (nm) {
        var o = document.createElement('option');
        o.value = nm;
        dl.appendChild(o);
      });
    })
    .catch(function () {});
}

function tileRow(t, i) {
  var row = el('div', { class: 'tile', draggable: 'true' });
  var img = el('img');
  img.src = '/icon/' + encodeURIComponent(t.icon || '') + '.png';
  img.onerror = function () { img.style.visibility = 'hidden'; };
  row.appendChild(img);

  var lab = el('input', { class: 'lab', value: t.label || '' });
  lab.oninput = function () { t.label = lab.value; mark(); };
  row.appendChild(lab);

  var sel = el('select');
  ACTIONS.forEach(function (a) {
    var o = el('option', { value: a });
    o.textContent = LABELS[a] || a;
    if (a === t.action) o.selected = true;
    sel.appendChild(o);
  });
  sel.onchange = function () { t.action = sel.value; mark(); };
  row.appendChild(sel);

  var tgt = el('input', { class: 'tgt', placeholder: 'target',
                          value: t.target || '' });
  tgt.oninput = function () { t.target = tgt.value; mark(); };
  row.appendChild(tgt);

  var pick = el('select');
  var none = el('option', { value: '' });
  none.textContent = '(no icon)';
  pick.appendChild(none);
  icons.forEach(function (n) {
    var o = el('option', { value: n });
    o.textContent = n;
    if (n === t.icon) o.selected = true;
    pick.appendChild(o);
  });
  pick.onchange = function () {
    t.icon = pick.value;
    img.src = '/icon/' + encodeURIComponent(t.icon) + '.png';
    img.style.visibility = t.icon ? 'visible' : 'hidden';
    mark();
  };
  row.appendChild(pick);

  // Eight thousand system glyphs beat one app's artwork almost every time, so
  // the name of one is a first-class way to give a tile its icon.
  var sym = el('input', { class: 'sym', placeholder: 'SF Symbol',
                          list: 'symbols', title:
                          'Type part of a name, pick one, press Enter' });
  var symTimer = null;
  sym.oninput = function () {
    clearTimeout(symTimer);
    var v = sym.value;
    symTimer = setTimeout(function () { suggestSymbols(v); }, 180);
  };
  sym.onkeydown = function (e) {
    if (e.key !== 'Enter' || !sym.value) return;
    e.preventDefault();
    sym.disabled = true;
    fetch('/api/symbol', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Deck-Token': TOKEN },
      body: JSON.stringify({ name: sym.value })
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) { alert(d.error || 'no such symbol'); return; }
        t.icon = d.icon;
        if (icons.indexOf(d.icon) < 0) icons.push(d.icon);
        icons.sort();
        sym.value = '';
        mark();
        draw();
      })
      .catch(function (err) { alert('' + err); })
      .then(function () { sym.disabled = false; });
  };
  row.appendChild(sym);

  // A hard threshold keeps line art readable at tile size, which is why it is
  // the default; error diffusion suits an icon that is really a photograph.
  // Which is which is a matter of taste, so the choice belongs here.
  var dith = el('span', { class: 'dith',
                          title: 'Redo this icon with halftone dithering' });
  dith.textContent = '\u25D0';
  dith.onclick = function () {
    if (!t.target) { alert('This tile has no file to take an icon from.'); return; }
    fetch('/api/add', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Deck-Token': TOKEN },
      body: JSON.stringify({ path: t.target, page: page, mode: 'dither' })
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) { alert(d.error || 'could not convert that'); return; }
        t.icon = d.tile.icon;
        if (icons.indexOf(t.icon) < 0) { icons.push(t.icon); icons.sort(); }
        mark();
        draw();
      })
      .catch(function (e) { alert('' + e); });
  };
  row.appendChild(dith);

  var x = el('span', { class: 'x', title: 'remove' });
  x.textContent = '✕';
  x.onclick = function () {
    // Removing a tile throws away an icon conversion and a path someone went
    // and found. One step back costs nothing and saves the evening.
    undo = { page: page, at: i, tile: cfg.pages[page][i] };
    cfg.pages[page].splice(i, 1);
    mark();
    draw();
  };
  row.appendChild(x);

  row.ondragstart = function (e) {
    row.classList.add('drag');
    e.dataTransfer.setData('text/plain', String(i));
  };
  row.ondragend = function () { row.classList.remove('drag'); };
  row.ondragover = function (e) { e.preventDefault(); };
  row.ondrop = function (e) {
    e.preventDefault();
    e.stopPropagation();
    var from = parseInt(e.dataTransfer.getData('text/plain'), 10);
    if (isNaN(from)) return;
    var tiles = cfg.pages[page];
    tiles.splice(i, 0, tiles.splice(from, 1)[0]);
    mark();
    draw();
  };
  return row;
}

function refreshPreview() {
  var f = document.getElementById('pv');
  if (f.contentWindow) f.contentWindow.location.reload();
}

function save(then) {
  fetch('/api/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Deck-Token': TOKEN },
    body: JSON.stringify(cfg)
  }).then(function (r) { return r.json(); })
    .then(function (d) {
      var s = document.getElementById('saved');
      var lost = (d.dropped || []);
      // A panel that came back smaller than it went out has to say so; the
      // alternative is "saved" over work that quietly disappeared.
      s.textContent = !d.ok ? ('error: ' + (d.error || '?'))
        : lost.length ? ('saved, but dropped: ' + lost.join('; '))
        : 'saved';
      s.className = (!d.ok || lost.length) ? 'warn' : '';
      if (d.ok) {
        dirty = false;
        document.getElementById('save').textContent = 'Save';
      }
      setTimeout(function () { s.textContent = ''; s.className = ''; },
                 lost.length ? 9000 : 2000);
      if (then) then();
      refreshPreview();
    });
}

function addPaths(paths) {
  var left = paths.length;
  if (!left) return;
  paths.forEach(function (u) {
    fetch('/api/add', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Deck-Token': TOKEN },
      body: JSON.stringify({ path: u, page: page })
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.ok) cfg.pages[page].push(d.tile);
        else alert('Could not add that: ' + (d.error || 'unknown error'));
        if (--left === 0) save(draw);
      })
      .catch(function (e) {
        alert('Could not add that: ' + e);
        if (--left === 0) save(draw);
      });
  });
}

// Only Safari hands a page the path of a dropped file. Rather than telling
// everyone else to switch browsers, ask macOS to open its own picker.
function choose(kind, btn) {
  var was = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'Picking\u2026';
  fetch('/api/choose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Deck-Token': TOKEN },
    body: JSON.stringify({ kind: kind, page: page })
  }).then(function (r) { return r.json(); })
    .then(function (d) {
      if (d.ok) { cfg.pages[page].push(d.tile); save(draw); }
      else if (d.error !== 'cancelled') alert('Could not add that: ' + d.error);
    })
    .catch(function (e) { alert('Could not add that: ' + e); })
    .then(function () { btn.disabled = false; btn.textContent = was; });
}

var drop = null;
function setupDrop() {
  drop = document.getElementById('drop');
  ['dragenter', 'dragover'].forEach(function (ev) {
    drop.addEventListener(ev, function (e) {
      e.preventDefault();
      drop.classList.add('over');
    });
  });
  ['dragleave', 'drop'].forEach(function (ev) {
    drop.addEventListener(ev, function () { drop.classList.remove('over'); });
  });
  drop.addEventListener('drop', function (e) {
    e.preventDefault();
    // Finder gives a page the file:// URL of what was dragged; the bytes of an
    // .app bundle are never readable here, but the path is all the server needs.
    var uris = (e.dataTransfer.getData('text/uri-list') || '').split('\n')
      .map(function (s) { return s.trim(); })
      .filter(function (s) { return s && s.indexOf('#') !== 0; });
    if (!uris.length) {
      alert('Drag an app or a folder out of Finder.');
      return;
    }
    addPaths(uris);
  });
}

document.getElementById('save').onclick = function () { save(); };
document.getElementById('title').oninput = function (e) {
  cfg.title = e.target.value;
  mark();
};
document.getElementById('media').onchange = function (e) {
  cfg.media = e.target.checked;
  mark();
};
document.getElementById('addtile').onclick = addTile;
document.getElementById('undo').onclick = undoRemove;
document.getElementById('pickapp').onclick = function () { choose('file', this); };
document.getElementById('pickdir').onclick = function () { choose('folder', this); };
setupDrop();
load();
"""


def builder_page(cfg, token=""):
    actions = ",".join(f'"{a}"' for a in ACTIONS)
    labels = ",".join(f'"{a}":"{LABELS.get(a, a)}"' for a in ACTIONS)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Deck builder</title><style>{BUILDER_CSS}</style></head><body>
<h1>Deck builder</h1>
<p class="lede">Add an application or a folder with the buttons below, or drag
one out of Finder if you are in Safari &mdash; other browsers hide the path from
the page, so they need the buttons. Either way the icon is pulled from the bundle
and reduced to one bit on the spot. Better still, type part of an SF Symbol
name into a tile's <em>SF Symbol</em> box and press Enter: macOS ships eight
thousand monochrome glyphs, and they were already drawn for a screen like this
one. Reorder tiles by dragging them. Everything you see is stored in one file —
<code>{html.escape(config.CONFIG_PATH)}</code> — which you can copy to another
Mac and have the same panel.</p>
<div class="cols">
  <div class="panel">
    <div class="tabs" id="tabs"></div>
    <div class="drop" id="drop">Drop apps or folders here</div>
    <div class="row">
      <button class="ghost" id="pickapp">Choose app or file…</button>
      <button class="ghost" id="pickdir">Choose folder…</button>
    </div>
    <div id="list"></div>
    <datalist id="symbols"></datalist>
    <div class="row">
      <label>Title <input id="title" size="10"></label>
      <label><input type="checkbox" id="media"> media card</label>
      <button class="ghost" id="addtile">+ Tile</button>
      <button class="ghost" id="undo" hidden>Undo remove</button>
      <button class="act" id="save">Save</button>
      <span id="saved"></span>
    </div>
    <p class="note">Everything here runs on this Mac only: the server listens on
    loopback, and a tile acts on the machine you are sitting at.</p>
  </div>
  <div class="panel preview">
    <iframe id="pv" src="/"></iframe>
  </div>
</div>
<script>var ACTIONS=[{actions}];var LABELS={{{labels}}};var TOKEN={token!r};{BUILDER_JS}</script>
</body></html>"""
