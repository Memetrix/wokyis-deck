"""The panel and the builder, as markup.

CSS is built with f-strings so the palette can flow in; the scripts are plain
strings so that nothing has to be brace-escaped. Keeping them apart is the only
reason this file stays readable.
"""

from .config import SKIN

CELLS = "".join("<i></i>" for _ in range(14))
BARS = "".join(f'<i style="height:{30 + i * 6}%"></i>' for i in range(10))

CSS = f"""
 @font-face {{ font-family:"ChiKareGo2"; src:url("/font.ttf") format("truetype");
               font-display:block; }}
 * {{ margin:0; padding:0; box-sizing:border-box; }}
 body {{ height:100vh; overflow:hidden; padding:8px; color:{SKIN['ink']};
         background:repeating-conic-gradient({SKIN['desk']} 0 25%,
                    {SKIN['face']} 0 50%) 0 0/3px 3px;
         font-family:"ChiKareGo2",Geneva,Monaco,sans-serif;
         -webkit-font-smoothing:none; font-synthesis:none;
         -webkit-user-select:none; user-select:none; }}
 .win {{ height:100%; background:{SKIN['face']}; border:2px solid {SKIN['ink']};
         box-shadow:4px 4px 0 {SKIN['shadow']}; display:flex;
         flex-direction:column; }}
 .bar {{ height:26px; flex:none; border-bottom:2px solid {SKIN['ink']};
         display:flex; align-items:center; gap:7px; padding:0 6px;
         background:repeating-linear-gradient({SKIN['ink']} 0 1px,
                    {SKIN['face']} 1px 4px); }}
 .box {{ width:15px; height:15px; border:2px solid {SKIN['ink']};
         background:{SKIN['face']}; flex:none; }}
 .name {{ background:{SKIN['face']}; padding:0 9px; font-size:16px; }}
 .body {{ flex:1; display:flex; gap:7px; padding:8px; min-height:0; }}
 .grid {{ flex:1; display:none; grid-template-columns:repeat(3,1fr);
          grid-auto-rows:1fr; gap:7px; min-width:0; }}
 .grid.on {{ display:grid; }}
 .key {{ background:{SKIN['face']}; border:2px solid {SKIN['ink']};
         border-radius:6px; box-shadow:3px 3px 0 {SKIN['shadow']};
         color:{SKIN['ink']}; display:flex; align-items:center;
         justify-content:center; gap:10px; cursor:pointer; font:inherit;
         font-size:24px; padding:6px; overflow:hidden; }}
 /* Pressed inverts, the way System 6 did — and the ink flips with it. */
 .key:active, .key.hit {{ background:{SKIN['ink']}; color:{SKIN['desk']};
                          box-shadow:0 0 0; transform:translate(3px,3px); }}
 .key.hit .ico {{ filter:invert(1); }}
 /* A tile mirroring a state stays pressed in while that state holds. */
 .key.on {{ background:{SKIN['ink']}; color:{SKIN['desk']}; }}
 .key.on .ico {{ filter:invert(1); }}
 /* Nearest neighbour: these are pixel art and must not be smoothed. */
 .ico {{ width:46px; height:46px; flex:none; image-rendering:pixelated;
         display:block; }}
 .wl {{ text-align:left; line-height:1.05; min-width:0; }}
 .sub {{ display:block; font-size:15px; opacity:.75; font-style:normal; }}

 /* The media card, when there is something to play. */
 /* Sized for 1280x720 — the M5's own panel — and still right at 960x540. */
 .col {{ width:30vw; min-width:344px; max-width:420px; flex:none;
         display:flex; flex-direction:column; gap:7px; }}
 .card {{ flex:1; min-height:0; background:{SKIN['face']};
          border:2px solid {SKIN['ink']}; border-radius:6px;
          box-shadow:3px 3px 0 {SKIN['shadow']}; padding:8px; display:flex;
          flex-direction:column; gap:6px; overflow:hidden; }}
 /* The cover takes whatever is left and the picture is contained inside it, so
    a 16:9 thumbnail is never cropped and square art is never stretched. */
 .cover {{ width:100%; flex:1; min-height:0; border:2px solid {SKIN['ink']};
           background:{SKIN['desk']} center/contain no-repeat;
           image-rendering:pixelated; cursor:pointer; }}
 .cover.hit {{ filter:invert(1); }}
 .mq {{ flex:none; overflow:hidden; white-space:nowrap; }}
 .mq span {{ display:inline-block; font-size:20px; }}
 @keyframes marquee {{ from {{ transform:translateX(0); }}
                       to {{ transform:translateX(-50%); }} }}
 .mq span.roll {{ animation:marquee 15s linear infinite; }}
 .cinfo {{ flex:none; display:flex; align-items:center; gap:8px; min-width:0; }}
 .artist {{ flex:1; min-width:0; font-size:16px; opacity:.75;
            overflow:hidden; white-space:nowrap; }}
 .times {{ flex:none; font-size:18px; }}
 /* Cells rather than bars: a filled square is countable across a desk. */
 .cells {{ flex:none; display:flex; gap:3px; }}
 .cells i {{ flex:1; height:18px; border:2px solid {SKIN['ink']}; }}
 .cells i.on, .vol i.on {{ background:{SKIN['ink']}; }}
 .trans {{ flex:none; height:56px; display:flex; gap:7px; }}
 .trans .key {{ flex:1; }}
 .trans .key.play {{ flex:1.6; }}
 .volrow {{ flex:none; height:48px; display:flex; gap:7px; }}
 .vol {{ flex:1; border:2px solid {SKIN['ink']}; border-radius:6px;
         box-shadow:3px 3px 0 {SKIN['shadow']}; display:flex;
         align-items:flex-end; gap:3px; padding:5px; }}
 .vol i {{ flex:1; border:2px solid {SKIN['ink']}; }}
 .mini {{ width:48px; flex:none; background:{SKIN['face']};
          border:2px solid {SKIN['ink']}; border-radius:6px;
          box-shadow:3px 3px 0 {SKIN['shadow']}; color:{SKIN['ink']};
          font:inherit; font-size:24px; cursor:pointer; }}
 .mini:active, .mini.hit {{ background:{SKIN['ink']}; color:{SKIN['desk']};
                            box-shadow:0 0 0; transform:translate(3px,3px); }}
 /* Transport arrows are drawn, not pixel art: at this size a glyph would be
    guesswork, and a triangle is the same shape on every machine. */
 .tri {{ display:block; }}
 .tri.play {{ width:0; height:0; border-left:22px solid {SKIN['ink']};
              border-top:14px solid transparent;
              border-bottom:14px solid transparent; }}
 .tri.back, .tri.fwd {{ width:26px; height:26px;
   background:{SKIN['ink']};
   clip-path:polygon(0 50%, 45% 0, 45% 40%, 100% 0, 100% 100%, 45% 60%, 45% 100%); }}
 .tri.fwd {{ transform:scaleX(-1); }}
 .key:active .tri, .key.hit .tri {{ filter:invert(1); }}
"""

