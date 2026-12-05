"""Drawing helpers for the README graphics: panels, cards, buttons, and the Inter font subset into each picture."""
import base64, io, os, re, json, sys, html
from PIL import Image
from fontTools import subset
from fontTools.ttLib import TTFont

FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + os.sep
FACES = [("D", 700, "InterDisplay-Bold.otf"), ("D", 600, "InterDisplay-SemiBold.otf"),
         ("I", 400, "Inter-Regular.otf"), ("I", 500, "Inter-Medium.otf"), ("I", 600, "Inter-SemiBold.otf"), ("I", 700, "Inter-Bold.otf")]
def esc(s): return html.escape(s, quote=True)
def fontcss(svgbody):
    texts = "".join(html.unescape(t) for t in re.findall(r">([^<>]+)</text>", svgbody) + re.findall(r">([^<>]+)</tspan>", svgbody))
    chars = set(texts) | set(" ")
    used = set((f, w) for f, w in re.findall(r'font-family="(D|I)" font-weight="(\d+)"', svgbody))
    css = []
    for fam, wt, fn in FACES:
        if (fam, str(wt)) not in used: continue
        opts = subset.Options(); opts.flavor = "woff"; opts.layout_features = ["kern", "liga", "calt", "tnum"]; opts.name_IDs = []
        font = TTFont(FD + fn); sub = subset.Subsetter(opts); sub.populate(text="".join(chars)); sub.subset(font)
        buf = io.BytesIO(); font.flavor = "woff"; font.save(buf)
        css.append("@font-face{font-family:%s;font-weight:%d;src:url(data:font/woff;base64,%s) format('woff');}" % (fam, wt, base64.b64encode(buf.getvalue()).decode()))
    return "<style>" + "".join(css) + "</style>"

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
FILES = {("D", 700): "InterDisplay-Bold.otf", ("D", 600): "InterDisplay-SemiBold.otf", ("I", 400): "Inter-Regular.otf",
         ("I", 500): "Inter-Medium.otf", ("I", 600): "Inter-SemiBold.otf", ("I", 700): "Inter-Bold.otf", ("M", 400): "JetBrainsMono-Regular.ttf"}
_F = {}
GLYPHS = {}; USED = set()
def glyph_defs(body):
    return "".join(f'<path id="{k}" d="{GLYPHS[k]}"/>' for k in sorted(set(re.findall(r'href="#([^"]+)"', body))) if k in GLYPHS)
def _font(fam, wt):
    k = (fam, int(wt))
    if k not in _F:
        path = FD + FILES[k]; blob = hb.Blob.from_file_path(path); face = hb.Face(blob); font = hb.Font(face)
        tt = TTFont(path); _F[k] = (font, tt, tt.getGlyphSet(), tt["head"].unitsPerEm, tt.getGlyphOrder())
    return _F[k]
def shape(s, size, fam="I", wt=400, ls=0):
    font, tt, gs, upm, order = _font(fam, wt)
    if not s: return [], 0, size / upm
    buf = hb.Buffer(); buf.add_str(s); buf.guess_segment_properties(); hb.shape(font, buf, {"kern": True, "liga": True, "calt": True})
    k = size / upm; x = 0; glyphs = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        glyphs.append((order[info.codepoint], x + pos.x_offset * k, pos.y_offset * k)); x += pos.x_advance * k + ls
    return glyphs, x - (ls if glyphs else 0), k
def measure(s, size, fam="I", wt=400, ls=0): return shape(s, size, fam, wt, ls)[1]
def capheight(size, fam="I", wt=400):
    font, tt, gs, upm, order = _font(fam, wt)
    return getattr(tt["OS/2"], "sCapHeight", 0.727 * upm) * size / upm
