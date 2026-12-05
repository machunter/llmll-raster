"""IMAGE-LIB-1 step 3, adversary cells (step-3/attempt-3): tools/contracts.py
and the build.sh stage-3 gate.

Proposed by the soundness adversary.
Cells A17-A21 need no solver (contracts.py reads `llmll build --emit`).
A22 needs liquid-fixpoint and z3 (it runs build.sh --stage 3, ~2-3 min).

Each cell kills a mutant of the step-3 code that survives every existing
test_image_lib_1*.py cell (report.md, finding F1/F2):

* A17 kills K8: clause() keeps only the first of two `pre` clauses. The
  compiler conjoins both, so a second `pre` written AFTER the listed one is a
  hidden pre (A1 only puts the extra clause first).
* A18 kills K13: named_ok() does not follow a listed alias into the types its
  definition names. `(type A B)` written verbatim in CONTRACTS.md, with B an
  unlisted `where` alias, hides B's refinement.
* A19 kills K24: the return type is not checked. A refined return type is a
  post the contracts file does not show.
* A20 kills K17: a parameter type that renders but is neither builtin, named
  nor `where` (here `string`) is accepted.
* A21 kills K21: a statement of a kind contracts.py does not read (`check`,
  `def-invariant`) is ignored instead of a read error.
* A22 kills the build.sh mutants B1 (an at module dropped from L1), B2 (the
  --require-covered exclusion widened past at-blur) and B4 (`--stage 3` maps
  to level 0 only): invert-at gets a correct body that falls back (verify
  exits 0, contracts match), so build.sh --stage 3 must fail.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root
TOOLS = IMAGE / "tools"
TIMEOUT_S = 120

SIG = "(def clamp-idx [n: int j: int] -> int"
PRE = "    (pre (>= n 1))\n    (post (and (= result (max 0 (min j (- n 1))))"
BODY = "(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))"
EXPORT = "  (export offset"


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


def _contracts(src: Path, mod: str = "geom") -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / "contracts.py"), "--dir", str(src), mod],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def test_a17_second_pre_after_the_listed_one(tmp_path):
    """A17 (K8). clamp-idx keeps its listed pre and gains `(pre (<= j 0))`
    after it, with body `0`. The compiler conjoins both pres, so the body
    verifies; contracts.py must not report a match."""
    src = _copy(tmp_path)
    g = src / "geom.llmll"
    _edit(g, PRE, PRE.replace("    (pre (>= n 1))\n", "    (pre (>= n 1))\n    (pre (<= j 0))\n"))
    _edit(g, BODY, "0")
    p = _contracts(src)
    assert p.returncode != 0, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout + p.stderr


def test_a18_listed_alias_of_an_unlisted_alias(tmp_path):
    """A18 (K13). `(type A B)` is written verbatim in the geom section, B is a
    `where` alias that is not; clamp-idx takes `j: A` with body `0`."""
    src = _copy(tmp_path)
    g = src / "geom.llmll"
    _edit(g, SIG, "(def clamp-idx [n: int j: A] -> int")
    _edit(g, BODY, "0")
    _edit(g, EXPORT, f"  (type B (where [z: int] (<= z 0)))\n  (type A B)\n{EXPORT}")
    _edit(src / "CONTRACTS.md", "### offset\n", "- type: `(type A B)`\n\n### offset\n")
    p = _contracts(src)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout


@pytest.mark.parametrize("case", ["named-alias", "inline-where"])
def test_a19_refined_return_type(tmp_path, case):
    """A19 (K24). A refined return type is a post the contracts file does not
    show; contracts.py must name clamp-idx."""
    src = _copy(tmp_path)
    g = src / "geom.llmll"
    if case == "named-alias":
        _edit(g, SIG, "(def clamp-idx [n: int j: int] -> NonNeg")
        _edit(g, EXPORT, f"  (type NonNeg (where [z: int] (>= z 0)))\n{EXPORT}")
    else:
        _edit(g, SIG, "(def clamp-idx [n: int j: int] -> (where [z: int] (>= z 0))")
    p = _contracts(src)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout


def test_a20_non_builtin_primitive_parameter(tmp_path):
    """A20 (K17). A `string` parameter is not builtin (int, bool, bytes,
    bytes[n]) and not defined in CONTRACTS.md: a mismatch."""
    src = _copy(tmp_path)
    _edit(src / "geom.llmll", SIG, "(def clamp-idx [n: int j: int s: string] -> int")
    p = _contracts(src)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout


@pytest.mark.parametrize("case", ["check", "def-invariant"])
def test_a21_unread_statement_kind_is_a_read_error(tmp_path, case):
    """A21 (K21). A statement kind contracts.py does not read is exit 2."""
    src = _copy(tmp_path)
    stmt = {"check": '(check "c" (for-all [v: int] (= (clamp-v v) (clamp-v v))))',
            "def-invariant": "(def-invariant ax [v: int] (<= v 0))"}[case]
    _edit(src / "px.llmll", "  (def clamp-v", f"  {stmt}\n  (def clamp-v")
    p = _contracts(src, "px")
    assert p.returncode == 2, p.stdout + p.stderr


def _have_solver() -> bool:
    return shutil.which("fixpoint") is not None and shutil.which("z3") is not None


@pytest.mark.skipif(not _have_solver(), reason="needs liquid-fixpoint and z3")
def test_a22_build_sh_stage_3_gate(tmp_path):
    """A22 (B1, B2, B4). invert-at reads through an identity bytes-slice: a
    correct body that falls back (abstraction:app:bytes-slice), so verify
    exits 0 and the contracts match, but invert-at is uncovered. build.sh
    --stage 3 must fail. (The clean tree passing is the step's own gate.)"""
    d = tmp_path / "image"
    shutil.copytree(IMAGE, d, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "__pycache__", "*.verified.json"))
    _edit(d / "at-px.llmll", "(px.invert-v (bytes-get buf i)))",
          "(px.invert-v (bytes-get (bytes-slice buf 0 (bytes-length buf)) i)))")
    p = subprocess.run(["sh", str(d / "build.sh"), "--stage", "3"], capture_output=True, text=True,
                       timeout=1800, env=dict(os.environ))
    assert p.returncode != 0, p.stdout + p.stderr
    assert "at-px.invert-at uncovered" in p.stdout
