"""PNG-FILTER-2: the Paeth generator, filled through LLMLL's hole workflow.

at-paeth.paeth-at (filter type 4) stops at the default solver limits with
any body (its post's cost, PNG-FILTER-1 step 5), and verifies with raised
ones: solver-limits.txt gives at-paeth `--solver-mem-mb 6144 --time-limit
900` (user decision 2026-12-16; measured 185 s, 3.03 GB peak), and
tools/holes.py passes a module's limits to patch, refine and verify. The
fill is the PNG-FILTER-1 r2 body of agent k01r2 (attempt 4, stopped at the
default limits there), tried again in sandbox paeth-at-r3.

* Q1: contracts.py at-paeth matches, and classify gives paeth-at covered.
* Q2: `holes.py refill pngf at-paeth` replays at-paeth.llmll byte for byte;
  with one body changed in a copy it exits 1 naming at-paeth.
* Q2L: in a copy without at-paeth's solver-limits.txt line, the replay stops
  at a solver limit (PatchVerifyUnavailable) and refill exits 1: the limits
  reach patch through holes.py, and the line is needed.
* Q3: `holes.py audit at-paeth` passes, HOLES.md has its row, and the audit
  fails on a copy with paeth-at's successful swarm record removed.
* Q4: paeth-at equals tools/pngref.py filter_raster with type 4 on P3's 33
  rasters, one equality per index (33 checks of `llmll test`). Q5: one wrong
  byte fails that check only.
* Q6: paeth-at has a refuted mutant, and no verified mutant that
  EQUIVALENT.md does not list.
The round trip of paeth-at through unfilter is pngprops' type-4 check
(test_png_filter_1.py G7 and G8).

Whole-image filtering: pngfilt.filter tabulates the generator of its type.
Over at-paeth.paeth-at it gave no verdict in 900 s (bytes-tabulate's
obligation T3 carries the generator's whole post), so type 4 tabulates
at-paethr.paethr-at: paeth-at's pre and body, a byte-range post (user
decision 2026-12-17). Both are filled by the lead, no subagent.

* W1: at-paethr's body is paeth-at's, and its pre and sig are paeth-at's.
* W2: contracts.py at-paethr pngfilt matches; classify gives paethr-at and
  filter shape-verified.
* W3: `holes.py refill at-paethr pngfilt` replays both byte for byte; with
  filter's body changed in a copy it exits 1 naming pngfilt.
* W4: the audits of at-paethr and pngfilt pass, HOLES.md has their rows, and
  each saved brief says no subagent was briefed; the audit fails on a copy
  without filter's successful swarm record.
* W5: tools/ratchet.py exempts paethr-at and pngfilt.filter, and nothing else
  of theirs; paeth-at stays in the covered target.
* W6: with pngfilt's type 4 tabulating at-pngf.up-at in a copy, pngprops'
  filter-against-the-generators fails and every other check passes: the
  round trip cannot see it (Up writes type byte 2, and unfilter follows the
  type byte), so that check is the one that ties type 4 to Paeth.
* W7: `pngff.py filt`: every row of ffmpeg's PNG files equals the same row of
  pngfilt.filter with that row's type, types 0 to 4 all met; one changed
  byte fails one check only.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_png_filter_1 import (FILTER_EQ, FILTER_TRIPS, FUNCTIONS, REPO_ROOT, ROUND_TRIPS, TOOLS,  # noqa: F401
                               _change_a_body, _conj, _edit_log, _list, _log, _mutants_of, _png_hole_copy,
                               _props, _repo_copy, gen_verified, holes, mutants, needs_ffmpeg, needs_solver,
                               pngff, pngref)
import ratchet  # noqa: E402  (tools/ is on sys.path through test_png_filter_1)

# One verify of at-paeth takes about 190 s under its limits (900 s at most).
PAETH_TIMEOUT_S = 1500
LIMITS = ["--solver-mem-mb", "6144", "--time-limit", "900"]


def _tool(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(TOOLS / name), *args],
                          capture_output=True, text=True, timeout=PAETH_TIMEOUT_S)


def _paeth_copy(d: Path, limits: bool = True) -> Path:
    """CONTRACTS.md, holed/, fills/, the root pngf and at-paeth modules and
    (with LIMITS) solver-limits.txt in D."""
    _png_hole_copy(d)
    shutil.copy(REPO_ROOT / "at-paeth.llmll", d / "at-paeth.llmll")
    text = (REPO_ROOT / "solver-limits.txt").read_text()
    if not limits:
        text = "".join(ln for ln in text.splitlines(keepends=True) if not ln.startswith("at-paeth "))
    (d / "solver-limits.txt").write_text(text)
    return d


def test_q0_at_paeth_has_its_solver_limits():
    """Q0. holes.solver_limits reads at-paeth's line, and none for pngf."""
    assert holes.solver_limits(REPO_ROOT, "at-paeth") == LIMITS
    assert holes.solver_limits(REPO_ROOT, "pngf") == []


