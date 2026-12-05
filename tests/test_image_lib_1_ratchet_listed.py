"""IMAGE-LIB-1 step 7, adversary attempt 2: proposed R cells for tools/ratchet.py.

No solver: the classifier is stubbed in-process, as in
test_image_lib_1_ratchet_logic.py.

Kills:
  A2-F1 (MEDIUM)  A new core function outside ops, not covered and not F1-exempt,
         passes the ratchet once COVERED.json lists it with a non-covered class.
         The design's baseline is the covered *set*; listing a function as
         `uncovered` must not exempt it. (Mutant M12 of the report, dropping the
         `was is None` conjunct, is the fix and passes every other R cell.)
  A2-F2 (LOW)     A `build.sh --mutants --only ...` summary passes the mode check
         (mutants.py writes the default mode string with --only). Needs
         mutants.py to record `only` in mutants-summary.json, and the ratchet
         to refuse such a summary.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT  # the library is the repository root
IMAGE_TOOLS = IMAGE / "tools"


@pytest.fixture
def ratchet():
    sys.path.insert(0, str(IMAGE_TOOLS))
    spec = importlib.util.spec_from_file_location("ratchet_under_test_a2", IMAGE_TOOLS / "ratchet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _baseline() -> dict[str, str]:
    return json.loads((IMAGE / "COVERED.json").read_text())["functions"]


def _tree(tmp: Path, extra_listed: dict[str, str] | None = None) -> Path:
    src = tmp / "src"
    src.mkdir()
    for f in IMAGE.glob("*.llmll"):
        shutil.copy(f, src / f.name)
    # a new core module (not in the module table, so core at an unknown level)
    (src / "color.llmll").write_text(
        "(module color\n  (export luma)\n  (def luma [r: int g: int] -> int\n"
        "    (pre (and (>= r 0) (>= g 0)))\n    (+ r g)))\n")
    cov = json.loads((IMAGE / "COVERED.json").read_text())
    cov["functions"].update(extra_listed or {})
    (src / "COVERED.json").write_text(json.dumps(cov))
    shutil.copy(IMAGE / "RATE.json", src / "RATE.json")
    return src


def _summary(tmp: Path, **extra) -> Path:
    rate = json.loads((IMAGE / "RATE.json").read_text())
    doc = {"covered": rate["covered"], "shape-verified": {}, "other": {},
           "rate": {"refuted": rate["refuted"], "non_equivalent": rate["non_equivalent"],
                    "equivalent": rate["equivalent"], "rate": rate["rate"]},
           "mode": rate["mode"], **extra}
    p = tmp / "summary.json"
    p.write_text(json.dumps(doc))
    return p


def _run(ratchet, monkeypatch, capsys, tmp, src, measured, summary):
    def fake(src_dir, work, modules):
        return [{"module": k.split(".", 1)[0], "function": k.split(".", 1)[1], "class": v}
                for k, v in measured.items() if k.split(".", 1)[0] in modules]
    monkeypatch.setattr(ratchet.classify, "classify", fake)
    code = ratchet.main(["--dir", str(src), "--work", str(tmp / "rwork"), "--summary", str(summary)])
    return code, capsys.readouterr().out


@pytest.mark.parametrize("listed", ["uncovered", "shape-verified"])
def test_ra7_listing_a_new_core_function_as_not_covered_does_not_exempt_it(
        ratchet, monkeypatch, capsys, tmp_path, listed):
    """A2-F1. color.luma is a new core function outside ops, not F1-exempt, and
    not covered. COVERED.json lists it with its non-covered class. The full
    check must still fail and name it. On 2c016659 it passes (exit 0, diff none)."""
    src = _tree(tmp_path, {"color.luma": listed})
    measured = dict(_baseline(), **{"color.luma": listed})
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, src, measured, _summary(tmp_path))
    assert code == 1, out
    assert "ratchet: FAIL color.luma" in out, out


def test_ra8_listed_exempt_functions_still_pass(ratchet, monkeypatch, capsys, tmp_path):
    """Control for the A2-F1 fix: COVERED.json's own non-covered entries (ops,
    pnm, the pnmhdr drivers, blur-at, main) stay exempt."""
    src = _tree(tmp_path, {"color.luma": "covered"})
    measured = dict(_baseline(), **{"color.luma": "covered"})
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, src, measured, _summary(tmp_path))
    assert code == 0, out
    assert "ratchet: passed" in out


def test_ra9_a_summary_of_an_only_run_is_refused(ratchet, monkeypatch, capsys, tmp_path):
    """A2-F2 (LOW). `build.sh --mutants --only px.invert-v` writes the default
    mode string and an 8-mutant rate of 8/8; the ratchet must not compare it
    with RATE.json (on 2c016659 it passes and says the rate rose). Needs
    mutants.py to write `"only": [...]` into mutants-summary.json."""
    src = _tree(tmp_path, {"color.luma": "covered"})
    measured = dict(_baseline(), **{"color.luma": "covered"})
    summ = _summary(tmp_path, only=["px.invert-v"])
    doc = json.loads(summ.read_text())
    doc["rate"] = {"refuted": 8, "non_equivalent": 8, "equivalent": 0, "rate": 1.0}
    doc["covered"] = {"refuted": 8, "fallback": 0, "resource-limit": 0, "verified": 0, "dropped": 0}
    summ.write_text(json.dumps(doc))
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, src, measured, summ)
    assert code == 1, out
    assert "ratchet: FAIL rate:" in out, out