def T(x, y, s, size, fam="I", wt=400, fill="#ffffff", anchor="start", ls=None, op=None, vcenter=None):
    s = html.unescape(s); glyphs, width, k = shape(s, size, fam, wt, ls or 0)
    font, tt, gs, upm, order = _font(fam, wt)
    x0 = x - (width / 2 if anchor == "middle" else width if anchor == "end" else 0)
    if vcenter is not None: y = vcenter + capheight(size, fam, wt) / 2
    uses = []
    for g, gx, gy in glyphs:
        key = f"{fam}{wt}-{re.sub(r'[^A-Za-z0-9_.-]', '_', g)}"
        if key not in GLYPHS:
            pen = SVGPathPen(gs, ntos=lambda v: ("%.0f" % v))
            gs[g].draw(pen); GLYPHS[key] = pen.getCommands()
        if GLYPHS[key]: uses.append(f'<use href="#{key}" transform="translate({x0 + gx:.1f} {y - gy:.1f}) scale({k:.5f} {-k:.5f})"/>'); USED.add(key)
    d = None
    return f'<g fill="{fill}"' + (f' opacity="{op}"' if op is not None else "") + '>' + ''.join(uses) + '</g>'
def wrap(text, size, width, k=None, fam="I", wt=400):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if measure(t, size, fam, wt) > width and cur: lines.append(cur); cur = w
        else: cur = t
    return lines + ([cur] if cur else [])
def para(x, y, text, size, width, lh, fill="#9fb2c5", anchor="start", wt=400, maxl=9):
    return "".join(T(x, y + i * lh, l, size, "I", wt, fill, anchor) for i, l in enumerate(wrap(text, size, width, wt=wt)[:maxl]))

def jpeg(path, box=None, width=1200, q=84):
    im = Image.open(path).convert("RGB")
    if box: im = im.crop(box)
    if im.width > width: im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=q, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), im.size

