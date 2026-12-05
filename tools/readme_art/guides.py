"""Draws each guide in docs/ from its source in tools/readme_art/guides/, as one continuous designed page.
Edit the source file, then run: python tools/readme_art/guides.py
Needs Pillow, fontTools and uharfbuzz."""
from PIL import Image
import sys, os, re, json, glob, html as H
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from design import *
from theme import picture
spec = json.load(open(os.path.join(HERE, "readme.json")))
A1, A2, A3 = spec["a1"], spec["a2"], spec["a3"]; p = P(A1, A2, A3); W = 1280; L = 96; CW = W - 2 * L
OUT = os.path.join(ROOT, "docs", "assets", "guides"); os.makedirs(OUT, exist_ok=True)
for old in glob.glob(OUT + "/*.svg"): os.remove(old)
PAGES = [(slug.upper(), title) for slug, title in spec["pages"]]
BODY, LH = 18, 30
MONO = ("I", 600)

def appicon(x, y, size):
    s = open(os.path.join(ROOT, spec["appicon"])).read()
    vb = re.search(r'viewBox="([^"]+)"', s).group(1)
    body = s[s.index('>', s.index('<svg')) + 1: s.rindex('</svg>')]
    for i in set(re.findall(r'id="([^"]+)"', body)):
        body = body.replace('id="%s"' % i, 'id="ai_%s"' % i).replace('url(#%s)' % i, 'url(#ai_%s)' % i)
    return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="{vb}">{body}</svg>'

