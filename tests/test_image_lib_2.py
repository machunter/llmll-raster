"""IMAGE-LIB-2: the Y4M modules, built through LLMLL's hole workflow.

Design: https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md
(Rev 4b), Parts A and D.

* S cells: the contracts, the holed skeletons (holed/), tools/holes.py and
  the shape checks of build.sh.

Every cell works in its own temporary folder: no sidecar, `work/` or
`.ast.json` lands in the repository. A cell that runs llmll needs a built
llmll (LLMLL_BIN, else `llmll` on PATH); a cell that verifies also needs
liquid-fixpoint and z3 (`needs_solver`); a cell that runs ffmpeg needs ffmpeg
and ffprobe (`needs_ffmpeg`).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT  # the library is the repository root
IMAGE_TOOLS = IMAGE / "tools"
TIMEOUT_S = 300

solver = [
    pytest.mark.skipif(not os.environ.get("LLMLL_BIN"), reason="set LLMLL_BIN to a built llmll"),
    pytest.mark.skipif(
        shutil.which("liquid-fixpoint") is None and shutil.which("fixpoint") is None,
        reason="needs liquid-fixpoint on PATH",
    ),
    pytest.mark.skipif(shutil.which("z3") is None, reason="the native recheck needs z3 on PATH"),
]


def needs_solver(f):
    for m in solver:
        f = m(f)
    return f


needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are the Y4M oracle; CI installs them",
)

Y4M = ("y4m-hdr", "y4m")
NUM_END_POST = "(<= result (+ pos (- 9 k)))"
NUM_END_EDIT = "(<= result (+ pos (- 10 k)))"


def _tool(name: str, *args: str, tools: Path = IMAGE_TOOLS) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(tools / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S)


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def _repo_copy(dst: Path) -> Path:
    """The repository files a build needs: sources, CONTRACTS.md, tools/,
    holed/, build.sh (no .git, tests, work or sidecars)."""
    shutil.copytree(IMAGE, dst, ignore=shutil.ignore_patterns(
        ".git", ".github", "tests", "work", "build", "*.verified.json", "*.ast.json", "__pycache__"))
    return dst


# ---------------------------------------------------------------------------
# Step 1: the contracts, the holed skeletons and the shape check.


def test_s1_contracts_match_the_skeletons(tmp_path):
    """S1. CONTRACTS.md and both skeletons agree (`contracts.py --holed`).
    With num-end's post bound changed in the skeleton of a copy that has no
    root Y4M module, `--holed` reads the skeleton and names the clause (a
    `--holed` that read the root module would exit 2)."""
    ok = _tool("contracts.py", "--holed", *Y4M)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert ok.stdout.strip().splitlines()[-1] == "contracts: 25 functions in 2 modules match"
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    shutil.copytree(IMAGE / "holed", src / "holed")
    _edit(src / "holed" / "y4m-hdr.llmll", NUM_END_POST, NUM_END_EDIT)
    bad = _tool("contracts.py", "--dir", str(src), "--holed", "y4m-hdr")
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "y4m-hdr.num-end: post differs" in bad.stdout


def test_s2_skeleton_shape(tmp_path):
    """S2. `holes.py check` passes the unedited skeletons, and names
    y4m-hdr.is-digit when its body is filled, when its hole has another name,
    and when its post is ill-typed (the `llmll check` call)."""
    def copy(name: str) -> Path:
        d = tmp_path / name
        d.mkdir()
        shutil.copytree(IMAGE / "holed", d / "holed")
        return d

    src = copy("clean")
    ok = _tool("holes.py", "--dir", str(src), "check", *Y4M)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "holes: y4m-hdr: 13 holes, one per function" in ok.stdout
    assert "holes: y4m: 12 holes, one per function" in ok.stdout
    assert "holes: y4m-hdr /statements/1/body ?is-digit-body bool" in ok.stdout
    assert "holes: y4m /statements/13/body ?encode-body bytes" in ok.stdout

    cases = {
        "filled": ("?is-digit-body)", "(and (>= b 48) (<= b 57)))", None),
        "renamed": ("?is-digit-body)", "?isdigit-body)", "?isdigit-body"),
        "ill-typed": ("(post (= result (and (>= b 48) (<= b 57))))", "(post (= result (+ b true)))", None),
    }
    for name, (old, new, also) in cases.items():
        d = copy(name)
        _edit(d / "holed" / "y4m-hdr.llmll", old, new)
        bad = _tool("holes.py", "--dir", str(d), "check", "y4m-hdr", "y4m")
        out = bad.stdout + bad.stderr
        assert bad.returncode == 1, (name, out)
        assert "y4m-hdr.is-digit" in bad.stdout, (name, out)
        if also:
            assert also in bad.stdout, (name, out)


def test_s3_contracts_read_the_skeleton_when_the_module_is_missing(tmp_path):
    """S3. With no root Y4M module, contracts.py reads holed/<m>.llmll: all 65
    functions of 12 modules match. Without holed/ it is a read error (exit 2)
    naming y4m-hdr."""
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    for f in IMAGE.glob("*.llmll"):
        if f.stem not in Y4M:
            shutil.copy(f, src / f.name)
    shutil.copytree(IMAGE_TOOLS, src / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(IMAGE / "holed", src / "holed")
    ok = _tool("contracts.py", "--dir", str(src), tools=src / "tools")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert ok.stdout.strip().splitlines()[-1] == "contracts: 65 functions in 12 modules match"
    shutil.rmtree(src / "holed")
    bad = _tool("contracts.py", "--dir", str(src), tools=src / "tools")
    assert bad.returncode == 2, bad.stdout + bad.stderr
    assert "y4m-hdr" in bad.stderr


def test_s6_build_sh_checks_the_skeletons_first(tmp_path):
    """S6. build.sh checks the skeletons before any verify: with S1's num-end
    edit in holed/y4m-hdr.llmll, `build.sh --stage 2` stops before `verify: px`
    and names the clause."""
    lib = _repo_copy(tmp_path / "image")
    _edit(lib / "holed" / "y4m-hdr.llmll", NUM_END_POST, NUM_END_EDIT)
    p = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "2"],
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    out = p.stdout + p.stderr
    assert p.returncode != 0, out
    assert "y4m-hdr.num-end: post differs" in out
    assert "verify: px" not in out
