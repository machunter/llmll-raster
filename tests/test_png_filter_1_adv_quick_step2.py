"""PNG-FILTER-1 step 2, adversary (quick): wiring cells the step's own tests
do not pin.

* AQ1 (static, no solver): every L7 module is verified by the default build
  (`5|all`), after $L6 and before main. Kills the mutant that drops $L7 from
  the `5|all)` line: N7 runs only `--stage png`, so it survives today.
* AQ2: the pngf kernels get the sample-valued constant mutant 255 (`mutants.py
  --list`). Kills the mutant that drops 'pngf' from mutants.SAMPLE_VALUED
  (reached only by `--full`: the 255 mutant is never among the first 8).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from test_image_lib_2 import needs_solver  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[1]
PNGF = ["paeth-v", "avg-v", "filt-v", "recon-v"]


def _case_line(text: str, label: str) -> str:
    m = re.search(rf"^\s*{re.escape(label)}\)\s*MODULES=\"([^\"]*)\"\s*;;", text, re.M)
    assert m, f"build.sh has no {label}) case"
    return m.group(1)


def test_aq1_l7_is_in_the_default_build():
    text = (REPO_ROOT / "build.sh").read_text()
    l7 = re.search(r'^L7="([^"]*)"$', text, re.M)
    assert l7 and "pngf" in l7.group(1).split(), "build.sh has no L7 holding pngf"
    full = _case_line(text, "5|all").split()
    assert "$L7" in full, full
    assert full.index("$L6") < full.index("$L7") < full.index("main"), full
    assert _case_line(text, "png").split() == ["$L7"]


@needs_solver
def test_aq2_pngf_kernels_get_the_255_constant_mutant(tmp_path):
    p = subprocess.run(["python3", "-I", str(REPO_ROOT / "tools" / "mutants.py"), "--work", str(tmp_path / "w"),
                        "--list", "--only", *[f"pngf.{f}" for f in PNGF], "pngf"],
                       capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, p.stdout + p.stderr
    for f in PNGF:
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith(f"pngf.{f}-")]
        assert any(ln.endswith("constant-result 255") for ln in lines), (f, lines[-6:])
        assert any(ln.endswith("constant-result 0") for ln in lines), (f, lines[-6:])