@needs_solver
def test_q1_paeth_class(tmp_path):
    """Q1. contracts.py at-paeth matches the root module, and classify gives
    paeth-at covered."""
    c = _tool("contracts.py", "at-paeth")
    assert c.returncode == 0, c.stdout + c.stderr
    p = _tool("classify.py", "--work", str(tmp_path / "classify"), "--json", "at-paeth")
    assert p.returncode == 0, p.stdout + p.stderr
    got = {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}
    assert got == {"at-paeth.paeth-at": "covered"}, got


@needs_solver
def test_q2_paeth_replays(tmp_path):
    """Q2. `holes.py refill pngf at-paeth` gives at-paeth.llmll byte for
    byte; with one body changed in a copy it exits 1 naming at-paeth."""
    ok = _tool("holes.py", "refill", "pngf", "at-paeth", "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "refill: at-paeth: at-paeth.llmll equals the replay" in ok.stdout, ok.stdout
    d = _paeth_copy(tmp_path / "lib")
    _change_a_body(d / "at-paeth.llmll")
    bad = _tool("holes.py", "--dir", str(d), "refill", "pngf", "at-paeth", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "holes: refill at-paeth: at-paeth.llmll differs" in bad.stderr, bad.stdout + bad.stderr


@needs_solver
def test_q2l_the_replay_needs_the_solver_limits(tmp_path):
    """Q2L. Without at-paeth's solver-limits.txt line, the replay's patch
    stops at a solver limit and refill exits 1 (the replay failed)."""
    d = _paeth_copy(tmp_path / "lib", limits=False)
    assert holes.solver_limits(d, "at-paeth") == []
    bad = _tool("holes.py", "--dir", str(d), "refill", "at-paeth", "--work", str(tmp_path / "w"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "apply: at-paeth ?paeth-at-body /statements/2/body: PatchVerifyUnavailable" in bad.stdout, \
        bad.stdout + bad.stderr
    assert "holes: refill at-paeth: the replay failed" in bad.stderr, bad.stdout + bad.stderr


def test_q3_paeth_hole_log_and_briefs(tmp_path):
    """Q3. `holes.py audit at-paeth` passes, HOLES.md has a row for paeth-at
    ending in PatchSuccess, and the audit fails on a copy whose log lacks
    paeth-at's successful swarm record (b)."""
    ok = _tool("holes.py", "audit", "at-paeth")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert [e["fn"] for e in holes._entries(REPO_ROOT, "at-paeth")] == ["paeth-at"]
    rows = [ln for ln in (REPO_ROOT / "fills" / "HOLES.md").read_text().splitlines()
            if ln.startswith("| at-paeth | paeth-at |")]
    assert len(rows) == 1 and rows[0].endswith("| PatchSuccess |"), rows
    assert "paeth-at-r3" in rows[0], rows
    d = _paeth_copy(tmp_path / "lib")
    _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r.get("module") == "at-paeth"
                                                       and r.get("result") == "PatchSuccess")])
    p = _tool("holes.py", "--dir", str(d), "audit", "at-paeth")
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) paeth-at"), p.stdout + p.stderr


