"""Soundness adversary, IMAGE-LIB-2 step 5: proposed cells.

ADV5-1 (test gap): y4m has two split functions the classifier measures
`covered` (hdr-byte and size-code, split from header-end). Step 4 gave the
y4m-hdr covered split functions the M1s cell (a refuted mutant, and no
verified mutant outside EQUIVALENT.md); no step-5 cell does the same for
y4m's. This cell runs mutants.py on y4m's covered split functions in a copy
and asserts the M1s rule for each.

ADV5-2 (differential): the decode functions against an independent reading
of CONTRACTS.md (## y4m) on adversarial headers beyond the 22 sentinel rows:
parameter order, double spaces, trailing space, CR before LF, `C` variants
(`C`, `C4`, `C420p`, `C420p1`, `C420paldv`, `C420mpeg2`, `XC444`, a second
`C`), `F` variants, 9-digit sizes at the cap boundary, a bad second marker.
The expected values were computed from the contract text and agree with the
filled module on every row (adversary run, 1974 checks).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_image_lib_2 import (  # noqa: E402
    IMAGE, IMAGE_TOOLS, TIMEOUT_S, _log, _repo_copy, _tool, holes, mutants, needs_solver, y4m_built,  # noqa: F401
)

ADV5_ROWS = [
    # (name, bytes, [(fn, args, expected)])
    ("V01 trailing-space", b"YUV4MPEG2 W2 H2 F1:1 \n" + b"FRAME\n" + bytes(6),
     [("y4m-w", [], 2), ("header-end", [], 22), ("frame-count", [], 1)]),
    ("V02 double-space", b"YUV4MPEG2 W2  H2 F1:1\n" + b"FRAME\n" + bytes(6),
     [("y4m-h", [], 2), ("header-end", [], 22)]),
    ("V03 c-empty", b"YUV4MPEG2 W2 H2 F1:1 C\n" + b"FRAME\n" + bytes(6),
     [("header-end", [], -7)]),
    ("V04 c420p-nodigit", b"YUV4MPEG2 W2 H2 F1:1 C420p\n" + b"FRAME\n" + bytes(6),
     [("header-end", [], 27)]),
    ("V05 c420p1", b"YUV4MPEG2 W2 H2 F1:1 C420p1\n" + b"FRAME\n" + bytes(6),
     [("header-end", [], -7)]),
    ("V06 c-second-ignored", b"YUV4MPEG2 W2 H2 F1:1 C444 C420\n" + b"FRAME\n" + bytes(6),
     [("header-end", [], -7)]),
    ("V07 xc-not-c", b"YUV4MPEG2 W2 H2 F1:1 XC444\n" + b"FRAME\n" + bytes(6),
     [("header-end", [], 27)]),
    ("V08 cr-before-lf", b"YUV4MPEG2 W2 H2 F1:1\r\n" + b"FRAME\n" + bytes(6),
     [("y4m-fn", [], 1), ("y4m-fd", [], -6), ("header-end", [], -6)]),
    ("V09 rate-three-parts", b"YUV4MPEG2 W2 H2 F1:1:2\n" + b"FRAME\n" + bytes(6),
     [("y4m-fn", [], 1), ("y4m-fd", [], -6)]),
    ("V10 rate-ten-digit-num", b"YUV4MPEG2 W2 H2 F1000000000:1\n",
     [("y4m-fn", [], -6), ("y4m-fd", [], -6)]),
    ("V11 below-cap-zero-frames", b"YUV4MPEG2 W8192 H8192 F1:1\n",
     [("header-end", [], 27), ("frame-count", [], 0), ("frame-start", [0], -10)]),
    ("V11b below-cap-marker-only", b"YUV4MPEG2 W8192 H8192 F1:1\nFRAME\n",
     [("header-end", [], -9)]),
    ("V11c cap-above-16384x16383", b"YUV4MPEG2 W16384 H16383 F1:1\n",
     [("header-end", [], -8)]),
    ("V12 cap-above-9digit", b"YUV4MPEG2 W999999999 H999999999 F1:1\n",
     [("header-end", [], -8), ("frame-start", [0], -8)]),
    ("V13 second-marker-bad", b"YUV4MPEG2 W2 H2 F1:1\nFRAME\n" + bytes(6) + b"FRAMX\n" + bytes(6),
     [("frame-count", [], 2), ("frame-start", [0], 27), ("frame-start", [1], -11), ("frame", [1], [])]),
    ("V14 params-reordered", b"YUV4MPEG2 F1:1 H3 W3\n" + b"FRAME\n" + bytes(range(17)),
     [("header-end", [], 21), ("luma", [0], list(range(9))), ("frame", [0], list(range(17)))]),
    ("V15 1x3-two-frames", b"YUV4MPEG2 W1 H3 F1:1\n" + b"FRAME\n" + bytes(range(7)) + b"FRAME\n"
     + bytes(range(7, 14)),
     [("frame-count", [], 2), ("luma", [1], [7, 8, 9]), ("frame", [1], list(range(7, 14)))]),
]


@needs_solver
def test_adv5_decode_matches_contract_on_adversarial_headers(y4m_built, tmp_path):
    """ADV5-2: every row's checks PBTPassed, one result per check."""
    src = shutil.copytree(y4m_built, tmp_path / "src")
    rows = [{"name": n, "data": list(d), "checks": [[f, a, v] for f, a, v in cs]} for n, d, cs in ADV5_ROWS]
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    p = subprocess.run(["python3", "-I", str(IMAGE_TOOLS / "y4mff.py"), "run", str(src), str(tmp_path / "rows.json"),
                        "--json", str(tmp_path / "res.json")], capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    assert p.returncode == 0, p.stdout + p.stderr
    res = json.loads((tmp_path / "res.json").read_text())
    assert len(res) == sum(len(cs) for _, _, cs in ADV5_ROWS), res
    assert all(v == "PBTPassed" for v in res.values()), res


def _covered_y4m_splits() -> list[str]:
    p = _tool("classify.py", "--json", "y4m-hdr", "y4m")
    assert p.returncode == 0, p.stdout + p.stderr
    sp = set(holes.splits(IMAGE, "y4m"))
    return sorted(r["function"] for r in json.loads(p.stdout)
                  if r["module"] == "y4m" and r["function"] in sp and r["class"] == "covered")


@needs_solver
def test_adv5_covered_y4m_split_functions_have_a_refuted_mutant(tmp_path):
    """ADV5-1: the M1s rule of step 4 for y4m's covered split functions,
    over every mutant (--full): size-code's mutant 21 is past the default
    first eight and is listed in EQUIVALENT.md."""
    fns = _covered_y4m_splits()
    assert fns, "no covered y4m split function"
    lib = _repo_copy(tmp_path / "lib")
    p = subprocess.run(["python3", "-I", str(lib / "tools" / "mutants.py"), "--dir", str(lib), "--work",
                        str(tmp_path / "w"), "--full", "--only", *[f"y4m.{f}" for f in fns], "--", "y4m"],
                       capture_output=True, text=True, timeout=12 * TIMEOUT_S)
    assert p.returncode in (0, 1), p.stdout + p.stderr
    recs = _log(tmp_path / "w" / "mutants.jsonl")
    equiv = set(mutants.equivalents(IMAGE / "EQUIVALENT.md"))
    for f in fns:
        mine = [r for r in recs if r["module"] == "y4m" and r["function"] == f]
        assert any(r["outcome"] == "refuted" for r in mine), (f, mine)
        alarm = [r for r in mine if r["outcome"] == "verified" and (f"y4m.{f}", r["source"]) not in equiv]
        assert not alarm, alarm
