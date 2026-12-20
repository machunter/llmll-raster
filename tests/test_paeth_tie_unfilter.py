"""PNG-RECON-1 follow-up: pngunf.unfilter's Paeth tie order.

No test pins how pngunf.unfilter breaks a Paeth tie between distinct
values. Mutants of unf-one's branch-free Paeth selection that break the
b-versus-c tie (`lbc`: `(+ (- pc pb) 1)` -> `(- pc pb)`) or the a-versus-c
tie (`sa`'s second clause: `(+ (- pc pa) 1)` -> `(- pc pa)`) towards c
verify SAFE, and pass U4/U5, U6 (pngff's 18 ffmpeg cases) and every input
pngprops can generate (w, h in 1..5, c 1 or 3, all 256 seeds), yet give
wrong bytes on 7 to 10 of 1500 random streams. Pre-existing: unf-row at
894a93e has the same selection and the same gap. Each raster below is
2x2 pixels whose pixel (1, 1) holds a tie of distinct values: a-vs-c
(a=4, b=1, c=2: pa = pc = 1 < pb = 2) and b-vs-c (a=1, b=4, c=2:
pb = pc = 1 < pa = 2), gray and rgb.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest  # noqa: F401

from test_png_filter_1 import _list, _run_checks, _unf_checks, needs_solver, pngunf_verified  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pngref  # noqa: E402


def _tie_rasters() -> list[tuple[bytes, int, int, int]]:
    out = []
    for (a, b, cc) in ((4, 1, 2), (1, 4, 2), (104, 101, 102), (101, 104, 102)):
        out.append((bytes([cc, b, a, 7]), 2, 2, 1))
        out.append((bytes([cc, cc + 10, cc + 20, b, b + 10, b + 20, a, a + 10, a + 20, 7, 8, 9]), 6, 2, 3))
    return out


def _kinds(a: int, b: int, cc: int) -> set[str]:
    p = a + b - cc
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - cc)
    k = set()
    if pa == pc < pb and a != cc:
        k.add("a-vs-c")
    if pb == pc < pa and b != cc:
        k.add("b-vs-c")
    return k


def test_paeth_tie_rasters_hold_both_ties():
    """The rasters hold each tie kind of distinct values at pixel (1, 1), in
    every channel, and pngref round-trips them."""
    seen = set()
    for buf, s, h, c in _tie_rasters():
        for ch in range(c):
            a, b, cc = buf[s + ch], buf[c + ch], buf[ch]
            seen |= _kinds(a, b, cc)
        assert pngref.unfilter(pngref.filter_raster(buf, s, h, c, 4), s, h, c) == buf
    assert seen == {"a-vs-c", "b-vs-c"}, seen


@needs_solver
def test_paeth_tie_unfilter_breaks_ties_as_png(pngunf_verified):
    """pngunf.unfilter of each tie raster, filtered with type 4 on every row,
    is the raster (PNG section 9: a, then b, then c)."""
    cases = []
    for n, (buf, s, h, c) in enumerate(_tie_rasters()):
        f = pngref.filter_raster(buf, s, h, c, 4)
        cases.append((f"paeth tie raster {n}", f, s, h, c, f"(= (bytes-to-list r) {_list(buf)})"))
    d = _run_checks(pngunf_verified, _unf_checks(cases))
    rs = d["results"]
    assert len(rs) == len(cases), len(rs)
    bad = [r for r in rs if r["status"] != "PBTPassed"]
    assert not bad, bad
