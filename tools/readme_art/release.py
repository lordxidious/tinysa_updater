"""Draws the release-notes panels for one version into docs/assets/release/<version> from release.json.
Run: python tools/readme_art/release.py   (needs Pillow, fontTools and uharfbuzz)"""
import sys, os, re, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from design import *
from theme import light
spec = json.load(open(os.path.join(HERE, "readme.json"))); rel = json.load(open(os.path.join(HERE, "release.json")))
def R(p_): return os.path.join(ROOT, p_)
V = rel["version"]; A1, A2, A3 = spec["a1"], spec["a2"], spec["a3"]; p = P(A1, A2, A3); W = 1280
OUT = R(f"docs/assets/release/{V}"); os.makedirs(OUT, exist_ok=True)
def ib(name):
    s = open(os.path.join(HERE, "icons", name + ".svg")).read()
    return re.search(r'<g fill="none"[^>]*>(.*?)</g>', s, re.S).group(1)
def save(name, svg):
    open(f"{OUT}/{name}.svg", "w").write(svg); open(f"{OUT}/{name}-light.svg", "w").write(light(svg))
def eyebrow_title(y, eyebrow, title, sub=None):
    out = T(W / 2, y, eyebrow.upper(), 15, "I", 600, A1, "middle", ls=3) + T(W / 2, y + 54, title, 44, "D", 700, "#ffffff", "middle", ls=-0.5)
    if sub: out += para(W / 2, y + 96, sub, 19, 900, 28, "#93a7bb", "middle")
    return out
def cards(top, items, cols, h=None):
    L = 48; G = 20; cw = (W - 2 * L - (cols - 1) * G) / cols; body = ""; y = top
    for r0 in range(0, len(items), cols):
        row = items[r0:r0 + cols]
        rh = h or max(150 + 23 * max(0, len(wrap(c["text"], 15.5, cw - 60)) - 1) for c in row)
        x0s = [L + (cols - len(row)) * (cw + G) / 2 + j * (cw + G) for j in range(len(row))]
        for x0, c in zip(x0s, row):
            body += p.card(x0, y, cw, rh) + p.icon(x0 + 30, y + 30, ib(c["icon"]), 46) + T(x0 + 92, 0, c["title"], 22, "D", 700, vcenter=y + 53)
            body += para(x0 + 30, y + 112, c["text"], 15.5, cw - 60, 23, maxl=6)
        y += rh + G
    return body, y

# 1. hero: the version, one line, the app
h = rel["hero"]; body = T(W / 2, 96, h["eyebrow"].upper(), 15, "I", 600, A1, "middle", ls=3)
for i, line in enumerate(h["headline"]): body += T(W / 2, 168 + i * 72, line, 64, "D", 700, "#ffffff", "middle", ls=-1.5)
y = 168 + len(h["headline"]) * 72 - 10
body += para(W / 2, y, h["sub"], 21, 920, 32, "#9fb2c5", "middle"); y += 32 * len(wrap(h["sub"], 21, 920)) + 40
win, wh = p.window(80, y, W - 160, R(h["shot"]), h["shot_title"], fade=True, h=560)
body += f'<ellipse cx="{W/2}" cy="{y+40}" rx="520" ry="60" fill="{A2}" fill-opacity="0.16" filter="url(#shadow)"/>' + win
save("hero", p.panel(W, y + 572, body, divider=False))

# 2. sections of cards
for key in ("new", "changed"):
    s_ = rel[key]; body = eyebrow_title(96, s_["eyebrow"], s_["title"], s_.get("sub"))
    b_, y = cards(236 if s_.get("sub") else 196, s_["items"], s_.get("cols", 3)); body += b_
    save(key, p.panel(W, y + 24, body))

# 3. tested: big numbers
s2 = rel["tested"]; body = eyebrow_title(96, s2["eyebrow"], s2["title"]); top = 190; n = len(s2["items"]); cw = (W - 96 - (n - 1) * 20) / n
ch = 220
for i, (big, lab, sub) in enumerate(s2["items"]):
    x0 = 48 + i * (cw + 20)
    body += p.card(x0, top, cw, ch) + T(x0 + 32, top + 92, big, 64, "D", 700, "url(#accd)", ls=-1) + T(x0 + 32, top + 134, lab, 20, "D", 700) + para(x0 + 32, top + 164, sub, 15.5, cw - 64, 23, maxl=2)
