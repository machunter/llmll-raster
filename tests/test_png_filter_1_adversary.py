"""PNG-FILTER-1 step 1, adversary tests. Each test names the finding or the
surviving mutant it kills (report.md, adversary of step 1 attempt 1).

* A1 (MEDIUM): check_contracts' coverage of the generator and avg-k posts,
  its pre check and its unfilter identity check were untested. Mutants
  R1 (no pre check), R2 (h = 1 only), R3 (first row only), R4 (no avg-k
  point), R5 (no c = 3 shape), R7 (no identity check), R11 (paeth-at not
  checked) all passed tests/test_png_filter_1.py.
* A2 (MEDIUM): R6 (pngref.unfilter without its type-above-4 arm), B1
  (build.sh without `pngref.py contracts`), H1 (y4m briefs without the y4m
  rule) and F6 (`pngff.refcheck` always 0) passed the suite.
* A3 (LOW): pngff.idat's backup checks (F1-F5, F8, F9), unreachable with
  ffmpeg's own files.
* A4 (LOW): the ffmpeg cases never reach row 0 of types 2-4 and few Paeth
  ties; an outside decoder of the reference's own filtered streams pins
  every filter type on every row.
"""

from __future__ import annotations

import random
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from test_image_lib_2 import _repo_copy, holes, needs_ffmpeg, needs_solver  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS = REPO_ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import pngff  # noqa: E402
import pngref  # noqa: E402

K = "(- (- i (/ i (+ s 1))) 1)"  # the raw index k of byte i, as the posts spell it


def _section(text: str, fn: str) -> tuple[int, int]:
    start = text.index(f"\n### {fn}\n")
    nxt = [j for j in (text.find("\n### ", start + 1), text.find("\n## ", start + 1)) if j != -1]
    return start, min(nxt) if nxt else len(text)


def _mutated(tmp_path: Path, fn: str, old: str, new: str, last: bool = False) -> Path:
    text = (REPO_ROOT / "CONTRACTS.md").read_text()
    a, b = _section(text, fn)
    entry = text[a:b]
    assert old in entry, (fn, old)
    if last:
        i = entry.rindex(old)
        bad = entry[:i] + new + entry[i + len(old):]
    else:
        bad = entry.replace(old, new, 1)
    copy = tmp_path / "CONTRACTS.md"
    copy.write_text(text[:a] + bad + text[b:])
    return copy


# A1: a wrong generator or avg-k post is caught, naming its function. Each
# case is chosen so that one coverage mutant of check_contracts lets it pass.
GENERATOR_MUTANTS = [
    # row >= 1 only (kills R2 h = 1 only, R3 first row only): Up reads k - c
    pytest.param("up-at", f"(- {K} s)", f"(- {K} c)", False, id="up-at-row1-reads-left"),
    # c = 3 only (kills R5 no c = 3 shape): Sub reads k - 1
    pytest.param("sub-at", f"(- {K} c)", f"(- {K} 1)", False, id="sub-at-bpp-1"),
    # row >= 1 interior only (R2, R3): Average rounds up
    pytest.param("avg-at", f"(/ (+ (bytes-get buf (- {K} c)) (bytes-get buf (- {K} s))) 2)",
                 f"(/ (+ (+ (bytes-get buf (- {K} c)) (bytes-get buf (- {K} s))) 1) 2)", False,
                 id="avg-at-rounds-up"),
    # paeth-at's c branch (kills R11 paeth-at unchecked, R2, R3): predicts b
    pytest.param("paeth-at", f"(bytes-get buf (- (- {K} s) c))) 256) 256)",
                 f"(bytes-get buf (- {K} s))) 256) 256)", True, id="paeth-at-c-branch-is-b"),
    pytest.param("none-at", "(= result 0))", "(= result 1))", False, id="none-at-type-byte"),
    # kills R4 (no avg-k point): b read as a
    pytest.param("avg-k", "(bytes-get buf (- k s))", "(bytes-get buf (- k c))", False, id="avg-k-b-is-a"),
]


@pytest.mark.parametrize("fn,old,new,last", GENERATOR_MUTANTS)
def test_a1_wrong_generator_post_is_caught(tmp_path, fn, old, new, last):
    errors = pngref.check_contracts(_mutated(tmp_path, fn, old, new, last))
    assert errors, f"a wrong {fn} post passed check_contracts"
    assert all(e.startswith(f"{fn}:") for e in errors), errors[:3]


