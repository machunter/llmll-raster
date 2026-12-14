"""PNG-FILTER-1: the PNG row filters, built through LLMLL's hole workflow.

Step 1 cells: the contracts of the seven PNG modules (pngf, at-pngf, at-avgk,
at-avg, pngunf, at-paeth, pngfilt), their holed skeletons, the reference that
the contracts are checked against, and that reference checked against
ffmpeg's PNG files. Every generator, `unfilter` and `filter` take `s`, the
bytes of one row (`w c`).

* P1: CONTRACTS.md and the seven skeletons agree (`contracts.py --holed`).
* P2: every skeleton body is one typed hole of the declared type
  (`holes.py check`).
* P3: every exact post holds on the Python reference (tools/pngref.py, the
  PNG specification, section 9) and fails on wrong values, `avg-k` at every
  valid `k`; the reference's unfilter inverts its filter.
* P4: P3 catches a wrong contract: the results of Paeth's first two cases
  swapped (`a` and `b` exchanged; not the tie order).
* P5 (x2): P3 catches a reference whose Paeth breaks the a-versus-c or the
  b-versus-c tie the wrong way. P5e: the a-versus-b tie order is not
  observable (by design: `pa = pb` with `a != b` forces `pc = 0`).
* P5w: P3 catches a post weakened to a range (the evaluator tries wrong
  values, not only the reference one).
* P6: a clause naming an unknown name (a `w` left in an `s`-form post) is
  reported as an error of its function, not a crash.
* P7 (x18): the reference's unfilter of the IDAT data of each ffmpeg PNG of
  tools/pngff.py CASES equals ffmpeg's raw decode.
* P8: each prediction mode's case holds its own row type, every row type is
  in 0-4, `mixed` gives at least two, the union is 0-4; `idat` refuses
  interlace and bit depth 16, naming the field. No exact row-type set is
  asserted (it depends on the ffmpeg version).
* P9: build.sh checks the seven skeletons (contracts and holes) before any
  verify.
* P10: a brief may not name the reference (`pngref` is FORBIDDEN), and the
  freshly rendered brief of every PNG skeleton hole holds the PNG rule, not
  the y4m one, and passes `audit_brief`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_image_lib_2 import _repo_copy, holes, needs_ffmpeg, needs_solver  # noqa: F401
from test_image_lib_2_adversary import toy_done  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS = REPO_ROOT / "tools"
MODULES = ["pngf", "at-pngf", "at-avgk", "at-avg", "pngunf", "at-paeth", "pngfilt"]
FUNCTIONS = {"pngf": ["paeth-v", "avg-v", "filt-v", "recon-v"], "at-pngf": ["none-at", "sub-at", "up-at"],
             "at-avgk": ["avg-k"], "at-avg": ["avg-at"], "pngunf": ["unfilter"], "at-paeth": ["paeth-at"],
             "pngfilt": ["filter"]}
TIMEOUT_S = 300

sys.path.insert(0, str(TOOLS))
import pngff  # noqa: E402
import pngref  # noqa: E402


def _tool(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def test_p1_contracts_match_the_skeletons():
    p = _tool("contracts.py", "--holed", *MODULES)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "12 functions in 7 modules match" in p.stdout


def test_p2_every_body_is_one_typed_hole():
    p = _tool("holes.py", "check", *MODULES)
    assert p.returncode == 0, p.stdout + p.stderr
    for mod, n in (("pngf", 4), ("at-pngf", 3), ("at-avgk", 1), ("at-avg", 1), ("pngunf", 1),
                   ("at-paeth", 1), ("pngfilt", 1)):
        assert f"holes: {mod}: {n} holes, one per function" in p.stdout


def test_p3_posts_agree_with_the_reference():
    assert pngref.check_contracts() == []


def test_p4_a_wrong_paeth_contract_is_caught(tmp_path):
    text = (REPO_ROOT / "CONTRACTS.md").read_text()
    sec = text.index("\n### paeth-v\n")
    end = text.index("\n### avg-v\n")
    entry = text[sec:end]
    # The results of the first two cases swapped: where `a` is the nearest,
    # the post asks for `b`, and the other way round. This is not the tie order.
    bad = entry.replace("(= result a))", "(= result TMP))", 1).replace("(= result b))", "(= result a))", 1)
    bad = bad.replace("(= result TMP))", "(= result b))", 1)
    assert bad != entry
    copy = tmp_path / "CONTRACTS.md"
    copy.write_text(text[:sec] + bad + text[end:])
    errors = pngref.check_contracts(copy)
    assert errors and all(e.startswith("paeth-v:") for e in errors), errors[:3]


def _paeth(first, second):
    """A Paeth predictor with the given first test (`a`) and second test (`b`
    over `c`); the true one is `pa <= pb and pa <= pc`, then `pb <= pc`."""
    def p(a: int, b: int, c: int) -> int:
        q = a + b - c
        pa, pb, pc = abs(q - a), abs(q - b), abs(q - c)
        if first(pa, pb, pc):
            return a
        return b if second(pb, pc) else c
    return p


@pytest.mark.parametrize("variant", [
    pytest.param(_paeth(lambda pa, pb, pc: pa <= pb and pa < pc, lambda pb, pc: pb <= pc), id="a-vs-c"),
    pytest.param(_paeth(lambda pa, pb, pc: pa <= pb and pa <= pc, lambda pb, pc: pb < pc), id="b-vs-c"),
])
def test_p5_a_reference_with_a_wrong_paeth_tie_is_caught(monkeypatch, variant):
    """P5. A reference whose Paeth breaks the a-versus-c (or b-versus-c) tie
    towards c disagrees with paeth-v's post, and only there."""
    monkeypatch.setattr(pngref, "paeth", variant)
    errors = pngref.check_contracts()
    assert errors and all(e.startswith("paeth-v:") for e in errors), errors[:3]


