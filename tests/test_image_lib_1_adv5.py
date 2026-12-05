"""IMAGE-LIB-1 step 4, adversary cells (step-4/attempt-1): ops, props.llmll
and the build.sh stage-4 gate.

Proposed by the soundness adversary.
A24 needs no solver. A23 and A25 need liquid-fixpoint and z3
(A23 runs build.sh --stage 4, ~3-5 min per case).

Each cell kills a mutant that survives every existing test_image_lib_1*.py
cell (report.md, findings F1 and F2):

* A23 kills the build.sh mutants B1 (the `classify.py --require-class
  shape-verified ops` line dropped), B2 (the props JSON check made to exit 0)
  and B4 (`--stage 4` mapped to levels 0 and 1 only).
  fallback-body: ops.invert binds its tabulate (and an unused second one) in
  a let and returns it. The body is correct, contracts match, verify exits 0 and props pass, but
  invert falls back (not shape-verified). build.sh --stage 4 must fail.
  wrong-content: ops.resize passes `dh dw` to resize-at. It is still
  shape-verified (the tabulate length is symmetric), but the property
  "resize to the same size is the identity" fails. build.sh must fail.
* A24 kills the ops argument mutants O1, O2, O13 and O14 by a source check:
  each ops body hands the generator exactly the def's own parameters, in
  order.
* A25 kills the same mutants by behaviour: with each one applied, ops still
  verifies (every function shape-verified), so props.llmll is the only
  content evidence and must fail. It FAILS on the step-4 props.llmll (the
  involution and identity-crop checks cannot see a w/h swap, a fixed
  threshold or a dropped crop origin) and passes once props.llmll has the
  element-wise checks of tests/props-strong.llmll.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root
TOOLS = IMAGE / "tools"

needs_solver = pytest.mark.skipif(shutil.which("fixpoint") is None or shutil.which("z3") is None,
                                  reason="needs liquid-fixpoint and z3")

OPS_IMPORTS = ["px", "geom", "at-px", "at-flip", "at-crop", "at-resize"]

# name: (old, new) in ops.llmll. Each verifies (shape-verified) when applied.
ARG_MUTANTS = {
    "O1-hflip-wh": ("at-flip.hflip-at buf w h c)", "at-flip.hflip-at buf h w c)"),
    "O2-vflip-wh": ("at-flip.vflip-at buf w h c)", "at-flip.vflip-at buf h w c)"),
    "O13-threshold-t0": ("at-px.threshold-at buf w h c t)", "at-px.threshold-at buf w h c 0)"),
    "O14-crop-origin": ("at-crop.crop-at buf w h c x0 y0 cw ch)", "at-crop.crop-at buf w h c 0 0 cw ch)"),
}


def _llmll() -> list[str]:
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            return shlex.split(os.environ[var])
    found = shutil.which("llmll")
    if found is None:
        pytest.skip("set LLMLL_BIN (or LLMLL) or put llmll on PATH")
    return [found]


def _limits() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in (IMAGE / "solver-limits.txt").read_text().splitlines():
        parts = line.split("#", 1)[0].split()
        if parts:
            out[parts[0]] = parts[1:]
    return out


def _edit(p: Path, old: str, new: str) -> None:
    t = p.read_text()
    assert t.count(old) == 1, (p, old)
    p.write_text(t.replace(old, new))


def _json(stdout: str) -> dict:
    for ln in stdout.splitlines():
        if ln.strip().startswith("{"):
            return json.loads(ln)
    raise AssertionError("no JSON object in:\n" + stdout)


# --- A23: the build.sh stage-4 gate ------------------------------------------

@needs_solver
@pytest.mark.parametrize("case", ["fallback-body", "wrong-content"])
def test_a23_build_sh_stage_4_gate(tmp_path, case):
    """A23 (B1, B2, B4). See the module docstring."""
    d = tmp_path / "image"
    shutil.copytree(IMAGE, d, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "__pycache__", "*.verified.json"))
    if case == "fallback-body":
        # A correct body (it returns the same tabulate) that falls back:
        # body-outside-fragment (measured on 0.43.0: exit 0, invert asserted).
        # An identity bytes-slice wrap does NOT fall back (its length is exact).
        _edit(d / "ops.llmll", "(bytes-tabulate (bytes-length buf) at-px.invert-at buf w h c))",
              "(let [(z (bytes-tabulate (bytes-length buf) at-px.invert-at buf w h c))"
              " (y (bytes-tabulate (bytes-length buf) at-flip.vflip-at buf w h c))] z))")
    else:
        _edit(d / "ops.llmll", "at-resize.resize-at buf w h c dw dh)", "at-resize.resize-at buf w h c dh dw)")
    env = dict(os.environ)
    env.setdefault("LLMLL_BIN", " ".join(_llmll()))
    p = subprocess.run(["sh", str(d / "build.sh"), "--stage", "4"], capture_output=True, text=True,
                       timeout=2400, env=env)
    assert p.returncode != 0, p.stdout + p.stderr
    if case == "fallback-body":
        assert "ops.invert uncovered" in p.stdout, p.stdout
    else:
        assert "props: PBTFailed resize to the same size is the identity" in p.stdout, p.stdout


# --- A24: ops bodies pass the def's own parameters ---------------------------

def test_a24_ops_generator_arguments_are_the_params():
    """A24 (O1, O2, O13, O14). Every ops body is `(bytes-tabulate n G p1 ... pk)`
    where p1 ... pk are the def's parameter names in declaration order."""
    import sys
    sys.path.insert(0, str(TOOLS))
    try:
        import sexp
    finally:
        sys.path.remove(str(TOOLS))
    (m,) = [f for f in sexp.parse((IMAGE / "ops.llmll").read_text()) if f and f[0] == "module"]
    defs = [f for f in m[2:] if isinstance(f, list) and f and f[0] == "def"]
    assert len(defs) == 7
    for d in defs:
        name, params, body = d[1], d[2], d[-1]
        names = [t.rstrip(":") for t in params if isinstance(t, str) and t.endswith(":")]
        assert body[0] == "bytes-tabulate", name
        assert list(body[3:]) == names, (name, body[3:], names)


