"""IMAGE-LIB-1 step 2, adversary cells: tools/contracts.py and tools/classify.py.

Proposed by the soundness adversary (step-2/attempt-1). Its fixtures are in
tests/fixtures/image_lib_1_adv/.

* A1-A3 are the findings: the contract check reads a def differently from the
  compiler, so a hidden pre, or a def outside the (module ...) form, passes
  contracts.py and the classifier. They fail on ca1f3856.
* A4-A7 kill surviving mutants of classify.py and contracts.py (each test
  names its mutant). They pass on ca1f3856.

Every cell works on a temporary copy of the library.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root
TOOLS = IMAGE / "tools"
FIX = Path(__file__).resolve().parent / "fixtures" / "image_lib_1_adv"
TIMEOUT_S = 300

needs_solver = [
    pytest.mark.skipif(not os.environ.get("LLMLL_BIN"), reason="set LLMLL_BIN to a built llmll"),
    pytest.mark.skipif(shutil.which("fixpoint") is None and shutil.which("liquid-fixpoint") is None,
                       reason="needs liquid-fixpoint on PATH"),
]


def solver(f):
    for m in needs_solver:
        f = m(f)
    return f


def _copy(tmp: Path, *extra: Path) -> Path:
    src = tmp / "src"
    src.mkdir()
    for f in IMAGE.glob("*.llmll"):
        shutil.copy(f, src / f.name)
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    for f in extra:
        shutil.copy(f, src / f.name)
    return src


def _tool(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def _edit(p: Path, old: str, new: str) -> None:
    t = p.read_text()
    assert t.count(old) == 1, (p, old)
    p.write_text(t.replace(old, new))


def _classify(tmp: Path, src: Path, *args: str) -> subprocess.CompletedProcess:
    return _tool("classify.py", "--dir", str(src), "--work", str(tmp / "work"), *args)


def _rows(proc: subprocess.CompletedProcess) -> dict:
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return {(r["module"], r["function"]): r["class"] for r in json.loads(proc.stdout)}


INVERT = ("  (def invert-v [v: int] -> int\n"
          "    (pre (and (>= v 0) (<= v 255)))\n"
          "    (post (= result (- 255 v)))\n"
          "    (- 255 v))")
INVERT_HIDDEN_PRE = ("  (def invert-v [v: int] -> int\n"
                     "    (pre (= v 0))\n"
                     "    (pre (and (>= v 0) (<= v 255)))\n"
                     "    (post (= result (- 255 v)))\n"
                     "    255)")


# --- findings -------------------------------------------------------------

def test_a1_duplicate_pre_is_a_mismatch(tmp_path):
    """A1 (finding F1). The compiler conjoins every `pre` clause of a def
    (verify and the run-time check). A second, hidden `pre (= v 0)` lets the
    body `255` verify while contracts.py, which keeps only the last clause,
    reports a match. contracts.py must reject it."""
    src = _copy(tmp_path)
    _edit(src / "px.llmll", INVERT, INVERT_HIDDEN_PRE)
    p = _tool("contracts.py", "--dir", str(src), "px")
    assert p.returncode != 0, p.stdout + p.stderr
    assert "invert-v" in p.stdout + p.stderr


def test_a2_refined_param_type_is_a_mismatch(tmp_path):
    """A2 (finding F1). A refinement alias on a parameter is a pre the
    contract file does not show. clamp-idx with `j: NonPos` and body `0`
    verifies and is classed covered, while CONTRACTS.md promises the clamp
    for every j. contracts.py must reject it."""
    src = _copy(tmp_path)
    g = src / "geom.llmll"
    _edit(g, "(def clamp-idx [n: int j: int] -> int", "(def clamp-idx [n: int j: NonPos] -> int")
    _edit(g, "(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))", "0")
    _edit(g, "  (export offset", "  (type NonPos (where [z: int] (<= z 0)))\n  (export offset")
    p = _tool("contracts.py", "--dir", str(src), "geom")
    assert p.returncode != 0, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout + p.stderr


@solver
def test_a3_def_outside_the_module_form_is_seen(tmp_path):
    """A3 (finding F2). A def after the (module ...) form belongs to the
    module (the compiler verifies it and lists it in the trust report), but
    sexp.module reads only the module form: contracts.py and classify.py never
    see it, and `classify --require-covered px` exits 0 with an unproved
    function in px. Both tools must see it."""
    src = _copy(tmp_path)
    with (src / "px.llmll").open("a") as f:
        f.write("\n(def-shell sneaky [v: int] -> int\n  (pre (>= v 0))\n"
                "  (post (>= result 0))\n  (string-length (int-to-string v)))\n")
    c = _tool("contracts.py", "--dir", str(src), "px")
    assert c.returncode == 1 and "px.sneaky" in c.stdout, c.stdout + c.stderr
    k = _classify(tmp_path, src, "--require-covered", "px")
    assert k.returncode != 0 and "px.sneaky" in k.stdout + k.stderr, k.stdout + k.stderr


# --- mutant killers (pass on the change) ----------------------------------

@solver
def test_a4_termination_assumed_is_uncovered(tmp_path):
    """A4. Kills: classify.py drops the termination_assumed_fns check. `lp`
    has effective level verified and post_exact true; only that list makes it
    uncovered."""
    src = _copy(tmp_path, FIX / "termloop.llmll")
    assert _rows(_classify(tmp_path, src, "--json", "termloop")) == {("termloop", "lp"): "uncovered"}


@solver
def test_a5_meet_downgrade_is_uncovered(tmp_path):
    """A5. Kills: classify.py drops the effective-level check. `u`'s own post
    verifies (post_level verified) but its callee's post is assumed, so the
    effective level is asserted: uncovered, not shape-verified."""
    src = _copy(tmp_path, FIX / "fbdep.llmll", FIX / "fbuse.llmll")
    assert _rows(_classify(tmp_path, src, "--json", "fbuse")) == {("fbuse", "u"): "uncovered"}


@solver
def test_a6_require_covered_exit_code(tmp_path):
    """A6. Kills: classify.py ignores --require-covered (the build.sh gate).
    Exit 0 on the library, 1 with a refuting clamp-idx body."""
    src = _copy(tmp_path)
    ok = _classify(tmp_path, src, "--require-covered", "px", "geom")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    _edit(src / "geom.llmll", "(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))", "(if (< j 0) 0 j)")
    bad = _classify(tmp_path, src, "--require-covered", "geom")
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "geom.clamp-idx uncovered" in bad.stdout


@pytest.mark.parametrize("case", ["pre", "extra-def", "extra-def-shell", "missing-def", "no-section"])
def test_a7_contracts_mismatches(tmp_path, case):
    """A7. Kills, in order: contracts.py skips the pre; drops the
    source-minus-contracts check; reads only `def` (not `def-shell`); drops the
    contracts-minus-source check; skips a module without a section."""
    src = _copy(tmp_path)
    px, cm = src / "px.llmll", src / "CONTRACTS.md"
    if case == "pre":
        _edit(px, "    (pre (and (>= v 0) (<= v 255)))\n    (post (= result (- 255 v)))",
              "    (pre (and (>= v 0) (<= v 254)))\n    (post (= result (- 255 v)))")
        want = "px.invert-v: pre differs"
    elif case in ("extra-def", "extra-def-shell"):
        kw = "def" if case == "extra-def" else "def-shell"
        _edit(px, "  (def clamp-v", f"  ({kw} extra [v: int] -> int\n    v)\n  (def clamp-v")
        want = "px.extra: in px.llmll, not in the contracts file"
    elif case == "missing-def":
        _edit(cm, "### clamp-v\n", "### clamp-w\n- pre: none\n- post: none\n\n### clamp-v\n")
        want = "px.clamp-w: in the contracts file, not in px.llmll"
    else:
        _edit(cm, "## px\n", "## pxx\n")
        want = "px: no section in the contracts file"
    p = _tool("contracts.py", "--dir", str(src), "px")
    assert p.returncode == 1, p.stdout + p.stderr
    assert want in p.stdout


@pytest.mark.parametrize("case", ["dup-fn", "dup-kind", "no-post-line"])
def test_a8_contracts_file_format_errors(tmp_path, case):
    """A8. Kills: contracts.py accepts a function listed twice, a clause given
    twice, or an entry without a post line (each must be exit 2, a read error)."""
    src = _copy(tmp_path)
    cm = src / "CONTRACTS.md"
    if case == "dup-fn":
        _edit(cm, "### clamp-v\n", "### clamp-v\n- pre: none\n- post: none\n\n### clamp-v\n")
    elif case == "dup-kind":
        _edit(cm, "### clamp-v\n- pre: none\n", "### clamp-v\n- pre: none\n- pre: none\n")
    else:
        t = cm.read_text()
        i = t.index("### clamp-v\n")
        j = t.index("- post:", i)
        cm.write_text(t[:j] + t[t.index("\n", j) + 1:])
    p = _tool("contracts.py", "--dir", str(src), "px")
    assert p.returncode == 2, p.stdout + p.stderr