@pytest.fixture(scope="module")
def paeth_verified(tmp_path_factory):
    """pngf and at-paeth verified once, leaf first, in a scratch directory,
    at-paeth with its solver limits."""
    d = tmp_path_factory.mktemp("paeth") / "v"
    d.mkdir()
    for m in ("pngf", "at-paeth"):
        shutil.copy(REPO_ROOT / f"{m}.llmll", d / f"{m}.llmll")
        v = subprocess.run([*holes.llmll_cmd(), *holes.solver_limits(REPO_ROOT, m), "verify",
                            "--trust-report", f"{m}.llmll"], cwd=d,
                           capture_output=True, text=True, timeout=PAETH_TIMEOUT_S)
        assert v.returncode == 0, v.stdout + v.stderr
    return d


def _paeth_table() -> list[tuple[str, bytes, list[str]]]:
    """Per raster of P3: (name, buf, the clauses (= (at-paeth.paeth-at b S H
    C i) <ref>) at every index of the type-4 filtered stream)."""
    out = []
    for n, (buf, s, h, c) in enumerate(pngref.rasters()):
        ref = pngref.filter_raster(buf, s, h, c, 4)
        assert len(ref) == h * (s + 1)
        out.append((f"q4 paeth-at raster {n}", buf,
                    [f"(= (at-paeth.paeth-at b {s} {h} {c} {i}) {v})" for i, v in enumerate(ref)]))
    return out


