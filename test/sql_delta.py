"""Exercise the Emacs parser + real isolated browser against a disposable Git baseline."""
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import museum_pipeline as m


def block(sql, args=""):
    return f"#+begin_src sql {args}\n{sql}\n#+end_src\n"


def main(root, emacs):
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args]).strip()

    git("init", "-q")
    (root / "notes").mkdir()
    note = root / "notes/demo.org"
    unchanged = block("SELECT missing_column FROM missing_table;")
    hidden = block("INSTALL excel;", ":run no")
    note.write_text(unchanged + hidden + block("SELECT 42;"), "utf8")
    git("add", "notes")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline")
    base = git("rev-parse", "HEAD")
    # Explicit CRLF even on Linux. Compare only runnable declarations.
    prev = block("SELECT 42;") + hidden
    now = block("SELECT 42;", ":dataset fiat") + block("INSTALL excel;") + hidden
    draft = "#+WIKI_STATUS: draft\n" + prev
    examples = m.changed_sql([("mixed.org", prev, now.replace("\n", "\r\n")),
                              ("draft.org", "", draft), ("publish.org", draft, prev)], emacs)
    assert [(x["sourceLine"], x["dataset"]) for x in examples] == [(1, "fiat"), (4, None), (1, None)]
    try:
        m.changed_sql([("bad.org", "", block("SELECT 1;", ":run maybe"))], emacs)
    except m.Invalid as error:
        assert "bad.org:1" in str(error), error
    else:
        raise AssertionError("invalid header skipped")

    other = root / "notes/unselected.org"
    other.write_text(block("ATTACH 'a' AS demo;"), "utf8")

    def selected():
        review = m.review(root)
        review["files"] = [x for x in review["files"] if x["path"] == "notes/demo.org"]
        return review

    moved = "* 修改说明\n" + block("SELECT 42;") + unchanged + hidden
    note.write_text(moved, "utf8")
    assert m.check_sql_changes(root, selected(), emacs) == 0
    print("No browser needed for text-only edits, reordering, disabled or unselected SQL", flush=True)
    sql = block("SELECT name FROM demo_employees;") + block("SELECT 42;")
    pk = "CREATE TEMP TABLE demo_t(id INTEGER PRIMARY KEY); INSERT INTO demo_t VALUES(1); INSERT INTO demo_t VALUES(1);"
    note.write_text(moved + sql + block(pk, ":expect-error duplicate-key") +
                    block("CREATE TEMP TABLE demo_t(id INTEGER); SELECT * FROM demo_t;"), "utf8")
    snapshot = selected()
    assert m.check_sql_changes(root, snapshot, emacs) == 4
    print("Four changes passed, including duplicate occurrence, dataset, expected error and isolated table", flush=True)
    note.write_text("* 失败\n\n" + block("SELECT 42;", ":expect-error duplicate-key"), "utf8")
    for manifest, reason in [(snapshot, "selection changed"), (selected(), "demo.org:3")]:
        try:
            m.check_sql_changes(root, manifest, emacs)
        except m.Invalid as error:
            assert reason in str(error), error
            print(str(error), flush=True)
        else:
            raise AssertionError(reason)
    # Exercise the same CLI used by Emacs. No remote exists in the fixture.
    proc = subprocess.run([sys.executable, "-X", "utf8", str(Path(m.__file__)), "--root", str(root),
                           "sync", "--selection", "-", "--check-sql", "--emacs", emacs],
                          input=json.dumps(selected()).encode(), capture_output=True)
    assert proc.returncode == 1 and "demo.org:3" in json.loads(proc.stdout)["error"], proc.stderr
    print("CLI stopped before sync", flush=True)
    assert base == git("rev-parse", "HEAD")
    assert not git("diff", "--cached", "--name-only")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder), os.getenv("EMACS", "emacs"))