def _a24_mutant_check(text: str) -> bool:
    """True when every def of `text` passes its params (used to prove A24
    kills each mutant without the compiler)."""
    import sys
    sys.path.insert(0, str(TOOLS))
    try:
        import sexp
    finally:
        sys.path.remove(str(TOOLS))
    (m,) = [f for f in sexp.parse(text) if f and f[0] == "module"]
    for d in [f for f in m[2:] if isinstance(f, list) and f and f[0] == "def"]:
        names = [t.rstrip(":") for t in d[2] if isinstance(t, str) and t.endswith(":")]
        if list(d[-1][3:]) != names:
            return False
    return True


@pytest.mark.parametrize("mutant", sorted(ARG_MUTANTS))
def test_a24_rejects_each_argument_mutant(mutant):
    old, new = ARG_MUTANTS[mutant]
    t = (IMAGE / "ops.llmll").read_text()
    assert t.count(old) == 1
    assert _a24_mutant_check(t)
    assert not _a24_mutant_check(t.replace(old, new))


# --- A25: props.llmll sees each argument mutant ------------------------------

@pytest.fixture(scope="module")
def ops_imports(tmp_path_factory):
    base = tmp_path_factory.mktemp("adv5-base") / "src"
    base.mkdir()
    for f in IMAGE.glob("*.llmll"):
        shutil.copy(f, base / f.name)
    lim = _limits()
    for m in OPS_IMPORTS:
        p = subprocess.run([*_llmll(), *lim.get(m, []), "verify", f"{m}.llmll"], cwd=base,
                           capture_output=True, text=True, timeout=900)
        assert p.returncode == 0, (m, p.stdout + p.stderr)
    return base


@needs_solver
@pytest.mark.parametrize("mutant", sorted(ARG_MUTANTS))
def test_a25_props_catch_each_argument_mutant(ops_imports, tmp_path, mutant):
    src = tmp_path / "src"
    shutil.copytree(ops_imports, src, ignore=shutil.ignore_patterns("ops.llmll.verified.json",
                                                                    "props.llmll.verified.json"))
    _edit(src / "ops.llmll", *ARG_MUTANTS[mutant])
    v = subprocess.run([*_llmll(), "--json", "verify", "--trust-report", "ops.llmll"], cwd=src,
                       capture_output=True, text=True, timeout=900)
    assert v.returncode == 0, v.stdout + v.stderr
    levels = {e["name"]: e["effective_level"] for e in _json(v.stdout)["trust_report"]["entries"]
              if "." not in e["name"]}
    assert all(lv.startswith("verified") for lv in levels.values()), levels
    t = subprocess.run([*_llmll(), "--json", "test", "props.llmll"], cwd=src,
                       capture_output=True, text=True, timeout=900)
    doc = _json(t.stdout)
    failed = [r["description"] for r in doc["results"] if r["status"] != "PBTPassed"]
    assert failed, f"{mutant}: every property passed on a wrong ops body"