def test_p5e_the_a_vs_b_tie_order_is_not_observable(monkeypatch):
    """P5e (by design). `pa = pb` with `a != b` forces `pc = 0`, so breaking
    the a-versus-b tie towards b changes no byte: P3 passes."""
    monkeypatch.setattr(pngref, "paeth", _paeth(lambda pa, pb, pc: pa < pb and pa <= pc, lambda pb, pc: pb <= pc))
    assert pngref.check_contracts() == []


def test_p5w_a_weakened_post_is_caught(tmp_path):
    """P5w. avg-v's post weakened to its range holds on wrong values; the
    evaluator tries them and reports every pair."""
    text = (REPO_ROOT / "CONTRACTS.md").read_text()
    old = "- post: `(and (= result (/ (+ a b) 2)) (and (>= result 0) (<= result 255)))`"
    assert text.count(old) == 1
    copy = tmp_path / "CONTRACTS.md"
    copy.write_text(text.replace(old, "- post: `(and (>= result 0) (<= result 255))`"))
    errors = pngref.check_contracts(copy)
    assert errors, "a range-only post of avg-v passed"
    assert all(e.startswith("avg-v:") and "holds on the wrong value" in e for e in errors), errors[:3]


def test_p6_an_unknown_name_is_reported(tmp_path):
    """P6. sub-at's post with the row length written `(* w c)`, as the
    prototype had it: the s-form evaluator has no `w`, and reports it as an
    error of sub-at instead of raising."""
    text = (REPO_ROOT / "CONTRACTS.md").read_text()
    sec = text.index("\n### sub-at\n")
    end = text.index("\n### up-at\n")
    entry = text[sec:end]
    post = next(ln for ln in entry.splitlines() if ln.startswith("- post:"))
    bad = entry.replace(post, post.replace("(+ s 1)", "(+ (* w c) 1)"))
    assert bad != entry
    copy = tmp_path / "CONTRACTS.md"
    copy.write_text(text[:sec] + bad + text[end:])
    errors = pngref.check_contracts(copy)
    assert errors and all(e.startswith("sub-at:") and "unknown name w" in e for e in errors), errors[:3]


@pytest.fixture(scope="module")
def ffmpeg_cases(tmp_path_factory):
    """(OUT, the 18 cases of pngff.make), made once by ffmpeg."""
    out = tmp_path_factory.mktemp("pngff")
    return out, {r["id"]: r for r in pngff.make(out)}


@needs_ffmpeg
@pytest.mark.parametrize("case", [pngff.case_id(*k) for k in pngff.CASES])
def test_p7_reference_unfilter_equals_ffmpeg(ffmpeg_cases, case):
    """P7. pngref.unfilter of the inflated IDAT data equals ffmpeg's raw decode."""
    _, rows = ffmpeg_cases
    r = rows[case]
    assert len(r["raw"]) == r["s"] * r["h"]
    assert pngref.unfilter(r["filtered"], r["s"], r["h"], r["c"]) == r["raw"]


