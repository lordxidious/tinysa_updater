"""Draws every README graphic (docs/assets/design and docs/assets/headers) from readme.json.
Run it after changing readme.json, a screenshot, the app icon or the version: python tools/readme_art/build.py
Needs Pillow, fontTools and uharfbuzz."""
import sys, os, re, json, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from design import *
spec = json.load(open(os.path.join(HERE, "readme.json")))
def R(p): return os.path.join(ROOT, p)
VERSION = re.search(spec["version_regex"], open(R(spec["version_file"])).read(), re.M).group(1)
A1, A2, A3 = spec["a1"], spec["a2"], spec["a3"]; OUT = R("docs/assets/design")
os.makedirs(OUT, exist_ok=True)
for old in glob.glob(OUT + "/*.svg"): os.remove(old)
p = P(A1, A2, A3); W = 1280
def ib(name):
    s = open(os.path.join(HERE, "icons", name + ".svg")).read()
    return re.search(r'<g fill="none"[^>]*>(.*?)</g>', s, re.S).group(1)
def appicon(x, y, size):
    s = open(R(spec["appicon"])).read()
    vb = re.search(r'viewBox="([^"]+)"', s).group(1)
    body = s[s.index('>', s.index('<svg')) + 1: s.rindex('</svg>')]
    for i in set(re.findall(r'id="([^"]+)"', body)):
        body = body.replace('id="%s"' % i, 'id="ai_%s"' % i).replace('url(#%s)' % i, 'url(#ai_%s)' % i)
    return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="{vb}">{body}</svg>'
def save(name, svg): open(f"{OUT}/{name}.svg", "w").write(svg)
def eyebrow_title(y, eyebrow, title, sub=None, x=None, anchor="middle", width=900):
    x = W / 2 if x is None else x
    out = T(x, y, eyebrow.upper(), 15, "I", 600, A1, anchor, ls=3) + T(x, y + 54, title, 44, "D", 700, "#ffffff", anchor, ls=-0.5)
    if sub: out += para(x, y + 96, sub, 19, width, 28, "#93a7bb", anchor)
    return out

# 1. top bar: the app icon and name on the left, the version on the right (a link to the releases)
TB = 112; tb = appicon(80, 26, 60) + T(158, 0, spec["name"], 40, "D", 700, "#ffffff", ls=-0.5, vcenter=56)
vl = "VERSION " + VERSION; vw = measure(vl, 15, "I", 700, 1.6) + 88; vx = W - 80 - vw
tb += f'<rect x="{vx:.1f}" y="33" width="{vw:.1f}" height="46" rx="23" fill="#0f1822"/><rect x="{vx+1:.1f}" y="34" width="{vw-2:.1f}" height="44" rx="22" fill="none" stroke="url(#accd)" stroke-width="2"/>'
tb += f'<circle cx="{vx+24:.1f}" cy="56" r="5" fill="{A1}"/>' + T(vx + 40, 0, vl, 15, "I", 700, "#ffffff", ls=1.6, vcenter=56) + T(vx + vw - 24, 0, "→", 16, "I", 600, A1, "middle", vcenter=57)
full = p.panel(W, TB, tb, top=True, glow=False)
m_ = re.search(r'viewBox="0 0 (\d+) (\d+)" width="\d+" height="\d+"', full); TBH = int(m_.group(2))
save("top-left", full.replace(m_.group(0), f'viewBox="0 0 {W//2} {TBH}" width="{W//2}" height="{TBH}"', 1))
save("top-right", full.replace(m_.group(0), f'viewBox="{W//2} 0 {W//2} {TBH}" width="{W//2}" height="{TBH}"', 1))

