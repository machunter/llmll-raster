"""Y4M-ENCODE-1: encode in linear time, with the same bytes.

* E1: y4m.frames-out equals CONTRACTS.md's description, written in Python, on
  0 to 13 whole chunks, a short last chunk and a start past 0.
* E2, E3: `tools/y4mff.py cost`: the linear-time test of the measured times,
  and the two byte comparisons of the built `video`.
* E4: `llmll verify` does not prove pngunf or y4m with its rows or frames wired
  together wrongly (the pre of unf-chain and of frames-tree).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_image_lib_2 import _llmll_test, needs_ffmpeg, needs_solver, y4m_built  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import holes  # noqa: E402
import y4mff  # noqa: E402

# (bytes of buf, fs, pos)
CASES = [(n * fs + tail + pos, fs, pos) for fs in (1, 3, 4) for n in (0, 1, 2, 3, 5, 8, 13)
         for tail in (0, fs - 1) for pos in (0, 2)]


def _buf(n: int) -> bytes:
    return bytes((i * 37 + 11) % 256 for i in range(n))


def _want(buf: bytes, fs: int, pos: int) -> bytes:
    """CONTRACTS.md, y4m.frames-out: per chunk of fs bytes, FRAME LF, the chunk."""
    return b"".join(b"FRAME\n" + buf[p:p + fs] for p in range(pos, len(buf), fs))


def _list(xs: bytes) -> str:
    return "[" + " ".join(map(str, xs)) + "]" if xs else "(list-empty)"


def _checks() -> str:
    out = ["(module framesout", "  (import y4m)"]
    for n, fs, pos in CASES:
        b = _buf(n)
        out.append(f'  (check "frames-out {n} {fs} {pos}" (for-all [z: int] (match (bytes-from-list {_list(b)})'
                   f' ((Success f) (= (bytes-to-list (y4m.frames-out f {fs} {pos})) {_list(_want(b, fs, pos))}))'
                   f' ((Error e) false))))')
    return "\n".join(out) + ")\n"


def _run(d: Path) -> list[dict]:
    (d / "framesout.llmll").write_text(_checks())
    return _llmll_test(d, "framesout.llmll")["results"]


@needs_solver
def test_e1_frames_out_equals_the_reference(y4m_built, tmp_path):
    d = tmp_path / "t"
    shutil.copytree(y4m_built, d)
    rs = _run(d)
    assert len(rs) == len(CASES)
    assert [r for r in rs if r["status"] != "PBTPassed"] == []


def test_e2_the_linear_time_test():
    """E2. Four times the frames in about four times the time is linear; the
    times of the recursion frame by frame (2.25 s, 40.3 s) are not."""
    assert y4mff.not_linear([(200, 0.05), (800, 0.15), (3200, 0.61)]) is None
    assert y4mff.not_linear([(200, 0.12), (800, 2.25), (3200, 40.3)]) is not None


def _cost(src: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "y4mff.py"), "cost", str(src),
                           "--frames", "2,4", *args], capture_output=True, text=True, timeout=1200)


@needs_ffmpeg
@needs_solver
@pytest.mark.skipif(shutil.which("stack") is None, reason="cost builds the video executable with stack")
def test_e3_cost_compares_the_bytes(tmp_path):
    """E3. cost passes on the tree; against a tree whose encode writes another
    header byte (the `:` of F<rn>:<rd>) it reports the difference, exit 1."""
    ok = _cost(ROOT)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert [ln.split()[2] + ln.split()[-1] for ln in ok.stdout.splitlines()] == ["2(same)", "4(same)"], ok.stdout
    for f in ROOT.glob("*.llmll"):
        shutil.copy(f, tmp_path / f.name)
    text = (tmp_path / "y4m.llmll").read_text()
    assert text.count('(bytes-from-string ":")') == 1
    (tmp_path / "y4m.llmll").write_text(text.replace('(bytes-from-string ":")', '(bytes-from-string "/")'))
    bad = _cost(ROOT, "--against", str(tmp_path))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert sum("against" in ln and "(DIFFERS)" in ln for ln in bad.stdout.splitlines()) == 2, bad.stdout


# unf-chain's pre has a product (* r (+ s 1)). z3 4.15.4 refutes a wrong
# stride or hand-off; CI's z3 4.8.12 finds no counterexample, so the body
# falls back and unf-chain is "assumed, not proved". Either way verify does
# not prove the wrong wiring, which is what E4 checks.
UNF_CHAIN_NOT_PROVED = ("REFUTED (liquid-fixpoint): unf-chain", "assumed, not proved: unf-chain")

# (id, module, the text in the module, the wrong text, what verify must say: one of these)
WIRING = [
    ("unf-chain-stride", "pngunf", "row (+ r 1) (+ fo (+ s 1))", "row (+ r 1) (+ fo s)", UNF_CHAIN_NOT_PROVED),
    ("unf-chain-hand-off", "pngunf", "c row (+ r 1)", "c prev (+ r 1)", UNF_CHAIN_NOT_PROVED),
    ("unf-chain-start", "pngunf", "(bytes-make s 0) 0 1)", "(bytes-make s 0) 0 2)",
     ("assumed, not proved: unfilter",)),
    ("frames-tree-mid", "y4m", "(+ lo (* k fs))", "(- (+ lo (* k fs)) 1)",
     ("REFUTED (liquid-fixpoint): frames-tree",)),
    ("frames-tree-right", "y4m", "frames-tree buf fs m mid hi", "frames-tree buf fs m lo hi",
     ("REFUTED (liquid-fixpoint): frames-tree",)),
]


@needs_solver
@pytest.mark.parametrize("mod,old,new,says", [w[1:] for w in WIRING], ids=[w[0] for w in WIRING])
def test_e4_verify_rejects_wrong_wiring(tmp_path, mod, old, new, says):
    """E4. verify does not prove a module whose rows or frames are wired
    together wrongly: the pre of unf-chain or of frames-tree fails."""
    imp = {"pngunf": "pngf", "y4m": "y4m-hdr"}[mod]
    shutil.copy(ROOT / f"{imp}.llmll", tmp_path)
    v = subprocess.run([*holes.llmll_cmd(), "verify", f"{imp}.llmll"], cwd=tmp_path, capture_output=True,
                       text=True, timeout=600)
    assert v.returncode == 0, v.stdout + v.stderr
    text = (ROOT / f"{mod}.llmll").read_text()
    assert text.count(old) == 1, old
    (tmp_path / f"{mod}.llmll").write_text(text.replace(old, new))
    p = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", f"{mod}.llmll"], cwd=tmp_path,
                       capture_output=True, text=True, timeout=600)
    assert any(s in p.stdout + p.stderr for s in says), (p.returncode, (p.stdout + p.stderr)[-1500:])
