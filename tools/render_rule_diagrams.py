"""Regenerate trusted WBS artwork offline after a structure or style change."""
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# PlantUML 1.2025.2, local standalone distribution and Maven Central respectively.
JARS = {
    "52e528e82893e0d77a639a0c63e3630af7bbdaa2e549c5f736d9c44d83488e11",
    "1cd5997e353fc23bf9ddcf78d57ba846c1aa8a33dc4e3787872c8dec34fd35ce",
}


def automatic(source, digest, style):
    default = Path(__file__).resolve().parents[2] / ".utils/plantuml/plantuml.jar"
    jar = Path(os.getenv("MUSEUM_PLANTUML_JAR") or default).resolve()
    if not jar.is_file() or hashlib.sha256(jar.read_bytes()).hexdigest() not in JARS:
        raise ValueError("需要已核验的 PlantUML 1.2025.2，请检查 MUSEUM_PLANTUML_JAR")
    return render(jar, source, digest, style)


def render(jar, source, digest, style):
    # Only accept the WBS vocabulary produced by rule_lab.views. Never accept
    # free-form PlantUML, remote includes, links or paths from the article.
    lines = source.splitlines()
    if (len(lines) < 4 or lines[:2] != ["@startwbs", "!include " + style.name]
            or lines[-1] != "@endwbs" or not all(
                re.fullmatch(r"\*{1,6} (?:AND|OR|NOT|[\u4e00-\u9fffA-Za-z0-9]{1,49} (?:= (?:true|false)|[<>]=? [0-9]{1,5}))", line)
                for line in lines[2:-1])):
        raise ValueError("只接受规则树生成的 WBS")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        images = {}
        files = []
        # Embed the trusted style here, so the JVM can run without include permissions.
        ink = style.read_text("utf8")
        for theme in ("light", "dark"):
            path = root / (theme + ".puml")
            path.write_text("\n".join([lines[0], '!$THEME = "' + theme + '"', ink, *lines[2:]]), encoding="utf8")
            files.append(path)
        try:
            subprocess.run(["java", "-Djava.awt.headless=true", "-DPLANTUML_SECURITY_PROFILE=SANDBOX",
                            "-jar", str(jar), "-charset", "UTF-8", "-tsvg", *map(str, files)],
                           cwd=root, check=True, timeout=30, capture_output=True)
            for path in files:
                svg = ET.parse(path.with_suffix(".svg")).getroot()
                if svg.get("data-diagram-type") != "WBS":
                    raise ValueError("PlantUML 未生成 WBS 图形")
                # The upstream style activates svginteractive. Never embed its script or style blocks.
                shapes = []
                for e in svg.iter():
                    tag = e.tag.split("}")[-1]
                    if tag in ("rect", "line", "text"):
                        shapes.append([tag, e.attrib, e.text or ""])
                images[path.stem] = [svg.get("viewBox"), shapes]
        except (OSError, ET.ParseError, subprocess.SubprocessError) as exc:
            raise ValueError("无法生成规则图，请检查 Java 和 PlantUML 安装") from exc
        return dict(digest=digest, images=images)


def generate(jar):
    import rule_lab as lab
    style = lab.SOURCE.with_name(lab.STYLE)
    for key in lab.registry():
        _, puml, _ = lab.views(lab.load(key))
        source, digest = lab.layout(puml)
        data = render(jar, source, digest, style)
        lab.SOURCE.with_name(key + ".wbs.json").write_bytes(
            (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())


if __name__ == "__main__":
    generate(Path(sys.argv[1]).resolve())