# 1b. hero: headline, line, the systems it runs on, and the app
h = spec["hero"]; body = ""
for i, line in enumerate(h["headline"]): body += T(W / 2, 96 + i * 72, line, 64, "D", 700, "#ffffff", "middle", ls=-1.5)
y = 96 + len(h["headline"]) * 72 - 10
lines = wrap(h["sub"], 21, 900); body += para(W / 2, y, h["sub"], 21, 900, 32, "#9fb2c5", "middle"); y += 32 * len(lines) + 30
tw_, th_, gp = 210, 84, 18; tot = len(h["systems"]) * tw_ + (len(h["systems"]) - 1) * gp; x = W / 2 - tot / 2
for name_, icon_ in h["systems"]:
    body += f'<rect x="{x:.1f}" y="{y}" width="{tw_}" height="{th_}" rx="20" fill="url(#card)"/><rect x="{x+1:.1f}" y="{y+1}" width="{tw_-2}" height="{th_-2}" rx="19" fill="none" stroke="url(#accd)" stroke-opacity="0.55" stroke-width="1.5"/>'
    osf = os.path.join(HERE, "icons", "os", name_.lower() + ".svg"); osp = osf[:-4] + ".png"
    if os.path.exists(osp):        # the owner's logo file
        import base64 as _b64
        d64 = _b64.b64encode(open(osp, "rb").read()).decode()
        mid_ = "osm" + name_.lower()     # the logo's shape, filled with the buttons' own gradient
        body += (f'<rect x="{x+18}" y="{y+18}" width="48" height="48" rx="12" fill="{A2}" fill-opacity="0.12"/>'
                 f'<defs><mask id="{mid_}" maskUnits="userSpaceOnUse" x="{x+26}" y="{y+26}" width="32" height="32" style="mask-type:alpha">'
                 f'<image x="{x+26}" y="{y+26}" width="32" height="32" href="data:image/png;base64,{d64}"/></mask></defs>'
                 f'<rect x="{x+26}" y="{y+26}" width="32" height="32" fill="url(#accd)" mask="url(#{mid_})"/>')
    elif os.path.exists(osf):
        o_ = open(osf).read(); vb_ = re.search(r'viewBox="([^"]+)"', o_).group(1); in_ = o_[o_.index('>', o_.index('<svg')) + 1: o_.rindex('</svg>')]
        body += f'<rect x="{x+18}" y="{y+18}" width="48" height="48" rx="12" fill="{A2}" fill-opacity="0.12"/><svg x="{x+28}" y="{y+28}" width="28" height="28" viewBox="{vb_}">{in_}</svg>'
    else: body += p.icon(x + 18, y + 18, ib(icon_), 48)
    body += T(x + 82, 0, name_, 21, "D", 700, "#ffffff", vcenter=y + th_ / 2)
    x += tw_ + gp
y += th_ + 56
win, wh = p.window(80, y, W - 160, R(h["shot"]), h["shot_title"], fade=True, h=560)
body += f'<ellipse cx="{W/2}" cy="{y+40}" rx="520" ry="60" fill="{A2}" fill-opacity="0.16" filter="url(#shadow)"/>' + win
save("hero", p.panel(W, y + 572, body, divider=False))

# 2. buttons, as three slices of one strip
BW = [427, 426, 427]; BH = 112; OX = [0, 427, 853]
for (slug, label, prim), bw, side, ox in zip(spec["buttons"], BW, ("right", "center", "left"), OX):
    tw = measure(label, 19, "I", 600); w = tw + 100; H = 60
    bx = {"right": bw - w - 10, "center": (bw - w) / 2, "left": 10}[side]; by = (BH - H) / 2
    b = (f'<rect x="{bx:.1f}" y="{by}" width="{w:.1f}" height="{H}" rx="30" fill="url(#accd)"/>' if prim else
         f'<rect x="{bx:.1f}" y="{by}" width="{w:.1f}" height="{H}" rx="30" fill="#0f1822"/><rect x="{bx+1:.1f}" y="{by+1}" width="{w-2:.1f}" height="{H-2}" rx="29" fill="none" stroke="url(#accd)" stroke-width="2"/>')
    b += T(bx + 32 + tw / 2, 0, label, 19, "I", 600, "#06101a" if prim else "#ffffff", "middle", vcenter=by + H / 2)
    b += T(bx + w - 42, 0, "→", 19, "I", 600, "#06101a" if prim else A1, "middle", vcenter=by + H / 2 + 1)
    save(f"btn-{slug}", p.panel(bw, BH, b, divider=False, glow=False, ox=ox))

