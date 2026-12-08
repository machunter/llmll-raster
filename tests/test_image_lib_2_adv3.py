"""Adversary step 3 (IMAGE-LIB-2): kill the surviving mutants of tools/y4mff.py
and of _ffmpeg_ci_problem. Each test names the mutant class it kills.

Standalone (own helpers) so it can be copied as is; the functions can also be
appended to tests/test_image_lib_2.py, whose helpers have the same meaning.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS = REPO_ROOT / "tools"
Y4MFF = TOOLS / "y4mff.py"
FIX = Path(__file__).resolve().parent / "fixtures" / "image_lib_2"
FFSTUB = FIX / "ffstub.py"
ADVWRONG = FIX / "advwrong.py"
TIMEOUT_S = 300

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are the Y4M oracle; CI installs them",
)

sys.path.insert(0, str(TOOLS))
import y4mff  # noqa: E402


def _y4mff(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(Y4MFF), *args], capture_output=True, text=True,
                          timeout=TIMEOUT_S, env=env)


def _ci_problem():
    # The helper under test lives in tests/test_image_lib_2.py.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_image_lib_2 as t
    return t._ffmpeg_ci_problem


@needs_ffmpeg
def test_adv3_exe_judges_every_command_on_its_own(tmp_path):
    """Kills: exe drops the plane exit-code check, the plane byte compare, the
    out-of-range check, or the ffprobe compare of the encoded stream. One wrong
    tool, one fault per case, each visible to exactly one of those paths."""
    cmd = f"{shlex.quote(sys.executable)} -I {shlex.quote(str(ADVWRONG))}"
    p = _y4mff("exe", cmd, str(tmp_path / "w"))
    diff = sorted(l for l in p.stdout.splitlines() if l.startswith("DIFFERENT: "))
    assert diff == sorted([
        "DIFFERENT: 7x5-2f y4m-frame 0",
        "DIFFERENT: 5x3-1f y4m-frame 0",
        "DIFFERENT: 9x9-2f y4m-luma 1",
        "DIFFERENT: 1x1-3f y4m-frame 3",
        "DIFFERENT: 2x2-1f y4m-encode",
    ]), p.stdout + p.stderr
    m = sum(2 * frames + 2 for _, _, _, frames, _ in y4mff.FF_CASES)
    assert f"y4mff: exe: {m - 5} of {m} the same" in p.stdout
    assert p.returncode == 1


@needs_ffmpeg
def test_adv3_exe_flip_names_every_output(tmp_path):
    """Kills: exe drops the plane byte compare (FFSTUB_FLIP flips every OUT,
    so every plane command and every encode must be named, not only the
    encode of 7x5-2f)."""
    cmd = f"{shlex.quote(sys.executable)} -I {shlex.quote(str(FFSTUB))}"
    p = _y4mff("exe", cmd, str(tmp_path / "w"), env={**os.environ, "FFSTUB_FLIP": "1"})
    want = []
    for name, _, _, frames, _ in y4mff.FF_CASES:
        want += [f"DIFFERENT: {name} {c} {k}" for c in ("y4m-frame", "y4m-luma") for k in range(frames)]
        want.append(f"DIFFERENT: {name} y4m-encode")
    got = [l for l in p.stdout.splitlines() if l.startswith("DIFFERENT: ")]
    assert sorted(got) == sorted(want), p.stdout + p.stderr
    assert p.returncode == 1


@needs_ffmpeg
def test_adv3_rows_luma_is_the_stub_luma(tmp_path):
    """Kills: rows writes a wrong luma slice of the right length (e.g. slice 0
    for every k). Each luma check equals the stub's (ffmpeg's) y4m-luma at k."""
    d = tmp_path / "g"
    assert _y4mff("gen", str(d)).returncode == 0
    out = tmp_path / "rows.json"
    assert _y4mff("rows", str(d), str(out)).returncode == 0
    for r in json.loads(out.read_text()):
        lumas = [c for c in r["checks"] if c[0] == "luma"]
        assert [c[1] for c in lumas] == [[k] for k in range(len(lumas))], r["name"]
        for _, (k,), want in lumas:
            f = tmp_path / f"{r['name']}.luma.{k}"
            s = subprocess.run([sys.executable, "-I", str(FFSTUB), "y4m-luma", str(d / f"{r['name']}.y4m"),
                                str(f), str(k)], capture_output=True, text=True, timeout=TIMEOUT_S)
            assert s.returncode == 0, s.stderr
            assert want == list(f.read_bytes()), (r["name"], k)


def _fake_llmll(tmp_path: Path, results: list[dict]) -> Path:
    out = tmp_path / "llmll-out.json"
    out.write_text(json.dumps({"results": results}))
    exe = tmp_path / "fake-llmll"
    exe.write_text(f"#!{sys.executable}\nimport sys\nsys.stdout.write(open({str(out)!r}).read())\n")
    exe.chmod(0o755)
    return exe


@needs_ffmpeg
@pytest.mark.parametrize("case,statuses,extra,rows_empty,code", [
    ("all-pass", ["PBTPassed", "PBTPassed"], [], False, 0),
    ("one-fails", ["PBTPassed", "PBTFailed"], [], False, 1),
    ("one-skipped", ["PBTPassed", "Skipped"], [], False, 1),
    ("one-missing", ["PBTPassed"], [], False, 1),
    ("extra-result", ["PBTPassed", "PBTPassed"], [{"description": "other", "status": "PBTPassed"}], False, 1),
    ("no-checks", [], [], True, 1),
])
def test_adv3_run_verdict(tmp_path, case, statuses, extra, rows_empty, code):
    """Kills: run exits 0 whatever the results; run drops `== len(results)`;
    run drops `bool(names)`. llmll is a stand-in printing fixed results."""
    rows = [] if rows_empty else [{"name": "r", "data": [1, 2],
                                   "checks": [["frame-count", [], -9], ["frame", [0], [7]]]}]
    names = ["r frame-count", "r frame 0"]
    results = [{"description": n, "status": s} for n, s in zip(names, statuses)] + extra
    fake = _fake_llmll(tmp_path, results)
    rp = tmp_path / "rows.json"
    rp.write_text(json.dumps(rows))
    src = tmp_path / "src"
    src.mkdir()
    res = tmp_path / "res.json"
    p = _y4mff("run", str(src), str(rp), "--json", str(res), env={**os.environ, "LLMLL_BIN": str(fake)})
    assert p.returncode == code, (case, p.stdout + p.stderr)
    if case == "all-pass":
        assert "y4mff: 2 of 2 the same" in p.stdout
        assert json.loads(res.read_text()) == {n: "PBTPassed" for n in names}
    if case == "one-fails":
        assert "DIFFERENT: r frame 0: PBTFailed" in p.stdout


def test_adv3_ci_problem_names_a_missing_ffprobe():
    """Kills: _ffmpeg_ci_problem checks only ffmpeg (or only ffprobe)."""
    f = _ci_problem()
    assert f({"CI": "1"}, lambda n: None if n == "ffprobe" else "/x/" + n) is not None
    assert f({"CI": "1"}, lambda n: None if n == "ffmpeg" else "/x/" + n) is not None


@needs_ffmpeg
def test_adv3_y4mff_needs_ffprobe_too(tmp_path):
    """Kills: y4mff's _tools checks only ffmpeg. With ffmpeg but no ffprobe on
    PATH, gen exits 2 with the no-ffmpeg line."""
    b = tmp_path / "bin"
    b.mkdir()
    (b / "ffmpeg").symlink_to(shutil.which("ffmpeg"))
    p = _y4mff("gen", str(tmp_path / "w"), env={**os.environ, "PATH": str(b)})
    assert p.returncode == 2, p.stdout + p.stderr
    assert "y4mff: no ffmpeg on PATH" in p.stderr
