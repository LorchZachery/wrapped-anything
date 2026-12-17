#!/usr/bin/env python3
"""Rendering for wrapped-anything: story cards as SVG (1080x1920), one self-contained HTML page (which can also
record an animated story video in the browser), markdown, optional PNGs through a local Chrome/Chromium/Edge,
and optional MP4/GIF story videos through ffmpeg if it is installed.

Library used by wrapped.py; no command line of its own.
"""
import html
import os
import re
import shutil
import subprocess
import tempfile

W, H = 1080, 1920
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
FOOTER = "made with wrapped-anything · lorchlabs.com"
CREDIT = True  # wrapped.py --no-credit turns the small credit line off


def esc(s):
    return html.escape(str(s), quote=True)


def _text_w(s, size):
    """Rough width of bold sans text; wide glyphs (CJK, emoji) count double."""
    w = 0.0
    for ch in str(s):
        o = ord(ch)
        if o > 0x2E80:
            w += 1.0
        elif ch in "il.,:;|!'1 ":
            w += 0.32
        elif ch in "mwMW@%":
            w += 0.85
        elif ch.isupper() or ch.isdigit():
            w += 0.64
        else:
            w += 0.55
    return w * size * 1.1


def wrap(s, size, width, max_lines=3):
    words = str(s).split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if _text_w(t, size) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    out = []
    for ln in lines:  # hard-cut very long single words
        while _text_w(ln, size) > width and len(ln) > 4:
            k = max(4, int(len(ln) * width / _text_w(ln, size)) - 1)
            out.append(ln[:k])
            ln = ln[k:]
        out.append(ln)
    if len(out) > max_lines:
        out = out[:max_lines]
        last = out[-1]
        while last and _text_w(last + "…", size) > width:
            last = last[:-1]
        out[-1] = last.rstrip() + "…"
    return out


def fit(s, max_size, width, min_size=56, max_lines=1):
    size = max_size
    while size > min_size and _text_w(s, size) > width * max_lines:
        size -= 4
    return size


def _lines(lines, x, y, size, fill, weight=800, anchor="start", gap=1.15, opacity=1):
    out = []
    for i, ln in enumerate(lines):
        out.append(f'<text x="{x}" y="{y + i * size * gap:.0f}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
                   f'fill-opacity="{opacity}" text-anchor="{anchor}">{esc(ln)}</text>')
    return "\n".join(out)


def _frame(app, period, colors, body, idx, total):
    step = idx
    acc, bg = colors
    light = _is_light(bg)
    fg = "#111111" if light else "#ffffff"
    # Gradient ids must be unique across every card on one HTML page (several apps share a page).
    idx = re.sub(r"[^a-z0-9]+", "", app.lower()) + "-" + re.sub(r"[^a-z0-9]+", "", period.lower()) + f"-{idx}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{esc(FONT)}">