def _check(d: Path, table: list[tuple[str, bytes, list[str]]]) -> dict:
    out = [";; PNG-FILTER-2 Q4: paeth-at against tools/pngref.py.", "(module paethcheck",
           "  (import at-paeth)"]
    for name, buf, xs in table:
        out.append(f'  (check "{name}" (for-all [x: int] (match (bytes-from-list {_list(buf)}) '
                   f"((Success b) {_conj(xs)}) ((Error e) false))))")
    out[-1] += ")"
    (d / "paethcheck.llmll").write_text("\n".join(out) + "\n")
    p = subprocess.run([*holes.llmll_cmd(), "--json", "test", "paethcheck.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=PAETH_TIMEOUT_S)
    try:
        return json.loads(p.stdout)
    except ValueError:
        raise AssertionError(p.stdout[-2000:] + p.stderr[-2000:])


@needs_solver
def test_q4_paeth_equals_the_reference(paeth_verified):
    """Q4. paeth-at equals pngref.filter_raster with type 4 at every index of
    P3's 33 rasters: 33 checks, every one PBTPassed, none failed or skipped.
    The rasters include rows shorter than c and the edge bytes 0, 1, 254 and
    255, so every branch of the predictor is met."""
    table = _paeth_table()
    assert len(table) == 33
    d = _check(paeth_verified, table)
    rs = d["results"]
    assert len(rs) == 33, len(rs)
    bad = [r for r in rs if r["status"] != "PBTPassed"]
    assert not bad, bad[:5]
    assert not d.get("failed") and not d.get("skipped"), d


@needs_solver
def test_q5_a_wrong_byte_fails(paeth_verified):
    """Q5. Q4's table with the last byte of raster 4 off by one: that check is
    PBTFailed, the others pass."""
    table = _paeth_table()
    name, buf, xs = table[4]
    m = re.fullmatch(r"\(= (.*) (\d+)\)", xs[-1])
    table[4] = (name, buf, xs[:-1] + [f"(= {m.group(1)} {(int(m.group(2)) + 1) % 256})"])
    st = {r["description"]: r["status"] for r in _check(paeth_verified, table)["results"]}
    assert st[name] == "PBTFailed", st[name]
    assert len(st) == 33 and all(v == "PBTPassed" for n, v in st.items() if n != name), st


@pytest.fixture(scope="module")
def paeth_mutants(tmp_path_factory):
    """One mutants.py run: the default selection of paeth-at's mutants (the
    first 8), in a copy, two at a time (each verify peaks at about 3 GB);
    the parsed mutants.jsonl."""
    t = tmp_path_factory.mktemp("paeth-mutants")
    lib = _repo_copy(t / "lib")
    p = subprocess.run(["python3", "-I", str(lib / "tools" / "mutants.py"), "--dir", str(lib),
                        "--work", str(t / "w"), "--jobs", "2", "--only", "at-paeth.paeth-at", "at-paeth"],
                       capture_output=True, text=True, timeout=6 * PAETH_TIMEOUT_S)
    assert p.returncode in (0, 1), p.stdout + p.stderr
    recs = _log(t / "w" / "mutants.jsonl")
    equiv = set(mutants.equivalents(REPO_ROOT / "EQUIVALENT.md"))
    return recs, equiv


@needs_solver
def test_q6_paeth_has_a_refuted_mutant(paeth_mutants):
    """Q6. paeth-at has a refuted mutant, and no verified mutant that
    EQUIVALENT.md does not list."""
    recs, equiv = paeth_mutants
    _mutants_of(recs, equiv, "at-paeth.paeth-at")


# --- whole-image filtering ----------------------------------------------------

def _entry(module: str, fn: str) -> dict[str, str]:
    """The pre, post and sig of CONTRACTS.md's entry MODULE.FN."""
    sec = holes._section(REPO_ROOT, module)
    k = sec.index(f"### {fn}")
    out = {}
    for ln in sec[k + 1:]:
        if ln.startswith("### "):
            break
        m = re.match(r"- (pre|post|sig): `(.*)`$", ln)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _filt_copy(d: Path) -> Path:
    """CONTRACTS.md, holed/, fills/ and the root modules pngfilt imports in D."""
    _png_hole_copy(d)
    for m in ("pngf", "at-pngf", "at-avgk", "at-avg", "at-paethr", "pngfilt"):
        shutil.copy(REPO_ROOT / f"{m}.llmll", d / f"{m}.llmll")
    return d


def test_w1_paethr_is_paeth_at_with_a_byte_post():
    """W1. fills/at-paethr.sexp's one body is fills/at-paeth.sexp's, word for
    word, and CONTRACTS.md gives paethr-at paeth-at's pre and sig, and the
    byte range as its post."""
    (r,), (p,) = holes._entries(REPO_ROOT, "at-paethr"), holes._entries(REPO_ROOT, "at-paeth")
    assert (r["fn"], p["fn"]) == ("paethr-at", "paeth-at")
    assert holes._ws(r["body"]) == holes._ws(p["body"])
    er, ep = _entry("at-paethr", "paethr-at"), _entry("at-paeth", "paeth-at")
    assert er["pre"] == ep["pre"] and er["sig"] == ep["sig"], (er, ep)
    assert er["post"] == "(and (>= result 0) (<= result 255))"


@needs_solver
def test_w2_filter_classes(tmp_path):
    """W2. contracts.py at-paethr pngfilt matches the root modules, and
    classify gives paethr-at and filter shape-verified."""
    c = _tool("contracts.py", "at-paethr", "pngfilt")
    assert c.returncode == 0, c.stdout + c.stderr
    p = _tool("classify.py", "--work", str(tmp_path / "classify"), "--json", "pngf", "at-pngf", "at-avgk",
              "at-avg", "at-paethr", "pngfilt")
    assert p.returncode == 0, p.stdout + p.stderr
    got = {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}
    assert got["at-paethr.paethr-at"] == "shape-verified" and got["pngfilt.filter"] == "shape-verified", got


@needs_solver
def test_w3_filter_replays(tmp_path):
    """W3. `holes.py refill at-paethr pngfilt` gives both root modules byte
    for byte; with filter's body changed in a copy it exits 1 naming pngfilt."""
    ok = _tool("holes.py", "refill", "pngf", "at-pngf", "at-avgk", "at-avg", "at-paethr", "pngfilt",
               "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    for m in ("at-paethr", "pngfilt"):
        assert f"refill: {m}: {m}.llmll equals the replay" in ok.stdout, ok.stdout
    d = _filt_copy(tmp_path / "lib")
    text = (d / "pngfilt.llmll").read_text()
    old = "at-avg.avg-at buf s h c)"
    assert text.count(old) == 1
    (d / "pngfilt.llmll").write_text(text.replace(old, "at-pngf.up-at buf s h c)"))
    bad = _tool("holes.py", "--dir", str(d), "refill", "pngfilt", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "holes: refill pngfilt: pngfilt.llmll differs" in bad.stderr, bad.stdout + bad.stderr


def test_w4_filter_hole_log_and_briefs(tmp_path):
    """W4. The audits of at-paethr and pngfilt pass; HOLES.md has one row for
    each, by the lead, ending in PatchSuccess; each saved brief says no
    subagent was briefed. A copy whose log lacks filter's successful swarm
    record fails the audit (b)."""
    for m, fn in (("at-paethr", "paethr-at"), ("pngfilt", "filter")):
        ok = _tool("holes.py", "audit", m)
        assert ok.returncode == 0, ok.stdout + ok.stderr
        rows = [ln for ln in (REPO_ROOT / "fills" / "HOLES.md").read_text().splitlines()
                if ln.startswith(f"| {m} | {fn} |")]
        assert len(rows) == 1 and rows[0].endswith("| PatchSuccess |") and "| lead |" in rows[0], rows
        brief = (REPO_ROOT / "fills" / "briefs" / m / f"{fn}-r1.txt").read_text()
        assert "No subagent: the lead fills this hole" in brief
    d = _filt_copy(tmp_path / "lib")
    _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r.get("module") == "pngfilt"
                                                       and r.get("result") == "PatchSuccess")])
    p = _tool("holes.py", "--dir", str(d), "audit", "pngfilt")
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) filter"), p.stdout + p.stderr


