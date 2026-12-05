import sys, json, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from theme import picture
root = sys.argv[1]; spec = json.load(open(root + "/tools/readme_art/readme.json"))
D = "docs/assets/design/"
def img(name, alt, w="100%", link=None):
    i = picture(f"{D}{name}.svg", f"{root}/{D}{name}.svg", f'alt="{alt}" width="{w}" align="top"')
    return f'<a href="{link}">{i}</a>' if link else i
name = spec["name"]; v = re.search(spec["version_regex"], open(root + "/" + spec["version_file"]).read(), re.M).group(1)
parts = [img("top-left", name, "50%"), img("top-right", f"Version {v}", "50%", "../../releases"),
         img("hero", f'{name}: {" ".join(spec["hero"]["headline"])} {spec["hero"]["sub"]} Runs on {", ".join(s[0] for s in spec["hero"]["systems"])}.')]
links = {"download": "../../releases", "docs": "docs/INSTALL.md", "build": "docs/BUILDING.md"}
for (slug, label, _), w in zip(spec["buttons"], ("33.36%", "33.28%", "33.36%")): parts.append(img("btn-" + slug, label, w, links[slug]))
for name_, alt, link in spec["readme_order"]:
    if name_ == "DOCS":
        parts.append(img("docs", spec["docs"]["title"]))
        for slug, icon, t, x in spec["docs"]["items"]: parts.append(img("doc-" + slug, t, "50%", spec["doc_links"][slug]))
    else: parts.append(img(name_, alt, link=link))
_fl = [("RELEASES", "../../releases"), ("REPORT A PROBLEM", "../../issues"), (spec["footer"]["license"].upper() + " LICENSE", "LICENSE"), ("THIRD-PARTY FILES", "docs/THIRD_PARTY.md")]
_L, _G, _W = 96, 14, 1280; _w = (_W - 2 * _L - _G * 3) / 4; _e = [0] + [_L + (i + 1) * (_w + _G) - _G / 2 for i in range(3)] + [_W]
for i, (lab, url) in enumerate(_fl): parts.append(img(f"footer{i}", lab.title(), f"{100 * (_e[i + 1] - _e[i]) / _W:.3f}%", url))
parts.append(img("footer4", spec["footer"]["credit"].replace("  ·  ", ", ")))
open(root + "/README.md", "w").write('<p align="center">' + "".join(parts) + "</p>\n")