# 3. features
f = spec["features"]; body = eyebrow_title(96, f["eyebrow"], f["title"], f.get("sub"))
top = 236; L = 48; G = 20; big_w = 724; small_w = W - 2 * L - big_w - G
b = f["big"]; body += p.card(L, top, big_w, 440)
body += p.icon(L + 36, top + 36, ib(b["icon"])) + T(L + 36, top + 128, b["title"], 28, "D", 700) + para(L + 36, top + 162, b["text"], 17, big_w - 72, 26)
data, (iw, ih) = jpeg(R(b["shot"]), box=tuple(b["crop"]), width=1300)
iy = top + 162 + 26 * len(wrap(b["text"], 17, big_w - 72)) + 18; iwid = big_w - 72; ihh = 440 - (iy - top)
body += f'<defs><clipPath id="bc"><rect x="{L+36}" y="{iy}" width="{iwid}" height="{ihh}" rx="12"/></clipPath><mask id="bm"><rect x="{L+36}" y="{iy}" width="{iwid}" height="{ihh}" fill="url(#fadeb)"/></mask></defs>'
body += f'<g mask="url(#bm)"><g clip-path="url(#bc)"><image x="{L+36}" y="{iy}" width="{iwid}" height="{iwid*ih/iw:.0f}" preserveAspectRatio="xMidYMin slice" href="{data}"/></g><rect x="{L+36.75}" y="{iy+0.75}" width="{iwid-1.5}" height="{ihh}" rx="11" fill="none" stroke="#ffffff" stroke-opacity="0.14" stroke-width="1.5"/></g>'
for i, c in enumerate(f["side"]):
    x0, y0 = L + big_w + G, top + i * 220
    body += p.card(x0, y0, small_w, 200) + p.icon(x0 + 30, y0 + 30, ib(c["icon"]), 46) + T(x0 + 30, y0 + 112, c["title"], 22, "D", 700) + para(x0 + 30, y0 + 140, c["text"], 15.5, small_w - 60, 23, maxl=2)
row_y = top + 460; sw = (W - 2 * L - 2 * G) / 3
for i, c in enumerate(f["row"]):
    x0 = L + i * (sw + G)
    body += p.card(x0, row_y, sw, 210) + p.icon(x0 + 30, row_y + 30, ib(c["icon"]), 46) + T(x0 + 30, row_y + 112, c["title"], 22, "D", 700) + para(x0 + 30, row_y + 140, c["text"], 15.5, sw - 60, 23, maxl=3)
save("features", p.panel(W, row_y + 210 + 40, body))

# 4. steps
st = spec["steps"]; body = eyebrow_title(96, st["eyebrow"], st["title"])
top = 200; sw = (W - 2 * 48 - 2 * 20) / 3
body += f'<line x1="{48+sw/2}" y1="{top+56}" x2="{W-48-sw/2}" y2="{top+56}" stroke="url(#acc)" stroke-width="2" stroke-dasharray="2 10" stroke-linecap="round" opacity="0.7"/>'
for i, (t, x) in enumerate(st["items"]):
    cx = 48 + i * (sw + 20) + sw / 2
    body += f'<circle cx="{cx}" cy="{top+56}" r="34" fill="#080d14"/><circle cx="{cx}" cy="{top+56}" r="30" fill="url(#accd)"/>' + T(cx, 0, str(i + 1), 28, "D", 700, "#06101a", "middle", vcenter=top + 56)
    body += T(cx, top + 136, t, 24, "D", 700, "#ffffff", "middle") + para(cx, top + 170, x, 16.5, sw - 40, 25, anchor="middle", maxl=3)
save("steps", p.panel(W, top + 260, body))

# 5. hardware tables
def matrix(name, m):
    body = eyebrow_title(96, m["eyebrow"], m["title"], m.get("sub"))
    top = 204 + (40 if m.get("sub") else 0); first = m["first"]; cols = m["cols"]; cw = (W - 64 - first) / len(cols)
    xs = [first + cw * i + cw / 2 for i in range(len(cols))]
    for x, c in zip(xs, cols): body += T(x, top, c, 16, "I", 600, "#8ea3b7", "middle", ls=0.5)
    y = top + 24
    for r, (nm, sub, vals) in enumerate(m["rows"]):
        body += p.card(40, y, W - 80, 68, 16) if r % 2 == 0 else ""
        if sub: body += T(68, y + 31, nm, 19, "I", 600) + T(68, y + 53, sub, 14.5, "I", 400, "#7f93a7")
        else: body += T(68, 0, nm, 19, "I", 600, vcenter=y + 34)
        for x, v in zip(xs, vals):
            if v == "✓": body += p.check(x, y + 34, 13)
            elif v == "": body += p.dot(x, y + 34)
            else: body += p.check(x, y + 25, 11) + T(x, y + 56, v, 13, "I", 500, "#9fb2c5", "middle")
        y += 74
    if m.get("note"): body += T(68, y + 30, m["note"], 15, "I", 400, "#7f93a7"); y += 40
    save(name, p.panel(W, y + 36, body))
