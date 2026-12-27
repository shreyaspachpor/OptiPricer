"""
Refresh optipricer/viz/assets/vendor from the npm packages the charts use.

    npm pack daisyui@5.8.3 lucide-static@1.96.0   (then extract each .tgz)
    python tools/vendor_ui.py <daisyui>/package <lucide-static>/package

Only the listed components and icons are kept, without the sm: / md: / ...
variants, so that a saved chart stays small.
"""

import json
import re
import sys
from pathlib import Path

COMPONENTS = [
    "components/badge", "components/button", "components/card", "components/kbd",
    "components/range", "components/table", "utilities/join",
]
ICONS = [
    "activity", "box", "calendar-days", "chart-line", "circle-percent", "grid-3x3", "layers", "minus",
    "moon", "pause", "play", "plus", "rotate-ccw", "scale", "sliders-horizontal", "sun", "table-2",
    "target", "trending-down", "trending-up", "wallet",
]
OUT = Path(__file__).resolve().parent.parent / "optipricer" / "viz" / "assets" / "vendor"


def without_breakpoints(css):
    """Drop the @media (width>=...) blocks, which only hold responsive variants."""
    out, i = [], 0
    for match in re.finditer(r"@media \(width>=\d+px\)\{", css):
        if match.start() < i:
            continue
        out.append(css[i:match.start()])
        i, depth = match.end(), 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
    return "".join(out) + css[i:]


def main(daisyui, lucide):
    OUT.mkdir(exist_ok=True)
    version = json.loads((daisyui / "package.json").read_text())["version"]
    sheets = []
    for name in COMPONENTS:
        css = without_breakpoints((daisyui / f"{name}.css").read_text(encoding="utf-8"))
        sheets.append(re.sub(r"^/\*!.*?\*/\s*", "", css).strip())
    licence = (daisyui / "LICENSE").read_text(encoding="utf-8").strip()
    (OUT / "daisyui.css").write_text(
        f"/*! daisyUI {version}, selected components\n{licence}\n*/\n" + "\n".join(sheets) + "\n", encoding="utf-8")

    version = json.loads((lucide / "package.json").read_text())["version"]
    icons = {}
    for name in ICONS:
        svg = (lucide / "icons" / f"{name}.svg").read_text(encoding="utf-8")
        icons[name] = re.sub(r"\s+", " ", re.search(r"<svg.*?>(.*)</svg>", svg, re.S).group(1)).strip()
    licence = (lucide / "LICENSE").read_text(encoding="utf-8").strip()
    (OUT / "icons.js").write_text(
        f"/*! Lucide {version}, selected icons\n{licence}\n*/\nconst ICONS = {json.dumps(icons, indent=1)};\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
