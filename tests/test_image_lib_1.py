"""IMAGE-LIB-1: the image library and its coverage machinery, end to end.

Design: https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md
(Rev 4b), Parts A and D.

Ported from llmll's scripts/tests/test_image_lib_1.py (branch
image-lib-1/step-1, 9027c4f1). Its D and A cells (D1-D10, A1, A2, A3.1-A3.3:
the step-1 witnesses of `verify --determinacy` over det.llmll and adv*.llmll)
test the compiler and stay in the llmll repository.

* L cells: the library modules, their classes, contracts, the PNM codec and
  the shell (with the step-5 adversary cells).
* M, MA cells: tools/mutants.py and `build.sh --mutants`.
* R cells: tools/ratchet.py.

Every test that verifies needs a built llmll (LLMLL_BIN), liquid-fixpoint and
z3 on PATH. Each runs in its own temporary folder (no sidecar in the repo).
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "image_lib_1"
TIMEOUT_S = 300

solver = [
    pytest.mark.skipif(not os.environ.get("LLMLL_BIN"), reason="set LLMLL_BIN to a built llmll"),
    pytest.mark.skipif(
        shutil.which("liquid-fixpoint") is None and shutil.which("fixpoint") is None,
        reason="needs liquid-fixpoint on PATH",
    ),
    pytest.mark.skipif(shutil.which("z3") is None, reason="the native recheck needs z3 on PATH"),
]


def needs_solver(f):
    for m in solver:
        f = m(f)
    return f


def _llmll() -> list[str]:
    return shlex.split(os.environ["LLMLL_BIN"])


def _run(cwd: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*_llmll(), *args], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_S, env=env
    )


def _json(proc: subprocess.CompletedProcess) -> dict:
    line = next(ln for ln in proc.stdout.splitlines() if ln.strip().startswith("{"))
    return json.loads(line)


def _entries(doc: dict) -> dict:
    return {e["name"]: e for e in doc["trust_report"]["entries"]}



# ---------------------------------------------------------------------------
# Step 2 (the L cells for px and geom): px.llmll and
# geom.llmll, tools/contracts.py and tools/classify.py. Each cell works on a
# temporary copy, so no sidecar or work/ folder is written in the repo.

IMAGE = REPO_ROOT  # the library is the repository root
IMAGE_TOOLS = IMAGE / "tools"
PX_GEOM = {
    "px": ["invert-v", "threshold-v", "gray-v", "clamp-v"],
    "geom": ["offset", "row-of", "col-of", "chan-of", "hflip-x", "vflip-y", "clamp-idx", "scale-src"],
}


def _image_copy(tmp: Path, *extra: Path) -> Path:
    src = tmp / "src"
    src.mkdir()
    for f in IMAGE.glob("*.llmll"):
        shutil.copy(f, src / f.name)
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    # classify.py reads per-module limits from --dir; without this file at-resize
    # verifies at the 2048 MB default and passes or fails by chance (peak 1.90-2.06 GB).
    shutil.copy(IMAGE / "solver-limits.txt", src / "solver-limits.txt")
    for f in extra:
        shutil.copy(f, src / f.name)
    # IMAGE-LIB-2: the hole-workflow skeletons and fills (contracts.py reads a
    # Y4M module from holed/ until its root module exists).
    for d in ("holed", "fills"):
        if (IMAGE / d).is_dir():
            shutil.copytree(IMAGE / d, src / d)
    return src


def _tool(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(IMAGE_TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def _classify(tmp: Path, src: Path, *modules: str) -> list[dict]:
    proc = _tool("classify.py", "--dir", str(src), "--work", str(tmp / "work"), "--json", *modules)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


@needs_solver
def test_l1_px_geom_all_covered(tmp_path):
    """L1. `classify.py px geom` classes all 12 functions `covered`."""
    rows = _classify(tmp_path, _image_copy(tmp_path), "px", "geom")
    got = {(r["module"], r["function"]): r["class"] for r in rows}
    want = {(m, f): "covered" for m, fs in PX_GEOM.items() for f in fs}
    assert got == want
    assert len(rows) == 12


@needs_solver
def test_l2_classify_own_entries_and_exactness(tmp_path):
    """L2. An importer of geom: its report also lists the geom.* entries, and
    the classifier classes only its own two functions. The exact post is
    covered; the range-only post verifies and is shape-verified. Fails if
    imported entries are counted or if `post_exact` is ignored."""
    src = _image_copy(tmp_path, FIXTURES / "geomuse.llmll")
    rows = _classify(tmp_path, src, "geomuse")
    got = {(r["module"], r["function"]): r["class"] for r in rows}
    assert got == {("geomuse", "mirror"): "covered", ("geomuse", "mirror-range"): "shape-verified"}
    rng = next(r for r in rows if r["function"] == "mirror-range")
    assert rng["effective_level"].startswith("verified") and rng["post_exact"] is False


def test_l3_contracts_match_and_catch_an_edit(tmp_path):
    """L3. contracts.py exits 0 on the tree. With one post clause edited in a
    copy (hflip-x loses its range conjunct), it exits 1 and names the function."""
    ok = _tool("contracts.py")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    src = _image_copy(tmp_path)
    g = src / "geom.llmll"
    text = g.read_text()
    old = "(post (and (= result (- (- w 1) x)) (and (>= result 0) (< result w))))"
    assert text.count(old) == 1
    g.write_text(text.replace(old, "(post (= result (- (- w 1) x)))"))
    bad = _tool("contracts.py", "--dir", str(src))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "geom.hflip-x: post differs" in bad.stdout
    assert "geom.vflip-y" not in bad.stdout


def test_l4_geom_matches_the_div_var_fixture():
    """L4. geom.llmll keeps the DIV-VAR-1 fixture's six functions, clause and
    body, except the hflip-x range conjunct (P7)."""
    import sys
    sys.path.insert(0, str(IMAGE_TOOLS))
    try:
        import sexp
    finally:
        sys.path.remove(str(IMAGE_TOOLS))

    def defs(p: Path) -> dict:
        (mod,) = [f for f in sexp.parse(p.read_text()) if f and f[0] == "module"]
        return {f[1]: f for f in mod[2:] if isinstance(f, list) and f and f[0] == "def"}

    lib = defs(IMAGE / "geom.llmll")
    fix = defs(Path(__file__).resolve().parent / "fixtures" / "div_var_1" / "geom.llmll")
    assert set(fix) == {"offset", "row-of", "col-of", "chan-of", "hflip-x", "scale-src"}
    for n in fix:
        a, b = sexp.show(lib[n]), sexp.show(fix[n])
        if n == "hflip-x":
            b = b.replace("(post (= result (- (- w 1) x)))",
                          "(post (and (= result (- (- w 1) x)) (and (>= result 0) (< result w))))")
        assert a == b, n
    assert "work/" in (IMAGE / ".gitignore").read_text().split()


# (module file, function, old body, refuting body): the plan's refuting
# bodies; row-of with (/ i w) is edge case 2.
L_MUTANTS = [
    ("geom.llmll", "row-of", "    (/ i (* w c)))\n", "    (/ i w))\n"),
    ("geom.llmll", "clamp-idx", "(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))", "(if (< j 0) 0 j)"),
    ("px.llmll", "invert-v", "    (- 255 v))\n", "    (- 254 v))\n"),
]


@needs_solver
@pytest.mark.parametrize("mod,fn,old,new", L_MUTANTS, ids=[m[1] for m in L_MUTANTS])
def test_l5_refuting_body_is_refuted(tmp_path, mod, fn, old, new):
    """L5. Each refuting body of the contract plan is refuted, and only it."""
    text = (IMAGE / mod).read_text()
    assert text.count(old) == 1
    (tmp_path / mod).write_text(text.replace(old, new))
    proc = _run(tmp_path, "--json", "verify", "--trust-report", mod)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    report = _json(proc)["trust_report"]
    assert report["refuted_fns"] == [fn]
    rows = _classify(tmp_path, tmp_path, mod.removesuffix(".llmll"))
    assert {r["function"]: r["class"] for r in rows}[fn] == "uncovered"


# ---------------------------------------------------------------------------
# Step 3 (plan amendment 2026-11-30): tools/contracts.py reads the compiler's
# parse (`llmll build M.llmll --emit`, JSON-AST) and follows no alias or
# import. A parameter or return type must be builtin or a module type written
# verbatim in CONTRACTS.md.

NONPOS_DECL = "(type NonPos (where [z: int] (<= z 0)))"


@pytest.mark.parametrize("case", ["local-alias", "listed-verbatim", "listed-differs"])
def test_l6_contracts_local_where_alias(tmp_path, case):
    """L6. clamp-idx with `j: NonPos`, a local `where` alias, and body `0`.
    local-alias: the alias is not in CONTRACTS.md, so its refinement is a pre
    the contracts file does not show (exit 1, names geom.clamp-idx).
    listed-verbatim: the same declaration written in the geom section is
    accepted (exit 0). listed-differs: a listed declaration that differs from
    the source is a mismatch (exit 1)."""
    src = _image_copy(tmp_path)
    g, cm = src / "geom.llmll", src / "CONTRACTS.md"
    text = g.read_text()
    for old, new in (("(def clamp-idx [n: int j: int] -> int", "(def clamp-idx [n: int j: NonPos] -> int"),
                     ("(if (< j 0) 0 (if (> j (- n 1)) (- n 1) j))", "0"),
                     ("  (export offset", f"  {NONPOS_DECL}\n  (export offset")):
        assert text.count(old) == 1
        text = text.replace(old, new)
    g.write_text(text)
    # Step 4 (plan amendment 2026-12-01): the entry records the signature as
    # declared, so the copy records `j: NonPos`; only the type rule decides.
    c = cm.read_text()
    old_sig = "- sig: `[n: int j: int] -> int`\n"
    assert c.count(old_sig) == 1
    cm.write_text(c.replace(old_sig, "- sig: `[n: int j: NonPos] -> int`\n"))
    listed = {"listed-verbatim": NONPOS_DECL,
              "listed-differs": "(type NonPos (where [z: int] (< z 0)))"}.get(case)
    if listed:
        c = cm.read_text()
        assert c.count("### offset\n") == 1
        cm.write_text(c.replace("### offset\n", f"- type: `{listed}`\n\n### offset\n"))
    p = _tool("contracts.py", "--dir", str(src), "geom")
    if case == "listed-verbatim":
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode == 1, p.stdout + p.stderr
        assert "geom.clamp-idx: a parameter has the refined type NonPos" in p.stdout
    if case == "listed-differs":
        assert "type NonPos differs" in p.stdout


# ---------------------------------------------------------------------------
# Step 3 (the L cells for at): the per-index generators, split over five
# modules so each verifies within the default solver limits (plan amendment
# 2026-11-30). blur-at is exempt from the covered target (F1 list): the
# product check refuses its body, so it falls back and is `uncovered`.

AT = {
    "at-px": {"invert-at": "covered", "threshold-at": "covered", "gray-at": "covered"},
    "at-flip": {"hflip-at": "covered", "vflip-at": "covered"},
    "at-crop": {"crop-at": "covered"},
    "at-resize": {"resize-at": "covered"},
    "at-blur": {"blur-at": "uncovered"},
}


@needs_solver
@pytest.mark.parametrize("mod", list(AT))
def test_l7_at_classes(tmp_path, mod):
    """L7. `classify.py` on each at module: every generator is covered
    (verified, post exact), except blur-at, which is uncovered."""
    rows = _classify(tmp_path, _image_copy(tmp_path), mod)
    assert {r["function"]: r["class"] for r in rows if r["module"] == mod} == AT[mod]
    assert {r["module"] for r in rows} == {mod}


def test_l8_at_invariants():
    """L8. No at body calls an at function (its own or a sibling module's),
    and no at post calls anything: its atoms are builtins, parameters,
    literals and `result`, never a qualified or library name."""
    import sys
    sys.path.insert(0, str(IMAGE_TOOLS))
    try:
        import sexp
    finally:
        sys.path.remove(str(IMAGE_TOOLS))
    at_fns = {f for fs in AT.values() for f in fs}
    post_ops = {"=", "+", "-", "*", "/", "mod", "and", "or", ">=", "<", "max", "min", "bytes-get", "result"}
    seen = set()
    for mod, fns in AT.items():
        (m,) = [f for f in sexp.parse((IMAGE / f"{mod}.llmll").read_text()) if f and f[0] == "module"]
        defs = {f[1]: f for f in m[2:] if isinstance(f, list) and f and f[0] == "def"}
        assert set(defs) == set(fns), mod
        for name, d in defs.items():
            seen.add(name)
            params = {p.split(":")[0] for p in sexp.tokens(d[2])} if isinstance(d[2], list) else set()
            post = next(x for x in d if isinstance(x, list) and x and x[0] == "post")
            body = d[-1]
            for a in sexp.tokens(body):
                assert a not in at_fns and not a.startswith("at-"), (name, a)
            for a in sexp.tokens(post[1]):
                assert "." not in a, (name, a)
                assert a in post_ops or a in params or a.lstrip("-").isdigit(), (name, a)
    assert seen == at_fns


# (module, function, old, new): the refuting bodies of the contract plan.
AT_MUTANTS = [
    ("at-px", "invert-at", "(px.invert-v (bytes-get buf i))", "(- 254 (bytes-get buf i))"),
    ("at-px", "threshold-at", "(px.threshold-v (bytes-get buf i) t)", "(px.threshold-v (bytes-get buf i) (+ t 1))"),
    ("at-px", "gray-at",
     "(px.gray-v (bytes-get buf (* 3 i)) (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (+ (* 3 i) 2)))",
     "(/ (+ (bytes-get buf (* 3 i)) (+ (bytes-get buf (+ (* 3 i) 1)) (bytes-get buf (+ (* 3 i) 2)))) 2)"),
    ("at-flip", "hflip-at",
     "(let [(y (geom.row-of w c h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) "
     "(xf (geom.hflip-x w x)) (j (geom.offset w h c y xf k))] (bytes-get buf j))", "(bytes-get buf i)"),
    ("at-flip", "vflip-at",
     "(let [(y (geom.row-of w c h i)) (x (geom.col-of w c h i)) (k (geom.chan-of c i)) "
     "(yf (geom.vflip-y h y)) (j (geom.offset w h c yf x k))] (bytes-get buf j))", "(bytes-get buf i)"),
    # The row stride (* cw c) is used for both the row and the column, so the
    # mutant puts w for cw in both. Changing the row alone stops at the memory
    # limit (exit 5, peak ~2.1 GB) instead of being refuted (step 3 attempt 3).
    ("at-crop", "crop-at", "(y (geom.row-of cw c ch i)) (x (geom.col-of cw c ch i))",
     "(y (geom.row-of w c ch i)) (x (geom.col-of w c ch i))"),
    ("at-resize", "resize-at", "(sx (geom.scale-src w dw x))", "(sx (/ (* (+ x 1) w) dw))"),
]


@needs_solver
@pytest.mark.parametrize("mod,fn,old,new", AT_MUTANTS, ids=[m[1] for m in AT_MUTANTS])
def test_l9_at_refuting_body_is_refuted(tmp_path, mod, fn, old, new):
    """L9. Each refuting body of the at contract plan is refuted, and only it.
    The imports px and geom are verified first, for their sidecars."""
    src = _image_copy(tmp_path)
    for imp in ("px", "geom"):
        p = _run(src, "verify", f"{imp}.llmll")
        assert p.returncode == 0, p.stdout + p.stderr
    f = src / f"{mod}.llmll"
    text = f.read_text()
    assert text.count(old) == 1
    f.write_text(text.replace(old, new))
    lim = _solver_limits().get(mod, []) or L9_TEST_LIMITS.get(fn, [])
    proc = _run(src, *lim, "--json", "verify", "--trust-report", f.name)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert _json(proc)["trust_report"]["refuted_fns"] == [fn]


# User decision 2026-12-02 (step 5 BLOCKED): the crop-at refuting body peaks at
# 2.05-2.48 GB before it is refuted, over the 2048 MB default, on the committed
# step-4 tree too. This raise is for this test cell only: it gives the solver
# more memory to find the refutation and proves nothing. solver-limits.txt and
# build.sh keep the default for at-crop, so L11 is unchanged.
L9_TEST_LIMITS: dict[str, list[str]] = {"crop-at": ["--solver-mem-mb", "4096"]}


def _solver_limits() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in (IMAGE / "solver-limits.txt").read_text().splitlines():
        parts = line.split("#", 1)[0].split()
        if parts:
            out[parts[0]] = parts[1:]
    return out


def test_l11_only_at_resize_raises_a_solver_limit():
    """L11. User decision 2026-11-30: every module verifies under the default
    solver limits except at-resize (one function, peak 1.90-2.06 GB against
    2048 MB). A new entry here must be a new decision, not a quiet raise."""
    assert _solver_limits() == {"at-resize": ["--solver-mem-mb", "4096"]}
    build = (IMAGE / "build.sh").read_text()
    assert "--solver-mem-mb" not in build and "--time-limit" not in build


@needs_solver
def test_l10_blur_refuting_body_is_not_caught(tmp_path):
    """L10. blur-at is exempt (F1 list, user decision 2026-11-30): its body
    falls back at the product limit, so its refuting body (the centre read
    counted twice, one corner dropped) is NOT refuted. It stays asserted and
    uncovered. This pins the gap: when the product-limit row lands, this cell
    fails and blur-at joins L7's covered set and L9's mutants."""
    src = _image_copy(tmp_path)
    for imp in ("px", "geom"):
        p = _run(src, "verify", f"{imp}.llmll")
        assert p.returncode == 0, p.stdout + p.stderr
    f = src / "at-blur.llmll"
    text = f.read_text()
    old = "(/ (+ pul (+ pum"
    assert text.count(old) == 1
    f.write_text(text.replace(old, "(/ (+ pmm (+ pum"))
    proc = _run(src, "--json", "verify", "--trust-report", f.name)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = _json(proc)["trust_report"]
    assert report["refuted_fns"] == []
    assert {e["name"]: e["effective_level"] for e in report["entries"]}["blur-at"] == "asserted"


# ---------------------------------------------------------------------------
# Step 4 (plan amendment 2026-12-01): each CONTRACTS.md entry records the
# signature as declared, and contracts.py checks it against the compiler's
# parse. A `bytes[n]` parameter is a length pre (step 3 adversary F3), so
# retyping one must show as a mismatch.

INVERT_AT_SIG = "(def invert-at [buf: bytes w: int h: int c: int i: int] -> int"
INVERT_AT_SIG_LINE = ("- post: `(= result (- 255 (bytes-get buf i)))`\n"
                      "- sig: `[buf: bytes w: int h: int c: int i: int] -> int`\n")


@pytest.mark.parametrize("case", ["bytes-n", "param-order", "param-name", "return-type",
                                  "no-sig-line", "sig-twice"])
def test_l12_contracts_signature(tmp_path, case):
    """L12. The sig line. bytes-n: `buf: bytes[3]` (a hidden length pre);
    param-order: two parameters swapped; param-name: one renamed;
    return-type: `-> bool`... each is a mismatch (exit 1) naming
    at-px.invert-at. no-sig-line: an entry without one is a mismatch too.
    sig-twice: a read error (exit 2)."""
    src = _image_copy(tmp_path)
    f, cm = src / "at-px.llmll", src / "CONTRACTS.md"
    text, ctext = f.read_text(), cm.read_text()
    assert text.count(INVERT_AT_SIG) == 1 and ctext.count(INVERT_AT_SIG_LINE) == 1
    new = {"bytes-n": INVERT_AT_SIG.replace("buf: bytes ", "buf: bytes[3] "),
           "param-order": INVERT_AT_SIG.replace("w: int h: int", "h: int w: int"),
           "param-name": INVERT_AT_SIG.replace("i: int]", "j: int]"),
           "return-type": INVERT_AT_SIG.replace("-> int", "-> bool")}.get(case)
    if new:
        f.write_text(text.replace(INVERT_AT_SIG, new))
    elif case == "no-sig-line":
        cm.write_text(ctext.replace(INVERT_AT_SIG_LINE, INVERT_AT_SIG_LINE.split("\n")[0] + "\n"))
    else:
        cm.write_text(ctext.replace(INVERT_AT_SIG_LINE, INVERT_AT_SIG_LINE + INVERT_AT_SIG_LINE.split("\n")[1] + "\n"))
    p = _tool("contracts.py", "--dir", str(src), "at-px")
    if case == "sig-twice":
        assert p.returncode == 2, p.stdout + p.stderr
        assert "at-px.invert-at: sig given twice" in p.stderr
        return
    assert p.returncode == 1, p.stdout + p.stderr
    assert "at-px.invert-at: sig differs" in p.stdout
    assert "threshold-at" not in p.stdout and "gray-at" not in p.stdout


# ---------------------------------------------------------------------------
# Step 4 (the L cells for ops and props): the whole-image operations. Each
# ops body is one bytes-tabulate over an imported at generator; each post
# states the length only, so every ops function is shape-verified. ops.blur
# is not in this release: a def cannot call the unproved at-blur.blur-at
# (plan amendment 2026-11-30, step 4 BLOCKED for ops.blur only).

OPS = {"invert": "at-px.invert-at", "threshold": "at-px.threshold-at", "grayscale": "at-px.gray-at",
       "hflip": "at-flip.hflip-at", "vflip": "at-flip.vflip-at", "crop": "at-crop.crop-at",
       "resize": "at-resize.resize-at"}
OPS_IMPORTS = ["px", "geom", "at-px", "at-flip", "at-crop", "at-resize"]


@pytest.fixture(scope="module")
def ops_base(tmp_path_factory):
    """A copy of the library with every import of ops verified once, leaf
    first, so each ops cell copies the sidecars instead of re-verifying."""
    base = tmp_path_factory.mktemp("ops-base")
    src = _image_copy(base)
    lim = _solver_limits()
    for m in OPS_IMPORTS:
        p = subprocess.run([*_llmll(), *lim.get(m, []), "verify", f"{m}.llmll"], cwd=src,
                           capture_output=True, text=True, timeout=900)
        assert p.returncode == 0, (m, p.stdout + p.stderr)
    return src


def _from_base(base: Path, tmp: Path) -> Path:
    dst = tmp / "ops"
    shutil.copytree(base, dst, ignore=shutil.ignore_patterns("ops.llmll.verified.json",
                                                             "props.llmll.verified.json"))
    return dst


def test_l13_ops_invariants():
    """L13. Every ops def's body is a single bytes-tabulate whose generator is
    the module-qualified at generator of the table, from an imported at-*
    module; no ops body names an ops function."""
    import sys
    sys.path.insert(0, str(IMAGE_TOOLS))
    try:
        import sexp
    finally:
        sys.path.remove(str(IMAGE_TOOLS))
    (m,) = [f for f in sexp.parse((IMAGE / "ops.llmll").read_text()) if f and f[0] == "module"]
    imports = {f[1] for f in m[2:] if isinstance(f, list) and f and f[0] == "import"}
    defs = {f[1]: f for f in m[2:] if isinstance(f, list) and f and f[0] in ("def", "def-shell")}
    assert set(defs) == set(OPS)
    for name, d in defs.items():
        assert d[0] == "def", name
        body = d[-1]
        assert isinstance(body, list) and body[0] == "bytes-tabulate", (name, body)
        gen = body[2]
        assert gen == OPS[name], (name, gen)
        assert gen.split(".")[0] in imports and gen.split(".")[0].startswith("at-"), (name, gen)
        for a in sexp.tokens(body):
            assert a not in defs, (name, a)


@needs_solver
def test_l14_ops_all_shape_verified(tmp_path):
    """L14. `classify.py ops`: every ops function is shape-verified (verified,
    post not exact: a bytes result has no determinacy VC)."""
    rows = _classify(tmp_path, _image_copy(tmp_path), "ops")
    assert {r["function"]: r["class"] for r in rows if r["module"] == "ops"} == \
        {f: "shape-verified" for f in OPS}
    assert {r["module"] for r in rows} == {"ops"}


@needs_solver
def test_l15_ops_grayscale_whole_raster_is_refuted(ops_base, tmp_path):
    """L15 (the step's must-fail mutation). ops.grayscale tabulating
    (* (* w h) c) bytes: gray-at's pre `i < w*h` fails at the extra indices,
    so grayscale is refuted on T2, and only it."""
    src = _from_base(ops_base, tmp_path)
    f = src / "ops.llmll"
    old = "(bytes-tabulate (* w h) at-px.gray-at buf w h c)"
    text = f.read_text()
    assert text.count(old) == 1
    f.write_text(text.replace(old, "(bytes-tabulate (* (* w h) c) at-px.gray-at buf w h c)"))
    proc = _run(src, "--json", "verify", "--trust-report", "ops.llmll")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    doc = _json(proc)
    assert doc["trust_report"]["refuted_fns"] == ["grayscale"]
    assert any("(T2)" in d.get("message", "") and "grayscale" in d.get("message", "")
               for d in doc.get("diagnostics", []) if d.get("kind") == "lh-unsafe")


@needs_solver
def test_l16_ops_invert_one_byte_short_is_not_verified(ops_base, tmp_path):
    """L16. ops.invert tabulating one byte fewer. The plan's witness wants it
    refuted on T1 or the post. Measured on 0.43.0, it is not: T1 holds
    (RASTER gives a length >= 1), and the post failure rests on the
    tabulate result's length, so it falls back with
    abstraction:app:bytes-tabulate (exit 0, asserted), as bytes-make and
    bytes-slice do with a wrong result-length post. This cell pins what holds
    either way: invert is not verified, and the stage-4 gate (classify
    --require-class shape-verified) rejects it. Reported to the user (step 4
    report); when the compiler refutes it, tighten this to refuted_fns."""
    src = _from_base(ops_base, tmp_path)
    f = src / "ops.llmll"
    old = "(bytes-tabulate (bytes-length buf) at-px.invert-at buf w h c)"
    text = f.read_text()
    assert text.count(old) == 1
    f.write_text(text.replace(old, "(bytes-tabulate (- (bytes-length buf) 1) at-px.invert-at buf w h c)"))
    proc = _run(src, "--json", "verify", "--trust-report", "ops.llmll")
    doc = _json(proc)
    es = _entries(doc)
    assert not es["invert"]["effective_level"].startswith("verified"), es["invert"]
    assert doc["trust_report"]["refuted_fns"] in ([], ["invert"])
    for n in OPS:
        if n != "invert":
            assert es[n]["effective_level"].startswith("verified"), es[n]
    gate = _tool("classify.py", "--dir", str(src), "--work", str(tmp_path / "work"),
                 "--require-class", "shape-verified", "ops")
    assert gate.returncode == 1, gate.stdout + gate.stderr
    assert "ops.invert uncovered" in gate.stdout


@needs_solver
@pytest.mark.parametrize("case", ["as-is", "wrong-expectation"])
def test_l17_props_for_all(ops_base, tmp_path, case):
    """L17. `llmll test props.llmll`: every property passes, none skipped, at
    least invert (255 - input), hflip twice and crop of the whole image,
    plus the element-wise hflip, vflip, threshold, crop and resize checks
    (12 in all; step-4 adversary F1).
    wrong-expectation: with invert's expected byte 254 - input, that property
    fails, so the checks are evaluated, not skipped."""
    src = _from_base(ops_base, tmp_path)
    v = _run(src, "verify", "ops.llmll")
    assert v.returncode == 0, v.stdout + v.stderr
    p = src / "props.llmll"
    if case == "wrong-expectation":
        t = p.read_text()
        old = "(= (bytes-get out i) (- 255 (bytes-get buf i)))"
        assert t.count(old) == 1
        p.write_text(t.replace(old, "(= (bytes-get out i) (- 254 (bytes-get buf i)))"))
    proc = _run(src, "--json", "test", "props.llmll")
    doc = _json(proc)
    status = {r["description"]: r["status"] for r in doc["results"]}
    for want in ("invert: each byte is 255 minus the input byte", "hflip twice is the identity",
                 "crop of the whole image is the identity"):
        assert want in status
    if case == "as-is":
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert set(status.values()) == {"PBTPassed"} and len(status) == 12, status
    else:
        assert proc.returncode == 1, proc.stdout + proc.stderr
        assert status.pop("invert: each byte is 255 minus the input byte") != "PBTPassed"
        assert set(status.values()) == {"PBTPassed"}, status


# ---------------------------------------------------------------------------
# Step 5 (the L cells for the PNM codec and the shell): pnmhdr (the header
# scans), pnm (decode and encode) and main (the `image` command line). The
# per-byte kernels are covered; the scan drivers and pnm are shape-verified
# (F1); main is the shell. The built main is cross-checked against
# tools/ref.py, the Python reference.

PNMHDR_KERNELS = ["is-digit", "is-ws", "acc-digit"]
PNMHDR_DRIVERS = ["skip-ws", "num-end", "num-val"]
PNM_FNS = ["pnm-c", "pnm-w", "pnm-h", "pnm-maxval", "header-end", "payload", "encode"]


def _tool_module(name: str):
    """tools/<name>.py, loaded as a module (it imports sexp
    from its own folder)."""
    import importlib.util
    import sys
    sys.path.insert(0, str(IMAGE_TOOLS))
    try:
        spec = importlib.util.spec_from_file_location(f"image_{name}", IMAGE_TOOLS / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(IMAGE_TOOLS))
    return mod


def _ref():
    return _tool_module("ref")


@pytest.fixture(scope="module")
def pnm_built(ops_base, tmp_path_factory):
    """ops_base with ops, pnmhdr, pnm and main verified, and main built once.
    Returns the path of the built executable."""
    src = tmp_path_factory.mktemp("pnm-base") / "src"
    shutil.copytree(ops_base, src)
    for m in ("ops", "pnmhdr", "pnm", "main"):
        p = subprocess.run([*_llmll(), "verify", f"{m}.llmll"], cwd=src,
                           capture_output=True, text=True, timeout=900)
        assert p.returncode == 0, (m, p.stdout + p.stderr)
    out = src.parent / "main-build"
    p = subprocess.run([*_llmll(), "build", "main.llmll", "-o", str(out)], cwd=src,
                       capture_output=True, text=True, timeout=1800)
    assert p.returncode == 0, p.stdout + p.stderr
    root = subprocess.run(["stack", "path", "--local-install-root"], cwd=out,
                          capture_output=True, text=True, check=True).stdout.strip()
    exe = Path(root) / "bin" / "main"
    assert exe.exists(), exe
    return exe


@needs_solver
def test_l18_pnm_classes(tmp_path):
    """L18. `classify.py pnmhdr pnm`: the per-byte kernels are covered (exact
    posts); the scan drivers and every pnm function are shape-verified (F1).
    contracts.py passes on both modules."""
    src = _image_copy(tmp_path)
    p = _tool("contracts.py", "--dir", str(src), "pnmhdr", "pnm")
    assert p.returncode == 0, p.stdout + p.stderr
    rows = _classify(tmp_path, src, "pnmhdr", "pnm")
    got = {(r["module"], r["function"]): r["class"] for r in rows}
    want = {("pnmhdr", f): "covered" for f in PNMHDR_KERNELS}
    want.update({("pnmhdr", f): "shape-verified" for f in PNMHDR_DRIVERS})
    want.update({("pnm", f): "shape-verified" for f in PNM_FNS})
    assert got == want


def _defs(path: Path):
    """({name: def form}, the sexp module) of one image source."""
    sexp = _tool_module("sexp")
    (m,) = [f for f in sexp.parse(path.read_text()) if f and f[0] == "module"]
    return {f[1]: f for f in m[2:] if isinstance(f, list) and f and f[0] in ("def", "def-shell")}, sexp


def _forms(form):
    if isinstance(form, list):
        yield form
        for x in form:
            yield from _forms(x)


def test_l19_pnm_invariants():
    """L19 (Part A rule 3, and the module table). No decoder function of pnm
    or pnmhdr calls bytes-make or bytes-tabulate; encode's bytes-make lengths
    are the literal 1. payload slices only in the else-branch of a sentinel
    test on (header-end buf). header-end returns its offset (+ e3 1) only as
    the then-branch of the payload-size test, itself the else-branch of the
    cap test: the size check comes first (rule 2). main defines def-shell
    functions only and is at the shell level."""
    pnm, sexp = _defs(IMAGE / "pnm.llmll")
    hdr, _ = _defs(IMAGE / "pnmhdr.llmll")
    assert set(pnm) == set(PNM_FNS) and set(hdr) == set(PNMHDR_KERNELS + PNMHDR_DRIVERS)
    for name, d in {**pnm, **hdr}.items():
        for f in _forms(d):
            if f and f[0] in ("bytes-make", "bytes-tabulate"):
                assert name == "encode" and f[0] == "bytes-make" and f[1] == "1", (name, sexp.show(f))
    # payload: (let [(he (header-end buf))] (if (< he 0) <empty> (bytes-slice buf he ...)))
    body = pnm["payload"][-1]
    assert body[0] == "let" and sexp.show(body[1]) == "[(he (header-end buf))]", sexp.show(body)
    test = body[2]
    assert test[0] == "if" and sexp.show(test[1]) == "(< he 0)", sexp.show(test)
    assert sexp.show(test[2]) == "(bytes-slice buf 0 0)"
    assert sexp.show(test[3]) == "(bytes-slice buf he (bytes-length buf))"
    # header-end: every (+ e3 1) leaf returned sits under the two size tests.
    he = pnm["header-end"]
    sites = 0
    for f in _forms(he):
        if f and f[0] == "if" and sexp.show(f[1]).startswith("(> (* (* v1 v2)"):
            assert sexp.show(f[1]).endswith("268435456)") and f[2] == "-7", sexp.show(f)
            inner = f[3]
            assert inner[0] == "if" and sexp.show(inner[1]).startswith("(= (- (bytes-length buf) (+ e3 1))")
            assert sexp.show(inner[2]) == "(+ e3 1)" and inner[3] == "-8", sexp.show(inner)
            sites += 1
    returned = [f for f in _forms(he) if f and f[0] == "if" and sexp.show(f[2]) == "(+ e3 1)"]
    assert sites == 2 and len(returned) == 2
    main, _ = _defs(IMAGE / "main.llmll")
    assert main and {d[0] for d in main.values()} == {"def-shell"}
    classify = _tool_module("classify")
    assert classify.LEVELS["main"] == "shell" and classify.LEVELS["pnmhdr"] == "L1"
    assert classify.LEVELS["pnm"] == "L2"


@needs_solver
def test_l20_round_trip_matches_ref(pnm_built, tmp_path):
    """L20. Each sample through the built main with every op (and its
    arguments) gives the bytes tools/ref.py gives; where ref refuses (gray
    input to grayscale), main refuses too and writes no file. The committed
    samples are what ref.py writes, each under 4 KiB."""
    ref = _ref()
    gen = tmp_path / "samples"
    ref.write_samples(gen)
    committed = sorted(p.name for p in (IMAGE / "samples").iterdir())
    assert committed == sorted(ref.SAMPLES)
    for name in committed:
        data = (IMAGE / "samples" / name).read_bytes()
        assert data == (gen / name).read_bytes() and len(data) < 4096, name
    import sys
    p = subprocess.run([sys.executable, "-I", str(IMAGE_TOOLS / "ref.py"), "check", str(pnm_built),
                        str(IMAGE / "samples"), str(tmp_path / "cross")],
                       capture_output=True, text=True, timeout=600)
    n = 2 * len(ref.OPS)
    assert p.returncode == 0, p.stdout + p.stderr
    assert f"crosscheck: {n} of {n} the same" in p.stdout


@needs_solver
@pytest.mark.parametrize("name", ["width-0.pgm", "maxval-65535.pgm", "ten-digit-width.pgm",
                                  "above-cap.ppm", "above-file-size.pgm",
                                  # the adversary's cells: each guard's other path or conjunct
                                  "p5-above-cap.pgm", "p6-above-file-size.ppm",
                                  "p6-payload-too-long.ppm", "height-0.pgm",
                                  "no-ws-after-maxval.pgm"])
def test_l21_hostile_header_is_refused(pnm_built, tmp_path, name):
    """L21 (edge cases 1, 8 and 9). A width of 0, a maxval of 65535, a
    ten-digit width, w*h*c above the cap and w*h*c above the file size: the
    built main exits 1 with the message for that fault (the decoder's
    sentinel, not a run-time contract stop) and writes no output file."""
    ref = _ref()
    data, code = ref.EDGE[name]
    assert ref.decode(data) == code
    src, out = tmp_path / name, tmp_path / "out"
    src.write_bytes(data)
    p = subprocess.run([str(pnm_built), "invert", str(src), str(out)], capture_output=True,
                       text=True, timeout=120)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stderr.strip() == f"{src}: {ref.MESSAGES[code]}", p.stderr
    assert not out.exists()


@needs_solver
@pytest.mark.parametrize("name", ["threshold-256", "crop-outside", "resize-above-cap"])
def test_l23_bad_op_argument_is_refused_by_the_shell(pnm_built, tmp_path, name):
    """L23. An out-of-range op argument (T above 255, a crop window outside
    the image, DW*DH*c above the cap) on rgb-11x5.ppm: the built main exits 1
    with the shell's own message (not the ops pre's run-time stop) and writes
    no output file."""
    ref = _ref()
    argv, msg = ref.BAD_ARGS[name]
    sample = IMAGE / "samples" / "rgb-11x5.ppm"
    assert ref.apply(argv[0], argv[1:], *ref.decode(sample.read_bytes())) == msg
    out = tmp_path / "out"
    p = subprocess.run([str(pnm_built), argv[0], str(sample), str(out), *argv[1:]],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stderr.strip() == msg, p.stderr
    assert not out.exists()


PNMHDR_MUTANTS = [
    ("is-digit", "    (and (>= b 48) (<= b 57)))", "    (and (>= b 48) (< b 57)))"),
    ("is-ws", "    (or (= b 32) (or (= b 9) (or (= b 10) (= b 13)))))", "    (or (= b 32) (or (= b 9) (= b 10))))"),
    ("acc-digit", "    (+ (* acc 10) (- b 48)))", "    (+ (* acc 10) (- b 47)))"),
    # the digit cap removed: a tenth digit ends the number instead of failing
    ("num-end", ";; A tenth digit: the digit cap (rule 1).\n    -1)",
     ";; A tenth digit: the digit cap (rule 1).\n    (+ pos 10))"),
]


@needs_solver
@pytest.mark.parametrize("fn,old,new", PNMHDR_MUTANTS, ids=[m[0] for m in PNMHDR_MUTANTS])
def test_l22_pnmhdr_refuting_body_is_refuted(tmp_path, fn, old, new):
    """L22. The refuting body of each per-byte kernel (contract plan), and
    num-end without its digit cap: each is refuted, and only it."""
    src = _image_copy(tmp_path)
    f = src / "pnmhdr.llmll"
    text = f.read_text()
    assert text.count(old) == 1, old
    f.write_text(text.replace(old, new))
    proc = _run(src, "--json", "verify", "--trust-report", "pnmhdr.llmll")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert _json(proc)["trust_report"]["refuted_fns"] == [fn]


# ---------------------------------------------------------------------------
# Soundness adversary, step 5 attempt 3: cells that kill the mutants of the
# decoder, encoder and shell guards that the L20-L23 cells let survive. Each
# entry names the mutant(s) it kills (see the adversary report).

ADV_HOSTILE = {
    'bad-magic-Q5.pgm': (b'Q5\n1 1\n255\n\x00', -1),  # HE02
    'magic-P7.pgm': (b'P7\n1 1\n255\n\x00', -1),  # HE03c
    'magic-P4.pgm': (b'P4\n1 1\n255\n\x00', -1),  # HE03c
    'one-byte.pgm': (b'P', -1),  # (len<2 arm)
    'magic-only.pgm': (b'P5', -2),  # (s1 >= len arm)
    'no-ws-after-magic.pgm': (b'P51 1\n255\n\x00', -2),  # HE04
    'comment-width.pgm': (b'P5\n# c\n1 1\n255\n\x00', -4),  # HE06
    'comment-height.pgm': (b'P5\n1 #c\n1\n255\n\x00', -4),  # HE10
    'comment-maxval.pgm': (b'P5\n1 1 #c\n255\n\x00', -4),  # HE14
    'nondigit-width.pgm': (b'P5\nx 1\n255\n\x00', -2),  # HE07b, NE02
    'nondigit-height.pgm': (b'P5\n1 x\n255\n\x00', -2),  # HE11b, NE02
    'nondigit-maxval.pgm': (b'P5\n1 1\nx\n\x00', -2),  # HE15b, NE02
    'ten-digit-height.pgm': (b'P5\n1 1000000000\n255\n\x00', -3),  # HE11a
    'ten-digit-maxval.pgm': (b'P5\n1 1\n0000000255\n\x00', -3),  # HE15a
    'hash-after-width.pgm': (b'P5\n1# 1\n255\n\x00', -2),  # HE08
    'hash-after-height.pgm': (b'P5\n1 1# 255\n\x00', -2),  # HE12
    'truncated-after-width.pgm': (b'P5\n1', -2),  # (s2 >= len arm)
    'truncated-after-height.pgm': (b'P5\n1 1', -2),  # (s3 >= len arm)
    'truncated-after-maxval.pgm': (b'P5\n1 1\n255', -2),  # (e3 >= len arm)
    'ws-only-after-width.pgm': (b'P5\n1 ', -2),  # (s2 >= len arm)
    'p5-exactly-cap.pgm': (b'P5\n16384 16384\n255\n\x00', -8),  # HE21b
    'p5-cap-plus-1.pgm': (b'P5\n268435457 1\n255\n\x00', -7),  # HE21c
    'p6-below-cap.ppm': (b'P6\n89478485 1\n255\n\x00', -8),  # HE24 boundary
    'p6-above-cap-by-2.ppm': (b'P6\n89478486 1\n255\n\x00', -7),  # HE23 boundary
    'p5-payload-too-long.pgm': (b'P5\n1 1\n255\n\x00\x00', -8),  # HE22
    'maxval-254.pgm': (b'P5\n1 1\n254\n\x00', -6),  # HE19
    'maxval-0.pgm': (b'P5\n1 1\n0\n\x00', -6),  # HE19
}

USAGE = ("usage: image invert|grayscale|hflip|vflip IN OUT\n"
         "       image threshold IN OUT T\n"
         "       image crop IN OUT X0 Y0 CW CH\n"
         "       image resize IN OUT DW DH")
NONNEG = ": numeric arguments must be non-negative integers"

ADV_ARGS = {
    'unknown-op': (['blur'], 'gray-13x7.pgm', USAGE),  # MA01
    'too-few': (['threshold'], 'gray-13x7.pgm', "threshold: wrong number of arguments\n" + USAGE),  # MA02
    'negative-t': (['threshold', '-1'], 'gray-13x7.pgm', 'threshold' + NONNEG),  # MA03
    'plus-t': (['threshold', '+5'], 'gray-13x7.pgm', 'threshold' + NONNEG),  # MA03
    'neg-x0': (['crop', '-1', '0', '1', '1'], 'gray-13x7.pgm', 'crop' + NONNEG),  # MA03
    'neg-y0': (['crop', '0', '-1', '1', '1'], 'gray-13x7.pgm', 'crop' + NONNEG),  # MA04
    'neg-cw': (['crop', '0', '0', '-1', '1'], 'gray-13x7.pgm', 'crop' + NONNEG),  # MA05
    'neg-ch': (['crop', '0', '0', '1', '-1'], 'gray-13x7.pgm', 'crop' + NONNEG),  # MA06
    'gray-to-grayscale': (['grayscale'], 'gray-13x7.pgm', 'grayscale: the input must be an RGB (P6) image'),  # MA09
    'crop-cw-0': (['crop', '0', '0', '0', '1'], 'gray-13x7.pgm', 'crop: the window 0x1+0+0 must be non-empty and lie inside the 13x7 image'),  # MA11a
    'crop-ch-0': (['crop', '0', '0', '1', '0'], 'gray-13x7.pgm', 'crop: the window 1x0+0+0 must be non-empty and lie inside the 13x7 image'),  # MA11b
    'crop-below': (['crop', '0', '5', '1', '3'], 'gray-13x7.pgm', 'crop: the window 1x3+0+5 must be non-empty and lie inside the 13x7 image'),  # MA11d
    'resize-dw-0': (['resize', '0', '1'], 'gray-13x7.pgm', 'resize: DW and DH must be at least 1, and DW*DH*channels at most 268435456'),  # MA12a
    'resize-dh-0': (['resize', '1', '0'], 'gray-13x7.pgm', 'resize: DW and DH must be at least 1, and DW*DH*channels at most 268435456'),  # MA12b
    'resize-p6-cap': (['resize', '89478486', '1'], 'rgb-11x5.ppm', 'resize: DW and DH must be at least 1, and DW*DH*channels at most 268435456'),  # MA12c (P6 path)
    'hex-t': (['threshold', '0x10'], 'gray-13x7.pgm', 'threshold' + NONNEG),  # MA07
    'space-t': (['threshold', ' 7'], 'gray-13x7.pgm', 'threshold' + NONNEG),  # MA07
}
# MA13 (the args-problem test in step) is killed by every ADV_ARGS entry.

# Widths and heights of 3 to 8 digits through encode (ENw3-8, ENh2-8). The
# 9-digit case needs a 100 MB image; L27 covers it.
ADV_WIDE = [("gray-13x7.pgm", ["resize", str(n), "1"]) for n in (100, 1000, 10000, 100000, 1000000, 10000000)] + \
           [("gray-13x7.pgm", ["resize", "1", str(n)]) for n in (100, 1000, 10000, 100000, 1000000, 10000000)] + \
           [("rgb-11x5.ppm", ["resize", "123", "45"]), ("rgb-11x5.ppm", ["resize", "9999", "2"])]
ADV_FIXTURES = Path(__file__).parent / "fixtures" / "image_lib_1"


@needs_solver
@pytest.mark.parametrize("name", sorted(ADV_HOSTILE))
def test_l24_more_hostile_headers_are_refused(pnm_built, tmp_path, name):
    """L24. Each header guard of pnm.header-end on its own: the magic, the
    whitespace before each number, a comment at each number, a non-digit or
    ten-digit number at each position, truncation, the cap at its boundary.
    main exits 1 with the sentinel's message (as tools/ref.py decodes it)
    and writes no file."""
    ref = _ref()
    data, code = ADV_HOSTILE[name]
    assert ref.decode(data) == code
    src, out = tmp_path / name, tmp_path / "out"
    src.write_bytes(data)
    p = subprocess.run([str(pnm_built), "invert", str(src), str(out)], capture_output=True,
                       text=True, timeout=120)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stderr.strip() == f"{src}: {ref.MESSAGES[code]}", p.stderr
    assert not out.exists()


@needs_solver
@pytest.mark.parametrize("name", sorted(ADV_ARGS))
def test_l25_shell_argument_checks(pnm_built, tmp_path, name):
    """L25. Each argument check of main on its own gives the shell's message
    (not the ops pre's run-time stop), exit 1, and no file."""
    argv, sample, msg = ADV_ARGS[name]
    out = tmp_path / "out"
    p = subprocess.run([str(pnm_built), argv[0], str(IMAGE / "samples" / sample), str(out), *argv[1:]],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stderr.strip() == msg, p.stderr
    assert not out.exists()


@needs_solver
@pytest.mark.parametrize("i", range(len(ADV_WIDE)))
def test_l26_wide_and_tall_round_trip(pnm_built, tmp_path, i):
    """L26. encode writes widths and heights of 3 to 8 digits: resize to
    them gives the bytes tools/ref.py gives."""
    ref = _ref()
    sample, argv = ADV_WIDE[i]
    mine, want = tmp_path / "main.out", tmp_path / "ref.out"
    p = subprocess.run([str(pnm_built), argv[0], str(IMAGE / "samples" / sample), str(mine), *argv[1:]],
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    assert ref.run(argv[0], IMAGE / "samples" / sample, want, argv[1:], quiet=True) == 0
    assert mine.read_bytes() == want.read_bytes()


@needs_solver
def test_l27_pnm_properties(tmp_path):
    """L27. fixtures/image_lib_1/pnmprops.llmll, by `llmll test`: encode
    writes every width and height of 1 to 9 digits so the decoder reads it
    back (ENw2-9, ENh2-9), header-end accepts an encoded image (ENkc), and
    pnm-c alone refuses magics other than P5 and P6 (PC01)."""
    src = _image_copy(tmp_path, ADV_FIXTURES / "pnmprops.llmll")
    for m in ("pnmhdr", "pnm"):
        p = _run(src, "verify", f"{m}.llmll")
        assert p.returncode == 0, (m, p.stdout + p.stderr)
    p = _run(src, "--json", "test", "pnmprops.llmll")
    d = _json(p)
    status = {r["description"]: r["status"] for r in d["results"]}
    assert len(status) == 4 and set(status.values()) == {"PBTPassed"}, status
    assert d["failed"] == 0


# ---------------------------------------------------------------------------
# Step 6 (the M cells): tools/mutants.py, EQUIVALENT.md and
# `build.sh --mutants`. The generator reads the JSON-AST of `llmll build
# --emit`, applies the ten operators of Part D one site at a time, and runs
# each mutant in WORK/mut. Plan amendment 2026-12-03: P5 uses restated
# examples for six at generators; the subterm must-fail is on hflip-x; the
# rate counts covered functions only.

# P5: (module, function, operator, old, new). The example is the function's
# body as printed (single spaces, the source's own text) with `old` replaced
# once by `new`. The first nine are the contract plan's Refuting body column;
# the last six are the amendment's restated at examples.
P5_EXAMPLES = [
    ("px", "invert-v", "constant", "(- 255 v)", "(- 254 v)"),
    ("px", "threshold-v", "ror", "(>= v t)", "(> v t)"),
    ("px", "gray-v", "constant", "3)", "2)"),
    ("px", "clamp-v", "subterm", "(if (> v 255) 255 v)", "v"),
    ("geom", "hflip-x", "subterm", "(- (- w 1) x)", "(- w x)"),
    ("geom", "vflip-y", "subterm", "(- (- h 1) y)", "(- h y)"),
    ("geom", "clamp-idx", "subterm", "(if (> j (- n 1)) (- n 1) j)", "j"),
    ("at-px", "threshold-at", "index", "(bytes-get buf i) t)", "(bytes-get buf i) (+ t 1))"),
    ("at-resize", "resize-at", "index", "(geom.scale-src w dw x)", "(geom.scale-src w dw (+ x 1))"),
    ("at-px", "invert-at", "index", "(bytes-get buf i)", "(bytes-get buf (+ i 1))"),
    ("at-px", "gray-at", "constant", "(+ (* 3 i) 1)", "(+ (* 3 i) 2)"),
    ("at-flip", "hflip-at", "swap", "(geom.hflip-x w x)", "(geom.hflip-x x w)"),
    ("at-flip", "vflip-at", "swap", "(geom.vflip-y h y)", "(geom.vflip-y y h)"),
    ("at-crop", "crop-at", "aor", "(+ x0 x)", "(- x0 x)"),
    ("at-blur", "blur-at", "constant", "(uy (geom.clamp-idx h (- y 1)))", "(uy (geom.clamp-idx h (- y 2)))"),
]

# The fixed sample: the first four mutants of each of the ten functions of
# px, geom, at-px and at-blur that come first in sorted order, and the
# outcome each must get (measured 2026-12-03, llmll 0.43.0, fixpoint
# 0.9.6.3.7). geom.clamp-idx-1, (< j 1) for (< j 0), is equivalent and listed
# in EQUIVALENT.md. The blur-at mutants keep the body that falls back.
M_SAMPLE = {
    "at-blur.blur-at-1": "fallback", "at-blur.blur-at-2": "fallback", "at-blur.blur-at-3": "fallback", "at-blur.blur-at-4": "fallback",
    "at-px.gray-at-1": "refuted", "at-px.gray-at-2": "refuted", "at-px.gray-at-3": "refuted", "at-px.gray-at-4": "refuted",
    "at-px.invert-at-1": "refuted", "at-px.invert-at-2": "refuted", "at-px.invert-at-3": "refuted", "at-px.invert-at-4": "refuted",
    "at-px.threshold-at-1": "refuted", "at-px.threshold-at-2": "refuted", "at-px.threshold-at-3": "refuted", "at-px.threshold-at-4": "refuted",
    "geom.chan-of-1": "refuted", "geom.chan-of-2": "refuted", "geom.chan-of-3": "refuted", "geom.chan-of-4": "refuted",
    "geom.clamp-idx-1": "verified", "geom.clamp-idx-2": "refuted", "geom.clamp-idx-3": "refuted", "geom.clamp-idx-4": "refuted",
    "geom.col-of-1": "refuted", "geom.col-of-2": "refuted", "geom.col-of-3": "refuted", "geom.col-of-4": "refuted",
    "geom.hflip-x-1": "refuted", "geom.hflip-x-2": "refuted", "geom.hflip-x-3": "refuted", "geom.hflip-x-4": "refuted",
    "geom.offset-1": "refuted", "geom.offset-2": "refuted", "geom.offset-3": "refuted", "geom.offset-4": "refuted",
    "geom.row-of-1": "refuted", "geom.row-of-2": "refuted", "geom.row-of-3": "refuted", "geom.row-of-4": "refuted",
}


def _src_body(module: str, fn: str) -> str:
    import sys as _sys
    _sys.path.insert(0, str(IMAGE_TOOLS))
    import sexp
    for f in sexp.parse((IMAGE / f"{module}.llmll").read_text())[0]:
        if isinstance(f, list) and f and f[0] in ("def", "def-shell") and f[1] == fn:
            return sexp.show(f[-1])
    raise KeyError(fn)


def _mutant_list(tmp: Path, *args: str) -> dict[str, list[tuple[str, str]]]:
    """{module.fn: [(operator, printed body), ...]} from `mutants.py --list`."""
    tmp.mkdir(parents=True, exist_ok=True)
    src = _image_copy(tmp)
    p = _tool("mutants.py", "--dir", str(src), "--work", str(tmp / "work"), "--list", *args)
    assert p.returncode == 0, p.stdout + p.stderr
    out: dict[str, list[tuple[str, str]]] = {}
    for line in p.stdout.splitlines():
        if line.startswith("mutants: "):
            continue
        mid, op, body = line.split(" ", 2)
        out.setdefault(mid.rsplit("-", 1)[0], []).append((op, body))
    return out


@needs_solver
def test_m1_every_p5_example_is_generated(tmp_path):
    """M1 (P5). Each of the 15 example mutants (contract plan, amendment
    2026-12-03) is in the generated set, by printed body and operator. With
    operator 10 (subterm) disabled, the hflip-x example is gone: only the
    subterm operator produces it."""
    muts = _mutant_list(tmp_path)
    missing = []
    for mod, fn, op, old, new in P5_EXAMPLES:
        body = _src_body(mod, fn)
        assert body.count(old) == 1, (fn, old, body)
        want = body.replace(old, new)
        if (op, want) not in muts.get(f"{mod}.{fn}", []):
            missing.append((fn, op, want))
    assert not missing, missing
    no10 = _mutant_list(tmp_path / "no10", "--disable-operator", "10")
    hx = _src_body("geom", "hflip-x").replace("(- (- w 1) x)", "(- w x)")
    assert all(b != hx for _, b in no10["geom.hflip-x"])
    assert all(op != "subterm" for ms in no10.values() for op, _ in ms)


@needs_solver
def test_m2_the_printer_and_the_scope(tmp_path):
    """M2. The generator prints every unmutated body as the source prints it
    (so P5 matches real source text), never prints a mutant equal to its
    original, and never uses a let-bound name out of its scope (the
    WEAKNESS-MUTANT-1 identity read (bytes-get buf j) at the top of hflip-at
    would leave j unbound)."""
    import importlib.util
    import sys as _sys
    _sys.path.insert(0, str(IMAGE_TOOLS))
    spec = importlib.util.spec_from_file_location("image_mutants", IMAGE_TOOLS / "mutants.py")
    mutants = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mutants)
    src = _image_copy(tmp_path)
    asts = mutants.emit(_llmll(), src, tmp_path / "emit", mutants.MODULES)
    for m, ast in asts.items():
        for s in ast["statements"]:
            if s.get("kind") in ("def", "def-shell"):
                assert mutants.show(s["body"]) == _src_body(m, s["name"]), (m, s["name"])
    muts = _mutant_list(tmp_path / "l", "at-flip")
    orig = _src_body("at-flip", "hflip-at")
    bodies = [b for _, b in muts["at-flip.hflip-at"]]
    assert orig not in bodies and "(bytes-get buf j)" not in bodies
    assert len(bodies) == len(set(bodies))
    # The selection (plan amendment 2026-12-03 (b)): the default run takes the
    # first 8 mutants of each covered function, --full all of them; a
    # shape-verified function only when named with --only; blur-at (F1) never.
    allm = mutants.generate(asts, mutants.Sigs(asts), mutants.MODULES, set(mutants.OPERATORS))
    classes = {"geom.clamp-idx": "covered", "at-blur.blur-at": "uncovered"}
    cov = [m for m in allm if m["module"] == "geom" and m["function"] == "clamp-idx"]
    assert len(cov) > 8
    dflt = mutants.select(allm, classes, None, False)
    assert [m["id"] for m in dflt] == [m["id"] for m in cov[:8]]
    assert [m["id"] for m in mutants.select(allm, classes, None, True)] == [m["id"] for m in cov]
    named = mutants.select(allm, classes, {"at-blur.blur-at"}, True)
    assert all(m["function"] != "blur-at" for m in named)
    shape = [m for m in allm if m["module"] == "pnmhdr"][:1]
    fn = f"{shape[0]['module']}.{shape[0]['function']}"
    assert mutants.select(shape, {fn: "shape-verified"}, None, True) == []
    assert mutants.select(shape, {fn: "shape-verified"}, {fn}, False) == shape


@needs_solver
def test_m3_the_fixed_sample_gives_its_pinned_outcomes(tmp_path):
    """M3. The fixed 40-mutant sample: every outcome as pinned, the verified
    one is listed in EQUIVALENT.md (exit 0, no alarm), and the counts line
    says so. A fallback counted as refuted, or a refutation counted as a
    fallback, fails here."""
    src = _image_copy(tmp_path)
    shutil.copy(IMAGE / "EQUIVALENT.md", src / "EQUIVALENT.md")
    work = tmp_path / "work"
    p = _tool("mutants.py", "--dir", str(src), "--work", str(work), "--sample", "--jobs", "4")
    assert p.returncode == 0, p.stdout + p.stderr
    rows = [json.loads(ln) for ln in (work / "mutants.jsonl").read_text().splitlines()]
    got = {r["id"]: r["outcome"] for r in rows}
    assert got == M_SAMPLE
    assert ("mutants: covered: 35 refuted, 0 fallback, 0 resource-limit, 1 verified, 0 dropped"
            in p.stdout), p.stdout
    assert ("mutants: uncovered or exempt (blur-at, F1; no rate): 0 refuted, 4 fallback, "
            "0 resource-limit, 0 verified, 0 dropped") in p.stdout, p.stdout
    assert "mutants: refutation rate 35 of 35 non-equivalent = 1.0000 (1 equivalent" in p.stdout
    assert "SOUNDNESS ALARM" not in p.stdout


@needs_solver
def test_m4_an_unlisted_verified_mutant_is_an_alarm_and_work_stays_put(tmp_path):
    """M4. With its EQUIVALENT.md entry removed, the sample's verified mutant
    is a soundness alarm: exit 1 and its id printed. The run writes nothing in
    the library folder outside work/, and work/ is ignored by git."""
    src = _image_copy(tmp_path)
    lines = (IMAGE / "EQUIVALENT.md").read_text().splitlines()
    eq = [ln for ln in lines
          if ln.startswith("| `geom.clamp-idx` | `(if (< j 1) 0 (if (> j (- n 1)) (- n 1) j))` |")]
    assert len(eq) == 1
    (src / "EQUIVALENT.md").write_text("\n".join(ln for ln in lines if ln not in eq) + "\n")
    before = {f: f.read_bytes() for f in src.rglob("*") if f.is_file()}
    p = _tool("mutants.py", "--dir", str(src), "--sample", "--only", "geom.clamp-idx", "--jobs", "4")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "SOUNDNESS ALARM: geom.clamp-idx-1 verified and not in EQUIVALENT.md" in p.stdout
    after = {f: f.read_bytes() for f in src.rglob("*") if f.is_file() and "work" not in f.relative_to(src).parts}
    assert after == before
    assert (src / "work" / "mutants.jsonl").exists()
    assert "work/" in (IMAGE / ".gitignore").read_text().splitlines()


# ---------------------------------------------------------------------------
# Soundness adversary, step 6 attempt 2 (MA1-MA9): cells that kill surviving
# mutations of tools/mutants.py and build.sh --mutants. The adversary hit its
# time limit before writing a report; the cells were accepted by hand.

import importlib.util  # noqa: E402
import sys  # noqa: E402

def _mutants():
    sys.path.insert(0, str(IMAGE_TOOLS))
    spec = importlib.util.spec_from_file_location("image_mutants_adv", IMAGE_TOOLS / "mutants.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _proc(doc, code=0, raw=None):
    return subprocess.CompletedProcess(["llmll"], code, raw if raw is not None else json.dumps(doc) + "\n", "")


def test_ma1_outcome_table():
    """Kills: resource-exit-off, nojson-refuted, nojson-dropped,
    refuted-no-tr, refuted-no-doc, entry-any, verified-never,
    fallback-is-refuted, drop-notr, drop-errdiag, drop-lhphase.
    Each verify answer maps to exactly one outcome."""
    M = _mutants()
    ver = {"name": "f", "effective_level": "verified"}
    other_ver = {"name": "g", "effective_level": "verified"}
    asserted = {"name": "f", "effective_level": "asserted"}
    cases = [
        # (proc, expected outcome)
        (_proc({}, code=5), "resource-limit"),
        (_proc(None, code=1, raw="llmll: internal error\n"), "fallback"),
        (_proc({"success": False, "phase": "typecheck",
                "diagnostics": [{"severity": "error", "message": "x"}]}, 1), "dropped"),
        (_proc({"success": False, "trust_report": {"refuted_fns": ["f"], "entries": [asserted]}}, 1), "refuted"),
        (_proc({"success": False, "refuted_fns": [{"name": "f"}], "trust_report": {"entries": [asserted]}}, 1), "refuted"),
        (_proc({"success": True, "trust_report": {"entries": [ver]}}), "verified"),
        # another function's verified entry is not the mutant's
        (_proc({"success": True, "trust_report": {"entries": [other_ver, asserted]}}), "fallback"),
        (_proc({"success": True, "trust_report": {"entries": [asserted]}}), "fallback"),
        # a solver-phase failure with diagnostics and no trust report is not a type error
        (_proc({"success": False, "phase": "lh-fixpoint",
                "diagnostics": [{"severity": "error", "message": "solver"}]}, 1), "fallback"),
        # a failure that carries a trust report is not a type error
        (_proc({"success": False, "phase": "verify", "trust_report": {"entries": [asserted]},
                "diagnostics": [{"severity": "error", "message": "x"}]}, 1), "fallback"),
        # warnings alone never drop a mutant
        (_proc({"success": False, "phase": "verify",
                "diagnostics": [{"severity": "warning", "message": "x"}]}, 1), "fallback"),
    ]
    got = [M.outcome(p, "f")[0] for p, _ in cases]
    assert got == [w for _, w in cases]


def test_ma2_summary_and_rate():
    """Kills: rate-num-counts-fallback, denom-drop-fallback, denom-drop-alarms,
    alarm-any-group, alarm-key-fn-only. Fallbacks and resource-limit stops
    count against the rate and never as refuted; an unlisted verified mutant
    is an alarm and is in the denominator; a listed one is not; mutants of
    shape-verified and uncovered functions are not in the rate."""
    M = _mutants()
    def r(fn, o, src="s"):
        return {"module": "geom", "function": fn, "outcome": o, "source": src}
    results = [r("a", "refuted"), r("a", "refuted"), r("a", "fallback"), r("a", "resource-limit"),
               r("a", "verified", "listed"), r("a", "verified", "unlisted"), r("a", "dropped"),
               r("s", "verified"), r("s", "refuted"), r("u", "fallback"), r("u", "refuted")]
    classes = {"geom.a": "covered", "geom.s": "shape-verified", "geom.u": "uncovered"}
    equiv = {("geom.a", "listed"): "why", ("geom.b", "unlisted"): "other function"}
    summary, alarms = M.summarise(results, classes, equiv)
    assert [a["source"] for a in alarms] == ["unlisted"]
    assert summary["rate"] == {"refuted": 2, "non_equivalent": 5, "equivalent": 1, "rate": 0.4}
    assert summary["covered"] == {"refuted": 2, "fallback": 1, "resource-limit": 1, "verified": 2, "dropped": 1}
    assert summary["shape-verified"]["verified"] == 1 and summary["other"]["refuted"] == 1


def test_ma3_an_equivalence_row_needs_a_reason(tmp_path):
    """Kills: eq-reason. A row whose reason is empty or only dashes does not
    silence the alarm."""
    M = _mutants()
    f = tmp_path / "EQUIVALENT.md"
    f.write_text("| Function | Mutant body | Why |\n|---|---|---|\n"
                 "| `geom.a` | `(x)` | because |\n| `geom.b` | `(y)` |  |\n| `geom.c` | `(z)` | - |\n")
    assert M.equivalents(f) == {("geom.a", "(x)"): "because"}


def _asts(tmp: Path):
    M = _mutants()
    src = tmp / "src"
    src.mkdir()
    for p in IMAGE.glob("*.llmll"):
        shutil.copy(p, src / p.name)
    return M, M.emit(M.classify.llmll_cmd(), src, tmp / "emit", M.MODULES)


def test_ma4_every_operator_produces_its_example(tmp_path):
    """Kills: op5-off, op7-off, op8-off, op9-off (P5 has no example for
    operators 5, 7, 8 and 9, and the sample never reaches them). One
    example each, by printed body."""
    M, asts = _asts(tmp_path)
    muts = M.generate(asts, M.Sigs(asts), M.MODULES, set(M.OPERATORS))
    by = {}
    for mu in muts:
        by.setdefault(f"{mu['module']}.{mu['function']}", set()).add((mu["operator_name"], mu["source"]))
    assert ("factor-deletion", "(+ (* (+ y x) c) k)") in by["geom.offset"]
    assert ("identity", "v") in by["px.clamp-v"]
    assert ("constant-result", "255") in by["px.invert-v"] and ("constant-result", "0") in by["px.invert-v"]
    assert ("generator", "(at-flip.hflip-at buf w h c i)") in by["at-px.invert-at"]
    assert {mu["operator"] for mu in muts} == set(M.OPERATORS)


def test_ma5_run_one_writes_the_import_and_maps_a_timeout(tmp_path):
    """Kills: no-import-insert, timeout-refuted, own-sidecar-copied. A
    generator mutant's AST imports the module it now calls; a verify that
    times out is a resource-limit stop, never refuted; the mutated module's
    own sidecar is not copied into the mutant directory."""
    M, asts = _asts(tmp_path)
    muts = M.generate(asts, M.Sigs(asts), M.MODULES, set(M.OPERATORS))
    gen = next(mu for mu in muts if mu["id"].startswith("at-px.invert-at-") and mu["operator"] == 9
               and mu["source"] == "(at-flip.hflip-at buf w h c i)")
    base = tmp_path / "base"
    base.mkdir()
    for p in (tmp_path / "src").glob("*.llmll"):
        shutil.copy(p, base / p.name)
        (base / f"{p.name}.verified.json").write_text("{}")
    fake = tmp_path / "fake.py"
    fake.write_text("import time, sys\ntime.sleep(30)\n")
    M.TIMEOUT_S = 2
    r = M.run_one([sys.executable, str(fake)], {}, base, tmp_path / "mut", asts, gen)
    assert r["outcome"] == "resource-limit", r
    d = tmp_path / "mut" / gen["id"]
    ast = json.loads((d / "at-px.ast.json").read_text())
    assert any(s.get("kind") == "import" and s.get("path") == "at-flip" for s in ast["statements"])
    assert not (d / "at-px.llmll.verified.json").exists()
    assert (d / "at-flip.llmll.verified.json").exists()


def test_ma6_build_sh_mutants_exits_1_on_an_alarm(tmp_path):
    """Kills: build-swallow, build-branch-gone. `build.sh --mutants` is the
    gate the plan names; with the clamp-idx-1 row removed from EQUIVALENT.md
    it must exit 1 and print the alarm (M4 tests mutants.py directly, never
    build.sh)."""
    lib = tmp_path / "image"
    shutil.copytree(IMAGE, lib, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "build", "*.verified.json", "__pycache__"))
    eq = lib / "EQUIVALENT.md"
    row = "| `geom.clamp-idx` | `(if (< j 1) 0 (if (> j (- n 1)) (- n 1) j))` |"
    lines = eq.read_text().splitlines()
    assert sum(ln.startswith(row) for ln in lines) == 1
    eq.write_text("\n".join(ln for ln in lines if not ln.startswith(row)) + "\n")
    p = subprocess.run(["bash", str(lib / "build.sh"), "--mutants", "--sample", "--only", "geom.clamp-idx", "--jobs", "4"],
                       capture_output=True, text=True, timeout=1200)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "SOUNDNESS ALARM: geom.clamp-idx-1" in p.stdout


def test_ma7_no_duplicate_and_no_identity_mutant_anywhere(tmp_path):
    """Kills: dedupe-off (M2 checks hflip-at only, and the first 8 per function
    are unchanged by the mutation, so M3 cannot see it; a --full run would
    count 43 duplicates, some equal to the original). Every function: no
    mutant prints as its original, and no two mutants print alike."""
    M, asts = _asts(tmp_path)
    muts = M.generate(asts, M.Sigs(asts), M.MODULES, set(M.OPERATORS))
    orig = {f"{m}.{s['name']}": M.show(s["body"]) for m, a in asts.items() for s in a["statements"]
            if s.get("kind") in ("def", "def-shell")}
    seen = set()
    for mu in muts:
        fn = f"{mu['module']}.{mu['function']}"
        assert mu["source"] != orig[fn], mu["id"]
        assert (fn, mu["source"]) not in seen, mu["id"]
        seen.add((fn, mu["source"]))


def test_ma8_a_missing_sidecar_stops_the_run(tmp_path, monkeypatch, capsys):
    """Kills: sidecar-check-off (a backup check: classify.py writes every
    sidecar first, so no end-to-end probe reaches it). With classify
    replaced by one that writes nothing, main() exits 2 and names it."""
    M = _mutants()
    src = tmp_path / "src"
    src.mkdir()
    for p in IMAGE.glob("*.llmll"):
        shutil.copy(p, src / p.name)
    monkeypatch.setattr(M.classify, "classify", lambda s, base, need: (Path(base).mkdir(parents=True, exist_ok=True), [])[1])
    monkeypatch.setattr(M.classify, "order", lambda base, need: ["geom"])
    rc = M.main(["--dir", str(src), "--work", str(tmp_path / "work"), "--only", "geom.clamp-idx", "geom"])
    assert rc == 2
    assert "no sidecar for geom" in capsys.readouterr().err


def test_ma9_run_one_passes_the_module_solver_limits(tmp_path):
    """Kills: no-limits. The module's solver-limits.txt options reach the
    verify command line (at-resize needs 4096 MB)."""
    M, asts = _asts(tmp_path)
    muts = M.generate(asts, M.Sigs(asts), M.MODULES, set(M.OPERATORS))
    mu = next(m for m in muts if m["module"] == "at-resize")
    base = tmp_path / "base"
    base.mkdir()
    argv = tmp_path / "argv.json"
    fake = tmp_path / "fake.py"
    fake.write_text(f"import json, sys\nopen({str(argv)!r}, 'w').write(json.dumps(sys.argv[1:]))\n")
    M.run_one([sys.executable, str(fake)], {"at-resize": ["--solver-mem-mb", "4096"]}, base, tmp_path / "mut", asts, mu)
    assert json.loads(argv.read_text())[:3] == ["--solver-mem-mb", "4096", "--json"]


# ---------------------------------------------------------------------------
# Step 7 (the R cells): tools/ratchet.py, the covered-set and refutation-rate
# ratchets of Part D. The classes come from the compiler on every run;
# COVERED.json and RATE.json are the reviewed baselines they are compared with.

RATCHET_TIMEOUT_S = 3600


def _ratchet(src: Path, tmp: Path, summary: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(IMAGE_TOOLS / "ratchet.py"), "--dir", str(src),
                           "--work", str(tmp / "rwork"), "--summary", str(summary), *extra],
                          capture_output=True, text=True, timeout=RATCHET_TIMEOUT_S)


def _summary(tmp: Path, name: str = "summary.json", refuted: int | None = None,
             non_equivalent: int | None = None, mode: str | None = None) -> Path:
    """A mutants-summary.json shaped like the one `build.sh --mutants` writes,
    with RATE.json's own counts unless overridden."""
    rate = json.loads((IMAGE / "RATE.json").read_text())
    r = rate["refuted"] if refuted is None else refuted
    n = rate["non_equivalent"] if non_equivalent is None else non_equivalent
    doc = {"covered": rate["covered"], "shape-verified": {}, "other": {},
           "rate": {"refuted": r, "non_equivalent": n, "equivalent": rate["equivalent"], "rate": round(r / n, 4)},
           "mode": rate["mode"] if mode is None else mode}
    p = tmp / name
    p.write_text(json.dumps(doc))
    return p


def _image_copy_with_baselines(tmp: Path) -> Path:
    src = _image_copy(tmp)
    for f in ("COVERED.json", "RATE.json"):
        shutil.copy(IMAGE / f, src / f)
    return src


Y4M_HDR_KERNELS = ("is-digit", "acc-digit", "magic-byte", "marker-byte", "is-420", "frame-size")
Y4M_HDR_DRIVERS = ("find-lf", "magic-ok", "marker-ok", "find-param", "num-end", "num-val", "field")
Y4M_FUNCTIONS = ("y4m-w", "y4m-h", "y4m-fn", "y4m-fd", "header-end", "frame-count", "frame-start",
                 "frame", "luma", "dec", "frames-out", "encode")


# IMAGE-LIB-2 step 6 (amendment A10): the functions of video.llmll, the second
# shell (the Y4M commands), every one def-shell and classified shell.
VIDEO_FUNCTIONS = ("st-phase", "st-args", "st-msg", "mk", "arg", "usage", "op-argc", "nat-arg",
                   "args-problem", "y4m-problem", "y4m-encode-problem", "y4m-process", "fail", "step",
                   "finished?", "exit-code", "report")


def _pending_baseline() -> dict[str, tuple[str, ...]]:
    """IMAGE-LIB-2 (plan decision 4): the functions of the Y4M modules that
    exist, with the classes R1 accepts, while COVERED.json waits for the last
    step. The 13 y4m-hdr functions and the 12 y4m functions (all
    shape-verified, F1) have literal classes; a split function
    (tools/holes.py splits) is covered or shape-verified. Every function of
    video.llmll (the second shell, the Y4M commands, amendment A10) is shell.
    Step 7 lists them in COVERED.json and removes this function."""
    if not (IMAGE / "y4m-hdr.llmll").exists():
        return {}
    sys.path.insert(0, str(IMAGE_TOOLS))
    import holes
    out = {f"y4m-hdr.{f}": ("covered",) for f in Y4M_HDR_KERNELS}
    out.update({f"y4m-hdr.{f}": ("shape-verified",) for f in Y4M_HDR_DRIVERS})
    out.update({f"y4m-hdr.{f}": ("covered", "shape-verified") for f in holes.splits(IMAGE, "y4m-hdr")})
    if (IMAGE / "y4m.llmll").exists():
        out.update({f"y4m.{f}": ("shape-verified",) for f in Y4M_FUNCTIONS})
        out.update({f"y4m.{f}": ("covered", "shape-verified") for f in holes.splits(IMAGE, "y4m")})
    if (IMAGE / "video.llmll").exists():
        out.update({f"video.{f}": ("shell",) for f in VIDEO_FUNCTIONS})
    return out


@needs_solver
def test_r1_the_ratchet_passes_on_the_tree(tmp_path):
    """R1. ratchet.py exits 0 on the library as committed, with a rate equal
    to RATE.json's: every function is classified from the compiler and its
    class is the one COVERED.json lists (no diff other than the pending Y4M
    functions of _pending_baseline), and the covered set is the 22 functions
    of F1's target plus the pending covered ones. COVERED.json's mode is the
    CI sample's."""
    src = _image_copy_with_baselines(tmp_path)
    md = tmp_path / "summary.md"
    p = _ratchet(src, tmp_path, _summary(tmp_path), "--markdown", str(md))
    assert p.returncode == 0, p.stdout + p.stderr
    pending = _pending_baseline()
    diff = [ln for ln in p.stdout.splitlines() if ln.startswith("ratchet: COVERED.json diff: ")]
    got = {}
    for ln in diff:
        name, _, rest = ln[len("ratchet: COVERED.json diff: "):].partition(": ")
        got.setdefault(name, []).append(rest)
    # The class each pending name was measured with, when it is one R1 accepts.
    cls = {n: rest[0].rpartition(" -> ")[2] for n, rest in got.items() if n in pending}
    cls = {n: c for n, c in cls.items() if c in pending[n]}
    pend_cov = sorted(n for n, c in cls.items() if c == "covered")
    want = {n: [f"(not listed) -> {c}"] + (["newly covered; add it to COVERED.json"] if c == "covered" else [])
            for n, c in cls.items()}
    assert (got == want and set(got) == set(pending)) if pending else diff == ["ratchet: COVERED.json diff: none"], p.stdout
    assert "ratchet: passed" in p.stdout
    assert "PARTIAL" not in p.stdout
    base = json.loads((IMAGE / "COVERED.json").read_text())["functions"]
    covered = sorted(k for k, v in base.items() if v == "covered")
    assert len(covered) == 22
    assert f"ratchet: {22 + len(pend_cov)} covered of {len(base) + len(pending)} functions classified" in p.stdout
    assert not any(k.startswith(("ops.", "pnm.", "main.", "video.", "at-blur.")) for k in covered)
    assert json.loads((IMAGE / "RATE.json").read_text())["mode"] == "first 8 per covered function"
    assert "Result: passed" in md.read_text()


PX_EDITS = {
    # A post that admits every sample: invert-v verifies and is not exact.
    "not-exact": ("    (post (= result (- 255 v)))\n    (- 255 v))",
                  "    (post (and (>= result 0) (<= result 255)))\n    (- 255 v))",
                  "px.invert-v: covered in COVERED.json and now shape-verified"),
    # clamp-v removed from the module (and its export).
    "missing": (" clamp-v)", ")", "px.clamp-v: covered in COVERED.json and missing from the library"),
    # A new function with no post.
    "new-uncovered": ("(module px\n", "(module px\n  (def bump-v [v: int] -> int (+ v 1))\n",
                      "px.bump-v: a new core function outside ops and not covered (uncovered)"),
}


@needs_solver
def test_r2_the_covered_set_falls(tmp_path):
    """R2. A partial check of px. Unedited it passes. Each edit fails it
    (exit 1) with its function named: a post that is no longer exact (the
    classes are recomputed, so a ratchet that read them from COVERED.json
    would pass here), a covered function removed, and a new core function
    that is not covered. The rate is RATE.json's own, so only the classes
    fail."""
    summary = _summary(tmp_path)
    ok = tmp_path / "ok"
    ok.mkdir()
    p = _ratchet(_image_copy_with_baselines(ok), ok, summary, "--modules", "px")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ratchet: PARTIAL check of px only" in p.stdout
    for case, (old, new, msg) in PX_EDITS.items():
        tmp = tmp_path / case
        tmp.mkdir()
        src = _image_copy_with_baselines(tmp)
        px = src / "px.llmll"
        text = px.read_text()
        assert text.count(old) == 1, case
        if case == "missing":
            text = text.replace(old, new)
            start = text.index("  (def clamp-v")
            text = text[:start].rstrip() + ")\n"
        else:
            text = text.replace(old, new)
        px.write_text(text)
        p = _ratchet(src, tmp, summary, "--modules", "px")
        assert p.returncode == 1, (case, p.stdout + p.stderr)
        assert f"ratchet: FAIL {msg}" in p.stdout, (case, p.stdout)
        assert "ratchet: FAILED" in p.stdout


@needs_solver
def test_r3_the_rate_falls(tmp_path):
    """R3. The rate ratchet, over a partial check of px: RATE.json's own rate
    passes, a higher one passes and says so, one refutation fewer fails, a
    fall hidden in rounding (refuted and non-equivalent both scaled, one
    fewer refuted) fails, and a summary of another mode (--full) fails.
    A missing summary is a tool error (exit 2)."""
    rate = json.loads((IMAGE / "RATE.json").read_text())
    r, n = rate["refuted"], rate["non_equivalent"]
    src = _image_copy_with_baselines(tmp_path)
    cases = [
        ("equal", {}, 0, "ratchet: passed"),
        ("higher", {"refuted": r + 1, "non_equivalent": n + 1}, 0, "rate: rose to"),
        ("one-fewer", {"refuted": r - 1}, 1, f"ratchet: FAIL rate: fell from {r}/{n}"),
        ("scaled", {"refuted": 10 * r - 1, "non_equivalent": 10 * n}, 1, "ratchet: FAIL rate: fell from"),
        ("full-mode", {"mode": "full"}, 1, "ratchet: FAIL rate: the summary's mode is 'full'"),
    ]
    for name, kw, code, msg in cases:
        p = _ratchet(src, tmp_path, _summary(tmp_path, f"{name}.json", **kw), "--modules", "px")
        assert p.returncode == code, (name, p.stdout + p.stderr)
        assert msg in p.stdout, (name, p.stdout)
    p = _ratchet(src, tmp_path, tmp_path / "absent.json", "--modules", "px")
    assert p.returncode == 2, p.stdout + p.stderr