# ---------- inline text ----------
def runs(text):
    """Split markdown inline text into (text, style, link) runs."""
    out = []; text = H.unescape(text)
    for m in re.finditer(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)|([^*`\[]+|[*`\[])", text):
        if m.group(1) is not None:
            for r in runs(m.group(1)): out.append((r[0], "b" if r[1] == "n" else r[1], r[2]))
        elif m.group(2) is not None: out.append((m.group(2), "c", None))
        elif m.group(3) is not None:
            for r in runs(m.group(3)): out.append((r[0], "l" if r[1] == "n" else r[1], m.group(4)))
        else: out.append((m.group(5), "n", None))
    return out
def fontof(style, size):
    return {"n": ("I", 400, size), "b": ("I", 600, size), "l": ("I", 500, size), "c": ("I", 600, size * 0.94)}[style]
def colorof(style, base):
    return {"n": base, "b": "#ffffff", "l": A1, "c": "#e8fff8"}[style]
def wrap_runs(rs, size, width):
    words = []
    for t, st, ln in rs:
        parts = re.split(r"( )", t) if st != "c" else [t]
        for part in parts:
            if part == "": continue
            words.append((part, st, ln))
    lines, cur, cw = [], [], 0
    for w in words:
        fam, wt, sz = fontof(w[1], size); ww = measure(w[0], sz, fam, wt) + (12 if w[1] == "c" else 0)
        if w[0] == " ":
            if cur: cur.append(w); cw += ww
            continue
        if cw + ww > width and cur:
            while cur and cur[-1][0] == " ": cw -= measure(" ", size); cur.pop()
            lines.append(cur); cur, cw = [], 0
        cur.append(w); cw += ww
    if cur: lines.append(cur)
    return lines
def draw_line(x, y, line, size, base="#a9bccd", anchor="start"):
    out = ""; widths = []
    for t, st, ln in line:
        fam, wt, sz = fontof(st, size); widths.append(measure(t, sz, fam, wt) + (12 if st == "c" else 0))
    if anchor == "middle": x -= sum(widths) / 2
    for (t, st, ln), w in zip(line, widths):
        fam, wt, sz = fontof(st, size)
        if st == "c":
            out += f'<rect x="{x:.1f}" y="{y - size * 0.98:.1f}" width="{w:.1f}" height="{size * 1.42:.1f}" rx="{size*0.71:.1f}" fill="{A2}" fill-opacity="0.16" stroke="{A1}" stroke-opacity="0.35"/>' + T(x + 6, y, t, sz, fam, wt, colorof(st, base))
        elif t != " ":
            out += T(x, y, t, sz, fam, wt, colorof(st, base))
            if st == "l": out += f'<rect x="{x:.1f}" y="{y + 4:.1f}" width="{w:.1f}" height="1.5" fill="{A1}" fill-opacity="0.45"/>'
        x += w
    return out
def rich(x, y, text, size, width, lh, base="#a9bccd", anchor="start"):
    lines = wrap_runs(runs(text), size, width)
    return "".join(draw_line(x, y + i * lh, l, size, base, anchor) for i, l in enumerate(lines)), len(lines)
ICONMAP = [("windows", "app"), ("mac", "app"), ("linux", "terminal"), ("android", "phone"), ("phone", "phone"), ("download", "download"),
    ("display", "eye"), ("gain", "spectrum"), ("location", "map"), ("map", "map"), ("gps", "map"), ("driver", "chip"), ("radio", "radio"),
    ("rtl", "radio"), ("hackrf", "radio"), ("b200", "radio"), ("bladerf", "radio"), ("uhd", "chip"), ("winusb", "usb"), ("usb", "usb"),
    ("bluetooth", "tracker"), ("tracker", "tracker"), ("monitor", "monitor"), ("native", "wifi"), ("wi-fi", "wifi"), ("wifi", "wifi"),
    ("channel", "channels"), ("capture", "monitor"), ("signal", "spectrum"), ("notification", "info"), ("startup", "bolt"), ("session", "folder"),
    ("log", "report"), ("report", "report"), ("save", "folder"), ("file", "folder"), ("folder", "folder"), ("record", "spectrum"),
    ("control", "gear"), ("two radios", "radio"), ("screen", "app"), ("pop", "app"), ("table", "book"), ("shortwave", "broadcast"),
    ("system", "gear"), ("row", "book"), ("play", "spectrum"), ("encrypt", "lock"), ("frequenc", "spectrum"), ("famil", "key"),
    ("dup", "key"), ("id", "key"), ("unknown", "info"), ("test", "test"), ("build", "build"), ("python", "terminal"), ("security", "lock"),
    ("approximate", "info"), ("automated", "test"), ("hardware", "chip"), ("not yet", "warning"), ("setting", "gear"), ("", "info")]
def pick_icon(text):
    t = text.lower()
    if re.match(r"(no |not |never|it never|headers, not)", t): return "no"
    for k, v in ICONMAP:
        if k in t and os.path.exists(os.path.join(HERE, "icons", v + ".svg")): return v
    return "info"
def ib(name):
    s_ = open(os.path.join(HERE, "icons", name + ".svg")).read()
    return re.search(r'<g fill="none"[^>]*>(.*?)</g>', s_, re.S).group(1)
def plain(t): return H.unescape(re.sub(r"\*\*|`|\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1) or "", t))
def links_in(text): return [(H.unescape(re.sub(r"[*`]", "", a)), b) for a, b in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", text)]

# ---------- blocks ----------
def parse(md):
    lines = md.split("\n"); i = 0; blocks = []
    while i < len(lines):
        l = lines[i]
        if not l.strip(): i += 1; continue
        if l.startswith("### "): blocks.append(("h3", l[4:].strip())); i += 1; continue
        if l.startswith("```"):
            j = i + 1; code = []; lang = l[3:].strip()
            while j < len(lines) and not lines[j].startswith("```"): code.append(lines[j]); j += 1
            blocks.append(("code", code, lang)); i = j + 1; continue
        if l.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells): rows.append(cells)
                i += 1
            blocks.append(("table", rows)); continue
        if l.startswith(">"):
            q = []
            while i < len(lines) and lines[i].startswith(">"): q.append(lines[i].lstrip("> ").rstrip()); i += 1
            kind = "NOTE"
            if q and re.fullmatch(r"\[!(\w+)\]", q[0]): kind = q[0][2:-1]; q = q[1:]
            blocks.append(("callout", kind, " ".join(q))); continue
        if "<img" in l or l.strip().startswith("<p"):
            j = i; chunk = ""
            while j < len(lines) and lines[j].strip(): chunk += lines[j]; j += 1
            m = re.search(r'src="([^"]+)"', chunk); a = re.search(r'alt="([^"]*)"', chunk)
            if m: blocks.append(("img", m.group(1), a.group(1) if a else ""))
            i = j; continue
        if re.match(r"\s*([-*]|\d+\.) ", l):
            items = []; num = bool(re.match(r"\s*\d+\. ", l))
            while i < len(lines) and lines[i].strip() and (re.match(r"\s*([-*]|\d+\.) ", lines[i]) or lines[i].startswith("  ")):
                if re.match(r"\s*([-*]|\d+\.) ", lines[i]): items.append(re.sub(r"^\s*([-*]|\d+\.) ", "", lines[i]))
                else: items[-1] += " " + lines[i].strip()
                i += 1
            blocks.append(("list", num, items)); continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"(### |```|\||>|\s*([-*]|\d+\.) |<p)", lines[i]) and "<img" not in lines[i]:
            para.append(lines[i].strip()); i += 1
        blocks.append(("p", " ".join(para)))
    return blocks

def card_grid(items, y, cols=2, icons=True):
    """items: list of (title, text, chip). Cards with an icon, a title, an optional chip and wrapped text."""
    G = 20; cw = (CW - G * (cols - 1)) / cols; out = ""; rowh = []
    lay = []
    items = [(t, (plain(chip) + (" · " + x if x else "")) if chip and len(plain(chip)) > 30 else x, chip if chip and len(plain(chip)) <= 30 else None) for t, x, chip in items]
    for t, x, chip in items:
        tx = 28 + (64 if icons else 0)
        tl = wrap_runs(runs(t), 19, cw - tx - 24)
        xl = wrap_runs(runs(x), 16, cw - tx - 24) if x else []
        h = 28 + 26 * len(tl) + (40 if chip else 6) + 25 * len(xl) + 22
        lay.append((tl, xl, chip, max(h, 104 if icons else 80)))
    i = 0; yy = y
    while i < len(lay):
        row = lay[i:i + cols]; rh = max(r[3] for r in row)
        for j, (tl, xl, chip, h) in enumerate(row):
            x0 = L + j * (cw + G); tx = x0 + 28 + (64 if icons else 0)
            out += p.card(x0, yy, cw, rh, 18)
            if icons: out += p.icon(x0 + 24, yy + 24, ib(pick_icon(plain(items[i + j][0]) + " " + plain(items[i + j][1] or ""))), 44)
            ty = yy + 44
            for ln in tl: out += draw_line(tx, ty, [(t_, "b" if st == "n" else st, lk) for t_, st, lk in ln], 19, "#ffffff"); ty += 26
            if chip:
                cr = runs(chip); cwid = sum(measure(t_, 15 * 0.88 if st == "c" else 15, *(fontof(st, 15)[:2])) for t_, st, _ in cr) + 24
                out += f'<rect x="{tx:.1f}" y="{ty-10:.1f}" width="{min(cwid, cw-tx+x0-24):.1f}" height="30" rx="15" fill="{A2}" fill-opacity="0.12" stroke="{A1}" stroke-opacity="0.3"/>'
                out += draw_line(tx + 12, ty + 10, [(t_, "n" if st == "c" else st, lk) for t_, st, lk in cr], 15, "#d9f6ee"); ty += 36
            ty += 6
            for ln in xl: out += draw_line(tx, ty, ln, 16, "#a9bccd"); ty += 25
        yy += rh + G; i += cols
    return out, yy - y

def render_block(b, y, lead=False):
    """Returns (svg, height) for a block placed at y."""
    k = b[0]; out = ""
    if k == "h3":
        out += f'<rect x="{L}" y="{y + 10}" width="4" height="26" rx="2" fill="url(#accd)"/>' + T(L + 18, y + 32, b[1], 26, "D", 700)
        return out, 60
    if k == "p":
        m = re.match(r"\*\*(.+?)\*\*\s*(.*)", b[1])
        if m and m.group(2).strip() and not lead:
            t = m.group(1).strip().rstrip(".:")
            lines = wrap_runs(runs(m.group(2)), 17, CW - 120)
            hh = 70 + len(lines) * 28 + 14
            out += p.card(L, y, CW, hh, 18) + p.icon(L + 24, y + 24, ib(pick_icon(t)), 44) + T(L + 88, y + 52, t, 20, "D", 700)
            for i2, ln in enumerate(lines): out += draw_line(L + 88, y + 86 + i2 * 28, ln, 17, "#b8c8d6")
            return out, hh + 16
        if lead:
            s_, n = rich(L, y + 26, b[1], 21, 980, 34, "#c3d2df"); return s_, n * 34 + 22
        s_, n = rich(L, y + 22, b[1], BODY, CW, LH); return s_, n * LH + 14
    if k == "list":
        items = b[2]
        if b[1]:   # numbered: a vertical run of steps
            h = 0; ys = []
            for idx, it in enumerate(items):
                lines = wrap_runs(runs(it), BODY, CW - 140)
                ys.append((h, lines)); h += max(56, len(lines) * LH + 18) + 14
            out += f'<line x1="{L+28}" y1="{y+28}" x2="{L+28}" y2="{y+ys[-1][0]+28}" stroke="url(#acc)" stroke-width="2" stroke-dasharray="2 8" stroke-linecap="round" opacity="0.6"/>'
            for idx, (hh, lines) in enumerate(ys):
                out += f'<circle cx="{L+28}" cy="{y+hh+28}" r="24" fill="#080d14"/><circle cx="{L+28}" cy="{y+hh+28}" r="21" fill="url(#accd)"/>' + T(L + 28, 0, str(idx + 1), 18, "D", 700, "#06101a", "middle", vcenter=y + hh + 28)
                bh = max(56, len(lines) * LH + 18)
                out += p.card(L + 72, y + hh, CW - 72, bh, 16)
                for i2, ln in enumerate(lines): out += draw_line(L + 96, y + hh + 35 + i2 * LH, ln, BODY)
            return out, h + 8
        lab = [re.match(r"\*\*(.+?)\*\*:?\s*(.*)", it) for it in items]
        if sum(1 for m in lab if m) >= max(2, len(items) * 0.6):   # "**Name:** text" items become cards
            cards_ = [(m.group(1).rstrip(":"), m.group(2), None) for m in lab if m]
            out, h = card_grid(cards_, y, cols=2 if len(cards_) > 1 else 1)
            rest = [it for m, it in zip(lab, items) if not m]
            if rest:
                s2, h2 = render_block(("list", False, rest), y + h); out += s2; h += h2
            return out, h
        short = all(measure(plain(it), BODY) < CW / 2 - 70 for it in items) and len(items) >= 4
        if short:   # a two-column checklist
            half = (len(items) + 1) // 2; colw = CW / 2
            for idx, it in enumerate(items):
                c = idx // half; r = idx % half; x0 = L + c * colw; yy = y + r * 44
                out += p.check(x0 + 12, yy + 16, 11) + draw_line(x0 + 36, yy + 22, wrap_runs(runs(it), BODY, colw - 60)[0], BODY, "#d5e0ea")
            return out, half * 44 + 12
        h = 0
        for it in items:
            lines = wrap_runs(runs(it), BODY, CW - 44)
            out += p.check(L + 12, y + h + 16, 11)
            for i2, ln in enumerate(lines): out += draw_line(L + 40, y + h + 22 + i2 * LH, ln, BODY, "#c9d6e2")
            h += len(lines) * LH + 12
        return out, h + 8
    if k == "callout":
        s_, n = rich(L + 92, y + 62, b[2], 17, CW - 128, 28, "#c9d6e2")
        hh = max(96, 62 + n * 28 + 8)
        warn = b[1] in ("WARNING", "IMPORTANT")
        out += f'<rect x="{L}" y="{y}" width="{CW}" height="{hh}" rx="18" fill="{A2}" fill-opacity="0.08" stroke="{A1}" stroke-opacity="0.35"/>'
        out += p.icon(L + 24, y + 24, ib("warning" if warn else "info"), 44)
        out += T(L + 92, y + 36, b[1], 13, "I", 700, A1, ls=2.5) + s_
        return out, hh + 20
    if k == "code":
        lines = b[1]; lang = b[2] if len(b) > 2 else ""; size = 16
        defs_ = [re.match(r"^(\s*)(\S.*?)\s{2,}(\S.*)$", l) for l in lines]
        if lines and sum(1 for d_ in defs_ if d_) >= len(lines) * 0.7:   # "name   what it is" lines: a definition list
            ws_ = sorted(measure(d_.group(1).replace(" ", "  ") + d_.group(2), 15, "I", 600) for d_ in defs_ if d_)
            colw = ws_[int(len(ws_) * 0.85) - 1 if len(ws_) > 1 else 0] + 40
            colw = min(colw, CW * 0.48); out = ""; yy = y; nrow = 0
            for l, d_ in zip(lines, defs_):
                if not l.strip(): continue
                if d_:
                    ind = len(d_.group(1)) * 9; name, desc = d_.group(2), d_.group(3)
                else:
                    ind = (len(l) - len(l.lstrip())) * 9; name, desc = l.strip(), ""
                dl = wrap(desc, 16, CW - colw - 48) if desc else [""]
                below = measure(name, 15, "I", 600) + ind > colw - 24
                rh = 22 + 24 * len(dl) + 4 + (26 if below else 0)
                if nrow % 2 == 0: out += f'<rect x="{L}" y="{yy}" width="{CW}" height="{rh}" rx="10" fill="#ffffff" fill-opacity="0.035"/>'
                out += T(L + 20 + ind, yy + 30, name, 15, "I", 600, A1 if not ind else "#bfeee0")
                for i2, dd in enumerate(dl): out += T(L + 20 + colw, yy + 30 + (26 if below else 0) + i2 * 24, dd, 16, "I", 400, "#b8c8d6")
                yy += rh + 4; nrow += 1
            return out, yy - y + 12
        longest = max([measure(l, size, "M", 400) for l in lines] + [1])
        if longest > CW - 64: size = max(10.5, size * (CW - 64) / longest)
        lh = size * 1.7; bar = 40; hh = bar + 28 + lh * len(lines)
        out += f'<rect x="{L}" y="{y}" width="{CW}" height="{hh:.0f}" rx="16" fill="#03070c" stroke="#ffffff" stroke-opacity="0.12"/>'
        out += f'<path d="M{L} {y+16}a16 16 0 0 1 16-16H{L+CW-16}a16 16 0 0 1 16 16V{y+bar}H{L}Z" fill="#ffffff" fill-opacity="0.05"/>'
        out += "".join(f'<circle cx="{L+22+i*18}" cy="{y+bar/2}" r="5.5" fill="{c}"/>' for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")))
        out += T(L + CW / 2, 0, {"powershell": "PowerShell", "sh": "Terminal", "bash": "Terminal"}.get(lang, "Text"), 13, "I", 500, "#7f93a7", "middle", vcenter=y + bar / 2)
        for i, l in enumerate(lines):
            if l.strip(): out += T(L + 32, y + bar + 22 + lh * i + size * 0.35, l, size, "M", 400, "#d7e3ee")
        return out, hh + 22
    if k == "table":
        rows = b[1]; ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        header = rows[0]; body_rows = rows[1:]
        checky = any(c.strip() in ("✓", "") for r in body_rows for c in r[1:]) and any(c.strip() == "✓" for r in body_rows for c in r[1:])
        if checky:   # a support matrix
            first = CW * 0.36; cwid = (CW - first) / (ncol - 1); xs = [L + first + cwid * i + cwid / 2 for i in range(ncol - 1)]
            for x, c in zip(xs, header[1:]): out += T(x, y + 20, plain(c), 15, "I", 600, "#8ea3b7", "middle")
            yy = y + 36
            for r_, row in enumerate(body_rows):
                if r_ % 2 == 0: out += f'<rect x="{L}" y="{yy}" width="{CW}" height="56" rx="14" fill="#ffffff" fill-opacity="0.04"/>'
                out += draw_line(L + 24, yy + 34, [(t_, "b" if st == "n" else st, lk) for t_, st, lk in wrap_runs(runs(row[0]), 17, first - 40)[0]], 17, "#ffffff")
                for x, v in zip(xs, row[1:]):
                    v = plain(v).strip()
                    if v == "✓": out += p.check(x, yy + 28, 12)
                    elif not v: out += p.dot(x, yy + 28)
                    else: out += T(x, yy + 34, v, 14, "I", 500, "#c9d6e2", "middle")
                yy += 60
            return out, yy - y + 10
        OS = ("windows", "macos", "linux", "android")
        if ncol >= 3 and sum(1 for c in header[1:] if plain(c).strip().lower() in OS) >= 2:
            first = CW * 0.2; cwid = (CW - first) / (ncol - 1); xs = [L + first + cwid * i for i in range(ncol - 1)]
            for x, c in zip(xs, header[1:]): out += T(x + 16, y + 20, plain(c).upper(), 13, "I", 600, "#8ea3b7", ls=1.5)
            yy = y + 36
            for r_, row in enumerate(body_rows):
                cells = [wrap_runs(runs(v), 15, cwid - 32) for v in row[1:]]
                rh = max(len(c) for c in cells) * 23 + 30
                out += p.card(L, yy, CW, rh, 14)
                out += draw_line(L + 24, yy + 34, [(t_, "b" if st == "n" else st, lk) for t_, st, lk in wrap_runs(runs(row[0]), 17, first - 40)[0]], 17, "#ffffff")
                for x, c in zip(xs, cells):
                    for i2, ln in enumerate(c): out += draw_line(x + 16, yy + 33 + i2 * 23, ln, 15, "#b8c8d6")
                yy += rh + 10
            return out, yy - y + 6
        if ncol == 2:
            short = all(measure(plain(r[1]), 16) < 380 for r in body_rows)
            return card_grid([(r[0], r[1], None) for r in body_rows], y, cols=3 if short and len(body_rows) >= 3 else 2)
        # three or more columns: a card per row; the title is the first column whose values all differ
        tcol = next((c for c in range(ncol) if len(set(plain(r[c]) for r in body_rows)) == len(body_rows)), 0)
        others = [c for c in range(ncol) if c != tcol]
        ccol = next((c for c in others if all(len(plain(r[c])) <= 16 or (r[c].strip().startswith('`') and len(plain(r[c])) <= 40) for r in body_rows)), None)
        items = []
        for r in body_rows:
            rest = "  ·  ".join(r[c] for c in others if c != ccol and r[c].strip())
            items.append((r[tcol], rest, r[ccol] if ccol is not None and r[ccol].strip() else None))
        return card_grid(items, y, cols=2)
    if k == "img":
        src = os.path.normpath(os.path.join(ROOT, "docs", b[1]))
        out += f'<ellipse cx="{W/2}" cy="{y+30}" rx="460" ry="50" fill="{A2}" fill-opacity="0.14" filter="url(#shadow)"/>'
        win, wh = p.window(L, y, CW, src, chrome=False)
        return out + win, wh + 34
    return "", 0

def section_panels(title, blocks, num=None):
    """One or more full-width panels for a section; long sections continue on the next panel."""
    out = []; y = 76; body = ""
    if title:
        if num: body += T(L, y, f"{num:02d}", 15, "I", 600, A1, ls=2)
        body += T(L, y + 50, tcase(title), 40, "D", 700, ls=-0.6); y += 88
    first_p = True
    for b in blocks:
        lead = first_p and b[0] == "p" and title is not None
        s_, h = render_block(b, y, lead) if b[0] == "p" else render_block(b, y)
        if b[0] == "p": first_p = False
        if y + h > 2400 and body:
            out.append((body, y)); body, y = "", 40
            s_, h = render_block(b, y, lead) if b[0] == "p" else render_block(b, y)
        body += s_; y += h + 6
    out.append((body, y + 30))
    return out

def chips(links, prefix):
    """Link chips as 4 slices per row, each linking on its own."""
    files = []; per = 4; SW = W // per
    for i in range(0, len(links), per):
        row = links[i:i + per]
        for j in range(per):
            ox = j * SW; body = ""
            if j < len(row):
                label, url = row[j]; ext = url.startswith("http")
                label = label if measure(label, 15, "I", 600) < SW - 110 else label[:28] + "…"
                tw = measure(label, 15, "I", 600) + 28 + 40; cx0 = (SW - tw) / 2
                body = f'<rect x="{cx0:.1f}" y="14" width="{tw:.1f}" height="44" rx="22" fill="#ffffff" fill-opacity="0.06" stroke="{A1}" stroke-opacity="0.35"/>'
                body += T(cx0 + 20, 0, label, 15, "I", 600, "#e6f0f8", vcenter=36) + T(cx0 + tw - 26, 0, "↗" if ext else "→", 15, "I", 600, A1, "middle", vcenter=37)
            name = f"{prefix}-chip{i//per:02d}{j}"
            open(f"{OUT}/{name}.svg", "w").write(p.panel(SW, 84, body, divider=False, glow=False, ox=ox).replace('height="84"', 'height="72"').replace('viewBox="0 0 %d 84"' % SW, 'viewBox="0 0 %d 72"' % SW))
            files.append((name, row[j][1] if j < len(row) else None, row[j][0] if j < len(row) else "", f"{100/per:.2f}%"))
    return files

def cards(items, prefix):
    """A list where every item is a link: cards, two per row, each linking on its own."""
    files = []; HW = 640
    for i, it in enumerate(items):
        lk = links_in(it)[0]; left = i % 2 == 0; x0 = 96 if left else 16; cw = 528
        m = re.match(r"\[([^\]]+)\]\(([^)]+)\)(.*)", it)
        name = H.unescape(re.sub(r"[*`]", "", m.group(1))) if m else lk[0]; rest = (m.group(3) if m else it).lstrip(" ,:")
        rest = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", rest)
        body = p.card(x0, 8, cw, 124, 18) + T(x0 + 28, 46, name if measure(name, 20, "D", 700) < cw - 80 else name[:40] + "…", 20, "D", 700) + T(x0 + cw - 30, 0, "↗", 18, "I", 600, A1, "middle", vcenter=38)
        s, n = rich(x0 + 28, 78, rest, 14.5, cw - 56, 22); body += s if n <= 2 else rich(x0 + 28, 78, " ".join(rest.split()[:18]) + " …", 14.5, cw - 56, 22)[0]
        nm = f"{prefix}-card{i:02d}"
        open(f"{OUT}/{nm}.svg", "w").write(p.panel(HW, 140, body, divider=False, glow=False, ox=0 if left else 640).replace('height="140"', 'height="140"'))
        files.append((nm, lk[1], name, "50%"))
    if len(items) % 2:
        nm = f"{prefix}-card{len(items):02d}"; open(f"{OUT}/{nm}.svg", "w").write(p.panel(HW, 140, "", divider=False, glow=False, ox=640)); files.append((nm, None, "", "50%"))
    return files

def gallery(lead):
    """Every decoder, by group, each with its screenshot."""
    files = []
    for gi, (gname, gicon, items) in enumerate(spec["decoders"]):
        y = 76; body = ""
        if gi == 0:
            body += T(L, y, "02", 15, "I", 600, A1, ls=2) + T(L, y + 50, "Every Decoder", 40, "D", 700, ls=-0.6); y += 88
            s_, n = rich(L, y + 26, lead, 21, 980, 34, "#c3d2df"); body += s_; y += n * 34 + 40
        body += p.icon(L, y, ib(gicon), 48) + T(L + 66, y + 33, gname.upper(), 28, "D", 700) + T(L + CW, y + 32, f"{len(items)} decoder" + ("s" if len(items) > 1 else ""), 15, "I", 500, "#7f93a7", "end"); y += 76
        for kind, name, text in items:
            shot = os.path.join(ROOT, "docs", "shots", "decoders", kind + ".png")
            iw_, ih_ = 640, 330; rh = ih_ + 32
            body += p.card(L, y, CW, rh, 20)
            if os.path.exists(shot):
                im = Image.open(shot).convert("L"); cw_, ch_ = im.size
                px = im.load(); x0_ = 0
                yb = 140
                for yy_ in range(110, ch_ - 40, 4):
                    if any(px[xx_, yy_] > 90 for xx_ in range(x0_ + 4, cw_, 6)): yb = yy_
                hh_ = max(380, min(ch_, yb + 50)); ww_ = min(cw_ - x0_, round(hh_ * iw_ / ih_)); hh_ = round(ww_ * ih_ / iw_)
                box = (x0_, 0, x0_ + ww_, hh_)
                data, _ = jpeg(shot, box=box, width=1280, q=86)
                body += f'<defs><clipPath id="dc{kind}"><rect x="{L+16}" y="{y+16}" width="{iw_}" height="{ih_}" rx="12"/></clipPath></defs><image x="{L+16}" y="{y+16}" width="{iw_}" height="{ih_}" href="{data}" clip-path="url(#dc{kind})" preserveAspectRatio="xMidYMin slice"/><rect x="{L+16.75}" y="{y+16.75}" width="{iw_-1.5}" height="{ih_-1.5}" rx="11.5" fill="none" stroke="#ffffff" stroke-opacity="0.12" stroke-width="1.5"/>'
            tx = L + 16 + iw_ + 36; tw = CW - iw_ - 16 - 36 - 28
            body += T(tx, y + 70, gname.upper(), 12.5, "I", 600, A1, ls=2.5) + T(tx, y + 110, re.sub(r"\b(\d+(?:\.\d+)?) ?(MHZ|KHZ|GHZ)\b", lambda m_: m_.group(1) + " " + {"MHZ": "MHz", "KHZ": "kHz", "GHZ": "GHz"}[m_.group(2)], name.upper()), 28, "D", 700) + para(tx, y + 150, text, 17, tw, 27)
            if kind in spec.get("decoders_waiting", []):
                lab = "SAMPLE DATA"; w_ = measure(lab, 11.5, "I", 600, 1.5) + 28
                body += f'<rect x="{tx}" y="{y+rh-62}" width="{w_:.0f}" height="28" rx="14" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.14"/>' + T(tx + 14, 0, lab, 11.5, "I", 600, "#9fb2c5", ls=1.5, vcenter=y + rh - 48)
            else:
                lab = "DECODING A SIMULATED SIGNAL"; w_ = measure(lab, 11.5, "I", 600, 1.5) + 28
                body += f'<rect x="{tx}" y="{y+rh-62}" width="{w_:.0f}" height="28" rx="14" fill="{A2}" fill-opacity="0.12" stroke="{A1}" stroke-opacity="0.35"/>' + T(tx + 14, 0, lab, 11.5, "I", 600, "#bfeee0", ls=1.5, vcenter=y + rh - 48)
            y += rh + 18
        files.append((body, y + 20))
    return files

STAT = {"real": ("Real", "real recordings"), "ref": ("Reference", "another project's test signals"), "sim": ("Simulated", "this program's own test signals")}
def stat_color(k): return {"real": A1, "ref": A2, "sim": "#8b98a8"}[k]
def pill(x, y, label, color, size=12.5, filled=True, w=None):
    tw = measure(label, size, "I", 600); w = w or tw + 34
    gx = x + (w - (tw + 14)) / 2   # the dot and the label, centered as one group
    return (f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="28" rx="14" fill="{color}" fill-opacity="0.14" stroke="{color}" stroke-opacity="0.45"/>'
            f'<circle cx="{gx+4:.1f}" cy="{y+14}" r="4" fill="{color}"/>' + T(gx + 14, 0, label, size, "I", 600, "#e6eef5", vcenter=y + 14)), w
def stat_w(size): return max(measure(STAT[k][0], size, "I", 600) for k in STAT) + 44
def testing_page(title, intro):
    t = spec["testing"]; panels = []
    # 1. at a glance
    y = 76; body = T(L, y, "01", 15, "I", 600, A1, ls=2) + T(L, y + 50, "At a glance", 40, "D", 700, ls=-0.6); y += 96
    n = len(t["stats"]); G = 18; cw = (CW - G * (n - 1)) / n
    cols = ["url(#accd)", A1, A2, "#8b98a8"]
    for i, (big, lab, sub) in enumerate(t["stats"]):
        x0 = L + i * (cw + G)
        body += p.card(x0, y, cw, 210, 20) + T(x0 + 26, y + 74, big, 54, "D", 700, cols[i], ls=-1) + para(x0 + 26, y + 112, lab, 17, cw - 52, 23, "#ffffff", wt=600, maxl=2) + para(x0 + 26, y + 164, sub, 14, cw - 52, 20, "#8ea3b7", maxl=2)
    panels.append((body, y + 210 + 50))
    # 2. hardware
    y = 76; body = T(L, y, "02", 15, "I", 600, A1, ls=2) + T(L, y + 50, "On real hardware", 40, "D", 700, ls=-0.6); y += 96
    hw_w = max(measure(pl[1], 12.5, "I", 600) for pl in t["platforms"]) + 40
    for name, status, text, lvl in t["platforms"]:
        lines = wrap(text, 16, CW - 360); rh = max(84, 40 + 25 * len(lines))
        body += p.card(L, y, CW, rh, 18) + T(L + 28, y + 44, name, 22, "D", 700)
        pc = {"part": A2, "no": "#8b98a8", "yes": A1}[lvl]; s_, w_ = pill(L + 28, y + 56, status, pc) if False else pill(L + 150, y + 22, status, pc, w=hw_w)
        body += s_
        for i, ln in enumerate(lines): body += T(L + 360, y + 38 + i * 25, ln, 16, "I", 400, "#b8c8d6")
        y += rh + 12
    panels.append((body, y + 40))
    # 3. decoders
    y = 76; body = T(L, y, "03", 15, "I", 600, A1, ls=2) + T(L, y + 50, "Decoder by decoder", 40, "D", 700, ls=-0.6); y += 92
    body += para(L, y + 4, "How far each decoder has been checked, and what it was checked against.", 18, 980, 28, "#b8c8d6"); y += 48
    x = L
    for k in ("real", "ref", "sim"):
        s_, w_ = pill(x, y + 8, STAT[k][0], stat_color(k), 13, w=stat_w(13)); body += s_
        body += T(x + w_ + 12, 0, STAT[k][1], 15, "I", 400, "#8ea3b7", vcenter=y + 22); x += w_ + 12 + measure(STAT[k][1], 15) + 36
    y += 84
    groups = spec["decoders"]; G = 24; cw = (CW - G) / 2
    def gblock(g, x0, y0):
        out = p.icon(x0, y0, ib(g[1]), 40) + T(x0 + 54, y0 + 28, g[0], 22, "D", 700); yy = y0 + 58
        for kind, name, _ in g[2]:
            st, note = (t["status"].get(kind) or ["sim", None])
            lab = STAT[st][0]; pw = stat_w(12)
            nl = wrap(note, 14, cw - pw - 64) if note else []
            rh = 56 + (22 * len(nl) + 10 if nl else 0)
            out += p.card(x0, yy, cw, rh, 14) + T(x0 + 20, yy + 34, name, 17, "I", 600, "#ffffff")
            s_, _ = pill(x0 + cw - pw - 16, yy + 14, lab, stat_color(st), 12, w=pw); out += s_
            for i, ln in enumerate(nl): out += T(x0 + 20, yy + 64 + i * 22, ln, 14, "I", 400, "#8ea3b7")
            yy += rh + 10
        return out, yy - y0
    colh = [y, y]
    for g in groups:
        c = 0 if colh[0] <= colh[1] else 1
        s_, h_ = gblock(g, L + c * (cw + G), colh[c]); body += s_; colh[c] += h_ + 26
    y = max(colh) + 6
    for nt in t["notes"]:
        body += p.icon(L, y - 6, ib("info"), 36) + T(L + 50, y + 18, nt, 16, "I", 400, "#b8c8d6"); y += 48
    warn = "Simulated-only decoders have read only signals this program made itself. ACARS and GSM both passed that way and were wrong on real signals until 0.3.1."
    s_, h_ = render_block(("callout", "WARNING", warn), y + 10); body += s_; y += h_ + 10
    panels.append((body, y + 30))
    return panels

SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "with", "per"}
def tcase(t):
    """Title Case for section titles; small words stay small, words with capitals or digits are kept as written"""
    ws = t.split(" "); out = []
    for i, w in enumerate(ws):
        if w != w.lower() or any(ch.isdigit() for ch in w): out.append(w)
        elif i and w in SMALL: out.append(w)
        else: out.append(w[:1].upper() + w[1:])
    return " ".join(out)
def sec_head(num, title, lead, y=76):
    out = T(L, y, f"{num:02d}", 15, "I", 600, A1, ls=2) + T(L, y + 50, tcase(title), 40, "D", 700, ls=-0.6); y += 92
    if lead:
        s_, n = rich(L, y + 6, lead, 18, 980, 28, "#b8c8d6"); out += s_; y += n * 28 + 30
    return out, y
def folder_icon(x, y, size=40, color=None):
    k = size / 48
    return (f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{size*0.28:.0f}" fill="{A2}" fill-opacity="0.13"/>'
            f'<g transform="translate({x} {y}) scale({k:.4f})" fill="none" stroke="url(#icg)" stroke-width="2.6" stroke-linejoin="round"><path d="M11 16a3 3 0 0 1 3-3h6l3.5 3.5H34a3 3 0 0 1 3 3V32a3 3 0 0 1-3 3H14a3 3 0 0 1-3-3Z"/></g>')
def file_icon(x, y, size=40):
    k = size / 48
    return (f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{size*0.28:.0f}" fill="#ffffff" fill-opacity="0.06"/>'
            f'<g transform="translate({x} {y}) scale({k:.4f})" fill="none" stroke="#9fb2c5" stroke-width="2.6" stroke-linejoin="round"><path d="M16 11h11l6 6v20H16Z"/><path d="M27 11v6h6"/></g>')
def rows_section(num, e):
    body, y = sec_head(num, e["title"], e.get("lead"))
    nw = max(measure(n_, 15, "I", 600) for _, items in e["groups"] for n_, _, _ in items) + 44
    vw = max([measure(v_, 13, "I", 600) for _, items in e["groups"] for _, _, v_ in items if v_] + [0]) + 30
    for gname, items in e["groups"]:
        body += T(L, y + 18, gname.upper(), 12.5, "I", 600, "#7f93a7", ls=2); y += 34
        h = 58 * len(items); body += p.card(L, y, CW, h, 16)
        for i, (name, d_, val) in enumerate(items):
            yy = y + i * 58
            if i: body += f'<line x1="{L+20}" y1="{yy}" x2="{L+CW-20}" y2="{yy}" stroke="#ffffff" stroke-opacity="0.07"/>'
            body += f'<rect x="{L+18}" y="{yy+14}" width="{nw-26:.0f}" height="30" rx="8" fill="{A2}" fill-opacity="0.12" stroke="{A1}" stroke-opacity="0.3"/>' + T(L + 30, 0, name, 15, "I", 600, "#bff5e6", vcenter=yy + 29)
            body += T(L + 22 + nw, 0, d_, 16, "I", 400, "#c3d2df", vcenter=yy + 29)
            if val:
                body += f'<rect x="{L+CW-18-vw:.0f}" y="{yy+15}" width="{vw:.0f}" height="28" rx="14" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.14"/>' + T(L + CW - 18 - vw / 2, 0, val, 13, "I", 600, "#c9d6e2", "middle", vcenter=yy + 29)
        y += h + 22
    if e.get("example"):
        s_, h_ = render_block(("code", [e["example"]], "powershell"), y + 8); body += T(L, y + 6, "EXAMPLE", 12.5, "I", 600, "#7f93a7", ls=2); y += 22
        s_, h_ = render_block(("code", [e["example"]], "powershell"), y); body += s_; y += h_
    if e.get("note"):
        s_, n = rich(L, y + 18, e["note"], 16.5, CW, 26, "#b8c8d6"); body += s_; y += n * 26 + 20
    return body, y + 20
def facts_section(num, f):
    body, y = sec_head(num, f["title"], f.get("lead"))
    for gname, gicon, items in f["groups"]:
        body += p.icon(L, y, ib(gicon), 40) + T(L + 56, y + 28, gname, 22, "D", 700); y += 58
        hs = [len(wrap(plain(t_), 16, CW - 80)) * 25 + 26 for t_ in items]
        body += p.card(L, y, CW, sum(hs) + 12, 16); yy = y + 6
        for t_, h_ in zip(items, hs):
            body += p.check(L + 28, yy + 22, 9)
            for i, ln in enumerate(wrap_runs(runs(t_), 16, CW - 80)): body += draw_line(L + 50, yy + 28 + i * 25, ln, 16, "#c3d2df")
            yy += h_
        y += sum(hs) + 12 + 26
    if f.get("note"):
        s_, h_ = render_block(("callout", "NOTE", f["note"]), y); body += s_; y += h_
    return body, y + 20
def tree_section(num, t_):
    body, y = sec_head(num, t_["title"], t_.get("lead"))
    rows = t_["rows"]; RH = 50; IND = 40; dcol = L + t_.get("desc_x", 470)
    body += p.card(L, y, CW, RH * len(rows) + 28, 18); y0 = y + 14
    for i, (dep, name, d_) in enumerate(rows):
        yy = y0 + i * RH; x = L + 24 + dep * IND
        if dep: body += f'<path d="M{x-IND+18} {yy-RH+38} V{yy+RH/2} H{x-4}" fill="none" stroke="#ffffff" stroke-opacity="0.16" stroke-width="1.5"/>'
        isdir = name.endswith("/")
        body += (folder_icon(x, yy + 8, 32) if isdir else file_icon(x, yy + 8, 32)) + T(x + 44, 0, name, 15, "I", 600, "#ffffff" if isdir else "#d7e3ee", vcenter=yy + 24)
        body += T(dcol, 0, d_, 15, "I", 400, "#a9bccd", vcenter=yy + 24)
    return body, y0 + RH * len(rows) + 60
def reference_page(num=1):
    r = spec["reference"]; panels = []
    if "sections" in r:
        for sec in r["sections"]:
            fn = {"rows": rows_section, "facts": facts_section, "tree": tree_section}[sec["type"]]
            panels.append(fn(len(panels) + 1, sec))
        return panels
    if "files" in r:
        f = r["files"]; body, y = sec_head(num, f["title"], f["lead"]); num += 1
        # the root, then one tile per folder
        body += p.card(L, y, CW, 64, 16) + folder_icon(L + 16, y + 12, 40) + T(L + 72, y + 40, f["root"], 18, "I", 600, "#ffffff")
        y += 80; cols = 3; G = 16; tw = (CW - G * (cols - 1)) / cols
        rows_ = [f["folders"][i:i + cols] for i in range(0, len(f["folders"]), cols)]
        for row in rows_:
            hs = [96 + 22 * max(0, len(wrap(d_, 14.5, tw - 40)) - 1) for _, d_ in row]; rh = max(hs)
            for j, (name, d_) in enumerate(row):
                x0 = L + j * (tw + G)
                body += p.card(x0, y, tw, rh, 16) + folder_icon(x0 + 18, y + 18, 34) + T(x0 + 64, y + 41, name, 15.5, "I", 600, "#ffffff")
                body += para(x0 + 20, y + 76, d_, 14.5, tw - 40, 22, "#a9bccd")
            y += rh + G
        y += 14
        for ic, fact in f["facts"]:
            lines = wrap(fact, 16.5, CW - 70)
            body += p.icon(L, y, ib(ic), 36)
            for i, ln in enumerate(lines): body += T(L + 54, y + 24 + i * 26, ln, 16.5, "I", 400, "#c3d2df")
            y += max(44, len(lines) * 26 + 18)
        panels.append((body, y + 30))
    if "env" in r:
        e = r["env"]; body, y = sec_head(num, e["title"], e["lead"]); num += 1
        nw = max(measure(n_, 15, "I", 600) for _, items in e["groups"] for n_, _, _ in items) + 44
        vw = max([measure(v_, 13, "I", 600) for _, items in e["groups"] for _, _, v_ in items if v_] + [0]) + 30
        for gname, items in e["groups"]:
            body += T(L, y + 18, gname.upper(), 12.5, "I", 600, "#7f93a7", ls=2); y += 34
            h = 58 * len(items); body += p.card(L, y, CW, h, 16)
            for i, (name, d_, val) in enumerate(items):
                yy = y + i * 58
                if i: body += f'<line x1="{L+20}" y1="{yy}" x2="{L+CW-20}" y2="{yy}" stroke="#ffffff" stroke-opacity="0.07"/>'
                pw = nw - 26
                body += f'<rect x="{L+18}" y="{yy+14}" width="{pw:.0f}" height="30" rx="8" fill="{A2}" fill-opacity="0.12" stroke="{A1}" stroke-opacity="0.3"/>' + T(L + 30, 0, name, 15, "I", 600, "#bff5e6", vcenter=yy + 29)
                body += T(L + 18 + nw + 4, 0, d_, 16, "I", 400, "#c3d2df", vcenter=yy + 29)
                if val:
                    body += f'<rect x="{L+CW-18-vw:.0f}" y="{yy+15}" width="{vw:.0f}" height="28" rx="14" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.14"/>' + T(L + CW - 18 - vw / 2, 0, val, 13, "I", 600, "#c9d6e2", "middle", vcenter=yy + 29)
            y += h + 22
        panels.append((body, y + 20))
    if "tree" in r:
        t_ = r["tree"]; body, y = sec_head(num, t_["title"], t_["lead"]); num += 1
        rows = t_["rows"]; RH = 52; IND = 40; dcol = L + 470
        body += p.card(L, y, CW, RH * len(rows) + 28, 18); y0 = y + 14
        for i, (dep, name, d_) in enumerate(rows):
            yy = y0 + i * RH; x = L + 24 + dep * IND
            if dep:   # connector from the parent
                body += f'<path d="M{x-IND+18} {yy-RH+38} V{yy+RH/2} H{x-4}" fill="none" stroke="#ffffff" stroke-opacity="0.16" stroke-width="1.5"/>'
            isdir = name.endswith("/")
            body += (folder_icon(x, yy + 8, 34) if isdir else file_icon(x, yy + 8, 34)) + T(x + 46, 0, name, 15.5, "I", 600, "#ffffff" if isdir else "#d7e3ee", vcenter=yy + 25)
            body += T(dcol, 0, d_, 15.5, "I", 400, "#a9bccd", vcenter=yy + 25)
        y = y0 + RH * len(rows) + 30
        panels.append((body, y + 30))
    return panels

def chip_row(x, y, label, items, maxw):
    """A small label, then rounded chips in a row (wrapping)."""
    y_start = y; out = T(x, y + 18, label.upper(), 12.5, "I", 600, "#7f93a7", ls=2); y += 32; cx = x
    for it in items:
        rs = runs(it); w = sum(measure(t_, 15 * (0.88 if st == "c" else 1), *(fontof(st, 15)[:2])) for t_, st, _ in rs) + 32
        if cx + w > x + maxw: cx = x; y += 44
        out += f'<rect x="{cx:.1f}" y="{y}" width="{w:.1f}" height="34" rx="17" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.14"/>' + draw_line(cx + 16, y + 22, [(t_, "n" if st == "c" else st, lk) for t_, st, lk in rs], 15, "#e3ecf4")
        cx += w + 10
    return out, y + 34 - y_start
def result_bar(y, label, text):
    name = plain(text)
    out = (f'<rect x="{L}" y="{y}" width="{CW}" height="72" rx="18" fill="{A2}" fill-opacity="0.10" stroke="{A1}" stroke-opacity="0.35"/>'
           + T(L + 24, 0, label.upper(), 12.5, "I", 700, A1, ls=2, vcenter=y + 36) + file_icon(L + 140, y + 16, 40) + T(L + 194, 0, name, 19, "D", 700, "#ffffff", vcenter=y + 36))
    return out, 90
def opt_badge(x, y, n, dim=False, w=52):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="32" rx="10" fill="{"#ffffff" if dim else A2}" fill-opacity="{0.05 if dim else 0.16}" stroke="{"#ffffff" if dim else A1}" stroke-opacity="{0.12 if dim else 0.45}"/>'
            + T(x + w / 2, 0, f"[{n}]", 15, "I", 600, "#7f93a7" if dim else "#bff5e6", "middle", vcenter=y + 16))
def building_page():
    b = spec["building"]; panels = []
    for sec in b["sections"]:
        body, y = sec_head(len(panels) + 1, sec["title"], sec.get("lead"))
        if sec.get("launch"):
            n = len(sec["launch"]); G = 18; cw = (CW - G * (n - 1)) / n
            for i, (sysname, how, cmd) in enumerate(sec["launch"]):
                x0 = L + i * (cw + G)
                body += p.card(x0, y, cw, 150, 18) + p.icon(x0 + 22, y + 22, ib(pick_icon(sysname)), 40) + T(x0 + 76, y + 48, sysname, 20, "D", 700)
                body += T(x0 + 24, y + 96, how, 15.5, "I", 400, "#a9bccd")
                body += file_icon(x0 + 22, y + 104, 34) + T(x0 + 66, 0, cmd, 17, "D", 700, "#ffffff", vcenter=y + 121)
            y += 170
        if sec.get("shot"):
            s_, h_ = render_block(("img", sec["shot"], ""), y); body += s_; y += h_
        if sec.get("needs"):
            s_, h_ = chip_row(L, y, "You need", sec["needs"], CW); body += s_; y += h_ + 26
        if sec.get("paths"):
            n = len(sec["paths"]); G = 20; cw = (CW - G * (n - 1)) / n
            heights = []
            for pth in sec["paths"]:
                h_ = 100 + sum(len(wrap_runs(runs(st_), 16, cw - 84)) * 25 + 14 for st_ in pth["steps"]) + 96
                heights.append(h_)
            rh = max(heights)
            for i, pth in enumerate(sec["paths"]):
                x0 = L + i * (cw + G); body += p.card(x0, y, cw, rh, 20)
                body += opt_badge(x0 + 24, y + 26, pth["option"]) + T(x0 + 90, 0, pth["title"], 22, "D", 700, vcenter=y + 42)
                yy = y + 88
                for j, st_ in enumerate(pth["steps"]):
                    body += f'<circle cx="{x0+38}" cy="{yy+8}" r="13" fill="url(#accd)"/>' + T(x0 + 38, 0, str(j + 1), 13, "D", 700, "#06101a", "middle", vcenter=yy + 8)
                    for k, ln in enumerate(wrap_runs(runs(st_), 16, cw - 84)): body += draw_line(x0 + 64, yy + 14 + k * 25, ln, 16, "#c9d6e2")
                    yy += len(wrap_runs(runs(st_), 16, cw - 84)) * 25 + 14
                isfile = pth["result"].startswith("`")
                body += f'<line x1="{x0+24}" y1="{y+rh-74}" x2="{x0+cw-24}" y2="{y+rh-74}" stroke="#ffffff" stroke-opacity="0.08"/>'
                body += T(x0 + 24, 0, "RESULT", 12, "I", 700, A1, ls=2, vcenter=y + rh - 38)
                body += (file_icon(x0 + 110, y + rh - 56, 36) if isfile else p.icon(x0 + 110, y + rh - 56, ib("app"), 36)) + T(x0 + 158, 0, plain(pth["result"]), 17, "D", 700, "#ffffff", vcenter=y + rh - 38)
            y += rh + 24
        if sec.get("steps"):
            s_, h_ = render_block(("list", True, sec["steps"]), y); body += s_; y += h_ + 8
        if sec.get("result"):
            s_, h_ = result_bar(y, "Result", sec["result"]); body += s_; y += h_
        if sec.get("tips"):
            body += T(L, y + 18, "GOOD TO KNOW", 12.5, "I", 600, "#7f93a7", ls=2); y += 34
            s_, h_ = render_block(("list", False, sec["tips"]), y); body += s_; y += h_
        if sec.get("menu"):
            cols = 2; G = 16; cw = (CW - G) / cols
            items = sec["menu"]
            for i in range(0, len(items), cols):
                row = items[i:i + cols]
                hs = [70 + 23 * max(0, len(wrap_runs(runs(d_), 15, cw - 120)) - 1) + 10 for _, _, d_ in row]; rh = max(hs)
                for j, (num, name, d_) in enumerate(row):
                    x0 = L + j * (cw + G); dim = d_ == "Not yet"
                    body += p.card(x0, y, cw, rh, 16) + opt_badge(x0 + 18, y + 18, num, dim)
                    body += T(x0 + 86, y + 39, name, 16, "I", 600, "#7f93a7" if dim else "#ffffff")
                    for k, ln in enumerate(wrap_runs(runs(d_), 15, cw - 120)): body += draw_line(x0 + 86, y + 63 + k * 23, ln, 15, "#6f8296" if dim else "#a9bccd")
                y += rh + G
            if sec.get("after"):
                s_, n_ = rich(L, y + 22, sec["after"], 16, CW, 26, "#a9bccd"); body += s_; y += n_ * 26 + 14
        panels.append((body, y + 30))
    return panels

def builder_page():
    b = spec["builder"]; panels = []
    # 1. the builder, with its parts marked on the screenshot
    body, y = sec_head(1, b["title"], b["lead"])
    shot = os.path.join(ROOT, "docs", b["shot"]); data, (iw, ih) = jpeg(shot, width=2400, q=93)
    sw = CW - 120; sh = sw * ih / iw; sx = L; sy = y
    body += f'<defs><clipPath id="bshot"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh:.0f}" rx="14"/></clipPath></defs><image x="{sx}" y="{sy}" width="{sw}" height="{sh:.0f}" href="{data}" clip-path="url(#bshot)"/><rect x="{sx+0.75}" y="{sy+0.75}" width="{sw-1.5}" height="{sh-1.5:.0f}" rx="13.25" fill="none" stroke="#ffffff" stroke-opacity="0.14" stroke-width="1.5"/>'
    for i, part in enumerate(b["parts"]):
        y0, y1 = part["band"]; ya, yb = sy + sh * y0, sy + sh * y1
        body += f'<rect x="{sx+sw*0.03:.0f}" y="{ya:.0f}" width="{sw*0.938:.0f}" height="{yb-ya:.0f}" rx="5" fill="none" stroke="#ff3d5a" stroke-width="2"/>'
        cy = (ya + yb) / 2
        body += f'<line x1="{sx+sw*0.968:.0f}" y1="{cy:.0f}" x2="{sx+sw+60}" y2="{cy:.0f}" stroke="#ff3d5a" stroke-width="2"/>'
        body += f'<circle cx="{sx+sw+82}" cy="{cy:.0f}" r="14" fill="#ff3d5a"/>' + T(sx + sw + 82, 0, str(i + 1), 14, "D", 700, "#fffffe", "middle", vcenter=cy)
    y = sy + sh + 40
    cols = 2; G = 18; cw = (CW - G) / cols
    for i in range(0, len(b["parts"]), cols):
        row = b["parts"][i:i + cols]
        hs = [76 + sum(len(wrap_runs(runs(l), 15.5, cw - 96)) * 24 + 6 for l in pt["lines"]) for pt in row]; rh = max(hs) + 10
        for j, pt in enumerate(row):
            x0 = L + j * (cw + G); n = i + j + 1
            body += p.card(x0, y, cw, rh, 18) + f'<circle cx="{x0+40}" cy="{y+40}" r="18" fill="#ff3d5a"/>' + T(x0 + 40, 0, str(n), 16, "D", 700, "#fffffe", "middle", vcenter=y + 40)
            body += T(x0 + 74, 0, pt["name"], 20, "D", 700, vcenter=y + 40); yy = y + 80
            for l in pt["lines"]:
                for k, ln in enumerate(wrap_runs(runs(l), 15.5, cw - 96)): body += draw_line(x0 + 74, yy + k * 24, ln, 15.5, "#b8c8d6")
                yy += len(wrap_runs(runs(l), 15.5, cw - 96)) * 24 + 6
        y += rh + G
    panels.append((body, y + 24))
    # 2. opening it
    body, y = sec_head(2, b["open_title"], None)
    n = len(b["open"]); G = 18; cw = (CW - G * (n - 1)) / n
    for i, (sysname, how, fname) in enumerate(b["open"]):
        x0 = L + i * (cw + G)
        body += p.card(x0, y, cw, 120, 18) + p.icon(x0 + 22, y + 22, ib(pick_icon(sysname)), 40) + T(x0 + 76, 0, sysname, 20, "D", 700, vcenter=y + 42)
        body += T(x0 + 24, 0, how, 15.5, "I", 400, "#a9bccd", vcenter=y + 90) + file_icon(x0 + 24 + measure(how, 15.5) + 12, y + 72, 34) + T(x0 + 24 + measure(how, 15.5) + 54, 0, fname, 17, "D", 700, vcenter=y + 90)
    panels.append((body, y + 160))
    # 3. notes for each system: only what is needed
    body, y = sec_head(3, b["notes_title"], None)
    n = len(b["notes"]); G = 18; cw = (CW - G * (n - 1)) / n
    hs = []
    for nt in b["notes"]:
        h_ = 84 + 40
        h_ += sum(len(wrap_runs(runs(x[2:] if x.startswith("- ") else x), 15, cw - (88 if x.startswith("- ") else 72))) * 23 + (6 if x.startswith("- ") else 10) for x in nt["needs"])
        h_ += 34 + sum(len(wrap_runs(runs(x), 15, cw - 72)) * 23 + 10 for x in nt["notes"])
        hs.append(h_ + 64)
    rh = max(hs)
    for i, nt in enumerate(b["notes"]):
        x0 = L + i * (cw + G); body += p.card(x0, y, cw, rh, 20)
        body += p.icon(x0 + 22, y + 22, ib(pick_icon(nt["system"])), 40) + T(x0 + 76, 0, nt["system"], 21, "D", 700, vcenter=y + 42)
        yy = y + 96; body += T(x0 + 26, yy, "NEEDS", 12, "I", 700, A1, ls=2); yy += 24
        for x in nt["needs"]:
            if x.startswith("- "):             # a sub-point of the line above
                lines = wrap_runs(runs(x[2:]), 14, cw - 88); body += f'<circle cx="{x0+56}" cy="{yy-5}" r="2.6" fill="#7f93a7"/>'
                for k, ln in enumerate(lines): body += draw_line(x0 + 66, yy + k * 23, ln, 14, "#a9bccd")
                yy += len(lines) * 23 + 6; continue
            lines = wrap_runs(runs(x), 15, cw - 72); body += p.check(x0 + 34, yy - 5, 8)
            for k, ln in enumerate(lines): body += draw_line(x0 + 50, yy + k * 23, ln, 15, "#d5e0ea")
            yy += len(lines) * 23 + 10
        yy += 14; body += T(x0 + 26, yy, "GOOD TO KNOW", 12, "I", 700, A1, ls=2); yy += 24
        for x in nt["notes"]:
            lines = wrap_runs(runs(x), 15, cw - 72); body += f'<circle cx="{x0+34}" cy="{yy-5}" r="3.5" fill="url(#accd)"/>'
            for k, ln in enumerate(lines): body += draw_line(x0 + 50, yy + k * 23, ln, 15, "#b8c8d6")
            yy += len(lines) * 23 + 10
        body += f'<line x1="{x0+24}" y1="{y+rh-80}" x2="{x0+cw-24}" y2="{y+rh-80}" stroke="#ffffff" stroke-opacity="0.08"/>'
        fs_ = 16
        while measure(nt["result"], fs_, "D", 700) > cw - 26 - 46 - 20 and fs_ > 11: fs_ -= 0.5
        body += T(x0 + 26, 0, "YOU GET", 12, "I", 700, A1, ls=2, vcenter=y + rh - 58) + file_icon(x0 + 24, y + rh - 44, 30) + T(x0 + 62, 0, nt["result"], fs_, "D", 700, vcenter=y + rh - 28)
    panels.append((body, y + rh + 40))
    return panels

def tour_page(key="tour", start=1):
    t = spec[key]; panels = []
    for si, sec in enumerate(t["sections"]):
        body, y = sec_head(si + start, sec["title"], sec.get("lead"))
        if sec.get("shot"):
            shp = os.path.join(ROOT, "docs", sec["shot"]); cf = sec.get("crop", 1)
            ow, oh = Image.open(shp).size
            data, (iw, ih) = jpeg(shp, box=(0, 0, ow, round(oh * cf)) if cf < 1 else None, width=2400 if sec.get("crisp") else 1600, q=93 if sec.get("crisp") else 84)
            sw = CW; sh = sw * ih / iw; sx = L; sy = y; cid = f"tshot{si}"
            body += f'<defs><clipPath id="{cid}"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh:.0f}" rx="14"/></clipPath></defs><image x="{sx}" y="{sy}" width="{sw}" height="{sh:.0f}" href="{data}" clip-path="url(#{cid})"/><rect x="{sx+0.75}" y="{sy+0.75}" width="{sw-1.5}" height="{sh-1.5:.0f}" rx="13.25" fill="none" stroke="#ffffff" stroke-opacity="0.14" stroke-width="1.5"/>'
            RED = "#ff3d5a"
            for i, pt in enumerate(sec["points"]):
                if "box" in pt:
                    b0, b1, b2, b3 = pt["box"]; pd = 0 if sec.get("crisp") else 5
                    x0_, y0_ = sx + sw * b0 - pd, sy + sh * b1 / cf - pd; x1_, y1_ = sx + sw * b2 + pd, sy + sh * b3 / cf + pd
                    body += (f'<rect x="{x0_:.1f}" y="{y0_:.1f}" width="{x1_-x0_:.1f}" height="{y1_-y0_:.1f}" rx="5" fill="none" stroke="{RED}" stroke-width="2"/>' if sec.get("crisp") else f'<rect x="{x0_:.1f}" y="{y0_:.1f}" width="{x1_-x0_:.1f}" height="{y1_-y0_:.1f}" rx="8" fill="none" stroke="#06101a" stroke-opacity="0.7" stroke-width="6"/><rect x="{x0_:.1f}" y="{y0_:.1f}" width="{x1_-x0_:.1f}" height="{y1_-y0_:.1f}" rx="8" fill="none" stroke="{RED}" stroke-width="3"/>')
                    side = pt.get("badge", "below"); r_ = 13 if sec.get("crisp") else 15; g_ = 6
                    mx, my = (x0_ + x1_) / 2, (y0_ + y1_) / 2
                    cx, cy = {"below": (mx, y1_ + g_ + r_), "above": (mx, y0_ - g_ - r_), "left": (x0_ - g_ - r_, my), "right": (x1_ + g_ + r_, my),
                              "in-bl": (x0_ + 14 + r_, y1_ - 14 - r_), "in-tr": (x1_ - 14 - r_, y0_ + 14 + r_), "in-r": (x1_ - 8 - r_, my)}[side]
                    body += f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r_}" fill="{RED}" stroke="#06101a" stroke-width="2.5"/>' + T(cx, 0, str(i + 1), 14, "D", 700, "#fffffe", "middle", vcenter=cy)
                    continue
                cx, cy = sx + sw * pt["at"][0], sy + sh * pt["at"][1] / cf
                body += f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="25" fill="{A1}" fill-opacity="0.18"/><circle cx="{cx:.0f}" cy="{cy:.0f}" r="17" fill="url(#accd)" stroke="#06101a" stroke-width="3"/>' + T(cx, 0, str(i + 1), 15, "D", 700, "#06101a", "middle", vcenter=cy)
            y = sy + sh + 36; items = [(str(i + 1), pt["name"], pt["text"], "box" if "box" in pt else None) for i, pt in enumerate(sec["points"])] + [(None, c["name"], c["text"], c.get("icon")) for c in sec.get("cards", [])]
        else:
            items = [(None, c["name"], c["text"], c.get("icon")) for c in sec.get("cards", [])]
        G = 18
        if sec.get("files"):
            n = len(sec["files"]); cw = (CW - G * (n - 1)) / n
            hs = [len(wrap_runs(runs(f_["note"]), 15, cw - 48)) for f_ in sec["files"]]; rh = 150 + max(hs) * 23
            for i, f_ in enumerate(sec["files"]):
                x0 = L + i * (cw + G); body += p.card(x0, y, cw, rh, 18)
                body += p.icon(x0 + 22, y + 20, ib(f_["icon"]), 40) + T(x0 + 74, 0, f_["system"], 19, "D", 700, vcenter=y + 40)
                body += file_icon(x0 + 24, y + 76, 34) + T(x0 + 68, 0, f_["file"], 16.5, "D", 700, vcenter=y + 93)
                for k, ln in enumerate(wrap_runs(runs(f_["note"]), 15, cw - 48)): body += draw_line(x0 + 24, y + 140 + k * 23, ln, 15, "#b8c8d6")
            y += rh + G
        if sec.get("table"):
            tb = sec["table"]; hh = 52; fr = tb["widths"]; xs = [L + 28]; 
            for w_ in fr[:-1]: xs.append(xs[-1] + (CW - 56) * w_)
            ws = [(CW - 56) * w_ - 20 for w_ in fr]
            fonts = [["I", 400, 16, "#ffffff"]] + [["I", 400, 15, "#b8c8d6"]] * (len(fr) - 1)
            rhs = []
            for row in tb["rows"]:
                n_ = max(len(wrap_runs(runs(c_), f_[2], ws[k])) for k, (c_, f_) in enumerate(zip(row, fonts)))
                rhs.append(max(54, 24 + n_ * 23))
            th_ = hh + sum(rhs)
            body += p.card(L, y, CW, th_, 18)
            body += f'<path d="M{L} {y+18}a18 18 0 0 1 18 -18h{CW-36}a18 18 0 0 1 18 18v{hh-18}h-{CW}Z" fill="{A1}" fill-opacity="0.08"/>'
            for x_, h_ in zip(xs, tb["cols"]): body += T(x_, 0, h_, 14, "I", 700, A1, ls=0.6, vcenter=y + hh / 2)
            ry = y + hh
            for i, (row, rh_) in enumerate(zip(tb["rows"], rhs)):
                if i % 2: body += f'<rect x="{L+1}" y="{ry}" width="{CW-2}" height="{rh_}" fill="#ffffff" fill-opacity="0.025"/>'
                body += f'<line x1="{L+20}" y1="{ry}" x2="{L+CW-20}" y2="{ry}" stroke="#ffffff" stroke-opacity="0.07"/>'
                for k, (c_, f_) in enumerate(zip(row, fonts)):
                    ls_ = wrap_runs(runs(c_), f_[2], ws[k]); y0_ = ry + rh_ / 2 - (len(ls_) - 1) * 23 / 2
                    for j, ln in enumerate(ls_):
                        body += draw_line(xs[k], y0_ + j * 23 + f_[2] * 0.36, ln, f_[2], f_[3])
                ry += rh_
            y += th_ + G
        if sec.get("matrix"):
            mx = sec["matrix"]; cols_ = mx["radios"]; hh = 64; rh_ = 76; th_ = hh + rh_ * len(mx["rows"])
            g0 = 260; cwid = (CW - g0 - 12) / len(cols_)
            body += p.card(L, y, CW, th_, 18)
            body += f'<path d="M{L} {y+18}a18 18 0 0 1 18 -18h{CW-36}a18 18 0 0 1 18 18v{hh-18}h-{CW}Z" fill="{A1}" fill-opacity="0.08"/>'
            body += T(L + 28, 0, mx.get("head", "DECODERS"), 14, "I", 700, A1, ls=0.6, vcenter=y + hh / 2)
            for k, c_ in enumerate(cols_): body += T(L + g0 + cwid * (k + 0.5), 0, c_, 14, "I", 700, A1, "middle", ls=0.4, vcenter=y + hh / 2)
            for i, row in enumerate(mx["rows"]):
                ry = y + hh + i * rh_; mid = ry + rh_ / 2
                if i % 2: body += f'<rect x="{L+1}" y="{ry}" width="{CW-2}" height="{rh_}" fill="#ffffff" fill-opacity="0.025"/>'
                body += f'<line x1="{L+20}" y1="{ry}" x2="{L+CW-20}" y2="{ry}" stroke="#ffffff" stroke-opacity="0.07"/>'
                body += p.icon(L + 28, mid - 18, ib(row["icon"]), 36) + T(L + 78, 0, row["name"], 16, "D", 700, vcenter=mid)
                for k, v_ in enumerate(row["cells"]):
                    xc = L + g0 + cwid * (k + 0.5); note = v_ if isinstance(v_, str) else None
                    cy_ = mid - 10 if note else mid
                    if v_ == 1: body += p.check(xc, cy_, 12)
                    elif v_ == 0: body += f'<circle cx="{xc}" cy="{cy_}" r="12" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.12"/><path d="M{xc-4.5} {cy_-4.5}l9 9M{xc+4.5} {cy_-4.5}l-9 9" stroke="#6f8193" stroke-width="2" stroke-linecap="round"/>'
                    else:
                        body += f'<circle cx="{xc}" cy="{cy_}" r="11" fill="none" stroke="#f5b942" stroke-width="2"/><path d="M{xc} {cy_-11}a11 11 0 0 0 0 22Z" fill="#f5b942"/>'
                        body += T(xc, 0, note, 12, "I", 600, "#d9c79a", "middle", vcenter=mid + 18)
            y += th_ + 16
            lx = L + 8
            for kind, lab in ((1, "ALL"), (2, "SOME"), (0, "NONE")):
                cy_ = y + 14
                if kind == 1: body += p.check(lx + 10, cy_, 10)
                elif kind == 0: body += f'<circle cx="{lx+10}" cy="{cy_}" r="10" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.12"/><path d="M{lx+6} {cy_-4}l8 8M{lx+14} {cy_-4}l-8 8" stroke="#6f8193" stroke-width="2" stroke-linecap="round"/>'
                else: body += f'<circle cx="{lx+10}" cy="{cy_}" r="9" fill="none" stroke="#f5b942" stroke-width="2"/><path d="M{lx+10} {cy_-9}a9 9 0 0 0 0 18Z" fill="#f5b942"/>'
                body += T(lx + 28, 0, lab, 12, "I", 700, "#9fb2c5", ls=1.4, vcenter=cy_); lx += 28 + measure(lab, 12, "I", 700, 1.4) + 30
            y += 28 + G
        if sec.get("radios") and sec.get("as_table"):
            t_, th_ = radio_table(p, L, y, CW, spec["radio_rows"], (lambda r_: ib(r_[len(spec.get("radio_cols") or RADIO_COLS)] if len(r_) > len(spec.get("radio_cols") or RADIO_COLS) else spec.get("radio_icon", "radio"))), A1, spec.get("radio_cols"), spec.get("radio_fr")); body += t_; y += th_ + G
        elif sec.get("radios"):
            cols = 3; cw = (CW - G * (cols - 1)) / cols
            for i in range(0, len(sec["radios"]), cols):
                row = sec["radios"][i:i + cols]; rh = 196
                for j, r_ in enumerate(row):
                    x0 = L + j * (cw + G); body += p.card(x0, y, cw, rh, 18)
                    body += p.icon(x0 + 22, y + 20, ib("radio"), 40) + T(x0 + 74, 0, r_["name"], 19, "D", 700, vcenter=y + 40)
                    for k, (lab, val) in enumerate((("RANGE", r_["range"]), ("SPAN", r_["span"]))):
                        yy = y + 90 + k * 44
                        body += T(x0 + 24, 0, lab, 11.5, "I", 700, A1, ls=1.5, vcenter=yy) + T(x0 + 96, 0, val, 16, "D", 700, vcenter=yy)
                    body += T(x0 + 24, 0, r_["note"], 15, "I", 400, "#b8c8d6", vcenter=y + 170)
                y += rh + G
        if sec.get("drivers"):
            cols = 2; cw = (CW - G) / cols
            for i in range(0, len(sec["drivers"]), cols):
                row = sec["drivers"][i:i + cols]
                def lines_of(dv): return [wrap_runs(runs(v), 15.5, cw - 150) for _, v in dv["rows"]]
                rh = max(84 + sum(len(ls_) * 23 + 20 for ls_ in lines_of(dv)) for dv in row) + 6
                for j, dv in enumerate(row):
                    x0 = L + j * (cw + G); body += p.card(x0, y, cw, rh, 18)
                    body += p.icon(x0 + 22, y + 20, ib("usb"), 40) + T(x0 + 74, 0, dv["name"], 19, "D", 700, vcenter=y + 40); yy = y + 96
                    for (sysn, _), ls_ in zip(dv["rows"], lines_of(dv)):
                        body += T(x0 + 24, 0, sysn.upper(), 13.5, "I", 700, A1, ls=0.6, vcenter=yy - 5)
                        for k, ln in enumerate(ls_): body += draw_line(x0 + 124, yy + k * 23, ln, 15.5, "#d5e0ea")
                        yy += len(ls_) * 23 + 20
                y += rh + G
        if sec.get("steps"):
            st_ = [(t_ if isinstance(t_, list) else [None, t_]) for t_ in sec["steps"]]
            n = len(st_); cw = (CW - G * (n - 1)) / n
            rh = 96 + max(len(wrap_runs(runs(t_), 15.5, cw - 48)) for _, t_ in st_) * 24
            for i, (nm_, t_) in enumerate(st_):
                x0 = L + i * (cw + G); body += p.card(x0, y, cw, rh, 18)
                body += f'<circle cx="{x0+40}" cy="{y+40}" r="17" fill="url(#accd)"/>' + T(x0 + 40, 0, str(i + 1), 15, "D", 700, "#06101a", "middle", vcenter=y + 40)
                if nm_: body += T(x0 + 72, 0, nm_, 19, "D", 700, vcenter=y + 40)
                for k, ln in enumerate(wrap_runs(runs(t_), 15.5, cw - 48)): body += draw_line(x0 + 26, y + 88 + k * 24, ln, 15.5, "#d5e0ea")
            y += rh + G
        cols = 3; G = 18; cw = (CW - G * (cols - 1)) / cols
        for i in range(0, len(items), cols):
            row = items[i:i + cols]
            rh = max(84 + len(wrap_runs(runs(tx), 15.5, cw - 52)) * 24 for _, _, tx, _ in row) + 8
            for j, (num, name, tx, ic) in enumerate(row):
                x0 = L + (cols - len(row)) * (cw + G) / 2 + j * (cw + G); body += p.card(x0, y, cw, rh, 18)
                if num and ic == "box":
                    body += f'<circle cx="{x0+40}" cy="{y+40}" r="17" fill="#ff3d5a"/>' + T(x0 + 40, 0, num, 15, "D", 700, "#fffffe", "middle", vcenter=y + 40)
                elif num:
                    body += f'<circle cx="{x0+40}" cy="{y+40}" r="17" fill="url(#accd)"/>' + T(x0 + 40, 0, num, 15, "D", 700, "#06101a", "middle", vcenter=y + 40)
                else:
                    body += p.icon(x0 + 22, y + 20, ib(ic or pick_icon(name)), 40)
                body += T(x0 + 72, 0, name, 19, "D", 700, vcenter=y + 40)
                for k, ln in enumerate(wrap_runs(runs(tx), 15.5, cw - 52)): body += draw_line(x0 + 26, y + 88 + k * 24, ln, 15.5, "#b8c8d6")
            y += rh + G
        panels.append((body, y + 22))
    return panels

