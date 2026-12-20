"""Y4M-ENCODE-1: the exit code of `tools/y4mff.py cost`, cause by cause.

Cell E3 sees `cost` exit 1 only through --against, and E2 calls not_linear
alone. So `cost` could ignore ffmpeg's decode, or the --linear message, and
pass both. These cells replace the build, ffmpeg and the timed runs with fakes
(no solver, stack or ffmpeg needed) and check each cause of exit 1 by itself.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import y4mff  # noqa: E402

INPUT = b"the input frames"


def _fake(monkeypatch, secs: dict, decoded: bytes = INPUT, old: bytes = INPUT) -> None:
    """cost with a fake `video`: the encode of n frames takes secs[n] seconds,
    ffmpeg decodes the stream to DECODED, and --against's stream is OLD."""
    count = []
    monkeypatch.setattr(y4mff.shutil, "which", lambda name: "/fake/" + name)
    monkeypatch.setattr(y4mff, "_video", lambda src, d: Path(d.name))

    def ffmpeg(*args):
        count.append(int(args[args.index("-frames:v") + 1]))
        Path(args[-1]).write_bytes(INPUT)

    def encode(exe, src, dst, runs):
        dst.write_bytes(old if exe.name == "old" else INPUT)
        return secs[count[-1]]

    monkeypatch.setattr(y4mff, "_ffmpeg", ffmpeg)
    monkeypatch.setattr(y4mff, "_encode", encode)
    monkeypatch.setattr(y4mff, "raw", lambda src, dst: dst.write_bytes(decoded))


LINEAR, QUADRATIC = {200: 0.05, 800: 0.2, 3200: 0.8}, {200: 0.05, 800: 0.8, 3200: 12.8}


def test_cost_verdict_passes_equal_bytes_in_linear_time(monkeypatch, capsys):
    _fake(monkeypatch, LINEAR)
    assert y4mff.main(["cost", "src", "--linear", "--against", "old"]) == 0
    assert capsys.readouterr().out.count("(same)") == 6


def test_cost_verdict_fails_on_a_decode_that_differs(monkeypatch, capsys):
    """Without --against, ffmpeg's decode is the only check of the bytes."""
    _fake(monkeypatch, LINEAR, decoded=b"other frames")
    assert y4mff.main(["cost", "src"]) == 1
    assert capsys.readouterr().out.count("(DIFFERS)") == 3


def test_cost_verdict_fails_on_an_old_stream_that_differs(monkeypatch, capsys):
    _fake(monkeypatch, LINEAR, old=b"another stream")
    assert y4mff.main(["cost", "src", "--against", "old"]) == 1
    assert capsys.readouterr().out.count("(DIFFERS)") == 3


def test_cost_verdict_linear_fails_on_a_quadratic_encode(monkeypatch, capsys):
    """--linear, and only --linear, makes a quadratic time exit 1."""
    _fake(monkeypatch, QUADRATIC)
    assert y4mff.main(["cost", "src"]) == 0
    assert "not linear" not in capsys.readouterr().out
    assert y4mff.main(["cost", "src", "--linear"]) == 1
    assert "not linear: 3200 frames take 16.0 times 800 frames" in capsys.readouterr().out


@pytest.mark.parametrize("n0,n1", [(800, 3200), (200, 3200), (100, 1000)])
def test_cost_verdict_linear_limit_scales_with_the_counts(n0, n1):
    """The limit is twice the proportional share at any pair of counts."""
    r = n1 / n0
    assert y4mff.not_linear([(n0, 1.0), (n1, 1.9 * r)]) is None
    assert y4mff.not_linear([(n0, 1.0), (n1, 2.1 * r)]) is not None
