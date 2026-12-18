"""PNG-FILTER-1 step 4, adversary finding UNF-STORE-UNPINNED-1.

The step's invariant: the new split functions' posts of pngunf pin their
results at least as strongly as step 3's unf-row did (every byte exact for
filter types 0, 1 and 2). Step 3's unf-row post pinned the stored byte
result[o+i] for t = 0, 1, 2; the new unf-run pins it for t = 0 only, and
unf-rows' store of byte 0 is unpinned. So a body that stores a wrong byte
for t = 1 or t = 2 (or at byte 0 of a row) still verifies. Each mutant below
must be refuted by `llmll verify` (pngf verified beside it).

Copy into tests/ beside test_png_filter_1.py. The mutant sites are the
store expressions of the current pngunf.llmll; if the split is reshaped,
keep the test names and retarget each mutant at the store of the same byte.

Retargeted after the unfilter-r5 refill: every byte of a row, byte 0
included, is now stored by the one site `(bytes-set b2 (+ o i) v)` in
unf-row, whose post is step 3's unf-row post. Each mutant zeroes the
same byte as before at that site.

Retargeted after the unfilter-r6 refill (PNG-RECON-1, reconstruction row by
row): every byte of a row is stored by the one site `(bytes-set b2 i v)` in
unf-one, which builds the row in a buffer of its own; its post is step 3's
unf-row post at offset 0, with the byte above read from the row above
(`prev`). Each mutant zeroes the same byte as before at that site.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
import holes  # noqa: E402

TIMEOUT_S = 600

needs_solver = pytest.mark.skipif(shutil.which("fixpoint") is None, reason="needs liquid-fixpoint")

# (name, the store in the current pngunf.llmll, the wrong store)
STORE_MUTANTS = [
    ("sub-byte-zeroed", "(bytes-set b2 i v)", "(bytes-set b2 i (if (= t 1) 0 v))"),
    ("up-byte-zeroed", "(bytes-set b2 i v)", "(bytes-set b2 i (if (= t 2) 0 v))"),
    ("row-byte0-zeroed", "(bytes-set b2 i v)", "(bytes-set b2 i (if (and (= i 0) (<= t 2)) 0 v))"),
]


@pytest.fixture(scope="module")
def pngf_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("unfstore") / "base"
    d.mkdir()
    shutil.copy(REPO_ROOT / "pngf.llmll", d / "pngf.llmll")
    v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "pngf.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    assert v.returncode == 0, v.stdout + v.stderr
    return d


@needs_solver
@pytest.mark.parametrize("name,old,new", STORE_MUTANTS, ids=[m[0] for m in STORE_MUTANTS])
def test_unf_store_unpinned_1_a_wrong_stored_byte_is_refuted(pngf_dir, tmp_path, name, old, new):
    d = tmp_path / name
    shutil.copytree(pngf_dir, d)
    text = (REPO_ROOT / "pngunf.llmll").read_text()
    assert text.count(old) == 1, f"store site {old!r} not found once; retarget mutant {name}"
    (d / "pngunf.llmll").write_text(text.replace(old, new))
    p = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "pngunf.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    out = p.stdout + p.stderr
    assert p.returncode != 0 and "refuted" in out, (name, p.returncode, out[-1500:])
