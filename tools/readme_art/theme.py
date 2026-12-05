"""Light-mode copies of the README and guide art, so GitHub's light theme shows light pages with no seams."""
import hashlib, os, re
MAP = {"#080d14": "#ffffff", "#0a1019": "#eef3f8", "#060a10": "#fbfdff", "#0a1220": "#eef3f8", "#0a1018": "#eef3f8",
       "#121a24": "#e6edf4", "#0f1822": "#e9eff6", "#0b1118": "#eef3f8",
       "#ffffff": "#0c1622", "#1de9b6": "#0a9d7b", "#bfeee0": "#0d6b55", "#bff5e6": "#0d6b55",
       "#b8c8d6": "#425466", "#a9bccd": "#4a5d70", "#9fb2c5": "#52667a", "#c9d6e2": "#34465a", "#d5e0ea": "#2b3c4f",
       "#e6eef5": "#1d2b3a", "#8b98a8": "#5f6d7d", "#8ea3b7": "#5b7085", "#b7c7d6": "#435567", "#c3d2df": "#38495c",
       "#7f93a7": "#66798c", "#6f8193": "#7a8a9b", "#d9c79a": "#8a6a12", "#d7e3ee": "#2a3b4d", "#e3ecf4": "#223244", "#93a7bb": "#576c80",
       "#2fd6a3": "#0a8f6e", "#4aa3ff": "#1f6fd1", "#e8fff8": "#0b5e4a", "#d9f6ee": "#0d5c4a", "#e6f0f8": "#1d2b3a", "#06101a": "#ffffff"}
PAT = re.compile("|".join(re.escape(k) for k in MAP), re.I)
GLOW = re.compile(r'<rect width="[\d.]+" height="[\d.]+" fill="url\(#g[12]\)"/>|<ellipse [^>]*filter="url\(#shadow\)"/>')
KEEP = re.compile(r'<svg x="[^"]*" y="[^"]*".*?</svg>', re.S)   # the app icon keeps its own colors
def light(svg):
    svg = GLOW.sub("", svg)            # the soft color glows end at each picture's edge, which shows as seams on white
    out, last = [], 0
    for m in KEEP.finditer(svg):
        out.append(PAT.sub(lambda c: MAP[c.group(0).lower()], svg[last:m.start()])); out.append(m.group(0)); last = m.end()
    out.append(PAT.sub(lambda c: MAP[c.group(0).lower()], svg[last:]))
    return "".join(out)
def picture(src, disk, attrs):
    """write the light copy of disk (an .svg) and return a <picture> that GitHub shows per theme"""
    lp = disk[:-4] + "-light.svg"; open(lp, "w").write(light(open(disk).read()))
    v = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()[:10]   # GitHub's image cache shows a new picture at once
    return (f'<picture><source media="(prefers-color-scheme: light)" srcset="{src[:-4]}-light.svg?v={v(lp)}">'
            f'<img src="{src}?v={v(disk)}" {attrs}></picture>')
