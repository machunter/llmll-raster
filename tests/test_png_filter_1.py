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


# ---------------------------------------------------------------------------
# Step 2: pngf, the four filter kernels, filled hole by hole by the swarm
# (holed/pngf.llmll, fills/pngf.sexp; pngf.llmll is generated).
#
# * N1: contracts.py pngf matches, and classify gives the four kernels
#   covered.
# * N2: `holes.py refill pngf` replays holed/ and fills/ into pngf.llmll byte
#   for byte; with one body changed in a copy it exits 1 naming pngf.
# * N3: `holes.py audit pngf` passes, HOLES.md has a row per node, and the
#   audit fails on a copy with one node's swarm records removed.
# * N4: the kernels equal a table written from tools/pngref.py, by `llmll
#   test` (paeth-v on {0,1,2,127,128,254,255}^3; avg-v, filt-v and recon-v on
#   its square). N5: the same table with one entry off by one fails that
#   check only.
# * N6 (x4): each kernel has a refuted mutant, and no verified mutant that
#   EQUIVALENT.md does not list.
# * N7: `build.sh --stage png` verifies and classifies every L7 module with a
#   root file, and `build.sh --refill --stage png` on a copy with one pngf
#   body changed stops at `refill pngf`, before any verify.

from test_image_lib_2 import _edit_log, _log, _mutants_of  # noqa: E402

import mutants  # noqa: E402

PNGF = FUNCTIONS["pngf"]
GRID = (0, 1, 2, 127, 128, 254, 255)


def _png_hole_copy(d: Path) -> Path:
    """CONTRACTS.md, holed/, fills/ and the root pngf.llmll in D."""
    d.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "CONTRACTS.md", d / "CONTRACTS.md")
    for sub in ("holed", "fills"):
        shutil.copytree(REPO_ROOT / sub, d / sub)
    shutil.copy(REPO_ROOT / "pngf.llmll", d / "pngf.llmll")
    return d


def _change_recon_body(path: Path) -> None:
    """Change the first integer literal of recon-v's body (after its post) in
    PATH, a generated pngf.llmll, by one."""
    text = path.read_text()
    start = text.index("(def recon-v")
    body = text.index("\n", text.index("(post", start))
    m = re.compile(r"(?<![\w-])\d+").search(text, body)
    assert m, "recon-v's body has no integer literal"
    path.write_text(text[:m.start()] + str(int(m.group()) + 1) + text[m.end():])


def _pngf_classes(tmp: Path) -> dict[str, str]:
    p = _tool("classify.py", "--work", str(tmp / "classify"), "--json", "pngf")
    assert p.returncode == 0, p.stdout + p.stderr
    return {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}


@needs_solver
def test_n1_pngf_classes(tmp_path):
    """N1. contracts.py pngf matches the root module, and classify gives the
    four kernels covered."""
    c = _tool("contracts.py", "pngf")
    assert c.returncode == 0, c.stdout + c.stderr
    got = _pngf_classes(tmp_path)
    assert got == {f"pngf.{f}": "covered" for f in PNGF}, got


@needs_solver
def test_n2_pngf_replays(tmp_path):
    """N2. `holes.py refill pngf` gives pngf.llmll byte for byte; with one
    body changed in a copy it exits 1 naming pngf."""
    ok = _tool("holes.py", "refill", "pngf", "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "refill: pngf: pngf.llmll equals the replay" in ok.stdout
    d = _png_hole_copy(tmp_path / "lib")
    _change_recon_body(d / "pngf.llmll")
    bad = _tool("holes.py", "--dir", str(d), "refill", "pngf", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "refill pngf" in bad.stderr


def test_n3_pngf_hole_log_and_briefs(tmp_path):
    """N3. `holes.py audit pngf` passes on the repository, HOLES.md has a row
    per node, and the audit fails on a copy with paeth-v's swarm records
    removed (b)."""
    ok = _tool("holes.py", "audit", "pngf")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    nodes = [e["fn"] for e in holes._entries(REPO_ROOT, "pngf")]
    assert sorted(nodes) == sorted(PNGF), nodes
    rows = [ln.split(" | ")[1] for ln in (REPO_ROOT / "fills" / "HOLES.md").read_text().splitlines()
            if ln.startswith("| pngf |")]
    assert sorted(rows) == sorted(nodes)
    d = _png_hole_copy(tmp_path / "lib")
    _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r.get("module") == "pngf"
                                                       and r["fn"] == "paeth-v")])
    p = _tool("holes.py", "--dir", str(d), "audit", "pngf")
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) paeth-v"), p.stdout + p.stderr