def test_a1_a_false_pre_is_caught(tmp_path):
    """Kills R1 (exact without its pre check): a pre false on every test
    raster (it would make every post hold vacuously) is reported."""
    errors = pngref.check_contracts(_mutated(tmp_path, "sub-at", "(>= s 1)", "(>= s 1000)"))
    assert errors and all(e.startswith("sub-at: the pre fails") for e in errors), errors[:3]


def test_a1_the_identity_check_reports_a_wrong_unfilter(monkeypatch):
    """Kills R7 (no unfilter-of-filter identity check): a reference unfilter
    that rounds Average up is reported for type 3."""
    def bad(f, s, h, c):
        raw = bytearray()
        for y in range(h):
            ft = f[y * (s + 1)]
            for k in range(s):
                a = raw[y * s + k - c] if k >= c else 0
                b = raw[(y - 1) * s + k] if y >= 1 else 0
                cc = raw[(y - 1) * s + k - c] if y >= 1 and k >= c else 0
                p = (a + b + 1) // 2 if ft == 3 else pngref._pred(ft, a, b, cc)
                raw.append((f[y * (s + 1) + 1 + k] + p) % 256)
        return bytes(raw)
    monkeypatch.setattr(pngref, "unfilter", bad)
    errors = pngref.check_contracts()
    assert "reference: unfilter of filter type 3 is not the identity" in errors
    assert all(e.startswith("reference: unfilter of filter type 3") for e in errors), errors[:3]


# A2
def test_a2_reference_unfilter_gives_no_bytes_above_type_4():
    """Kills R6: CONTRACTS.md (unfilter) says no bytes when a type byte is
    above 4; the reference is the oracle of pngunf."""
    assert pngref.unfilter(bytes([5, 1, 2]), 2, 1, 1) == b""
    assert pngref.unfilter(bytes([0, 1, 2, 255, 3, 4]), 2, 2, 1) == b""
    assert pngref.unfilter(bytes([0, 1, 2, 4, 3, 4]), 2, 2, 1) != b""


@needs_solver
def test_a2_build_sh_stops_on_the_reference_check(tmp_path):
    """Kills B1 (build.sh without `pngref.py contracts`): avg-v's post
    weakened to its range in CONTRACTS.md and in the skeleton alike passes
    contracts.py and holes.py; build.sh --stage 2 must stop at pngref,
    before any verify."""
    lib = _repo_copy(tmp_path / "image")
    old = "(and (= result (/ (+ a b) 2)) (and (>= result 0) (<= result 255)))"
    new = "(and (>= result 0) (<= result 255))"
    for p in (lib / "CONTRACTS.md", lib / "holed" / "pngf.llmll"):
        t = p.read_text()
        assert t.count(old) == 1, p
        p.write_text(t.replace(old, new))
    run = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "2"], cwd=lib,
                         capture_output=True, text=True, timeout=300)
    out = run.stdout + run.stderr
    assert run.returncode != 0, out
    assert "pngref: avg-v:" in out, out
    assert "verify: px" not in out, out


def test_a2_y4m_briefs_keep_the_read_and_slice_rule():
    """Kills H1 (module_rule without its y4m arm): every Y4M brief keeps the
    y4m rule and not the PNG one; another module gets no module rule."""
    import json
    for m, fn in (("y4m-hdr", "is-digit"), ("y4m", "frame")):
        co = json.dumps({"pointer": holes.hole_pointer(REPO_ROOT, m, fn), "token": "t"})
        brief = holes.render_brief(REPO_ROOT, m, fn, f"work/swarm/{m}/{fn}-r1", "t01", co)
        assert "No y4m-hdr function and no y4m decode function" in brief, (m, fn)
        assert "they read and\n  slice only." in brief or "slice only." in brief, (m, fn)
        assert "The PNG modules take s" not in brief, (m, fn)
    assert holes.module_rule("y4m-hdr") == holes.module_rule("y4m") == holes.Y4M_RULE
    assert holes.module_rule("toy") == ""


