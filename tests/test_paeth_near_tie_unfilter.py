"""Y4M-ENCODE-1: the other side of pngunf.unfilter's Paeth comparisons.

test_paeth_tie_unfilter.py pins the ties (pc = pa, pc = pb), so it refuses a
comparison that is too strict. It does not refuse one that is too loose:
`(+ (- pc pb) 1)` -> `(+ (- pc pb) 2)` in unf-one's `lbc`, and
`(+ (- pc pa) 1)` -> `(+ (- pc pa) 2)` in `sa`, pick b or a when c is nearer by
one. Each verifies and passes the tie cells and U4. Here pixel (1, 1) of each
2x2 raster has pc = pb - 1 < pa or pc = pa - 1 < pb, so the predictor is c.
"""

from __future__ import annotations

import sys
from pathlib import Path

from test_png_filter_1 import _list, _run_checks, _unf_checks, needs_solver, pngunf_verified  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pngref  # noqa: E402

# (a, b, c): left, above, above left of pixel (1, 1).
NEAR = [(a, b, c) for a, b, c in ((8, 0, 5), (2, 10, 5), (0, 8, 5), (10, 2, 5))]


def _rasters() -> list[tuple[bytes, int, int, int]]:
    out = []
    for a, b, c in NEAR:
        out.append((bytes([c, b, a, 7]), 2, 2, 1))
        out.append((bytes([c, c + 10, c + 20, b, b + 10, b + 20, a, a + 10, a + 20, 7, 8, 9]), 6, 2, 3))
    return out


def test_paeth_near_tie_rasters_hold_both_kinds():
    seen = set()
    for a, b, c in NEAR:
        pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
        assert pc < min(pa, pb) and pc + 1 == min(pa, pb) and pa != pb
        seen.add("a" if pa < pb else "b")
    assert seen == {"a", "b"}


@needs_solver
def test_paeth_near_tie_unfilter_picks_c(pngunf_verified):
    cases = []
    for n, (buf, s, h, c) in enumerate(_rasters()):
        f = pngref.filter_raster(buf, s, h, c, 4)
        cases.append((f"paeth near tie {n}", f, s, h, c, f"(= (bytes-to-list r) {_list(buf)})"))
    rs = _run_checks(pngunf_verified, _unf_checks(cases))["results"]
    assert len(rs) == len(cases), len(rs)
    assert [r for r in rs if r["status"] != "PBTPassed"] == []