def test_w5_the_ratchet_exempts_paethr_and_filter_only():
    """W5. ratchet.exempt: paethr-at (named) and pngfilt.filter (pngfilt is
    outside the target, as ops) are exempt; another at-paethr function and
    paeth-at are not."""
    assert ratchet.exempt("at-paethr.paethr-at") and ratchet.exempt("pngfilt.filter")
    assert not ratchet.exempt("at-paethr.other-at")
    assert not ratchet.exempt("at-paeth.paeth-at")


@needs_solver
def test_w6_a_wrong_type_4_fails_pngprops(gen_verified, tmp_path):
    """W6. In a copy whose pngfilt tabulates at-pngf.up-at for type 4 (it
    verifies: the post is the length), pngprops' filter-against-the-
    generators fails; every other check passes, the type-4 round trip too
    (Up writes its own type byte, 2, and unfilter follows it)."""
    d = tmp_path / "p"
    shutil.copytree(gen_verified, d)
    text = (d / "pngfilt.llmll").read_text()
    old = "at-paethr.paethr-at buf s h c)"
    assert text.count(old) == 1
    (d / "pngfilt.llmll").write_text(text.replace(old, "at-pngf.up-at buf s h c)"))
    v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "pngfilt.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=PAETH_TIMEOUT_S)
    assert v.returncode == 0, v.stdout + v.stderr
    st = _props(d)
    assert st[FILTER_EQ] == "PBTFailed", st
    assert all(v == "PBTPassed" for n, v in st.items() if n != FILTER_EQ), st


@needs_solver
@needs_ffmpeg
def test_w7_filter_against_ffmpeg(gen_verified, tmp_path):
    """W7. `pngff.py filt`: one check per case and row type, every one the
    same, types 0 to 4 all met; with --expect-wrong on a Paeth case, its
    first-row check differs and the others are the same."""
    p = _tool("pngff.py", "filt", str(gen_verified), str(tmp_path / "ok"))
    assert p.returncode == 0, p.stdout + p.stderr
    lines = [ln for ln in p.stdout.splitlines() if " filter type " in ln]
    assert lines and all(ln.endswith("same (PBTPassed)") for ln in lines), p.stdout
    assert {int(re.search(r"filter type (\d)", ln).group(1)) for ln in lines} == set(range(5)), lines
    bad = _tool("pngff.py", "filt", str(gen_verified), str(tmp_path / "bad"), "--expect-wrong", "13x7-gray-paeth")
    assert bad.returncode == 1, bad.stdout + bad.stderr
    differs = [ln for ln in bad.stdout.splitlines() if " DIFFERS " in ln]
    assert len(differs) == 1 and differs[0].startswith("pngff: 13x7-gray-paeth filter type "), bad.stdout