SCRIPT = r"""
var lastCover = -1, lastTitle = null, lastArtist = null, rev = null;

function show(page) {
  document.querySelectorAll('.grid').forEach(function (g) {
    g.classList.toggle('on', g.id === 'p-' + page);
  });
  var t = document.getElementById('title');
  if (t) t.textContent = page === 'main' ? DECK_TITLE : page.toUpperCase();
}

function mmss(t) {
  t = Math.max(0, Math.round(t || 0));
  var h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60;
  var p = function (v) { return (v < 10 ? '0' : '') + v; };
  return h ? h + ':' + p(m) + ':' + p(s) : m + ':' + p(s);
}

function fit(el, text) {
  el.textContent = text;
  if (el.scrollWidth <= el.clientWidth) return;
  var cut = text;
  while (cut.length > 1 && el.scrollWidth > el.clientWidth) {
    cut = cut.slice(0, -1);
    el.textContent = cut + '..';
  }
}

function paint(st) {
  var set = function (id, v) {
    var el = document.getElementById(id);
    if (el) el.textContent = v;
  };
  if (st.media) {
    var m = st.media;
    if (m.title !== lastTitle) {
      lastTitle = m.title;
      var mq = document.getElementById('mqt');
      if (mq) {
        mq.textContent = m.title || '—';
        mq.classList.remove('roll');
        if (mq.parentNode.clientWidth &&
            mq.scrollWidth > mq.parentNode.clientWidth) {
          var pad = '    ';
          mq.textContent = m.title + pad + m.title + pad;
          mq.classList.add('roll');
        }
      }
    }
    if (m.artist !== lastArtist) {
      lastArtist = m.artist;
      var a = document.getElementById('artist');
      if (a) fit(a, m.artist || '');
    }
    set('pos', mmss(m.elapsed));
    set('dur', mmss(m.duration));
    var frac = m.duration ? m.elapsed / m.duration : 0;
    var cells = document.querySelectorAll('#prog i');
    cells.forEach(function (c, i) {
      c.classList.toggle('on', i < frac * cells.length);
    });
    var bars = document.querySelectorAll('#vol i');
    bars.forEach(function (b, i) {
      b.classList.toggle('on', i < (m.vol || 0) / 100 * bars.length);
    });
    var cover = document.getElementById('cover');
    if (cover && m.cover !== lastCover) {
      lastCover = m.cover;
      cover.style.backgroundImage = m.cover
        ? 'url(/cover.png?r=' + m.cover + ')' : 'none';
    }
  }
  Object.keys(st.on || {}).forEach(function (key) {
    var k = document.querySelector('.key[data-t="' + key + '"]');
    if (k) k.classList.toggle('on', !!st.on[key]);
  });
}

function sync() {
  fetch('/state', { cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (st) {
      if (!st) return;
      if (rev === null) rev = st.rev;
      else if (st.rev !== rev) { location.reload(); }
      paint(st);
    })
    .catch(function () {});
}

function press(el, url, after) {
  el.classList.add('hit');
  setTimeout(function () { el.classList.remove('hit'); }, 220);
  fetch(url).then(function () { setTimeout(sync, after || 400); })
            .catch(function () {});
}

function bind() {
  document.querySelectorAll('.key[data-t]').forEach(function (k) {
    if (k.dataset.bound) return;
    k.dataset.bound = '1';
    k.addEventListener('click', function () {
      var page = k.dataset.page;
      if (page) { show(page); return; }
      press(k, '/act?tile=' + encodeURIComponent(k.dataset.t), 900);
    });
  });
  document.querySelectorAll('[data-x]').forEach(function (b) {
    if (b.dataset.bound) return;
    b.dataset.bound = '1';
    b.addEventListener('click', function () {
      press(b, '/act?do=' + b.dataset.x, b.dataset.x === 'playpause' ? 900 : 250);
    });
  });
  var cover = document.getElementById('cover');
  if (cover && !cover.dataset.bound) {
    cover.dataset.bound = '1';
    cover.addEventListener('click', function () {
      press(cover, '/act?do=playpause', 900);
    });
  }
}

bind();
sync();
setInterval(sync, 2000);
"""


