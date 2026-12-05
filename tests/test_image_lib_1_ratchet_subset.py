"""IMAGE-LIB-1 step 7, adversary attempt 3: proposed cells for tools/ratchet.py.

Adopted by hand (user decision 2026-12-04). They count toward the passed
count .github/workflows/ci.yml pins for tests/. RS1 needs the solver (about 3 s);
RS2 needs none.

Kills:
  A3-F1 (LOW)  a summary of a positional-module run (`build.sh --mutants px`)
               or of a `--disable-operator` run carries the default mode
               string and `"only": null`, and the rate ratchet compares it
               with RATE.json and passes ("rate: rose to 1.0000"). This is
               the twin of the A2-F2 `--only` fix. RS1 fails on 449542c3 and
               passes once mutants.py records the subset and check_rate
               refuses it.
  A3-M24 (MEDIUM) mutants.py writes `"only": null` whatever --only was. Every
               --only cell (RA9) builds its summary by hand, so nothing runs
               mutants.py's own summary; RS1[--only] kills it.
  A3-M21b (LOW) check_rate compared as rounded floats instead of Fractions.
               R3's "scaled" case (10r-1)/(10n) still differs at 4 digits,
               so it does not kill this mutant. RS2 scales by 10,000.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT  # the library is the repository root
IMAGE_TOOLS = IMAGE / "tools"


def _load_ratchet():
    sys.path.insert(0, str(IMAGE_TOOLS))
    spec = importlib.util.spec_from_file_location("ratchet_under_test_rs", IMAGE_TOOLS / "ratchet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _llmll() -> str | None:
    b = os.environ.get("LLMLL_BIN")
    return b if b and Path(b).exists() and shutil.which("fixpoint") else None


@pytest.mark.skipif(_llmll() is None, reason="needs LLMLL_BIN and fixpoint")
@pytest.mark.parametrize("args", [["--only", "px.invert-v"], ["px"], ["--disable-operator", "1"]])
def test_rs1_a_subset_mutant_run_is_refused_by_the_rate_ratchet(tmp_path, args):
    """A3-F1. A mutant run over a subset of modules or operators writes a
    summary in the default mode. The rate ratchet must refuse it, as it
    refuses a --only run, and not compare it with RATE.json."""
    if args[0] == "--disable-operator":
        args = args + ["px"]
    if args[0] == "--only":
        args = ["px"] + args  # keep the run small: px only, operator 1 off
    p = subprocess.run([sys.executable, "-I", str(IMAGE_TOOLS / "mutants.py"), "--dir", str(IMAGE),
                        "--work", str(tmp_path / "w"), *args],
                       capture_output=True, text=True, timeout=900, env=dict(os.environ, LLMLL_BIN=_llmll()))
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((tmp_path / "w" / "mutants-summary.json").read_text())
    rate = json.loads((IMAGE / "RATE.json").read_text())
    fails, info = _load_ratchet().check_rate(summary, rate)
    assert fails, (summary, info)
    assert any(f.startswith("rate:") for f in fails), fails


def test_rs2_a_fall_hidden_in_four_digit_rounding_fails():
    """A3-M21b. One refutation fewer over 10,000 times RATE.json's counts
    rounds to the same 4-digit rate; compared as fractions it is a fall."""
    rate = json.loads((IMAGE / "RATE.json").read_text())
    k = 10_000
    r, n = rate["refuted"] * k - 1, rate["non_equivalent"] * k
    assert round(r / n, 4) == round(rate["refuted"] / rate["non_equivalent"], 4)
    summary = {"covered": rate["covered"], "rate": {"refuted": r, "non_equivalent": n},
               "mode": rate["mode"], "only": None}
    fails, _ = _load_ratchet().check_rate(summary, rate)
    assert any("fell from" in f for f in fails), fails


def test_rs3_the_job_summary_names_each_failure(tmp_path, monkeypatch, capsys):
    """A3-M28. The markdown written to the CI job summary lists every FAIL,
    not only the result line. Classifier stubbed: px.invert-v falls to
    shape-verified."""
    ratchet = _load_ratchet()
    base = json.loads((IMAGE / "COVERED.json").read_text())["functions"]
    measured = dict(base, **{"px.invert-v": "shape-verified"})
    monkeypatch.setattr(ratchet.classify, "classify", lambda src, work, modules: [
        {"module": k.split(".", 1)[0], "function": k.split(".", 1)[1], "class": v}
        for k, v in measured.items() if k.split(".", 1)[0] in modules])
    rate = json.loads((IMAGE / "RATE.json").read_text())
    summ = tmp_path / "s.json"
    summ.write_text(json.dumps({"covered": rate["covered"], "mode": rate["mode"], "only": None,
                                "rate": {"refuted": rate["refuted"], "non_equivalent": rate["non_equivalent"]}}))
    md = tmp_path / "md"
    code = ratchet.main(["--dir", str(IMAGE), "--work", str(tmp_path / "w"), "--summary", str(summ),
                         "--markdown", str(md)])
    assert code == 1
    text = md.read_text()
    assert "**FAIL** px.invert-v: covered in COVERED.json and now shape-verified" in text, text


def test_rs4_an_unknown_module_is_named(tmp_path, capsys):
    """A3-M22 (backup; classify would stop on the missing file with exit 2
    anyway). `--modules nosuch` exits 2 and names the module."""
    ratchet = _load_ratchet()
    rate = IMAGE / "RATE.json"
    code = ratchet.main(["--dir", str(IMAGE), "--work", str(tmp_path / "w"), "--summary", str(rate),
                         "--modules", "nosuch"])
    assert code == 2
    assert "no such module: nosuch" in capsys.readouterr().err
