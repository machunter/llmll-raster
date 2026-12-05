"""IMAGE-LIB-1 step 7: the adversary's proposed R cells for tools/ratchet.py.

They need no solver. The classifier is replaced in-process by a stub that
returns given classes, so the tests pin the ratchet's comparison logic:
what it fails on, what it lets pass, and what it prints. (The real
classifier is covered by R1 and R2, which run the compiler.)

CI pins the passed count of the whole tests/ directory in
.github/workflows/ci.yml; a new cell anywhere in tests/ raises it.

Kills (adversary report, step 7 attempt 1):
  F1  a whole module deleted: its covered functions vanish silently
      (fails on b99b0ace: exit 0, no diff line).
  M5/C7  exempt() emptied or bypassed (survived R1-R3).
  C6  a new covered function counted as a failure (survived R1-R3).
  C2/C8  the class-diff lines dropped (survived R1-R3).
  C13  a run with no non-equivalent mutant (survived R1-R3; backup, LOW).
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


def _load_ratchet():
    sys.path.insert(0, str(IMAGE_TOOLS))
    spec = importlib.util.spec_from_file_location("ratchet_under_test", IMAGE_TOOLS / "ratchet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def ratchet():
    return _load_ratchet()


def _baseline() -> dict[str, str]:
    return json.loads((IMAGE / "COVERED.json").read_text())["functions"]


def _tree(tmp: Path, drop_modules: tuple[str, ...] = ()) -> Path:
    src = tmp / "src"
    src.mkdir()
    for f in IMAGE.glob("*.llmll"):
        if f.name[: -len(".llmll")] not in drop_modules:
            shutil.copy(f, src / f.name)
    for f in ("COVERED.json", "RATE.json"):
        shutil.copy(IMAGE / f, src / f)
    return src


def _summary(tmp: Path, refuted=None, non_equivalent=None) -> Path:
    rate = json.loads((IMAGE / "RATE.json").read_text())
    r = rate["refuted"] if refuted is None else refuted
    n = rate["non_equivalent"] if non_equivalent is None else non_equivalent
    doc = {"covered": rate["covered"], "shape-verified": {}, "other": {},
           "rate": {"refuted": r, "non_equivalent": n, "equivalent": rate["equivalent"],
                    "rate": round(r / n, 4) if n else None},
           "mode": rate["mode"]}
    p = tmp / "summary.json"
    p.write_text(json.dumps(doc))
    return p


def _run(ratchet, monkeypatch, capsys, tmp, src, measured, *extra, summary=None):
    """ratchet.main with the classifier stubbed to return `measured`."""
    def fake(src_dir, work, modules):
        return [{"module": k.split(".", 1)[0], "function": k.split(".", 1)[1], "class": v}
                for k, v in measured.items() if k.split(".", 1)[0] in modules]
    monkeypatch.setattr(ratchet.classify, "classify", fake)
    code = ratchet.main(["--dir", str(src), "--work", str(tmp / "rwork"),
                         "--summary", str(summary or _summary(tmp)), *extra])
    return code, capsys.readouterr().out


def test_ra1_stub_identity_passes(ratchet, monkeypatch, capsys, tmp_path):
    """Control: the stub returns COVERED.json's own classes; the ratchet passes."""
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path), _baseline())
    assert code == 0, out
    assert "ratchet: COVERED.json diff: none" in out


def test_ra2_a_deleted_module_fails(ratchet, monkeypatch, capsys, tmp_path):
    """F1. The at-crop module is deleted (with its import in ops). Its function
    crop-at is covered in COVERED.json and is now missing from the library, so
    the full check must fail and name it. On b99b0ace it passes: the baseline
    is filtered to the modules found on disk, so the whole module drops out."""
    measured = {k: v for k, v in _baseline().items()
                if not k.startswith("at-crop.") and k != "ops.crop"}
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path, ("at-crop",)), measured)
    assert code == 1, out
    assert "ratchet: FAIL at-crop.crop-at: covered in COVERED.json and missing from the library" in out


def test_ra3_new_covered_function_passes_and_is_reported(ratchet, monkeypatch, capsys, tmp_path):
    """C6, C8. A new covered core function passes, and is printed as one to add."""
    measured = dict(_baseline(), **{"px.bump-v": "covered"})
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path), measured)
    assert code == 0, out
    assert "ratchet: COVERED.json diff: px.bump-v: (not listed) -> covered" in out
    assert "ratchet: COVERED.json diff: px.bump-v: newly covered; add it to COVERED.json" in out


@pytest.mark.parametrize("name,cls", [
    ("ops.blend", "shape-verified"),      # outside the target (L2)
    ("main.helper", "shell"),             # the shell
    ("pnm.pnm-depth", "shape-verified"),  # F1: pnm
])
def test_ra4_exempt_new_functions_pass(ratchet, monkeypatch, capsys, tmp_path, name, cls):
    """M5, C7. A new function of ops, main or pnm is exempt from the covered
    target: the ratchet passes and prints the diff line."""
    measured = dict(_baseline(), **{name: cls})
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path), measured)
    assert code == 0, out
    assert f"ratchet: COVERED.json diff: {name}: (not listed) -> {cls}" in out


def test_ra5_class_change_prints_the_diff(ratchet, monkeypatch, capsys, tmp_path):
    """C2. A covered function that falls fails and its class change is printed."""
    measured = dict(_baseline(), **{"geom.offset": "shape-verified"})
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path), measured)
    assert code == 1, out
    assert "ratchet: COVERED.json diff: geom.offset: covered -> shape-verified" in out
    assert "ratchet: FAIL geom.offset: covered in COVERED.json and now shape-verified" in out


def test_ra6_no_non_equivalent_mutant_fails(ratchet, monkeypatch, capsys, tmp_path):
    """C13 (backup). A run with no non-equivalent mutant fails with exit 1 and
    its own message, not a ZeroDivisionError tool error."""
    code, out = _run(ratchet, monkeypatch, capsys, tmp_path, _tree(tmp_path), _baseline(),
                     summary=_summary(tmp_path, refuted=0, non_equivalent=0))
    assert code == 1, out
    assert "ratchet: FAIL rate: the run has no non-equivalent mutant" in out
