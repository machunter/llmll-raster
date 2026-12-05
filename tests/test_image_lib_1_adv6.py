"""IMAGE-LIB-1 step 4, adversary cells (step-4/attempt-2): the build.sh
stage-4 props gate.

Proposed by the soundness adversary.
Needs liquid-fixpoint and z3; each case runs build.sh --stage 4 (~7 min).

A26 kills two build.sh mutants that survive every existing
test_image_lib_1*.py cell (report.md, finding F1):

* B6: the props check keeps only failed properties,
  `bad = [r for r in rs if r["status"] == "PBTFailed"]`.
  `llmll test` exits 0 when a property is PBTSkipped (measured: 11 passed,
  1 skipped, exit 0), so a skipped property passes the gate.
  case skipped-prop: the invert property gains an out-of-range read
  `(z (bytes-get buf 100))` in its let, so every sample is discarded and the
  property is PBTSkipped. build.sh must fail.
* B7: the props check drops `not rs`. A props.llmll with no `check` gives
  `results: []`, `failed: 0` and exit 0.
  case no-checks: props.llmll keeps its helper defs and loses every check.
  build.sh must fail.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root

needs_solver = pytest.mark.skipif(shutil.which("fixpoint") is None or shutil.which("z3") is None,
                                  reason="needs liquid-fixpoint and z3")


def _llmll() -> list[str]:
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            return shlex.split(os.environ[var])
    found = shutil.which("llmll")
    if found is None:
        pytest.skip("set LLMLL_BIN (or LLMLL) or put llmll on PATH")
    return [found]


@needs_solver
@pytest.mark.parametrize("case", ["skipped-prop", "no-checks"])
def test_a26_build_sh_props_gate_needs_every_property_passed(tmp_path, case):
    """A26 (B6, B7). See the module docstring."""
    d = tmp_path / "image"
    shutil.copytree(IMAGE, d, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "__pycache__", "*.verified.json"))
    p = d / "props.llmll"
    t = p.read_text()
    if case == "skipped-prop":
        old = "(out (invert buf w h c))]"
        assert t.count(old) == 1
        p.write_text(t.replace(old, "(out (invert buf w h c)) (z (bytes-get buf 100))]"))
    else:
        i = t.index("  (check ")
        p.write_text(t[:i].rstrip() + ")\n")
    env = dict(os.environ)
    env.setdefault("LLMLL_BIN", " ".join(_llmll()))
    r = subprocess.run(["sh", str(d / "build.sh"), "--stage", "4"], capture_output=True, text=True,
                       timeout=2400, env=env)
    # Every earlier stage-4 step passed: the props gate is what must stop it.
    assert "classify: 7 shape-verified" in r.stdout, r.stdout + r.stderr
    assert r.returncode != 0, r.stdout + r.stderr
    if case == "skipped-prop":
        assert "props: PBTSkipped invert: each byte is 255 minus the input byte" in r.stdout, r.stdout
    else:
        assert "props: " not in r.stdout, r.stdout
