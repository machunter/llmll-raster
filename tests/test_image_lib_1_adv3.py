"""IMAGE-LIB-1 step 2, adversary pass 3 (attempt 3).

F1 (MEDIUM): contracts.py reads refined types only from imports it finds as
`DIR/<import>.llmll`. The compiler also resolves an import from a
subdirectory (`(import lib.rt)` -> `DIR/lib/rt.llmll`), from `.ast.json`, and
from the hub cache `~/.llmll/modules/` (always for `hub.*`, and as the
fallback for any import not found under DIR). A `where` alias reached that
way hides a pre that CONTRACTS.md does not show; with the hub cache the hidden
pre reaches `build.sh` exit 0 and `geom.clamp-idx covered` for the body `0`.
contracts.py must fail closed on an import it cannot read from DIR.

L1-L3 (LOW): unit cells for three backup checks no other cell kills
(see report.md): sexp's `defined twice`, classify's `e is None`, and
classify's import-verify exit check. They use a fake llmll, no solver.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root
TOOLS = IMAGE / "tools"
TIMEOUT_S = 120

SIG = "(def clamp-idx [n: int j: int] -> int"
BODY = "(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))"
EXPORT = "  (export offset"
NONPOS = "(type NonPos (where [z: int] (<= z 0)))"


def _copy(tmp: Path) -> Path:
    src = tmp / "src"
    src.mkdir()
    for f in IMAGE.glob("*.llmll"):
        shutil.copy(f, src / f.name)
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    return src


def _edit(p: Path, old: str, new: str) -> None:
    t = p.read_text()
    assert t.count(old) == 1, (p, old)
    p.write_text(t.replace(old, new))


def _tool(name: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S, env=env)


# --- F1: a refined type behind an import contracts.py cannot read ----------

@pytest.mark.parametrize("case", ["hub-fallback", "hub-prefix", "subdir", "ast-json"])
def test_f1_unreadable_import_hides_a_pre(tmp_path, case):
    """F1. clamp-idx gets `j` restricted to j <= 0 through a `where` alias in
    an import that is not `DIR/<import>.llmll`; the body `0` then verifies.
    contracts.py must not report a match."""
    src = _copy(tmp_path)
    home = tmp_path / "home"
    hub = home / ".llmll" / "modules"
    hub.mkdir(parents=True)
    if case == "hub-fallback":
        (hub / "rt.llmll").write_text(f"(module rt\n  (export NonPos)\n  {NONPOS})\n")
        imp, ty = "rt", "rt.NonPos"
    elif case == "hub-prefix":
        (hub / "nn.llmll").write_text(f"(module hub.nn\n  (export NonPos)\n  {NONPOS})\n")
        imp, ty = "hub.nn", "hub.nn.NonPos"
    elif case == "subdir":
        (src / "lib").mkdir()
        (src / "lib" / "rt.llmll").write_text(f"(module lib.rt\n  (export NonPos)\n  {NONPOS})\n")
        imp, ty = "lib.rt", "lib.rt.NonPos"
    else:
        # Any JSON body: contracts.py does not read it today, so the content
        # does not matter for the static check.
        (src / "rt.ast.json").write_text("{}\n")
        imp, ty = "rt", "rt.NonPos"
    g = src / "geom.llmll"
    _edit(g, SIG, f"(def clamp-idx [n: int j: {ty}] -> int")
    _edit(g, BODY, "0")
    _edit(g, EXPORT, f"  (import {imp})\n{EXPORT}")
    p = _tool("contracts.py", "--dir", str(src), "geom", env={**os.environ, "HOME": str(home)})
    assert p.returncode != 0, p.stdout + p.stderr
    assert "geom" in p.stdout + p.stderr


# --- LOW: backup checks, killed with a fake llmll ---------------------------

FAKE = r'''
import json, sys
args = sys.argv[1:]
mod = args[-1].removesuffix(".llmll")
mode = {MODE!r}
if "--json" not in args:
    # plain `verify` of an import
    sys.exit(1 if mode == "import-fails" else 0)
names = {NAMES!r}[mod]
if mode == "missing-entry":
    names = names[1:]
good = {{"effective_level": "verified (liquid-fixpoint)", "post_level": "verified (liquid-fixpoint)",
        "post_exact": True, "drifts": []}}
print(json.dumps({{"trust_report": {{"entries": [dict(good, name=n) for n in names], "refuted_fns": []}}}}))
'''


def _fake(tmp: Path, mode: str, names: dict) -> dict:
    f = tmp / "fake_llmll.py"
    f.write_text(FAKE.format(MODE=mode, NAMES=names))
    return {**os.environ, "LLMLL_BIN": f"{sys.executable} {f}"}


def test_l1_def_defined_twice_is_a_read_error(tmp_path):
    """LOW L1. Kills: sexp.module drops its `defined twice` check (the last
    def would win silently). The compiler rejects the duplicate today
    (duplicate-definition), so this is a backup."""
    src = _copy(tmp_path)
    _edit(src / "px.llmll", "  (def clamp-v",
          "  (def invert-v [v: int] -> int\n    (pre (= v 0))\n    (post (= result 255))\n    255)\n  (def clamp-v")
    p = _tool("contracts.py", "--dir", str(src), "px")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "defined twice" in p.stderr


def test_l2_def_missing_from_the_report_is_uncovered(tmp_path):
    """LOW L2. Kills: classify.py classes an own def that the trust report
    does not list as anything but uncovered (`e is None`)."""
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(IMAGE / "px.llmll", src / "px.llmll")
    env = _fake(tmp_path, "missing-entry", {"px": ["invert-v", "threshold-v", "gray-v", "clamp-v"]})
    p = _tool("classify.py", "--dir", str(src), "--work", str(tmp_path / "w"),
              "--require-covered", "px", env=env)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "px.invert-v uncovered" in p.stdout


def test_l3_failed_import_verify_is_an_error(tmp_path):
    """LOW L3. Kills: classify.py ignores the exit code of an import's
    `verify`. With a fake llmll whose import verify fails and whose importer
    report is all covered, classify must exit 2 and name the import."""
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(IMAGE / "geom.llmll", src / "geom.llmll")
    (src / "use.llmll").write_text("(module use\n  (import geom)\n  (export f)\n"
                                   "  (def f [x: int] -> int (post (= result x)) x))\n")
    env = _fake(tmp_path, "import-fails", {"use": ["f"], "geom": []})
    p = _tool("classify.py", "--dir", str(src), "--work", str(tmp_path / "w"), "use", env=env)
    assert p.returncode == 2, p.stdout + p.stderr
    assert "import geom" in p.stderr
