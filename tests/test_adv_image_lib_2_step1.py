"""Adversary tests for IMAGE-LIB-2 step 1 (contracts, holed skeletons, shape
check). Each test names the surviving mutants it kills (see report.md).

They follow tests/test_image_lib_2.py: every case works in tmp_path, runs the
tools of the repository (or of a copy) with `python3 -I`, and never writes
into the repository. Copy this file to tests/ and
fixtures/image_lib_2/lying_llmll.py to tests/fixtures/image_lib_2/.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT
IMAGE_TOOLS = IMAGE / "tools"
LYING = Path(__file__).resolve().parent / "fixtures" / "image_lib_2" / "lying_llmll.py"
TIMEOUT_S = 300

needs_llmll = pytest.mark.skipif(not os.environ.get("LLMLL_BIN") and shutil.which("llmll") is None,
                                 reason="set LLMLL_BIN to a built llmll")


def _tool(name: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(IMAGE_TOOLS / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S, env=env)


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def _holed_copy(d: Path) -> Path:
    d.mkdir()
    shutil.copy(IMAGE / "CONTRACTS.md", d / "CONTRACTS.md")
    shutil.copytree(IMAGE / "holed", d / "holed")
    return d


# A root y4m-hdr.llmll as holes.py apply would write it after one refine:
# is-digit's hole refined into a call of the split function dig-p.
DIG_P = """  (def-shell dig-p [b: int] -> bool
    (pre (and (>= b 0) (<= b 255)))
    (post (= result (and (>= b 48) (<= b 57))))
    ?dig-p-body)"""

FILLS = """;; fills of y4m-hdr (adversary fixture)
;; ?is-digit-body refine
(dig-p b)
;; spawn
(def-shell dig-p [b: int] -> bool
  (pre (and (>= b 0)
            (<= b 255)))
  (post (= result (and (>= b 48) (<= b 57))))
  ?dig-p-body)
"""


def _split_copy(d: Path, fills: str = FILLS, root_extra: str = DIG_P) -> Path:
    _holed_copy(d)
    text = (d / "holed" / "y4m-hdr.llmll").read_text()
    text = text.replace("?is-digit-body)", "(dig-p b))", 1)
    text = text.rstrip()
    assert text.endswith(")")
    (d / "y4m-hdr.llmll").write_text(text[:-1] + ("\n" + root_extra if root_extra else "") + ")\n")
    (d / "fills").mkdir()
    (d / "fills" / "y4m-hdr.sexp").write_text(fills)
    return d


@needs_llmll
def test_adv_split_contracts_match_and_catch_a_wrong_split(tmp_path):
    """Kills C5, C6, C8, C9, C12 (tools/contracts.py, part (c)) and H11b,
    H15 (tools/holes.py splits). A split function of a root module is
    matched against fills/<m>.sexp and counted; a wrong split clause, a
    split named like a contract entry and a missing split are mismatches."""
    ok = _split_copy(tmp_path / "ok")
    p = _tool("contracts.py", "--dir", str(ok), "y4m-hdr")
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1] == "contracts: 14 functions in 1 modules match"

    s = _tool("holes.py", "--dir", str(ok), "splits", "y4m-hdr")
    assert s.returncode == 0 and s.stdout.strip() == "split: y4m-hdr.dig-p is-digit 1", s.stdout + s.stderr

    deep = _split_copy(tmp_path / "deep", fills=FILLS + """;; ?dig-p-body refine