def _kernel_table() -> dict[str, list[str]]:
    """Per kernel, the (= (pngf.<k> ...) <ref>) clauses from tools/pngref.py."""
    t = {k: [] for k in PNGF}
    for a in GRID:
        for b in GRID:
            for c in GRID:
                t["paeth-v"].append(f"(= (pngf.paeth-v {a} {b} {c}) {pngref.paeth(a, b, c)})")
            t["avg-v"].append(f"(= (pngf.avg-v {a} {b}) {pngref._pred(3, a, b, 0)})")
            t["filt-v"].append(f"(= (pngf.filt-v {a} {b}) {(a - b) % 256})")
            t["recon-v"].append(f"(= (pngf.recon-v {a} {b}) {(a + b) % 256})")
    return t


def _conj(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"(and {xs[0]}\n      {_conj(xs[1:])})"


def _kernel_check_text(table: dict[str, list[str]]) -> str:
    out = [";; PNG-FILTER-1 N4: the pngf kernels on a grid, from tools/pngref.py.",
           "(module pngfcheck", "  (import pngf)"]
    for k, xs in table.items():
        out.append(f'  (check "{k}: {len(xs)} values of the reference" :subject {k}')
        out.append(f"    (for-all [x: int]\n      {_conj(xs)}))")
    out[-1] += ")"
    return "\n".join(out) + "\n"


@pytest.fixture(scope="module")
def pngf_verified(tmp_path_factory):
    """pngf verified once in a scratch directory."""
    d = tmp_path_factory.mktemp("pngf") / "v"
    d.mkdir()
    shutil.copy(REPO_ROOT / "pngf.llmll", d / "pngf.llmll")
    v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "pngf.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    assert v.returncode == 0, v.stdout + v.stderr
    return d


def _kernel_check(d: Path, text: str) -> dict:
    (d / "pngfcheck.llmll").write_text(text)
    p = subprocess.run([*holes.llmll_cmd(), "--json", "test", "pngfcheck.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    return json.loads(p.stdout)


@needs_solver
def test_n4_kernels_equal_the_reference(pngf_verified):
    """N4. The four kernel checks of the reference table, all PBTPassed,
    none failed or skipped."""
    table = _kernel_table()
    assert len(table["paeth-v"]) == 343 and all(len(table[k]) == 49 for k in PNGF[1:])
    d = _kernel_check(pngf_verified, _kernel_check_text(table))
    rs = d["results"]
    assert len(rs) == 4, rs
    assert all(r["status"] == "PBTPassed" for r in rs), rs
    assert not d.get("failed") and not d.get("skipped"), d
    for k in PNGF:
        assert sum(r["description"].startswith(k + ":") for r in rs) == 1, (k, rs)


@needs_solver
def test_n5_a_wrong_table_entry_fails(pngf_verified):
    """N5. The same table with paeth-v's (255, 0, 128) entry off by one: that
    check is PBTFailed, the other three pass."""
    table = _kernel_table()
    old = f"(= (pngf.paeth-v 255 0 128) {pngref.paeth(255, 0, 128)})"
    k = table["paeth-v"].index(old)
    table["paeth-v"][k] = f"(= (pngf.paeth-v 255 0 128) {pngref.paeth(255, 0, 128) + 1})"
    rs = _kernel_check(pngf_verified, _kernel_check_text(table))["results"]
    st = {r["description"].split(":")[0]: r["status"] for r in rs}
    assert st["paeth-v"] == "PBTFailed", rs
    assert all(v == "PBTPassed" for k, v in st.items() if k != "paeth-v") and len(st) == 4, rs


@pytest.fixture(scope="module")
def pngf_mutants(tmp_path_factory):
    """One mutants.py run: the default selection of the four pngf kernels, in
    a copy; the parsed mutants.jsonl."""
    t = tmp_path_factory.mktemp("pngf-mutants")
    lib = _repo_copy(t / "lib")
    p = subprocess.run(["python3", "-I", str(lib / "tools" / "mutants.py"), "--dir", str(lib),
                        "--work", str(t / "w"), "--only", *[f"pngf.{f}" for f in PNGF], "pngf"],
                       capture_output=True, text=True, timeout=12 * TIMEOUT_S)
    assert p.returncode in (0, 1), p.stdout + p.stderr
    recs = _log(t / "w" / "mutants.jsonl")
    equiv = set(mutants.equivalents(REPO_ROOT / "EQUIVALENT.md"))
    return recs, equiv


@needs_solver
@pytest.mark.parametrize("fn", PNGF)
def test_n6_each_pngf_kernel_has_a_refuted_mutant(fn, pngf_mutants):
    """N6. Each pngf kernel has a refuted mutant, and no verified mutant that
    EQUIVALENT.md does not list."""
    recs, equiv = pngf_mutants
    _mutants_of(recs, equiv, f"pngf.{fn}")


@needs_solver
def test_n7_build_sh_stage_png(tmp_path):
    """N7. `build.sh --stage png` on a copy verifies every L7 module of
    build.sh, and every PNG module with a root file is in L7, and prints a
    covered class line for each of its kernels; `build.sh --refill --stage
    png` on a copy with one pngf.llmll body changed exits non-zero, names
    `refill pngf` on stderr and prints no verify line."""
    lib = _repo_copy(tmp_path / "image")
    l7 = re.search(r'^L7="([^"]*)"$', (lib / "build.sh").read_text(), re.M)
    assert l7, "build.sh has no L7 line"
    rooted = [m for m in MODULES if (REPO_ROOT / f"{m}.llmll").exists()]
    assert rooted and set(rooted) <= set(l7.group(1).split()), (rooted, l7.group(1))
    ok = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "png"],
                        capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "verify: px" not in ok.stdout
    for m in rooted:
        assert f"verify: {m}" in ok.stdout, (m, ok.stdout)
    for f in PNGF:
        assert f"pngf.{f} covered" in ok.stdout, (f, ok.stdout)
    _change_recon_body(lib / "pngf.llmll")
    bad = subprocess.run(["sh", str(lib / "build.sh"), "--refill", "--stage", "png"],
                         capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    out = bad.stdout + bad.stderr
    assert bad.returncode != 0, out
    assert "refill pngf" in bad.stderr, out
    assert "verify:" not in bad.stdout, out


# ---------------------------------------------------------------------------
# Step 3: pngunf, the reconstruction, filled hole by hole by the swarm
# (holed/pngunf.llmll, fills/pngunf.sexp; pngunf.llmll is generated).
#
# * U1: contracts.py pngunf matches, and classify gives unfilter
#   shape-verified (F1), each split function covered or shape-verified.
# * U2: `holes.py refill pngf pngunf` replays pngunf.llmll byte for byte; with
#   one body changed in a copy it exits 1 naming pngunf.
# * U3: `holes.py audit pngunf` passes, HOLES.md has a row per node, and the
#   audit fails on a copy with unfilter's swarm records removed.
# * U4: unfilter equals tools/pngref.py on P3's 33 rasters, filtered with a
#   type per row (t_y = (y + seed) mod 5, seeds 0-4): 165 checks of `llmll
#   test`. U5: a type byte 5 (row 0, and the last row) gives no bytes.
# * U6 (x18): unfilter of each ffmpeg PNG's IDAT data equals ffmpeg's raw
#   decode. U7: `pngff.py run --expect-wrong` makes that case differ.
# * U8: the ratchet exempts pngunf (F1), splits included.
# * U9: `build.sh --stage png` prints the pngunf class line and runs pngff.

import ratchet  # noqa: E402

UNF_IMPORTS = ("pngf",)


def _unf_hole_copy(d: Path) -> Path:
    """CONTRACTS.md, holed/, fills/ and the root pngf.llmll and pngunf.llmll in D."""
    _png_hole_copy(d)
    shutil.copy(REPO_ROOT / "pngunf.llmll", d / "pngunf.llmll")
    return d


def _change_a_body(path: Path) -> None:
    """Change the first integer literal of a body (after a post line) of PATH,
    a generated pngunf.llmll, by one."""
    lines = path.read_text().split("\n")
    seen_post = False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("(post"):
            seen_post = True
            continue
        if seen_post and not ln.lstrip().startswith(("(pre", ";;", "(def")):
            m = re.compile(r"(?<![\w-])\d+").search(ln)
            if m:
                lines[i] = ln[:m.start()] + str(int(m.group()) + 1) + ln[m.end():]
                path.write_text("\n".join(lines))
                return
    raise AssertionError("pngunf.llmll has no integer literal in a body")


def _unf_classes(tmp: Path) -> dict[str, str]:
    p = _tool("classify.py", "--work", str(tmp / "classify"), "--json", "pngunf")
    assert p.returncode == 0, p.stdout + p.stderr
    return {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}


@needs_solver
def test_u1_pngunf_classes(tmp_path):
    """U1. contracts.py pngunf matches the root module, and classify gives
    unfilter shape-verified, each split function covered or shape-verified."""
    c = _tool("contracts.py", "pngunf")
    assert c.returncode == 0, c.stdout + c.stderr
    got = _unf_classes(tmp_path)
    splits = holes.splits(REPO_ROOT, "pngunf")
    assert set(got) == {"pngunf.unfilter"} | {f"pngunf.{f}" for f in splits}, got
    assert got["pngunf.unfilter"] == "shape-verified", got
    for f in splits:
        assert got[f"pngunf.{f}"] in ("covered", "shape-verified"), (f, got)


@needs_solver
def test_u2_pngunf_replays(tmp_path):
    """U2. `holes.py refill pngf pngunf` gives pngunf.llmll byte for byte;
    with one body changed in a copy it exits 1 naming pngunf."""
    ok = _tool("holes.py", "refill", *UNF_IMPORTS, "pngunf", "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "refill: pngunf: pngunf.llmll equals the replay" in ok.stdout
    d = _unf_hole_copy(tmp_path / "lib")
    _change_a_body(d / "pngunf.llmll")
    bad = _tool("holes.py", "--dir", str(d), "refill", *UNF_IMPORTS, "pngunf", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "refill pngunf" in bad.stderr


def test_u3_pngunf_hole_log_and_briefs(tmp_path):
    """U3. `holes.py audit pngunf` passes on the repository, HOLES.md has a
    row per node, and the audit fails on a copy with unfilter's swarm records
    removed (b)."""
    ok = _tool("holes.py", "audit", "pngunf")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    nodes = [e["fn"] for e in holes._entries(REPO_ROOT, "pngunf")]
    assert "unfilter" in nodes and set(nodes) == {"unfilter"} | set(holes.splits(REPO_ROOT, "pngunf")), nodes
    rows = [ln.split(" | ")[1] for ln in (REPO_ROOT / "fills" / "HOLES.md").read_text().splitlines()
            if ln.startswith("| pngunf |")]
    assert sorted(rows) == sorted(nodes)
    d = _unf_hole_copy(tmp_path / "lib")
    _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r.get("module") == "pngunf"
                                                       and r["fn"] == "unfilter")])
    p = _tool("holes.py", "--dir", str(d), "audit", "pngunf")
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) unfilter"), p.stdout + p.stderr


@pytest.fixture(scope="module")
def pngunf_verified(tmp_path_factory):
    """pngf and pngunf verified once in a scratch directory."""
    d = tmp_path_factory.mktemp("pngunf") / "v"
    d.mkdir()
    for m in ("pngf", "pngunf"):
        shutil.copy(REPO_ROOT / f"{m}.llmll", d / f"{m}.llmll")
        v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", f"{m}.llmll"], cwd=d,
                           capture_output=True, text=True, timeout=TIMEOUT_S)
        assert v.returncode == 0, v.stdout + v.stderr
    return d


