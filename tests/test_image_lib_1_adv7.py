"""IMAGE-LIB-1 step 4, adversary cells (step-4/attempt-3): the contracts.py
sig-line reader.

Proposed by the soundness adversary.
Needs no solver (contracts.py runs `llmll build --emit` only).

A27 kills mutant C8 (report.md, finding F2): read_contracts skips a `- sig:`
line it cannot read (`continue`) instead of raising a read error. Every
existing cell passes on that mutant, because an entry left without a sig is
still a mismatch (exit 1). The cell pins the documented behaviour: an
unreadable sig line is a read error (exit 2), also when the entry has a good
sig line too, and also before the first `###` entry.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(os.environ.get("IMAGE_LIB_REPO") or Path(__file__).resolve().parents[1])
IMAGE = REPO_ROOT  # the library is the repository root
TOOLS = IMAGE / "tools"

GOOD = ("- post: `(= result (- 255 (bytes-get buf i)))`\n"
        "- sig: `[buf: bytes w: int h: int c: int i: int] -> int`\n")


def _llmll() -> str:
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            return os.environ[var]
    found = shutil.which("llmll")
    if found is None:
        pytest.skip("set LLMLL_BIN (or LLMLL) or put llmll on PATH")
    return shlex.quote(found)


@pytest.mark.parametrize("case", ["no-backticks", "extra-after-good", "before-first-entry"])
def test_a27_contracts_unreadable_sig_line_is_a_read_error(tmp_path, case):
    """A27 (C8). See the module docstring."""
    d = tmp_path / "image"
    shutil.copytree(IMAGE, d, ignore=shutil.ignore_patterns(".git", ".github", "tests", "work", "__pycache__", "*.verified.json"))
    cm = d / "CONTRACTS.md"
    t = cm.read_text()
    assert t.count(GOOD) == 1
    bad = GOOD.split("\n")[0] + "\n- sig: [buf: bytes w: int h: int c: int i: int] -> int\n"
    if case == "no-backticks":
        t = t.replace(GOOD, bad)
    elif case == "extra-after-good":
        t = t.replace(GOOD, GOOD + bad.split("\n")[1] + "\n")
    else:
        # The line just before the at-px section's first entry heading.
        i = t.index("## at-px")
        j = t.index("\n### ", i)
        t = t[:j + 1] + "- sig: `[x: int] -> int`\n" + t[j + 1:]
    cm.write_text(t)
    env = {**os.environ, "LLMLL_BIN": _llmll()}
    p = subprocess.run([sys.executable, "-I", str(TOOLS / "contracts.py"), "--dir", str(d), "at-px"],
                       capture_output=True, text=True, timeout=600, env=env)
    assert p.returncode == 2, (p.returncode, p.stdout + p.stderr)
    assert "cannot read sig line" in p.stderr, p.stderr