(dig-q b)
;; spawn
(def-shell dig-q [b: int] -> bool (pre (>= b 0)) (post true) ?dig-q-body)
""")
    s = _tool("holes.py", "--dir", str(deep), "splits", "y4m-hdr")
    assert s.returncode == 0, s.stdout + s.stderr
    assert s.stdout.strip().splitlines() == ["split: y4m-hdr.dig-p is-digit 1",
                                             "split: y4m-hdr.dig-q dig-p 2"], s.stdout

    for kind, old, new in (("post", "(<= b 57))))\n    ?dig-p-body", "(<= b 58))))\n    ?dig-p-body"),
                           ("pre", "(pre (and (>= b 0) (<= b 255)))\n    (post (= result (and (>= b 48) (<= b 57))))\n    ?dig-p-body",
                            "(pre (and (>= b 0) (<= b 256)))\n    (post (= result (and (>= b 48) (<= b 57))))\n    ?dig-p-body"),
                           ("sig", "(def-shell dig-p [b: int] -> bool", "(def-shell dig-p [b: int c: int] -> bool")):
        d = _split_copy(tmp_path / f"wrong-{kind}")
        _edit(d / "y4m-hdr.llmll", old, new)
        if kind == "sig":
            _edit(d / "y4m-hdr.llmll", "(dig-p b))", "(dig-p b 0))")
        p = _tool("contracts.py", "--dir", str(d), "y4m-hdr")
        assert p.returncode == 1, (kind, p.stdout + p.stderr)
        assert f"y4m-hdr.dig-p: {kind} differs" in p.stdout, (kind, p.stdout)

    clash = _split_copy(tmp_path / "clash", fills=FILLS.replace("dig-p", "is-420"),
                        root_extra="")
    p = _tool("contracts.py", "--dir", str(clash), "y4m-hdr")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "y4m-hdr.is-420: a split function in fills/y4m-hdr.sexp has a name of the contracts file" in p.stdout

    missing = _split_copy(tmp_path / "missing", root_extra="")
    p = _tool("contracts.py", "--dir", str(missing), "y4m-hdr")
    assert p.returncode in (1, 2), p.stdout + p.stderr
    if p.returncode == 1:
        assert "y4m-hdr.dig-p: in fills/y4m-hdr.sexp, not in y4m-hdr.llmll" in p.stdout


@needs_llmll
@pytest.mark.parametrize("case", ["spawned-twice", "spawn-outside-refine", "text-before-entry", "spawn-is-def"])
def test_adv_fills_parser_refuses_malformed_fills(tmp_path, case):
    """Kills H11, H12, H13, H13b, H14 (tools/holes.py read_fills, splits,
    spawn_forms). A malformed fills file is a read error (exit 2) for both
    `holes.py splits` and `contracts.py`."""
    fills = {
        "spawned-twice": FILLS + ";; ?acc-digit-body refine\n(+ acc b)\n;; spawn\n"
                         "(def-shell dig-p [b: int] -> bool (post true) ?dig-p-body)\n",
        "spawn-outside-refine": FILLS + ";; ?acc-digit-body\n(+ acc b)\n;; spawn\n"
                                "(def-shell other [b: int] -> bool (post true) ?other-body)\n",
        "text-before-entry": "(stray text)\n" + FILLS,
        "spawn-is-def": FILLS.replace("(def-shell dig-p", "(def dig-p"),
    }[case]
    d = _split_copy(tmp_path / "c", fills=fills)
    s = _tool("holes.py", "--dir", str(d), "splits", "y4m-hdr")
    assert s.returncode == 2, (case, s.stdout + s.stderr)
    p = _tool("contracts.py", "--dir", str(d), "y4m-hdr")
    assert p.returncode == 2, (case, p.stdout + p.stderr)
    assert "Traceback" not in p.stderr, (case, p.stderr)


@needs_llmll
def test_adv_holes_check_refuses_a_hole_outside_the_body(tmp_path):
    """Kills H6 (tools/holes.py: the loop over holes not at a body). A hole
    in a `decreases` clause passes contracts.py (it does not read
    decreases), so holes.py check is the only guard."""
    d = _holed_copy(tmp_path / "d")
    _edit(d / "holed" / "y4m-hdr.llmll", "(decreases (- 9 k))", "(decreases ?nm-measure)")
    c = _tool("contracts.py", "--dir", str(d), "--holed", "y4m-hdr")
    assert c.returncode == 0, c.stdout + c.stderr  # the reason holes.py must catch it
    p = _tool("holes.py", "--dir", str(d), "check", "y4m-hdr")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "y4m-hdr.num-end: a hole ?nm-measure at /statements/11/decreases/0, not the whole body" in p.stdout


@needs_llmll
def test_adv_build_sh_runs_the_holes_check_too(tmp_path):
    """Kills B2 (build.sh without the `holes.py check` line; S6 covers only
    the contracts.py line). The decreases-hole skeleton passes contracts.py,
    so build.sh must stop at holes.py check, before `verify: px`."""
    lib = tmp_path / "image"
    shutil.copytree(IMAGE, lib, ignore=shutil.ignore_patterns(
        ".git", ".github", "tests", "work", "build", "*.verified.json", "*.ast.json", "__pycache__"))
    _edit(lib / "holed" / "y4m-hdr.llmll", "(decreases (- 9 k))", "(decreases ?nm-measure)")
    p = subprocess.run(["sh", str(lib / "build.sh"), "--stage", "2"],
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    out = p.stdout + p.stderr
    assert p.returncode != 0, out
    assert "y4m-hdr.num-end: a hole ?nm-measure" in out, out
    assert "verify: px" not in out, out


@needs_llmll
@pytest.mark.parametrize("lie,needle", [
    ("drop-is-digit", "y4m-hdr.is-digit: llmll holes does not report ?is-digit-body at /statements/1/body"),
    ("retype-is-digit", "y4m-hdr.is-digit: ?is-digit-body has the inferred type int, the declared return type is bool"),
    ("extra-hole", "y4m-hdr: llmll holes reports a hole at /statements/1/pre, not a function body"),
])
def test_adv_holes_check_refuses_a_wrong_holes_report(tmp_path, lie, needle):
    """Kills H4, H5, H7 (tools/holes.py: the checks against `llmll --json
    holes`). A holes report that misses a body hole, types it otherwise, or
    lists a hole the JSON-AST does not have is a failure, not a pass."""
    real = os.environ.get("LLMLL_BIN") or shutil.which("llmll")
    d = _holed_copy(tmp_path / "d")
    env = dict(os.environ, ADV_REAL_LLMLL=real, ADV_LIE=lie,
               LLMLL_BIN=f"{shlex.quote(sys.executable)} -I {shlex.quote(str(LYING))}")
    p = _tool("holes.py", "--dir", str(d), "check", "y4m-hdr", env=env)
    assert p.returncode == 1, (lie, p.stdout + p.stderr)
    assert needle in p.stdout, (lie, p.stdout)


@needs_llmll
def test_adv_holes_check_and_contracts_messages(tmp_path):
    """Kills H2 (the "one typed hole" rule; today H3's name check is its
    backup, so only the message shows it) and C4 (the read error names both
    paths, as plan.md step 1 (b) requires)."""
    d = _holed_copy(tmp_path / "filled")
    _edit(d / "holed" / "y4m-hdr.llmll", "?is-digit-body)", "(and (>= b 48) (<= b 57)))")
    p = _tool("holes.py", "--dir", str(d), "check", "y4m-hdr")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "holes: y4m-hdr.is-digit: the body is not one typed hole" in p.stdout, p.stdout

    e = tmp_path / "empty"
    e.mkdir()
    shutil.copy(IMAGE / "CONTRACTS.md", e / "CONTRACTS.md")
    p = _tool("contracts.py", "--dir", str(e), "y4m-hdr")
    assert p.returncode == 2, p.stdout + p.stderr
    assert str(e / "y4m-hdr.llmll") in p.stderr and str(e / "holed" / "y4m-hdr.llmll") in p.stderr, p.stderr


@needs_llmll
def test_adv_holes_check_imports_the_root_module_first(tmp_path):
    """Kills H10 (holes.py check takes an import from holed/ before the root
    module). From step 4 on, y4m is checked against the filled root
    y4m-hdr.llmll: a root module that does not check must fail y4m's check."""
    d = _holed_copy(tmp_path / "d")
    text = (d / "holed" / "y4m-hdr.llmll").read_text()
    (d / "y4m-hdr.llmll").write_text(text.replace("?is-digit-body)", "(+ b true))", 1))
    p = _tool("holes.py", "--dir", str(d), "check", "y4m")
    assert p.returncode != 0, p.stdout + p.stderr