@needs_ffmpeg
def test_p8_row_types_and_ihdr(ffmpeg_cases):
    """P8. (1) each of none, sub, up, avg and paeth has a 13x7 case of each
    format holding the mode's own row type; (2) every row type is in 0-4;
    (3) each 13x7 mixed case gives at least two types; (4) the union is 0-4;
    (5) idat refuses interlace 1 and bit depth 16, naming the field."""
    out, rows = ffmpeg_cases
    assert len(rows) == 18
    for pred, own in pngff.OWN.items():
        for fmt in ("gray", "rgb24"):
            cid = pngff.case_id(13, 7, fmt, pred)
            assert cid in rows, f"no {pred} case"
            assert own in rows[cid]["types"], (cid, rows[cid]["types"])
    assert all(r["types"] <= {0, 1, 2, 3, 4} for r in rows.values())
    for fmt in ("gray", "rgb24"):
        assert len(rows[pngff.case_id(13, 7, fmt, "mixed")]["types"]) >= 2
    assert set().union(*(r["types"] for r in rows.values())) == {0, 1, 2, 3, 4}
    png = (out / "13x7-gray-none.png").read_bytes()
    assert pngff.idat(png)[:3] == (13, 7, 1)
    assert png[12:16] == b"IHDR"
    for offset, value, field in ((28, 1, "interlace"), (24, 16, "bit depth")):
        bad = bytearray(png)
        bad[offset] = value
        with pytest.raises(ValueError, match=field):
            pngff.idat(bytes(bad))


@needs_solver
def test_p9_build_sh_checks_the_png_skeletons_first(tmp_path):
    """P9. With the pre of each of the seven PNG skeletons changed,
    `build.sh --stage 2` stops before `verify: px` and names every function;
    with every PNG hole renamed, it stops at `holes.py check` and names
    every function."""
    lib = _repo_copy(tmp_path / "image")
    for m in MODULES:
        p = lib / "holed" / f"{m}.llmll"
        old, new = ("(<= a 255)", "(<= a 256)") if m == "pngf" else ("(>= s 1)", "(>= s 2)")
        p.write_text(p.read_text().replace(old, new, 1))
    run = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "2"],
                         capture_output=True, text=True, timeout=TIMEOUT_S)
    out = run.stdout + run.stderr
    assert run.returncode != 0, out
    for m in MODULES:
        assert f"{m}.{FUNCTIONS[m][0]}: pre differs" in out, (m, out)
    assert "verify: px" not in out

    shutil.rmtree(lib / "holed")
    shutil.copytree(REPO_ROOT / "holed", lib / "holed")
    for m in MODULES:
        p = lib / "holed" / f"{m}.llmll"
        p.write_text(re.sub(r"\?([a-z-]+)-body", r"?\1-hole", p.read_text()))
    run = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "2"],
                         capture_output=True, text=True, timeout=TIMEOUT_S)
    out = run.stdout + run.stderr
    assert run.returncode != 0, out
    for m in MODULES:
        for fn in FUNCTIONS[m]:
            assert f"holes: {m}.{fn}: the body is the hole ?{fn}-hole" in out, (m, fn, out)
    assert "verify: px" not in out


@needs_solver
def test_p10_a_brief_may_not_name_the_reference(toy_done, tmp_path):
    """P10. (i) A toy brief naming tools/pngref.py after the contract block
    fails audit (e2) naming pngref. (ii) The brief of each of the 12 PNG
    skeleton holes, rendered fresh with a checkout text that holds only its
    hole pointer, holds the PNG rule and not the y4m one, and passes
    audit_brief."""
    t, _ = toy_done
    text = (t / "fills/briefs/toy/ok3-r1.txt").read_text()
    assert holes.audit_brief(t, "toy", "ok3", text) is None
    bad = text.replace(holes.CONTRACT_END + "\n", holes.CONTRACT_END + "\nread tools/pngref.py first\n")
    msg = holes.audit_brief(t, "toy", "ok3", bad)
    assert msg is not None and msg.startswith("(e2)") and "pngref" in msg, msg

    rule = ("- Do not read the Python reference, the tests or other fills: the contract above is "
            "the specification. The PNG modules take s, the bytes of one row, not a width.")
    n = 0
    for m in MODULES:
        for fn in FUNCTIONS[m]:
            co = json.dumps({"pointer": holes.hole_pointer(REPO_ROOT, m, fn), "token": "t"})
            brief = holes.render_brief(REPO_ROOT, m, fn, f"work/swarm/{m}/{fn}-r1", "t01", co)
            assert rule in brief, (m, fn)
            assert "No y4m-hdr function" not in brief, (m, fn)
            assert holes.audit_brief(REPO_ROOT, m, fn, brief) is None, (m, fn, holes.audit_brief(REPO_ROOT, m, fn, brief))
            n += 1
    assert n == 12