def deck_page(title, pages_html, card_html, page_names):
    nav = ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="{SKIN['desk']}">
<title>{title}</title><style>{CSS}</style></head><body>
 <div class="win">
   <div class="bar"><div class="box"></div>
     <div class="name" id="title">{title}</div></div>
   <div class="body">{card_html}{pages_html}</div>
 </div>
<script>var DECK_TITLE = {title!r};{SCRIPT}</script>
</body></html>"""


def media_card():
    return f"""
   <div class="col">
     <div class="card">
       <div class="cover" id="cover" title="play / pause"></div>
       <div class="mq"><span id="mqt">—</span></div>
       <div class="cinfo">
         <div class="artist" id="artist"></div>
         <div class="times"><span id="pos">0:00</span>/<span id="dur">0:00</span></div>
       </div>
       <div class="cells" id="prog">{CELLS}</div>
       <div class="trans">
         <button class="key" data-x="prev"><span class="tri back"></span></button>
         <button class="key play" data-x="playpause"><span class="tri play"></span></button>
         <button class="key" data-x="next"><span class="tri fwd"></span></button>
       </div>
     </div>
     <div class="volrow">
       <button class="mini" data-x="voldown">-</button>
       <div class="vol" id="vol">{BARS}</div>
       <button class="mini" data-x="volup">+</button>
     </div>
   </div>"""
