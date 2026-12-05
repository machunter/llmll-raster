"""IMAGE-LIB-1 step 2, adversary cells, attempt 2: tools/contracts.py.

Proposed by the soundness adversary (step-2/attempt-2). No solver is needed: contracts.py only reads sources.

* A9 (finding F1): the attempt-1 fix (A2) rejects a parameter typed with a
  `where` alias named directly in the module or a direct import. A hidden pre
  still passes through three twins: an inline `(where ...)` parameter type, an
  alias of an alias, and an alias of an alias from an imported module. In each
  case `clamp-idx` with body `0` verifies, classify.py classes it `covered`,
  and contracts.py exits 0. They fail on 62c53939.
* A10 kills the surviving mutant K4 (contracts.py ignores the `where` aliases
  of imported modules). It passes on 62c53939.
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


def _contracts(src: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / "contracts.py"), "--dir", str(src), "geom"],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def _hide(src: Path, param_type: str, decls: str = "", imports: str = "") -> None:
    g = src / "geom.llmll"
    _edit(g, SIG, f"(def clamp-idx [n: int j: {param_type}] -> int")
    _edit(g, BODY, "0")
    if decls or imports:
        _edit(g, EXPORT, f"{imports}{decls}{EXPORT}")


@pytest.mark.parametrize("case", ["inline-where", "alias-of-alias", "imported-alias-of-alias"])
def test_a9_hidden_pre_twins_are_mismatches(tmp_path, case):
    """A9 (finding F1). Each variant restricts j to j <= 0, a pre that
    CONTRACTS.md (`pre: (>= n 1)`) does not show; the body `0` then verifies
    and is classed covered. contracts.py must name geom.clamp-idx."""
    src = _copy(tmp_path)
    if case == "inline-where":
        _hide(src, "(where [z: int] (<= z 0))")
    elif case == "alias-of-alias":
        _hide(src, "Small", decls=f"  {NONPOS}\n  (type Small NonPos)\n")
    else:
        (src / "rt.llmll").write_text(f"(module rt\n  (export NonPos)\n  {NONPOS})\n")
        (src / "rt2.llmll").write_text("(module rt2\n  (import rt)\n  (export Small)\n  (type Small rt.NonPos))\n")
        _hide(src, "rt2.Small", imports="  (import rt2)\n")
    p = _contracts(src)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "geom.clamp-idx" in p.stdout


def test_a10_imported_alias_is_a_mismatch(tmp_path):
    """A10. Kills mutant K4: contracts.py drops `refined |= <import>.refined`.
    A `where` alias declared in an imported module, named directly."""
    src = _copy(tmp_path)
    (src / "rt.llmll").write_text(f"(module rt\n  (export NonPos)\n  {NONPOS})\n")
    _hide(src, "rt.NonPos", imports="  (import rt)\n")
    p = _contracts(src)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "geom.clamp-idx: a parameter has the refined type NonPos" in p.stdout


# --- mutant killers needing the solver ------------------------------------

needs_solver = [
    pytest.mark.skipif(not os.environ.get("LLMLL_BIN"), reason="set LLMLL_BIN to a built llmll"),
    pytest.mark.skipif(shutil.which("fixpoint") is None and shutil.which("liquid-fixpoint") is None,
                       reason="needs liquid-fixpoint on PATH"),
]


def solver(f):
    for m in needs_solver:
        f = m(f)
    return f


def _classify(tmp: Path, src: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / "classify.py"), "--dir", str(src),
                           "--work", str(tmp / "work"), *args],
                          capture_output=True, text=True, timeout=600)


@solver
def test_a11_def_invariant_member_is_listed_uncovered(tmp_path):
    """A11. Kills mutant C9 (classify.py drops the `unseen` rows). A
    def-invariant is a member of px that the compiler verifies like a def
    (here its body falls back) but sexp.module does not read. It must be
    listed uncovered, so --require-covered exits 1."""
    src = _copy(tmp_path)
    _edit(src / "px.llmll", "  (export invert-v",
          "  (def-invariant ax [v: int] (> (string-length (int-to-string v)) 0))\n  (export invert-v")
    p = _classify(tmp_path, src, "--require-covered", "px")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "px.ax uncovered" in p.stdout


@solver
def test_a12_shell_module_is_classed_shell(tmp_path):
    """A12. Kills mutant C10 (classify.py ignores the shell level). Every
    function of `main` is class shell, even one that verifies."""
    src = _copy(tmp_path)
    (src / "main.llmll").write_text(
        "(module main\n  (def-shell f [x: int] -> int\n    (pre (>= x 0))\n"
        "    (post (= result x))\n    x))\n")
    p = _classify(tmp_path, src, "main")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "main.f shell" in p.stdout


def _image_tree(tmp: Path) -> Path:
    dst = tmp / "image"
    shutil.copytree(IMAGE, dst, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "__pycache__", "*.verified.json"))
    return dst


@solver
@pytest.mark.parametrize("case", ["clean", "contract-edit", "shape-only"])
def test_a13_build_sh_stage_2_gate(tmp_path, case):
    """A13. Kills the build.sh mutants: B1 (classify without
    --require-covered), B2 (contracts.py line dropped), B3 (`set -e` dropped).
    clean: exit 0. contract-edit: CONTRACTS.md's hflip-x post differs from the
    source (verify passes), so build.sh must fail (B2, B3). shape-only: the
    hflip-x post becomes range-only in both source and CONTRACTS.md, so it
    verifies and contracts match, but it is shape-verified, so build.sh must
    fail (B1)."""
    d = _image_tree(tmp_path)
    full = "(and (= result (- (- w 1) x)) (and (>= result 0) (< result w)))"
    rng = "(and (>= result 0) (< result w))"
    if case == "contract-edit":
        _edit(d / "CONTRACTS.md", f"### hflip-x\n- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`\n- post: `{full}`",
              f"### hflip-x\n- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`\n- post: `{rng}`")
    elif case == "shape-only":
        _edit(d / "CONTRACTS.md", f"### hflip-x\n- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`\n- post: `{full}`",
              f"### hflip-x\n- pre: `(and (>= w 1) (and (>= x 0) (< x w)))`\n- post: `{rng}`")
        _edit(d / "geom.llmll", f"(post {full})", f"(post {rng})")
    p = subprocess.run(["sh", str(d / "build.sh"), "--stage", "2"], capture_output=True, text=True,
                       timeout=900, env=dict(os.environ))
    if case == "clean":
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout + p.stderr


# --- unit cells for backup checks (LOW findings) ---------------------------

def _classify_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("image_classify", TOOLS / "classify.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = {"name": "f", "effective_level": "verified (liquid-fixpoint)",
        "post_level": "verified (liquid-fixpoint)", "post_exact": True, "drifts": []}


@pytest.mark.parametrize("case", ["no-post", "refuted", "overflow", "overflow-entry", "depends-on-refuted", "termination"])
def test_a14_class_of_backup_checks(case):
    """A14. Kills mutants C2, C3, C5, C6 (and C4 again) at the unit level, and
    the overflow-entry case is finding F5 (fails on 62c53939):
    each check alone makes an otherwise covered entry uncovered. End to end,
    the effective-level check removes the input first (see report, F4)."""
    c = _classify_mod()
    assert c.class_of(dict(GOOD), {}) == "covered"
    e, r = dict(GOOD), {}
    if case == "no-post":
        e["post_level"] = None
    elif case == "refuted":
        r["refuted_fns"] = ["f"]
    elif case == "overflow":
        r["overflow_tainted_fns"] = ["f"]
    elif case == "overflow-entry":
        # Finding F5: the compiler writes the per-entry key `overflow_tainted`
        # (ObligationAssembly.hs:1816) and no `overflow_tainted_fns` list.
        # Fails on 62c53939.
        e["overflow_tainted"] = True
    elif case == "depends-on-refuted":
        e["drifts"] = [{"kind": "depends-on-refuted", "callee": "g"}]
    else:
        r["termination_assumed_fns"] = [{"name": "f"}]
    assert c.class_of(e, r) == "uncovered"


@pytest.mark.parametrize("case", ["no-pre-line", "clause-before-entry", "entry-before-section"])
def test_a15_contracts_read_errors_exit_2(tmp_path, case):
    """A15. Kills mutants K7c, K8, K9: each malformed contracts file is a read
    error (exit 2), not a traceback."""
    src = _copy(tmp_path)
    cm = src / "CONTRACTS.md"
    t = cm.read_text()
    if case == "no-pre-line":
        _edit(cm, "### clamp-v\n- pre: none\n", "### clamp-v\n")
    elif case == "clause-before-entry":
        _edit(cm, "## px\n", "## px\n- pre: none\n")
    else:
        cm.write_text("### stray\n- pre: none\n- post: none\n\n" + t)
    p = subprocess.run(["python3", "-I", str(TOOLS / "contracts.py"), "--dir", str(src), "px"],
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    assert p.returncode == 2, p.stdout + p.stderr
    assert "Traceback" not in p.stderr


def test_a16_two_module_forms_is_a_read_error(tmp_path):
    """A16. Kills mutant S7 (sexp.module accepts a second (module ...) form,
    whose defs it then never reads)."""
    src = _copy(tmp_path)
    with (src / "px.llmll").open("a") as f:
        f.write("\n(module px2\n  (def sneaky [v: int] -> int (pre (= v 0)) (post (= result 0)) v))\n")
    p = subprocess.run(["python3", "-I", str(TOOLS / "contracts.py"), "--dir", str(src), "px"],
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    assert p.returncode == 2, p.stdout + p.stderr
    assert "expected one (module ...) form" in p.stderr