m0 = spec["matrices"][0]; body = eyebrow_title(96, m0["eyebrow"], m0["title"], m0.get("sub"))
t_, th_ = radio_table(p, 40, 204, W - 80, spec["radio_rows"], (lambda r_: ib(r_[len(spec.get("radio_cols") or RADIO_COLS)] if len(r_) > len(spec.get("radio_cols") or RADIO_COLS) else spec.get("radio_icon", "radio"))), A1, spec.get("radio_cols"), spec.get("radio_fr")); body += t_
save("hardware", p.panel(W, 204 + th_ + 64, body))

# 6. builder showcase
sc = spec["showcase"]; body = ""; L = 64
win, wh = p.window(560, 84, 660, R(sc["shot"]), sc["shot_title"], chrome=sc.get("chrome", True))
lines = []
lines.append(T(L, 0, sc["eyebrow"].upper(), 15, "I", 600, A1, ls=3))
block = 26 + 52 * len(sc["title"]) + 10 + 28 * len(wrap(sc["text"], 18, 440)) + 26 + 40 * len(sc["bullets"])
y = 84 + wh / 2 - block / 2 + 12
body += T(L, y, sc["eyebrow"].upper(), 15, "I", 600, A1, ls=3); y += 56
for i, l in enumerate(sc["title"]): body += T(L, y + i * 52, l, 44, "D", 700, ls=-0.5)
y += 52 * (len(sc["title"]) - 1) + 44
body += para(L, y, sc["text"], 18, 440, 28); y += 28 * len(wrap(sc["text"], 18, 440)) + 30
for bl in sc["bullets"]:
    body += p.check(L + 12, y - 6, 12) + T(L + 36, y, bl, 17, "I", 500, "#d5e0ea"); y += 40
body += win
save("showcase", p.panel(W, 84 + wh + 84, body))

# 7. test results
s2 = spec["status"]; body = eyebrow_title(96, s2["eyebrow"], s2["title"]); top = 190; n = len(s2["items"]); cw = (W - 96 - (n - 1) * 20) / n
lines = max(2, *(len(wrap(sub, 15.5, cw - 64)) for _, _, sub in s2["items"]))   # every card tall enough for the longest text
ch = 220 + (lines - 2) * 23
for i, (big, lab, sub) in enumerate(s2["items"]):
    x0 = 48 + i * (cw + 20)
    body += p.card(x0, top, cw, ch) + T(x0 + 32, top + 92, big, 64, "D", 700, "url(#accd)", ls=-1) + T(x0 + 32, top + 134, lab, 20, "D", 700) + para(x0 + 32, top + 164, sub, 15.5, cw - 64, 23, maxl=lines)
save("status", p.panel(W, top + ch + 40, body))

# 8. guides: a title strip, then rows cut in two halves so each guide links on its own
d = spec["docs"]; save("docs", p.panel(W, 190, eyebrow_title(96, d["eyebrow"], d["title"], d.get("sub"))))
CH = 168
for i, (slug, icon, t, x) in enumerate(d["items"]):
    left = i % 2 == 0; HW = 640; cx0 = 48 if left else 10; cw = 582
    body = p.card(cx0, 4, cw, CH - 28, 22) + p.icon(cx0 + 28, 4 + (CH - 28) / 2 - 26, ib(icon), 52)
    body += T(cx0 + 104, 4 + (CH - 28) / 2 - 6, t, 22, "D", 700) + para(cx0 + 104, 4 + (CH - 28) / 2 + 22, x, 15, cw - 190, 21, maxl=2)
    body += f'<circle cx="{cx0+cw-44}" cy="{4+(CH-28)/2}" r="20" fill="#ffffff" fill-opacity="0.06"/>' + T(cx0 + cw - 44, 0, "→", 19, "I", 600, A1, "middle", vcenter=4 + (CH - 28) / 2 + 1)
    save(f"doc-{slug}", p.panel(HW, CH, body, divider=False, glow=False, ox=0 if left else 640))