def _typed_stream(buf: bytes, s: int, h: int, c: int, seed: int) -> bytes:
    """Row y of pngref.filter_raster(buf, s, h, c, (y + seed) mod 5): exact,
    because a filtered row depends on raw rows y and y - 1 only."""
    return b"".join(pngref.filter_raster(buf, s, h, c, (y + seed) % 5)[y * (s + 1):(y + 1) * (s + 1)]
                    for y in range(h))


def _unf_checks(cases: list[tuple[str, bytes, int, int, int, str]]) -> str:
    """Module unfcheck: per case (name, f, s, h, c, want), a check that the
    clause `want` (over `r`, unfilter's result) holds."""
    out = [";; PNG-FILTER-1 U4/U5: pngunf.unfilter against tools/pngref.py.", "(module unfcheck",
           "  (import pngunf)"]
    for name, f, s, h, c, want in cases:
        out.append(f'  (check "{name}" (for-all [x: int] (match (bytes-from-list {_list(f)}) '
                   f"((Success f) (let [(r (pngunf.unfilter f {s} {h} {c}))] {want})) ((Error e) false))))")
    out[-1] += ")"
    return "\n".join(out) + "\n"


def _list(xs) -> str:
    return "[" + " ".join(str(x) for x in xs) + "]"


def _run_checks(d: Path, text: str) -> dict:
    (d / "unfcheck.llmll").write_text(text)
    p = subprocess.run([*holes.llmll_cmd(), "--json", "test", "unfcheck.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    try:
        return json.loads(p.stdout)
    except ValueError:
        raise AssertionError(p.stdout[-2000:] + p.stderr[-2000:])


@needs_solver
def test_u4_unfilter_equals_the_reference(pngunf_verified):
    """U4. For seeds 0-4 and each of P3's 33 rasters, the stream with row
    type (y + seed) mod 5 unfilters to the raster: 165 checks, every one
    PBTPassed, every type 0-4 in every row position 0-2."""
    cases, seen = [], set()
    for seed in range(5):
        for n, (buf, s, h, c) in enumerate(pngref.rasters()):
            f = _typed_stream(buf, s, h, c, seed)
            assert pngref.unfilter(f, s, h, c) == buf
            seen |= {(y, f[y * (s + 1)]) for y in range(h)}
            cases.append((f"u4 seed {seed} raster {n}", f, s, h, c,
                          f"(= (bytes-to-list r) {_list(buf)})"))
    assert len(cases) == 165 and seen == {(y, t) for y in range(3) for t in range(5)}, seen
    d = _run_checks(pngunf_verified, _unf_checks(cases))
    rs = d["results"]
    assert len(rs) == 165, len(rs)
    bad = [r for r in rs if r["status"] != "PBTPassed"]
    assert not bad, bad[:5]
    assert not d.get("failed") and not d.get("skipped"), d


@needs_solver
def test_u5_a_type_byte_above_4_gives_no_bytes(pngunf_verified):
    """U5. The U4 streams of seed 0 with row 0's type byte set to 5, and
    (h >= 2) the last row's: unfilter gives no bytes, as pngref.unfilter."""
    cases = []
    for n, (buf, s, h, c) in enumerate(pngref.rasters()):
        for y in sorted({0, h - 1}):
            f = bytearray(_typed_stream(buf, s, h, c, 0))
            f[y * (s + 1)] = 5
            assert pngref.unfilter(bytes(f), s, h, c) == b""
            cases.append((f"u5 raster {n} row {y}", bytes(f), s, h, c, "(= (bytes-length r) 0)"))
    d = _run_checks(pngunf_verified, _unf_checks(cases))
    rs = d["results"]
    assert len(rs) == len(cases) >= 33, len(rs)
    bad = [r for r in rs if r["status"] != "PBTPassed"]
    assert not bad, bad[:5]


@pytest.fixture(scope="module")
def unf_ffmpeg(pngunf_verified, ffmpeg_cases):
    """The status of each ffmpeg case's pngunf check (pngff.checks), by one
    `llmll --json test` run."""
    _, rows = ffmpeg_cases
    rs = [rows[pngff.case_id(*k)] for k in pngff.CASES]
    return dict(zip((r["id"] for r in rs), pngff._test(pngunf_verified, rs, timeout=3 * TIMEOUT_S)))


@needs_solver
@needs_ffmpeg
@pytest.mark.parametrize("case", [pngff.case_id(*k) for k in pngff.CASES])
def test_u6_unfilter_equals_ffmpeg(unf_ffmpeg, case):
    """U6. pngunf.unfilter of the inflated IDAT data equals ffmpeg's raw decode."""
    assert unf_ffmpeg[case] == "PBTPassed", (case, unf_ffmpeg[case])


@needs_solver
@needs_ffmpeg
def test_u7_a_wrong_expected_byte_fails(pngunf_verified, tmp_path):
    """U7. `pngff.py run --expect-wrong 13x7-rgb24-paeth`: that case differs,
    the other 17 are the same, exit 1."""
    p = _tool("pngff.py", "run", str(pngunf_verified), str(tmp_path / "ff"), "--expect-wrong", "13x7-rgb24-paeth")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "pngff: 13x7-rgb24-paeth DIFFERS" in p.stdout, p.stdout
    assert "pngff: 17 of 18 the same" in p.stdout, p.stdout


def test_u8_the_ratchet_exempts_pngunf():
    """U8. pngunf is an F1 module: unfilter and each of its split functions
    are exempt from the covered target, and a shape-verified class of each is
    no ratchet failure."""
    assert "pngunf" in ratchet.F1_MODULES
    names = ["pngunf.unfilter"] + [f"pngunf.{f}" for f in holes.splits(REPO_ROOT, "pngunf")]
    assert all(ratchet.exempt(n, REPO_ROOT) for n in names), names
    fails, _ = ratchet.check_classes({n: "shape-verified" for n in names}, {}, {"pngunf"}, REPO_ROOT)
    assert fails == [], fails


@needs_solver
@needs_ffmpeg
def test_u9_build_sh_checks_pngunf(tmp_path):
    """U9. `build.sh --stage png` on a copy prints the pngunf class line
    (`pngunf.unfilter shape-verified`, from the pngunf block only) and runs
    pngff on pngunf (`pngff: 18 of 18 the same`)."""
    lib = _repo_copy(tmp_path / "image")
    ok = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "png"],
                        capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "verify: pngunf" in ok.stdout, ok.stdout
    assert "pngunf.unfilter shape-verified" in ok.stdout.splitlines(), ok.stdout
    assert "pngff: 18 of 18 the same" in ok.stdout, ok.stdout
