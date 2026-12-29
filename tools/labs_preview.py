"""Build a four-note preview through the unmodified build entry point."""
import argparse
import shutil
import tempfile
from pathlib import Path
import museum_pipeline as pipeline

parser = argparse.ArgumentParser()
parser.add_argument("notes", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--emacs", default="emacs")
parser.add_argument("--baseline", action="store_true")
args = parser.parse_args()
root = args.notes.resolve()
with tempfile.TemporaryDirectory(dir=root) as scratch:
    subset = Path(scratch)
    for name in ("pages", "assets", "resources"):
        shutil.copytree(root / name, subset / name)
    for name in ("ai-center.html", "ai-public.json", "assets.json", "museum.json"):
        shutil.copy2(root / name, subset / name)
    for prefix in ("8d31c2a7", "9c6e12b4", "689b15e0", "a35c610d"):
        source, = (root / "notes").rglob(prefix + "*.org")
        if (root / "note-assets" / source.stem).is_dir():
            shutil.copytree(root / "note-assets" / source.stem, subset / "note-assets" / source.stem)
        dest = subset / source.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if args.baseline:
            dest.write_bytes(pipeline.git(root, "show", "1e60d4a:" + source.relative_to(root).as_posix(), binary=True))
        else:
            shutil.copy2(source, dest)
    pipeline.build(subset, Path(__file__).resolve().parents[1], args.output, args.emacs)