@needs_ffmpeg
def test_a2_refcheck_exits_1_when_a_case_differs(tmp_path, monkeypatch):
    """Kills F6 (refcheck always 0): a reference whose unfilter drops the
    Paeth predictor differs on the paeth cases, and refcheck says so."""
    assert pngff.refcheck(tmp_path / "ok") == 0
    real = pngref._pred
    monkeypatch.setattr(pngref, "_pred", lambda ft, a, b, c: 0 if ft == 4 else real(ft, a, b, c))
    assert pngff.refcheck(tmp_path / "bad") == 1


# A3 (LOW): idat's backup checks, on a PNG written here (no ffmpeg needed).
def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def _png(w: int, h: int, c: int, filtered: bytes, depth=8, colour=None, comp=0, filt=0, inter=0) -> bytes:
    colour = (0 if c == 1 else 2) if colour is None else colour
    ihdr = struct.pack(">IIBBBBB", w, h, depth, colour, comp, filt, inter)
    return pngff.SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(filtered)) + _chunk(b"IEND", b"")


def test_a3_idat_refuses_each_unsupported_field():
    """Kills F1 (colour), F2 (compression), F3 (filter method), F4 (inflated
    length), F8 (truncated chunk), F9 (signature)."""
    good = _png(2, 2, 1, bytes([0, 1, 2, 0, 3, 4]))
    assert pngff.idat(good) == (2, 2, 1, bytes([0, 1, 2, 0, 3, 4]))
    for kw, field in (({"colour": 3}, "colour type"), ({"colour": 6}, "colour type"),
                      ({"comp": 1}, "compression"), ({"filt": 1}, "filter method"),
                      ({"inter": 1}, "interlace"), ({"depth": 16}, "bit depth")):
        with pytest.raises(ValueError, match=field):
            pngff.idat(_png(2, 2, 1, bytes([0, 1, 2, 0, 3, 4]), **kw))
    with pytest.raises(ValueError, match="IDAT"):
        pngff.idat(_png(2, 2, 1, bytes([0, 1, 2, 0, 3])))
    with pytest.raises(ValueError, match="truncated"):
        pngff.idat(good[:45])  # inside the IDAT body
    with pytest.raises(ValueError, match="signature"):
        pngff.idat(b"\x00" + good[1:])


@needs_ffmpeg
def test_a3_make_refuses_other_dimensions(tmp_path, monkeypatch):
    """Kills F5 (make without its IHDR size check)."""
    real = pngff.idat
    monkeypatch.setattr(pngff, "idat", lambda png: (lambda r: (r[0] + 1,) + r[1:])(real(png)))
    with pytest.raises(ValueError, match="IHDR gives"):
        pngff.make(tmp_path)


# A4 (LOW): an outside decoder of the reference's own filtered streams.
def _rasters():
    rnd = random.Random(23)
    for w in (1, 2, 5):
        for h in (1, 3):
            for c in (1, 3):
                for alpha in ([0, 1, 2, 254, 255], [0, 1, 2, 3, 4], [1, 2, 4], list(range(256))):
                    yield w, h, c, bytes(rnd.choice(alpha) for _ in range(w * c * h))


@needs_ffmpeg
def test_a4_reference_filter_decodes_with_ffmpeg(tmp_path):
    """Every filter type on every row (row 0 too, which ffmpeg's own files
    write as Sub), on rasters dense in Paeth ties and wrap-around: ffmpeg
    decodes pngref.filter_raster's stream to the raster. P3 ties each
    generator post to filter_raster, so this pins the posts to section 9
    through a decoder that is not the reference. The alphabets 0-4 and
    {1, 2, 4} hold Paeth ties with distinct values (a + 2b = 3c, as
    (4, 1, 2)): fails on the a-vs-c and b-vs-c tie variants, which P7
    passes."""
    n = 0
    for w, h, c, buf in _rasters():
        s = w * c
        for ft in range(5):
            png = tmp_path / f"r{n}.png"
            png.write_bytes(_png(w, h, c, pngref.filter_raster(buf, s, h, c, ft)))
            got = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-f", "rawvideo", "-pix_fmt",
                                  "gray" if c == 1 else "rgb24", "-"], capture_output=True, check=True).stdout
            assert got == buf, (w, h, c, ft, list(buf))
            n += 1
    assert n == 240
