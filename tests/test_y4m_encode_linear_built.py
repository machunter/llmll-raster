"""Y4M-ENCODE-1: the encode of this tree is linear, and the pre of frames-tree
holds the marker.

E1 pins frames-out's bytes and E2 gives not_linear fixed times, but no cell
timed the tree's own encode: `(k (/ n 2))` -> `(k 1)` in frames-tree verifies,
writes the same bytes, and is quadratic again. These cells fail on it, and on
the pre of frames-tree without its six marker bytes.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_image_lib_2 import needs_ffmpeg, needs_solver  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import holes  # noqa: E402


@needs_ffmpeg
@needs_solver
@pytest.mark.skipif(shutil.which("stack") is None, reason="cost builds the video executable with stack")
def test_linear_built_encode_of_the_tree():
    """Measured: 1600 frames take about 4 times 400 frames; with one frame
    split off at a time, 14 times. The limit is 8."""
    p = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "y4mff.py"), "cost", str(ROOT),
                        "--frames", "400,1600", "--linear"], capture_output=True, text=True, timeout=1200)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.count("(same)") == 2, p.stdout


@needs_solver
def test_linear_verify_rejects_a_wrong_marker(tmp_path):
    """frames-out with the marker FRBME is not proved: the pre of frames-tree fails."""
    shutil.copy(ROOT / "y4m-hdr.llmll", tmp_path)
    text = (ROOT / "y4m.llmll").read_text()
    assert text.count(" 2 65)") == 1
    (tmp_path / "y4m.llmll").write_text(text.replace(" 2 65)", " 2 66)"))
    out = ""
    for m in ("y4m-hdr", "y4m"):
        p = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", f"{m}.llmll"], cwd=tmp_path,
                           capture_output=True, text=True, timeout=600)
        out = p.stdout + p.stderr
    assert "assumed, not proved: frames-out" in out, out[-1500:]
