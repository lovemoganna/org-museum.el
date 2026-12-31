"""Regenerate trusted WBS artwork offline after a structure or style change."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import rule_lab as lab


def generate(jar):
    style = lab.SOURCE.with_name(lab.STYLE)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / lab.STYLE).write_bytes(style.read_bytes())
        for key in lab.registry():
            rule = lab.load(key)
            _, puml, _ = lab.views(rule)
            source, digest = lab.layout(puml)
            images = {}
            for theme in ("light", "dark"):
                path = root / (key + ".puml")
                path.write_text(source.replace("@startwbs", '@startwbs\n!$THEME = "' + theme + '"'), encoding="utf8")
                subprocess.run(["java", "-jar", str(jar), "-charset", "UTF-8", "-tsvg", str(path)],
                               check=True, timeout=30)
                svg = ET.parse(path.with_suffix(".svg")).getroot()
                if svg.get("data-diagram-type") != "WBS":
                    raise ValueError("PlantUML did not render a WBS")
                # The upstream style activates svginteractive. Never embed its script or style blocks.
                shapes = []
                for e in svg.iter():
                    tag = e.tag.split("}")[-1]
                    if tag in ("rect", "line", "text"):
                        shapes.append([tag, e.attrib, e.text or ""])
                images[theme] = [svg.get("viewBox"), shapes]
            data = dict(digest=digest, images=images)
            lab.SOURCE.with_name(key + ".wbs.json").write_bytes(
                (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())


if __name__ == "__main__":
    generate(Path(sys.argv[1]).resolve())