def build(page, title_full):
    src = open(os.path.join(HERE, "guides", page + ".md")).read()
    m = re.match(r"# (.+)\n\n(.+?)\n\n", src); title, intro = m.group(1), m.group(2); body_md = src[m.end():]
    slug = page.lower(); parts = []   # (file, link, alt, width)
    def save(name, svg): open(f"{OUT}/{name}.svg", "w").write(svg)
    # header
    # top bar like the README: icon and name on the left, the version (a link to the releases) on the right
    tb = appicon(80, 26, 60) + T(158, 0, spec["name"], 40, "D", 700, "#ffffff", ls=-0.5, vcenter=56)
    _v = re.search(spec["version_regex"], open(os.path.join(ROOT, spec["version_file"])).read(), re.M).group(1)
    vl = "VERSION " + _v; vw = measure(vl, 15, "I", 700, 1.6) + 88; vx = W - 80 - vw
    tb += f'<rect x="{vx:.1f}" y="33" width="{vw:.1f}" height="46" rx="23" fill="#0f1822"/><rect x="{vx+1:.1f}" y="34" width="{vw-2:.1f}" height="44" rx="22" fill="none" stroke="url(#accd)" stroke-width="2"/>'
    tb += f'<circle cx="{vx+24:.1f}" cy="56" r="5" fill="{A1}"/>' + T(vx + 40, 0, vl, 15, "I", 700, "#ffffff", ls=1.6, vcenter=56) + T(vx + vw - 24, 0, "→", 16, "I", 600, A1, "middle", vcenter=57)
    full = p.panel(W, 112, tb, top=True, glow=False)
    m_ = re.search(r'viewBox="0 0 (\d+) (\d+)" width="\d+" height="\d+"', full); TBH = int(m_.group(2))
    save(f"{slug}-top-l", full.replace(m_.group(0), f'viewBox="0 0 {W//2} {TBH}" width="{W//2}" height="{TBH}"', 1))
    save(f"{slug}-top-r", full.replace(m_.group(0), f'viewBox="{W//2} 0 {W//2} {TBH}" width="{W//2}" height="{TBH}"', 1))
    parts.append((f"{slug}-top-l", None, spec["name"], "50%")); parts.append((f"{slug}-top-r", "../../../releases", "Version " + _v, "50%"))
    hb = T(W / 2, 80, title, 56, "D", 700, "#ffffff", "middle", ls=-1)
    s, n = rich(W / 2, 132, intro, 20, 860, 30, "#9fb2c5", "middle"); hb += s
    save(f"{slug}-00", p.panel(W, 132 + 30 * n + 30, hb, divider=False)); parts.append((f"{slug}-00", None, f"{title}. {intro}", "100%"))
    # navigation: two rows of four, the buttons nearly touching, labels in capitals
    nav = [("README", "../README.md")] + [(t, f"{s_}.md") for s_, t in PAGES]
    PER = 4; MG = 44; SW = (W - 2 * MG) / PER; NH = 64; FS = 17
    while max(measure(l_.upper(), FS, "I", 700, 0.6) for l_, _ in nav) > SW - 40: FS -= 0.25
    def navslice(nm, w_, ox_, b2):
        save(nm, p.panel(round(w_), 84, b2, divider=False, glow=False, ox=round(ox_)).replace('viewBox="0 0 %d 84"' % round(w_), 'viewBox="0 0 %d %d"' % (round(w_), NH)).replace('height="84"', 'height="%d"' % NH))
    for r0 in range(0, len(nav), PER):
        navslice(f"{slug}-navL{r0}", MG, 0, ""); parts.append((f"{slug}-navL{r0}", None, "", f"{100*MG/W:.3f}%"))
        for j in range(r0, r0 + PER):
            lab, url = nav[j]; cur = url == f"{page}.md"; tw = SW - 10; cx0 = 5
            b2 = (f'<rect x="{cx0:.1f}" y="8" width="{tw:.1f}" height="48" rx="24" fill="url(#accd)"/>' if cur else
                  f'<rect x="{cx0:.1f}" y="8" width="{tw:.1f}" height="48" rx="24" fill="#0f1822"/><rect x="{cx0+1:.1f}" y="9" width="{tw-2:.1f}" height="46" rx="23" fill="none" stroke="url(#accd)" stroke-width="2"/>')
            b2 += T(SW / 2, 0, lab.upper(), FS, "I", 700, "#06101a" if cur else "#ffffff", "middle", ls=0.6, vcenter=32)
            nm = f"{slug}-nav{j:02d}"; navslice(nm, SW, MG + SW * (j - r0), b2)
            parts.append((nm, None if cur else url, lab, f"{100*SW/W:.3f}%"))
        navslice(f"{slug}-navR{r0}", MG, W - MG, ""); parts.append((f"{slug}-navR{r0}", None, "", f"{100*MG/W:.3f}%"))
    if page == "ACKNOWLEDGMENTS" and "ack_tour" in spec:
        for i, (pb, ph) in enumerate(tour_page("ack_tour")):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, spec["ack_tour"]["sections"][i]["title"], "100%"))
        body_md = ""
    elif page == "INSTALL" and "install_tour" in spec:
        for i, (pb, ph) in enumerate(tour_page("install_tour")):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, spec["install_tour"]["sections"][i]["title"], "100%"))
        body_md = ""
    elif page.lower() + "_tour" in spec:
        k_ = page.lower() + "_tour"
        for i, (pb, ph) in enumerate(tour_page(k_)):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, spec[k_]["sections"][i]["title"], "100%"))
        body_md = ""
    elif page == "FEATURES" and "tour" in spec:
        for i, (pb, ph) in enumerate(tour_page()):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, spec["tour"]["sections"][i]["title"], "100%"))
        body_md = ""
    elif page == "BUILDING" and "builder" in spec:
        for i, (pb, ph) in enumerate(builder_page()):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, [spec["builder"]["title"], spec["builder"]["open_title"], spec["builder"]["notes_title"]][i], "100%"))
        body_md = ""
    elif page == "BUILDING" and "building" in spec:
        for i, (pb, ph) in enumerate(building_page()):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, spec["building"]["sections"][i]["title"], "100%"))
        body_md = ""
    if page == "REFERENCE" and "reference" in spec:
        rt = tour_page("ref_tour") if "ref_tour" in spec else []
        names = [x["title"] for x in spec.get("ref_tour", {}).get("sections", [])] + ["Project Layout"]
        for i, (pb, ph) in enumerate(rt + reference_page(len(rt) + 1)):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, names[i] if i < len(names) else "Reference", "100%"))
        body_md = ""
    if page == "TESTING" and "testing" in spec and "decoders" in spec:
        for i, (pb, ph) in enumerate(testing_page(title, intro)):
            pn = f"{slug}-{i+1:02d}a"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, ["At a glance", "On real hardware", "Decoder by decoder"][i], "100%"))
        body_md = ""
    # sections
    secs = re.split(r"^## (.+)$", body_md, flags=re.M)
    pre = secs[0].strip(); pairs = [(None, pre)] if pre else []
    pairs += [(secs[i], secs[i + 1]) for i in range(1, len(secs), 2)]
    for si, (stitle, smd) in enumerate(pairs):
        blocks = parse(smd)
        if page == "DECODERS" and stitle == "Decoders" and "decoders" in spec:
            lead = next((b[1] for b in blocks if b[0] == "p"), "")
            for gi, (gb, gh) in enumerate(gallery(lead)):
                pn = f"{slug}-01{gi:02d}"; save(pn, p.panel(W, gh, gb))
                g = spec["decoders"][gi]; parts.append((pn, None, g[0] + ": " + "; ".join(f"{n}, {t}" for _, n, t in g[2]), "100%"))
            continue
        if page == "DECODERS" and stitle == "What it does not do" and "dec_not" in spec:
            for pi, (pb, ph) in enumerate(tour_page("dec_not", start=si + (0 if pre else 1))):
                pn = f"{slug}-{si+1:02d}{chr(97+pi)}"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, "What it does not do: no SSB or CW listening and no plugins; no voice yet for TETRA, D-STAR, Yaesu Fusion or M17; P25 Phase 2 reads the base station side only; nothing encrypted is decoded; ISM packets are shown raw; several decoders are unproven on air", "100%"))
            continue
        if page == "DECODERS" and stitle == "Using a decoder" and "dec_use" in spec:
            for pi, (pb, ph) in enumerate(tour_page("dec_use", start=si + (0 if pre else 1))):
                pn = f"{slug}-{si+1:02d}{chr(97+pi)}"; save(pn, p.panel(W, ph, pb)); parts.append((pn, None, "Using a decoder", "100%"))
            continue
        link_list = [b for b in blocks if b[0] == "list" and b[2] and all(re.match(r"\[[^\]]+\]\(https?://", it) for it in b[2])]
        if link_list and len(link_list[0][2]) >= 4 and len(blocks) == 1:
            pn = f"{slug}-{si+1:02d}a"; save(pn, p.panel(W, 140, T(L, 72, tcase(stitle), 36, "D", 700, ls=-0.5) + f'<rect x="{L}" y="92" width="56" height="4" rx="2" fill="url(#accd)"/>'))
            parts.append((pn, None, stitle, "100%")); parts += cards(link_list[0][2], f"{slug}-{si+1:02d}")
            continue
        for pi, (pb, ph) in enumerate(section_panels(stitle, blocks, num=si + (0 if pre else 1))):
            pn = f"{slug}-{si+1:02d}{chr(97+pi)}"; save(pn, p.panel(W, ph, pb))
            alt = (stitle or title) + ". " + re.sub(r"\s+", " ", re.sub(r"[*`#>|]|\[([^\]]+)\]\([^)]+\)", r"\1", smd)).strip()
            parts.append((pn, None, alt[:900], "100%"))
        lks = []
        for b in blocks:
            texts = [b[1]] if b[0] in ("p", "h3") else b[2] if b[0] == "list" else [b[2]] if b[0] == "callout" else [c for r in b[1] for c in r] if b[0] == "table" else []
            for t in texts:
                for lab, url in links_in(t):
                    if not url.startswith("#") and (lab, url) not in lks: lks.append((lab, url))
        if lks:
            from collections import Counter
            cnt = Counter(l for l, _ in lks)
            def hint(u):
                seg = [x for x in re.split(r"[/.]", u.split("//")[-1]) if x and x not in ("www", "com", "org", "html", "downloads", "https")]
                return {"windows": "Windows", "macos": "macOS", "linux": "Linux"}.get(seg[-1].lower(), seg[-1]) if seg else ""
            lks = [((f"{l} · {hint(u)}" if cnt[l] > 1 else l), u) for l, u in lks]
            parts += chips(lks, f"{slug}-{si+1:02d}")
    # footer
    order = [("README", "../README.md")] + [(t, f"{s_}.md") for s_, t in PAGES]
    k = [u for _, u in order].index(f"{page}.md"); prv = order[k - 1]; nxt = order[(k + 1) % len(order)]
    flinks = [("download", "RELEASES", "../../../releases"), ("warning", "REPORT A PROBLEM", "../../../issues"),
              ("key", spec["footer"]["license"].upper() + " LICENSE", "../LICENSE"), ("package", "THIRD-PARTY FILES", "THIRD_PARTY.md")]
    for i, (svg_, lk, alt, wp) in enumerate(footer_slices(p, W, A1, HERE, flinks, prv, nxt, spec["footer"]["credit"])):
        save(f"{slug}-99{i}", svg_); parts.append((f"{slug}-99{i}", lk, alt, f"{wp:.3f}%"))
    md = '<p align="center">' + "".join((f'<a href="{lk}">' if lk else "") + picture(f"assets/guides/{f}.svg", f"{OUT}/{f}.svg", f'alt="{H.escape(a, quote=True)}" width="{w}" align="top"') + ("</a>" if lk else "") for f, lk, a, w in parts) + "</p>\n"
    open(os.path.join(ROOT, "docs", page + ".md"), "w").write(md)

for page, title in PAGES:
    if os.path.exists(os.path.join(HERE, "guides", page + ".md")): build(page, title)
print("Guides drawn:", ", ".join(t for pg, t in PAGES))