class P:
    def __init__(s, A1, A2, A3): s.A1, s.A2, s.A3 = A1, A2, A3
    def defs(s, W, H):
        return f'''<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a1019"/><stop offset="1" stop-color="#060a10"/></linearGradient>
<linearGradient id="acc" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{W}" y2="0"><stop offset="0" stop-color="{s.A1}"/><stop offset="1" stop-color="{s.A2}"/></linearGradient>
<linearGradient id="icg" gradientUnits="userSpaceOnUse" x1="4" y1="4" x2="44" y2="44"><stop offset="0" stop-color="{s.A1}"/><stop offset="1" stop-color="{s.A2}"/></linearGradient>
<linearGradient id="accd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{s.A1}"/><stop offset="1" stop-color="{s.A2}"/></linearGradient>
<radialGradient id="g1" cx="0.2" cy="0.5" r="0.45"><stop offset="0" stop-color="{s.A1}" stop-opacity="0.10"/><stop offset="1" stop-color="{s.A1}" stop-opacity="0"/></radialGradient>
<radialGradient id="g2" cx="0.8" cy="0.5" r="0.45"><stop offset="0" stop-color="{s.A2}" stop-opacity="0.12"/><stop offset="1" stop-color="{s.A2}" stop-opacity="0"/></radialGradient>
<radialGradient id="g3" cx="0.5" cy="1" r="0.6"><stop offset="0" stop-color="{s.A3}" stop-opacity="0.10"/><stop offset="1" stop-color="{s.A3}" stop-opacity="0"/></radialGradient>
<linearGradient id="card" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity="0.065"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.025"/></linearGradient>
<linearGradient id="edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity="0.18"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.04"/></linearGradient>
<linearGradient id="fadeb" x1="0" y1="0" x2="0" y2="1"><stop offset="0.55" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<pattern id="dots" width="28" height="28" patternUnits="userSpaceOnUse"><circle cx="14" cy="14" r="1.1" fill="#ffffff" fill-opacity="0.06"/></pattern>
<filter id="shadow" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="24" stdDeviation="30" flood-color="#000" flood-opacity="0.55"/></filter>
</defs>'''
    def panel(s, W, H, body, dots=True, top=False, bottom=False, divider=True, glow=True, r=32, ox=0):
        H = int(-(-H // 28) * 28)
        rt, rb = (r if top else 0), (r if bottom else 0)
        shape = f"M{rt} 0H{W-rt}" + (f"A{rt} {rt} 0 0 1 {W} {rt}" if rt else "") + f"V{H-rb}" + (f"A{rb} {rb} 0 0 1 {W-rb} {H}" if rb else "") + f"H{rb}" + (f"A{rb} {rb} 0 0 1 0 {H-rb}" if rb else "") + f"V{rt}" + (f"A{rt} {rt} 0 0 1 {rt} 0" if rt else "") + "Z"
        g = f'<rect width="{W}" height="{H}" fill="#080d14"/>'
        if dots: g += f'<rect width="{W}" height="{H}" fill="url(#dots)"/>'
        if glow: g += f'<rect width="{W}" height="{H}" fill="url(#g1)"/><rect width="{W}" height="{H}" fill="url(#g2)"/>'
        if divider and not top: g += f'<line x1="64" y1="0.75" x2="{W-64}" y2="0.75" stroke="#ffffff" stroke-opacity="0.07" stroke-width="1.5"/>'
        inner = f'<defs>{glyph_defs(body)}</defs><clipPath id="panel"><path d="{shape}"/></clipPath><g clip-path="url(#panel)">{g}{body}</g>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">{s.defs(W, H).replace(chr(60) + "pattern id=" + chr(34) + "dots" + chr(34), chr(60) + "pattern id=" + chr(34) + "dots" + chr(34) + " x=" + chr(34) + str(-ox) + chr(34))}{inner}</svg>'
    def card(s, x, y, w, h, r=22):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#card)"/><rect x="{x+0.75}" y="{y+0.75}" width="{w-1.5}" height="{h-1.5}" rx="{r-0.75}" fill="none" stroke="url(#edge)" stroke-width="1.5"/>'
    def header(s, W, y, eyebrow, title, sub=None, center=True):
        x = W / 2 if center else 64; a = "middle" if center else "start"
        out = T(x, y, eyebrow.upper(), 15, "I", 600, "url(#acc)" if not center else s.A1, a, ls=3)
        out += T(x, y + 54, title, 44, "D", 700, "#ffffff", a, ls=-0.5)
        if sub: out += para(x, y + 96, sub, 19, W - 300, 28, "#93a7bb", a)
        return out
    def icon(s, x, y, body, size=52):
        k = size / 48
        return f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{size*0.28:.0f}" fill="{s.A2}" fill-opacity="0.13"/><rect x="{x+0.5}" y="{y+0.5}" width="{size-1}" height="{size-1}" rx="{size*0.28-0.5:.0f}" fill="none" stroke="{s.A1}" stroke-opacity="0.25"/><g transform="translate({x} {y}) scale({k:.4f})" fill="none" stroke="url(#icg)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{body}</g>'
    def window(s, x, y, w, src, title="", fade=False, h=None, chrome=True):
        data, (iw, ih) = jpeg(src, width=1600)
        bar = 34 if chrome else 0
        ih_s = w * ih / iw; H = h or ih_s + bar
        clip = f'<clipPath id="wc{x}{y}"><rect x="{x}" y="{y}" width="{w}" height="{H}" rx="14"/></clipPath>'
        mask = f'<mask id="wm{x}{y}"><rect x="{x}" y="{y}" width="{w}" height="{H}" fill="url(#fadeb)"/></mask>' if fade else ""
        g = f'<defs>{clip}{mask}</defs><g {"mask=" + chr(34) + "url(#wm%s%s)" % (x, y) + chr(34) if fade else ""}><rect x="{x}" y="{y}" width="{w}" height="{H}" rx="14" fill="#0b1118" filter="url(#shadow)"/><g clip-path="url(#wc{x}{y})"><rect x="{x}" y="{y}" width="{w}" height="{bar}" fill="#121a24"/>'
        if chrome: g += "".join(f'<circle cx="{x+20+i*18}" cy="{y+bar/2}" r="5.5" fill="{c}"/>' for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")))
        if title and chrome: g += T(x + w / 2, y + 22, title, 13, "I", 500, "#7f93a7", "middle")
        g += f'<image x="{x}" y="{y+bar}" width="{w}" height="{ih_s:.0f}" preserveAspectRatio="xMidYMin slice" href="{data}"/></g><rect x="{x+0.75}" y="{y+0.75}" width="{w-1.5}" height="{H-1.5}" rx="13.25" fill="none" stroke="#ffffff" stroke-opacity="0.14" stroke-width="1.5"/></g>'
        return g, H
    def pill(s, x, y, label, w=None):
        w = w or len(label) * 8.6 + 36
        return f'<rect x="{x}" y="{y}" width="{w:.0f}" height="34" rx="17" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.12"/>' + T(x + w / 2, y + 22, label, 14, "I", 500, "#c9d6e2", "middle"), w
    def check(s, x, y, r=14):
        return f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#accd)"/><path d="M{x-r*0.42:.1f} {y+0.5:.1f} l{r*0.3:.1f} {r*0.3:.1f} l{r*0.58:.1f} {-r*0.62:.1f}" fill="none" stroke="#06101a" stroke-width="{r*0.2:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
    def dot(s, x, y): return f'<circle cx="{x}" cy="{y}" r="4" fill="#ffffff" fill-opacity="0.16"/>'

def textw(label, size, fn="Inter-SemiBold.otf"):
    f = TTFont(FD + fn); cmap = f.getBestCmap(); hm = f["hmtx"]; upm = f["head"].unitsPerEm
    return sum(hm[cmap[ord(c)]][0] for c in label if ord(c) in cmap) * size / upm
def button(path, label, A1, A2, primary=True, w=None):
    tw = textw(label, 19); w = w or int(tw + 100); H = 60
    lx = 32 + tw / 2
    body = (f'<defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{A1}"/><stop offset="1" stop-color="{A2}"/></linearGradient></defs>'
            + (f'<rect x="1" y="1" width="{w-2}" height="{H-2}" rx="29" fill="url(#b)"/>' if primary else f'<rect x="1" y="1" width="{w-2}" height="{H-2}" rx="29" fill="#0c131c"/><rect x="1" y="1" width="{w-2}" height="{H-2}" rx="29" fill="none" stroke="url(#b)" stroke-width="2"/>')
            + T(lx, 38, label, 19, "I", 600, "#06101a" if primary else "#ffffff", "middle") + T(w - 42, 38, "→", 19, "I", 600, "#06101a" if primary else A1, "middle"))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {H}" width="{w}" height="{H}">{body}</svg>'
    open(path, "w").write(svg)

RADIO_COLS = ["RADIO", "RANGE", "SPAN", "BIT", "OVERLOAD", "WINDOWS", "MACOS", "LINUX", "ANDROID"]
RADIO_FR = [0.235, 0.17, 0.11, 0.05, 0.111, 0.081, 0.081, 0.081, 0.081]
def xmark(x, y, r=12):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.12"/><path d="M{x-r*0.37:.1f} {y-r*0.37:.1f}l{r*0.75:.1f} {r*0.75:.1f}M{x+r*0.37:.1f} {y-r*0.37:.1f}l{-r*0.75:.1f} {r*0.75:.1f}" stroke="#6f8193" stroke-width="2" stroke-linecap="round"/>'
def radio_table(p, x, y, w, rows, icon_body, A1, cols=None, fr=None):
    """the one hardware table used on the README and the Install guide: three text columns, one centered, then a check or a cross per column"""
    RADIO_COLS_, RADIO_FR_ = cols or RADIO_COLS, fr or RADIO_FR
    hh, rh = 56, 64; th = hh + rh * len(rows); xs = [x + 24]
    for f in RADIO_FR_[:-1]: xs.append(xs[-1] + (w - 48) * f)
    mids = [xs[i] + (w - 48) * RADIO_FR_[i] / 2 for i in range(len(xs))]
    out = p.card(x, y, w, th, 18) + f'<path d="M{x} {y+18}a18 18 0 0 1 18 -18h{w-36}a18 18 0 0 1 18 18v{hh-18}h-{w}Z" fill="{A1}" fill-opacity="0.08"/>'
    for i, c in enumerate(RADIO_COLS_):
        out += T(xs[i] if i < 3 else mids[i], 0, c, 14, "I", 700, A1, "start" if i < 3 else "middle", ls=0.2, vcenter=y + hh / 2)
    for r, row in enumerate(rows):
        ry = y + hh + r * rh; mid = ry + rh / 2
        if r % 2: out += f'<rect x="{x+1}" y="{ry}" width="{w-2}" height="{rh}" fill="#ffffff" fill-opacity="0.025"/>'
        out += f'<line x1="{x+20}" y1="{ry}" x2="{x+w-20}" y2="{ry}" stroke="#ffffff" stroke-opacity="0.07"/>'
        out += p.icon(xs[0], mid - 18, icon_body(row) if callable(icon_body) else icon_body, 36) + T(xs[0] + 50, 0, row[0], 17, "D", 700, vcenter=mid)
        out += T(xs[1], 0, row[1], 16, "D", 700, "#e6eef5", vcenter=mid) + T(xs[2], 0, row[2], 16, "D", 700, "#e6eef5", vcenter=mid)
        out += T(mids[3], 0, row[3], 16, "D", 700, "#e6eef5", "middle", vcenter=mid)
        for k in range(4, len(RADIO_COLS_)): out += p.check(mids[k], mid, 12) if row[k] else xmark(mids[k], mid)
    return out, th


def _icon_body(here, name):
    s = open(os.path.join(here, "icons", name + ".svg")).read()
    return re.search(r'<g fill="none"[^>]*>(.*?)</g>', s, re.S).group(1)


def footer_slices(p, W, A1, here, links, prev=None, nxt=None, credit=""):
    """The footer as separate pictures, so every card and link can be clicked: previous and next (guides only), a row of
    four links, then one small credit line. Returns [(svg text, link or None, alt, width %)]."""
    L = 96; CW = W - 2 * L; out = []

    def cut(svg, x0, w, h):
        m_ = re.search(r'viewBox="0 0 (\d+) (\d+)" width="\d+" height="\d+"', svg)
        return svg.replace(m_.group(0), f'viewBox="{x0:.2f} 0 {w:.2f} {h}" width="{w:.2f}" height="{h}"', 1)

    first = True
    if prev and nxt:
        H = 168; pw = 400; G = 20; nx = L + pw + G; nw = CW - pw - G; body = ""
        body += (f'<rect x="{L}" y="40" width="{pw}" height="112" rx="20" fill="url(#card)"/><rect x="{L+0.75}" y="40.75" width="{pw-1.5}" height="110.5" rx="19.25" fill="none" stroke="url(#edge)" stroke-width="1.5"/>'
                 + T(L + 32, 82, "PREVIOUS", 13, "I", 700, "#8ea3b7", ls=1.8)
                 + f'<path d="M{L+46} 114h-14m0 0l6 -6m-6 6l6 6" fill="none" stroke="#d5e0ea" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
                 + T(L + 58, 122, prev[0], 24, "D", 700, "#d5e0ea"))
        body += (f'<rect x="{nx}" y="40" width="{nw}" height="112" rx="20" fill="url(#card)"/><rect x="{nx+1}" y="41" width="{nw-2}" height="110" rx="19" fill="none" stroke="url(#accd)" stroke-width="2"/>'
                 + T(nx + nw - 32, 82, "NEXT", 13, "I", 700, A1, "end", ls=1.8) + T(nx + nw - 32, 122, nxt[0] + "  →", 28, "D", 700, "#ffffff", "end"))
        full = p.panel(W, H, body, glow=False); h = int(re.search(r'viewBox="0 0 \d+ (\d+)"', full).group(1)); b = L + pw + G / 2
        out += [(cut(full, 0, b, h), prev[1], "Previous: " + prev[0], 100 * b / W), (cut(full, b, W - b, h), nxt[1], "Next: " + nxt[0], 100 * (W - b) / W)]
        first = False
    G = 14; w = (CW - G * 3) / 4; H = 76; body = ""
    for i, (ic, lab, _) in enumerate(links):
        x = L + i * (w + G)
        body += (f'<rect x="{x:.1f}" y="{12 if first else 4}" width="{w:.1f}" height="52" rx="26" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.12"/>'
                 + p.icon(x + 14, (12 if first else 4) + 10, _icon_body(here, ic), 32) + T(x + 56, 0, lab, 13.5, "I", 700, "#c9d6e2", ls=0.8, vcenter=(12 if first else 4) + 26))
    full = p.panel(W, H, body, glow=False, divider=first); h = int(re.search(r'viewBox="0 0 \d+ (\d+)"', full).group(1))
    edges = [0] + [L + (i + 1) * (w + G) - G / 2 for i in range(3)] + [W]
    for i, (ic, lab, url) in enumerate(links):
        out.append((cut(full, edges[i], edges[i + 1] - edges[i], h), url, lab.title(), 100 * (edges[i + 1] - edges[i]) / W))
    out.append((p.panel(W, 64, T(W / 2, 30, credit, 14, "I", 500, "#7f93a7", "middle"), bottom=True, divider=False, glow=False), None, credit, 100.0))
    return out