<defs><radialGradient id="g{idx}" cx="85%" cy="8%" r="75%"><stop offset="0" stop-color="{acc}" stop-opacity="0.55"/><stop offset="1" stop-color="{acc}" stop-opacity="0"/></radialGradient>
<radialGradient id="h{idx}" cx="5%" cy="100%" r="60%"><stop offset="0" stop-color="{acc}" stop-opacity="0.30"/><stop offset="1" stop-color="{acc}" stop-opacity="0"/></radialGradient></defs>
<rect width="{W}" height="{H}" fill="{bg}"/><rect width="{W}" height="{H}" fill="url(#g{idx})"/><rect width="{W}" height="{H}" fill="url(#h{idx})"/>
<text x="60" y="110" font-size="40" font-weight="800" fill="{fg}" letter-spacing="2">{esc(app.upper())}</text>
<text x="{W - 60}" y="110" font-size="36" font-weight="600" fill="{fg}" fill-opacity="0.7" text-anchor="end">{esc(period)}</text>
<rect x="60" y="140" width="{W - 120}" height="8" rx="4" fill="{fg}" fill-opacity="0.15"/>
<rect x="60" y="140" width="{(W - 120) * step / max(1, total):.0f}" height="8" rx="4" fill="{acc}"/>
{body.replace("FG", fg)}
<text x="{W / 2:.0f}" y="{H - 60}" font-size="28" font-weight="600" fill="{fg}" fill-opacity="0.45" text-anchor="middle">{FOOTER if CREDIT else ""}</text>
</svg>'''


def _is_light(hexcolor):
    h = hexcolor.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 160


def _acc_text(colors):
    """Accent color to use for text on this background (falls back to the foreground if contrast is poor)."""
    acc, bg = colors
    return acc if abs(_lum(acc) - _lum(bg)) > 0.25 else "FG"


def _lum(hexcolor):
    h = hexcolor.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def svg_cover(app, period, colors, headline, sub, total):
    acc = _acc_text(colors)
    size = fit(headline, 150, W - 120, 80, 3)
    lines = wrap(headline, size, W - 120, 4)
    body = _lines(["Your"], 60, 560, 90, "FG", 700, opacity=0.8)
    body += _lines(lines, 60, 560 + 90 * 0.6 + size, size, acc)
    y = 560 + 90 * 0.6 + size + size * 1.15 * len(lines) + 30
    body += _lines(wrap(sub, 48, W - 120, 3), 60, y, 48, "FG", 600, opacity=0.8)
    body += _lines(["Swipe →"], 60, H - 220, 44, "FG", 700, opacity=0.6).replace("<text ", "<text data-swipe='1' ", 1)
    return _frame(app, period, colors, body, 0, total)


def svg_card(card, app, period, colors, idx, total):
    acc = _acc_text(colors)
    t = card["type"]
    body = ""
    if t == "big":
        body += _lines(wrap(card["label"], 64, W - 120, 2), 60, 420, 64, acc)
        val = str(card["value"])
        size = fit(val, 230, W - 120, 84, 1)
        vl = wrap(val, size, W - 120, 3) if _text_w(val, size) > W - 120 else [val]
        if len(vl) > 1:
            size = min(size, 120)
            vl = wrap(val, size, W - 120, 3)
        body += _lines(vl, 60, 760, size, "FG")
        y = 760 + size * 1.15 * (len(vl) - 1) + 120
        if card.get("sub"):
            body += _lines(wrap(card["sub"], 50, W - 120, 4), 60, y, 50, "FG", 600, opacity=0.8)
        if card.get("emoji"):
            body += f'<text x="{W - 80}" y="{H - 230}" font-size="220" text-anchor="end">{esc(card["emoji"])}</text>'
    elif t == "line":
        body += _lines(["✦"], 60, 520, 120, acc)
        ll = wrap(card["label"], 120, W - 120, 2)
        body += _lines(ll, 60, 760, 120, acc)
        ty = 760 + 120 * 1.15 * (len(ll) - 1) + 200
        body += _lines(wrap(card["text"][:1].upper() + card["text"][1:], 66, W - 120, 6), 60, ty, 66, "FG", 700)
    elif t == "top":
        body += _lines(wrap(card["label"], 76, W - 120, 2), 60, 330, 76, acc)
        y = 520
        items = card["items"][:5]
        for i, it in enumerate(items):
            body += f'<text x="60" y="{y + 64}" font-size="96" font-weight="900" fill="{acc}">{i + 1}</text>'
            nl = wrap(it["name"], 56, W - 220, 2)
            body += _lines(nl, 170, y + 20, 56, "FG", 800)
            vy = y + 20 + 56 * 1.15 * (len(nl) - 1) + 58
            body += _lines([it["value"]], 170, vy, 40, "FG", 600, opacity=0.75)
            if it.get("share"):
                body += (f'<rect x="170" y="{vy + 22:.0f}" width="{W - 230}" height="10" rx="5" fill="FG" fill-opacity="0.12"/>'
                         f'<rect x="170" y="{vy + 22:.0f}" width="{max(10, (W - 230) * min(1, it["share"])):.0f}" height="10" rx="5" fill="{colors[0]}"/>')
            y += 250
        if card.get("note"):
            body += _lines(wrap(card["note"], 44, W - 120, 2), 60, min(y + 40, H - 200), 44, "FG", 700, opacity=0.75)
    elif t == "heat":
        body += _lines(wrap(card["label"], 76, W - 120, 2), 60, 330, 76, acc)
        grid = card["grid"]
        mx = max(max(r) for r in grid) or 1
        x0, y0, cw, ch = 150, 470, (W - 60 - 150) / 24, 120
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        for d in range(7):
            body += f'<text x="60" y="{y0 + d * ch + ch * 0.62:.0f}" font-size="36" font-weight="700" fill="FG" fill-opacity="0.7">{days[d]}</text>'
            for h in range(24):
                v = grid[d][h] / mx
                body += (f'<rect x="{x0 + h * cw + 2:.1f}" y="{y0 + d * ch + 4:.0f}" width="{cw - 4:.1f}" height="{ch - 8}" rx="6" '
                         f'fill="{colors[0]}" fill-opacity="{0.07 + 0.93 * v:.3f}"/>')
        for h, lab in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
            body += f'<text x="{x0 + h * cw:.0f}" y="{y0 + 7 * ch + 50:.0f}" font-size="34" font-weight="700" fill="FG" fill-opacity="0.7">{lab}</text>'
        # Busiest slot
        best = max(((grid[d][h], d, h) for d in range(7) for h in range(24)))
        if best[0] > 0:
            hh = best[2] % 12 or 12
            ap = "am" if best[2] < 12 else "pm"
            full = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"][best[1]]
            body += _lines(wrap(f"Peak: {full} around {hh} {ap}", 54, W - 120, 2), 60, y0 + 7 * ch + 200, 54, "FG", 700)
    elif t == "bars":
        body += _lines(wrap(card["label"], 76, W - 120, 2), 60, 330, 76, acc)
        vals, labs, texts = card["values"], card["labels"], card["texts"]
        k = len(vals)
        if len(vals) > 14:  # keep the most recent 14 (years)
            vals, labs, texts = vals[-14:], labs[-14:], texts[-14:]
            k = 14
        mx = max(vals) or 1
        x0, y0, y1 = 60, 560, 1500
        bw = (W - 120) / max(1, k)
        for i, (v, lab, tx) in enumerate(zip(vals, labs, texts)):
            h = (y1 - y0) * v / mx
            x = x0 + i * bw
            body += f'<rect x="{x + bw * 0.12:.1f}" y="{y1 - h:.1f}" width="{bw * 0.76:.1f}" height="{max(h, 4):.1f}" rx="10" fill="{colors[0]}" fill-opacity="{0.35 + 0.65 * v / mx:.2f}"/>'
            lab_size = 30 if k > 8 else 38
            body += f'<text x="{x + bw / 2:.1f}" y="{y1 + 56}" font-size="{lab_size}" font-weight="700" fill="FG" fill-opacity="0.75" text-anchor="middle">{esc(lab[:4] if k > 8 else lab)}</text>'
            short = _short(tx)
            ts = min(30, fit(short, 30, bw * 0.98, 16))
            if v > 0:
                body += f'<text x="{x + bw / 2:.1f}" y="{y1 - h - 16:.1f}" font-size="{ts}" font-weight="700" fill="FG" text-anchor="middle">{esc(short)}</text>'
        if card.get("note"):
            body += _lines([card["note"]], 60, y1 + 140, 38, "FG", 600, opacity=0.6)
        top_i = max(range(len(vals)), key=lambda i: vals[i])
        if vals[top_i] > 0:
            body += _lines(wrap(f"Top: {labs[top_i]} ({texts[top_i]})", 54, W - 120, 2), 60, y1 + 200, 54, "FG", 700)
    return _frame(app, period, colors, body, idx, total)


def _short(t):
    t = str(t)
    t = re.sub(r"\s*hours?$", "h", t)
    t = re.sub(r"\s*minutes?$", "m", t)
    t = re.sub(r"\s*seconds?$", "s", t)
    m = re.fullmatch(r"([\d,]+)(\.\d)?", t)
    if m:
        v = float(t.replace(",", ""))
        if v >= 10000:
            return f"{v / 1000:.0f}k"
        if v >= 1000:
            return f"{v / 1000:.1f}k"
    m = re.fullmatch(r"([\d,]+) km", t)
    if m and float(m.group(1).replace(",", "")) >= 1000:
        return f"{float(m.group(1).replace(',', '')) / 1000:.1f}k km"
    return t


def svg_outro(app, period, colors, highlights, total):
    acc = _acc_text(colors)
    body = _lines(["That's a wrap."], 60, 420, 110, acc)
    y = 640
    for label, value in highlights[:5]:
        body += _lines([label], 60, y, 44, "FG", 700, opacity=0.7)
        vl = wrap(value, 76, W - 120, 2)
        body += _lines(vl, 60, y + 86, 76, "FG", 900)
        y += 86 + 76 * 1.15 * len(vl) + 60
    return _frame(app, period, colors, body, total, total)


# --------------------------------------------------------------------------- whole recap

def build_svgs(recap):
    """recap: {'app', 'label', 'colors', 'period', 'headline', 'sub', 'cards', ...} -> list of (name, svg)."""
    cards = recap["cards"]
    total = len(cards) + 1
    out = [("00-cover", svg_cover(recap["label"], recap["period"], recap["colors"], recap["headline"], recap["sub"], total))]
    for i, c in enumerate(cards, 1):
        slug = re.sub(r"[^a-z0-9]+", "-", c["label"].lower()).strip("-")[:30] or c["type"]
        out.append((f"{i:02d}-{slug}", svg_card(c, recap["label"], recap["period"], recap["colors"], i, total)))
    hl = [(c["label"], c["value"]) for c in cards if c["type"] == "big"][:3]
    hl += [(c["label"], c["items"][0]["name"]) for c in cards
           if c["type"] == "top" and c["items"] and c["label"].lower().startswith(("top", "most", "who"))][:2]
    out.append((f"{total:02d}-thats-a-wrap", svg_outro(recap["label"], recap["period"], recap["colors"], hl, total)))
    return out


PAGE_CSS = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#0b0b0f;color:#f2f2f2;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}
header{padding:28px 20px 8px;max-width:1100px}
h1{font-size:clamp(28px,5vw,44px);margin:0 0 6px}
h2{font-size:24px;margin:28px 20px 10px;max-width:1100px}
p.lead{opacity:.75;margin:0}
.row{display:flex;gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;padding:8px 20px 20px;-webkit-overflow-scrolling:touch}
.card{flex:0 0 auto;width:min(86vw,340px);scroll-snap-align:center;display:flex;flex-direction:column;gap:8px}
.card svg{width:100%;height:auto;border-radius:18px;box-shadow:0 8px 30px rgba(0,0,0,.45);display:block}
button{font:inherit;font-weight:700;border:0;border-radius:999px;padding:10px 18px;min-height:44px;background:#2a2a33;color:#fff;cursor:pointer;transition:background-color .15s ease}
button:hover{background:#3a3a46}
button:active{background:#4a4a58}
button:focus-visible,.row:focus-visible{outline:2px solid #9ab4ff;outline-offset:2px}
button.primary{background:#f2f2f2;color:#0b0b0f}
button.primary:hover{background:#ffffff}
.nav{display:flex;align-items:center;gap:10px;padding:0 20px}
.nav button{width:44px;padding:0;font-size:20px;line-height:1}
.nav span{opacity:.75;font-size:14px;font-variant-numeric:tabular-nums}
@media (hover:none){.nav button{display:none}}
progress{width:min(100%,340px);height:8px;accent-color:#9ab4ff;display:block;margin:8px 0}
.tools{display:flex;gap:10px;flex-wrap:wrap;padding:0 20px;max-width:1100px}
details{margin:6px 20px 24px;max-width:1060px;opacity:.85}
details li{margin:4px 0}
footer{padding:30px 20px 50px;opacity:.6;font-size:14px;max-width:1100px}
a{color:#9ab4ff}
.video{padding:4px 20px;max-width:1100px}
.video .status{opacity:.85;font-size:15px;margin:6px 0}
.video video{display:block;width:min(70vw,300px);border-radius:18px;margin:8px 0}
.video p{opacity:.75;font-size:14px}
button:disabled{opacity:.5;cursor:default}
@media (prefers-reduced-motion:reduce){.row{scroll-behavior:auto}*{transition:none!important}}
.row{scroll-behavior:smooth;overscroll-behavior-x:contain}
"""

PAGE_JS = r"""
function cardWidth(row){ var c = row.querySelector('.card'); return c ? c.getBoundingClientRect().width + 16 : 300; }
function step(id, d){ var r = document.getElementById(id); r.scrollBy({left: d * cardWidth(r)}); }
function count(id){
  var r = document.getElementById(id), n = r.querySelectorAll('.card').length;
  var i = Math.min(n, Math.round(r.scrollLeft / cardWidth(r)) + 1);
  document.getElementById('n-' + id).textContent = i + ' of ' + n;
}
document.addEventListener('keydown', function(e){
  var r = document.activeElement;
  if (r && r.classList && r.classList.contains('row') && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
    e.preventDefault(); step(r.id, e.key === 'ArrowRight' ? 1 : -1);
  }
});
function loadCard(svg){
  return new Promise(function(resolve){
    var copy = svg.cloneNode(true);
    var hint = copy.querySelector('[data-swipe]'); if (hint) hint.remove();  // a video doesn't swipe
    var img = new Image();
    img.onload = function(){ resolve(img); };
    img.onerror = function(){ resolve(null); };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy));
  });
}
function pickType(){
  var types = ['video/mp4;codecs=avc1.42E01E', 'video/mp4;codecs=avc1', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'];
  if (!window.MediaRecorder) return null;
  for (var i = 0; i < types.length; i++) if (MediaRecorder.isTypeSupported(types[i])) return types[i];
  return null;
}
function ease(t){ return t < 0 ? 0 : t > 1 ? 1 : 1 - Math.pow(1 - t, 3); }
function el(tag, text, cls){ var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
// Story video: each card zooms in slowly and the next one slides up over it (a cross-fade when the
// system asks for reduced motion). Recorded live from a canvas, so it takes as long as the video.
function makeVideo(id){
  var box = document.getElementById('v-' + id), btn = document.getElementById('b-' + id), label = btn.dataset.label;
  var status = box.querySelector('.status');
  var type = pickType();
  var c = document.createElement('canvas'); c.width = 1080; c.height = 1920;
  Array.prototype.slice.call(box.children).forEach(function(k){ if (k !== status) k.remove(); });
  if (!type || !c.captureStream) { status.textContent = 'This browser can\'t record video. Try Chrome, Edge or Safari, or save the cards as images.'; return; }
  var calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  btn.disabled = true; btn.textContent = 'Making your video…';
  var bar = el('progress'); bar.max = 100; bar.value = 0; box.appendChild(bar);
  var stop = el('button', 'Cancel'); box.appendChild(stop);
  var cancelled = false;
  var svgs = document.querySelectorAll('#' + id + ' .card svg');
  Promise.all(Array.prototype.map.call(svgs, loadCard)).then(function(imgs){
    imgs = imgs.filter(Boolean);
    var per = 3.0, fade = 0.45, total = imgs.length * per - (imgs.length - 1) * fade;
    var g = c.getContext('2d');
    var chunks = [], rec = new MediaRecorder(c.captureStream(30), {mimeType: type, videoBitsPerSecond: 8000000});
    stop.onclick = function(){ cancelled = true; rec.stop(); };
    rec.ondataavailable = function(e){ if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = function(){
      bar.remove(); stop.remove();
      btn.disabled = false; btn.textContent = 'Make a story video';
      if (cancelled) { status.textContent = 'Stopped. Nothing was saved.'; return; }
      var mp4 = type.indexOf('mp4') >= 0, ext = mp4 ? 'mp4' : 'webm';
      var blob = new Blob(chunks, {type: mp4 ? 'video/mp4' : 'video/webm'});
      var name = id.replace(/^r-/, '') + '-story.' + ext, url = URL.createObjectURL(blob);
      var mobile = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent);
      status.textContent = 'Your ' + label + ' video is ready: ' + Math.floor(total) + ' seconds, 1080x1920, the size for Instagram and TikTok stories.';
      var v = el('video'); v.src = url; v.controls = true; v.playsInline = true; v.loop = true; v.muted = true;
      v.setAttribute('aria-label', label + ' story video'); box.appendChild(v);
      var save = el('button', mobile ? 'Share or save video' : 'Save video', 'primary'); box.appendChild(save);
      save.onclick = function(){
        var f = new File([blob], name, {type: blob.type});
        if (navigator.canShare && mobile && navigator.canShare({files: [f]})) { navigator.share({files: [f]}).catch(function(){}); return; }
        download({blob: blob, name: name});
      };
      if (!mp4) box.appendChild(el('p', 'This browser made a WebM video, which Instagram may not accept. Use Safari or a recent Chrome, or run wrapped.py with --video-dir for an MP4.', 'status'));
      save.focus();
    };
    function draw(img, y, s, a){
      g.globalAlpha = a; var w = 1080 * s, h = 1920 * s;
      g.drawImage(img, (1080 - w) / 2, y + (1920 - h) / 2, w, h); g.globalAlpha = 1;
    }
    var t0 = null, shown = -1;
    function frame(now){
      if (cancelled) return;
      if (t0 === null) t0 = now;
      var t = (now - t0) / 1000;
      g.fillStyle = '#000'; g.fillRect(0, 0, 1080, 1920);
      var stepT = per - fade, i = Math.min(imgs.length - 1, Math.floor(t / stepT));
      var local = t - i * stepT, zoom = calm ? 0 : 0.035;
      if (i > 0 && local < fade) {
        var k = ease(local / fade);
        if (calm) { draw(imgs[i - 1], 0, 1, 1); draw(imgs[i], 0, 1, k); }
        else { draw(imgs[i - 1], -k * 240, 1 + zoom, 1); draw(imgs[i], (1 - k) * 1920, 1 + zoom * local / per, 1); }
      } else {
        draw(imgs[i], 0, 1 + zoom * Math.min(local, per) / per, 1);
      }
      bar.value = Math.min(100, 100 * t / total);
      if (i !== shown) { shown = i; status.textContent = 'Recording ' + label + ' video: card ' + (i + 1) + ' of ' + imgs.length + '. Keep this tab open.'; }
      if (t < total) requestAnimationFrame(frame); else rec.stop();
    }
    rec.start(250);
    requestAnimationFrame(frame);
  });
}
function svgToPng(svg, name){
  return new Promise(function(resolve){
    var s = new XMLSerializer().serializeToString(svg);
    var img = new Image();
    img.onload = function(){
      var c = document.createElement('canvas'); c.width = 1080; c.height = 1920;
      c.getContext('2d').drawImage(img, 0, 0, 1080, 1920);
      try {
        c.toBlob(function(b){ resolve({blob: b, name: name}); }, 'image/png');
      } catch (e) { resolve(null); }
    };
    img.onerror = function(){ resolve(null); };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s);
  });
}
function download(r){
  var a = document.createElement('a'); a.href = URL.createObjectURL(r.blob); a.download = r.name;
  document.body.appendChild(a); a.click(); setTimeout(function(){ URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
function saveOne(btn){
  var svg = btn.parentNode.querySelector('svg');
  svgToPng(svg, btn.dataset.name + '.png').then(function(r){
    if (!r) { alert('This browser blocked the image. Take a screenshot of the card instead.'); return; }
    if (navigator.canShare && /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent)) {
      var f = new File([r.blob], r.name, {type: 'image/png'});
      if (navigator.canShare({files: [f]})) { navigator.share({files: [f]}).catch(function(){}); return; }
    }
    download(r);
  });
}
function saveAll(id){
  var btns = document.querySelectorAll('#' + id + ' button[data-name]');
  var i = 0;
  (function next(){
    if (i >= btns.length) return;
    var b = btns[i++];
    svgToPng(b.parentNode.querySelector('svg'), b.dataset.name + '.png').then(function(r){ if (r) download(r); setTimeout(next, 350); });
  })();
}
"""


def html_page(recaps, title):
    parts = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>{esc(title)}</title><style>{PAGE_CSS}</style></head><body>",
             f"<header><h1>{esc(title)}</h1><p class='lead'>Made on your own computer from your own data download. "
             f"Nothing was uploaded. Swipe through the cards, then make a story video or save the cards you want to share.</p></header>"]
    for r in recaps:
        sid = "r-" + r["app"]
        parts.append(f"<h2>{esc(r['label'])} · {esc(r['period'])}</h2>")
        svgs = build_svgs(r)
        parts.append(f"<div class='tools'><button class='primary' id='b-{sid}' data-label='{esc(r['label'])}' onclick=\"makeVideo('{sid}')\">"
                     f"Make a story video</button><button onclick=\"saveAll('{sid}')\">Save all {len(svgs)} cards as images</button></div>"
                     f"<div class='video' id='v-{sid}'><p class='status' role='status' aria-live='polite'></p></div>")
        parts.append(f"<div class='nav'><button aria-label='Previous card' onclick=\"step('{sid}',-1)\">‹</button>"
                     f"<button aria-label='Next card' onclick=\"step('{sid}',1)\">›</button>"
                     f"<span id='n-{sid}'>1 of {len(svgs)}</span></div>")
        parts.append(f"<div class='row' id='{sid}' tabindex='0' role='region' aria-label='{esc(r['label'])} cards' onscroll=\"count('{sid}')\">")
        for i, (name, svg) in enumerate(svgs, 1):
            fname = f"{r['app']}-{name}"
            parts.append(f"<div class='card' role='group' aria-label='Card {i} of {len(svgs)}'>{svg}"
                         f"<button data-name='{esc(fname)}' onclick='saveOne(this)'>Save image</button></div>")
        parts.append("</div>")
        if r.get("notes"):
            parts.append("<details><summary>About these numbers</summary><ul>" +
                         "".join(f"<li>{esc(n)}</li>" for n in r["notes"]) + "</ul></details>")
    credit = ("Made with the free wrapped-anything skill by Lorch Labs · "
              "<a href='https://lorchlabs.com'>lorchlabs.com</a>. ") if CREDIT else ""
    parts.append(f"<footer>{credit}Not affiliated with any of the apps shown.</footer>")
    parts.append(f"<script>{PAGE_JS}</script></body></html>")
    return "\n".join(parts)


def markdown(recaps):
    out = []
    for r in recaps:
        out.append(f"## {r['headline']}" + ("" if r["period"] in r["headline"] or r["period"] == "All time" else f" ({r['period']})") + "\n")
        out.append(f"{r['sub']}\n")
        for c in r["cards"]:
            t = c["type"]
            if t == "big":
                out.append(f"- **{c['label']}:** {c['value']}" + (f" · {c['sub']}" if c.get("sub") else ""))
            elif t == "line":
                out.append(f"- **{c['label']}:** {c['text']}")
            elif t == "top":
                out.append(f"- **{c['label']}:** " + "; ".join(f"{i + 1}. {it['name']} ({it['value']})" for i, it in enumerate(c["items"][:5]))
                           + (f" · {c['note']}" if c.get("note") else ""))
            elif t == "bars":
                pairs = [f"{l} {tx}" for l, v, tx in zip(c["labels"], c["values"], c["texts"]) if v]
                out.append(f"- **{c['label']}:** " + ", ".join(pairs) + (f" · {c['note']}" if c.get("note") else ""))
            elif t == "heat":
                g = c["grid"]
                best = max(((g[d][h], d, h) for d in range(7) for h in range(24)))
                if best[0]:
                    hh = best[2] % 12 or 12
                    out.append(f"- **{c['label']}:** busiest on {['Mondays', 'Tuesdays', 'Wednesdays', 'Thursdays', 'Fridays', 'Saturdays', 'Sundays'][best[1]]} around {hh} {'am' if best[2] < 12 else 'pm'}")
        if r.get("notes"):
            out.append("\nNotes:")
            out += [f"- {n}" for n in r["notes"]]
        out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------- optional PNG through a local browser

BROWSERS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]


def find_browser():
    for b in BROWSERS:
        p = shutil.which(b) if not os.path.isabs(b) else (b if os.path.exists(b) else None)
        if p:
            return p
    return None


def svg_to_png(svg_path, png_path, browser):
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "card.html")
        with open(svg_path, encoding="utf-8") as f:
            svg = f.read()
        with open(page, "w", encoding="utf-8") as f:
            f.write(f"<!DOCTYPE html><html><head><style>html,body{{margin:0;padding:0;overflow:hidden}}svg{{display:block}}</style></head><body>{svg}</body></html>")
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
               "--disable-sync", "--disable-extensions", f"--user-data-dir={tmp}/profile",
               f"--window-size={W},{H}", f"--screenshot={os.path.abspath(png_path)}", "file://" + page]
        if os.path.exists(png_path):
            os.remove(png_path)  # a card left from an earlier run must not count as success
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return os.path.exists(png_path) and os.path.getsize(png_path) > 0


# --------------------------------------------------------------------------- optional story video through ffmpeg

VIDEO_SECONDS = 3.0   # each card on screen
VIDEO_FADE = 0.45     # slide between cards
FPS = 30


def find_ffmpeg():
    for b in ("ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", r"C:\ffmpeg\bin\ffmpeg.exe"):
        p = shutil.which(b) if not os.path.isabs(b) else (b if os.path.exists(b) else None)
        if p:
            return p
    return None


def video_filter(n, seconds=VIDEO_SECONDS, fade=VIDEO_FADE, fmt="mp4"):
    """ffmpeg filter graph: every card zooms in slowly, and each one slides up over the one before."""
    frames = int(round(seconds * FPS))
    zoom = "1" if fmt == "gif" else f"1+0.035*on/{frames}"  # a still card keeps a GIF small
    parts = []
    for i in range(n):
        # zoompan on a 2x image keeps the slow zoom smooth instead of stepping one pixel at a time
        parts.append(f"[{i}:v]scale=2160:3840,setsar=1,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
                     f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={FPS},format=yuv420p,settb=AVTB[c{i}]")
    last = "c0"
    for i in range(1, n):
        off = i * (seconds - fade)
        parts.append(f"[{last}][c{i}]xfade=transition=slideup:duration={fade}:offset={off:.3f}[x{i}]")
        last = f"x{i}"
    if fmt == "gif":
        parts.append(f"[{last}]fps=10,scale=360:640:flags=lanczos,split[g1][g2];[g1]palettegen=max_colors=128:stats_mode=diff[pal];"
                     f"[g2][pal]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle[out]")
    else:
        parts.append(f"[{last}]format=yuv420p[out]")
    return ";".join(parts)


def video_length(n, seconds=VIDEO_SECONDS, fade=VIDEO_FADE):
    return n * seconds - (n - 1) * fade if n else 0


def make_video(pngs, out, ffmpeg, fmt="mp4", seconds=VIDEO_SECONDS):
    """Cards (1080x1920 PNGs, in order) -> one story video. Returns True when the file was written."""
    if not pngs:
        return False
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for p in pngs:
        cmd += ["-i", p]
    cmd += ["-filter_complex", video_filter(len(pngs), seconds, fmt=fmt), "-map", "[out]"]
    if fmt == "gif":
        cmd += ["-loop", "0", out]
    else:
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-movflags", "+faststart", out]
    if os.path.exists(out):
        os.remove(out)
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return os.path.exists(out) and os.path.getsize(out) > 0