save("tested", p.panel(W, top + ch + 40, body))

# 4. install: three steps
st = rel["install"]; body = eyebrow_title(96, st["eyebrow"], st["title"])
top = 200; sw = (W - 2 * 48 - 2 * 20) / 3
body += f'<line x1="{48+sw/2}" y1="{top+56}" x2="{W-48-sw/2}" y2="{top+56}" stroke="url(#acc)" stroke-width="2" stroke-dasharray="2 10" stroke-linecap="round" opacity="0.7"/>'
for i, (t, x) in enumerate(st["items"]):
    cx = 48 + i * (sw + 20) + sw / 2
    body += f'<circle cx="{cx}" cy="{top+56}" r="34" fill="#080d14"/><circle cx="{cx}" cy="{top+56}" r="30" fill="url(#accd)"/>' + T(cx, 0, str(i + 1), 28, "D", 700, "#06101a", "middle", vcenter=top + 56)
    body += T(cx, top + 136, t, 24, "D", 700, "#ffffff", "middle") + para(cx, top + 170, x, 16.5, sw - 40, 25, anchor="middle", maxl=3)
body += para(W / 2, top + 260, st["note"], 16, 1000, 24, "#7f93a7", "middle")
save("install", p.panel(W, top + 300, body))

# 5. the markdown that shows them, for the release description
RAW = "https://raw.githubusercontent.com/lordxidious/tinysa_updater/main/"
D = f"docs/assets/release/{V}/"; DS = "docs/assets/design/"
import hashlib
def bust(path_):                       # the file's own hash in the address, so GitHub's image cache shows a new picture at once
    return hashlib.sha256(open(R(path_), "rb").read()).hexdigest()[:10]
def pic(path, alt, w="100%", link=None):
    lp = path[:-4] + "-light.svg"
    i = (f'<picture><source media="(prefers-color-scheme: light)" srcset="{RAW}{lp}?v={bust(lp)}">'
         f'<img src="{RAW}{path}?v={bust(path)}" alt="{alt}" width="{w}" align="top"></picture>')
    return f'<a href="{link}">{i}</a>' if link else i
REPO = "https://github.com/lordxidious/tinysa_updater"
parts = [pic(DS + "top-left.svg", "tinySA Updater", "50%"), pic(DS + "top-right.svg", f"Version {V}", "50%", REPO + "/releases"),
         pic(D + "hero.svg", " ".join(h["headline"]) + ". " + h["sub"]),
         pic(D + "new.svg", rel["new"]["title"] + ": " + "; ".join(f'{c["title"]}, {c["text"]}' for c in rel["new"]["items"])),
         pic(D + "changed.svg", rel["changed"]["title"] + ": " + "; ".join(f'{c["title"]}, {c["text"]}' for c in rel["changed"]["items"])),
         pic(D + "tested.svg", "Tested: " + "; ".join(f"{a} {b}, {c}" for a, b, c in s2["items"])),
         pic(D + "install.svg", "Install: " + "; ".join(f"{a}, {b}" for a, b in st["items"]))]
fl = [("RELEASES", REPO + "/releases"), ("REPORT A PROBLEM", REPO + "/issues"), ("GPL-3.0 LICENSE", REPO + "/blob/main/LICENSE"), ("THIRD-PARTY FILES", REPO + "/blob/main/docs/THIRD_PARTY.md")]
for i, ((lab, url), w_) in enumerate(zip(fl, ("28.477%", "21.523%", "21.523%", "28.477%"))): parts.append(pic(DS + f"footer{i}.svg", lab.title(), w_, url))
parts.append(pic(DS + "footer4.svg", spec["footer"]["credit"].replace("  ·  ", ", ")))
open(os.path.join(OUT, "RELEASE.md"), "w").write('<p align="center">' + "".join(parts) + "</p>\n")
print("Release panels drawn for", V)