# 9. contributors
c = spec["contributors"]; body = eyebrow_title(96, c["eyebrow"], c["title"], c.get("sub"))
top = 196; n = len(c["people"]); cw = (W - 96 - (n - 1) * 20) / n
for i, (ini, name, role, detail) in enumerate(c["people"]):
    x0 = 48 + i * (cw + 20)
    body += p.card(x0, top, cw, 196)
    body += f'<circle cx="{x0+70}" cy="{top+70}" r="38" fill="url(#accd)"/>' + T(x0 + 70, 0, ini, 28, "D", 700, "#06101a", "middle", vcenter=top + 70)
    body += T(x0 + 128, top + 62, name, 26, "D", 700) + T(x0 + 128, top + 92, role.upper(), 13, "I", 600, A1, ls=2)
    body += para(x0 + 40, top + 146, detail, 16, cw - 70, 24, maxl=2)
save("contributors", p.panel(W, top + 236, body))

# 10. acknowledgments: the projects, grouped by what they gave
a = spec["acks"]; body = eyebrow_title(96, a["eyebrow"], a["title"], a.get("sub"))
top = 236; cols = 3; G = 18; cw = (W - 96 - (cols - 1) * G) / cols
def chip_rows(names, width):
    rows_, cur, cw_ = [], [], 0
    for n_ in names:
        w_ = measure(n_, 14, "I", 600) + 28
        if cur and cw_ + w_ > width: rows_.append(cur); cur, cw_ = [], 0
        cur.append((n_, w_)); cw_ += w_ + 8
    return rows_ + [cur]
hs = [96 + len(chip_rows(g[2], cw - 48)) * 40 for g in a["groups"]]
for r0 in range(0, len(a["groups"]), cols):
    rh = max(hs[r0:r0 + cols]); y0 = top + sum(max(hs[i:i + cols]) + G for i in range(0, r0, cols))
    for j, (icon, title, names) in enumerate(a["groups"][r0:r0 + cols]):
        x0 = 48 + j * (cw + G); body += p.card(x0, y0, cw, rh, 18) + p.icon(x0 + 22, y0 + 20, ib(icon), 44) + T(x0 + 80, 0, title, 19, "D", 700, vcenter=y0 + 42)
        yy = y0 + 84
        for row in chip_rows(names, cw - 48):
            xx = x0 + 24
            for n_, w_ in row:
                body += f'<rect x="{xx:.1f}" y="{yy}" width="{w_:.1f}" height="30" rx="15" fill="{A2}" fill-opacity="0.10" stroke="{A1}" stroke-opacity="0.30"/>' + T(xx + w_ / 2, 0, n_, 14, "I", 600, "#d5e0ea", "middle", vcenter=yy + 15); xx += w_ + 8
            yy += 40
yE = top + sum(max(hs[i:i + cols]) + G for i in range(0, len(a["groups"]), cols))
body += T(W / 2, yE + 26, a["more"], 16, "I", 600, A1, "middle")
save("acknowledgments", p.panel(W, yE + 64, body))

# 11. footer
FOOT_LINKS = [("download", "RELEASES", "../../releases"), ("warning", "REPORT A PROBLEM", "../../issues"),
              ("key", spec["footer"]["license"].upper() + " LICENSE", "LICENSE"), ("package", "THIRD-PARTY FILES", "docs/THIRD_PARTY.md")]
for i, (svg_, lk, alt, wp) in enumerate(footer_slices(p, W, A1, HERE, FOOT_LINKS, credit=spec["footer"]["credit"])):
    save(f"footer{i}", svg_)

# guide page header strips
os.makedirs(R("docs/assets/headers"), exist_ok=True)
for slug, title in spec["pages"]:
    body = appicon(48, 36, 88) + T(164, 74, spec["name"].upper() + "  ·  DOCUMENTATION", 15, "I", 600, A1, ls=3) + T(162, 122, title, 46, "D", 700, ls=-0.5)
    open(R(f"docs/assets/headers/{slug}.svg"), "w").write(p.panel(W, 160, body, top=True, bottom=True, r=24))
print("README graphics drawn for version", VERSION)
