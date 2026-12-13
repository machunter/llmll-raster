"""PNG-FILTER-1: the PNG row filters, built through LLMLL's hole workflow.

Step 1 cells: the contracts of pngf, at-pngf, at-paeth and pngfilt, their
holed skeletons, and the reference that the contracts are checked against.

* P1: CONTRACTS.md and the four skeletons agree (`contracts.py --holed`).
* P2: every skeleton body is one typed hole of the declared type
  (`holes.py check`).
* P3: every exact post holds on the Python reference (tools/pngref.py, the
  PNG specification, section 9) and fails on wrong values; the reference's
  unfilter inverts its filter.
* P4: P3 catches a wrong contract: Paeth's ties broken towards `b`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS = REPO_ROOT / "tools"
MODULES = ["pngf", "at-pngf", "at-paeth", "pngfilt"]
TIMEOUT_S = 300

sys.path.insert(0, str(TOOLS))
import pngref  # noqa: E402


def _tool(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def test_p1_contracts_match_the_skeletons():
    p = _tool("contracts.py", "--holed", *MODULES)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "11 functions in 4 modules match" in p.stdout


def test_p2_every_body_is_one_typed_hole():
    p = _tool("holes.py", "check", *MODULES)
    assert p.returncode == 0, p.stdout + p.stderr
    for mod, n in (("pngf", 4), ("at-pngf", 4), ("at-paeth", 1), ("pngfilt", 2)):
        assert f"holes: {mod}: {n} holes, one per function" in p.stdout


def test_p3_posts_agree_with_the_reference():
    assert pngref.check_contracts() == []


def test_p4_a_wrong_paeth_contract_is_caught(tmp_path):
    text = (REPO_ROOT / "CONTRACTS.md").read_text()
    sec = text.index("\n### paeth-v\n")
    end = text.index("\n### avg-v\n")
    entry = text[sec:end]
    # Ties between a and b go to b: swap the results of the first two cases.
    bad = entry.replace("(= result a))", "(= result TMP))", 1).replace("(= result b))", "(= result a))", 1)
    bad = bad.replace("(= result TMP))", "(= result b))", 1)
    assert bad != entry
    copy = tmp_path / "CONTRACTS.md"
    copy.write_text(text[:sec] + bad + text[end:])
    errors = pngref.check_contracts(copy)
    assert errors and all(e.startswith("paeth-v:") for e in errors), errors[:3]
