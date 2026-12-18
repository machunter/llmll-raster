"""IMAGE-LIB-2: the Y4M modules, built through LLMLL's hole workflow.

Design: https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md
(Rev 4b), Parts A and D.

* S cells: the contracts, the holed skeletons (holed/), tools/holes.py and
  the shape checks of build.sh; from S4 on, the hole driver (sandboxes,
  patch, refine, the log, the briefs, the audit, the replay), proved end to
  end on the toy module of tests/fixtures/image_lib_2/toy/.
* F cells: the ffmpeg harness (tools/y4mff.py: ffmpeg is the oracle for valid
  streams), the stub of the image executable's Y4M commands
  (tests/fixtures/image_lib_2/ffstub.py), the header-level SENTINELS table
  and the CI check that ffmpeg is installed.
* E cells: video.llmll, the second shell (the Y4M commands y4m-frame,
  y4m-luma and y4m-encode), built and checked end to end with ffmpeg.

Every cell works in its own temporary folder: no sidecar, `work/` or
`.ast.json` lands in the repository. A cell that runs llmll needs a built
llmll (LLMLL_BIN, else `llmll` on PATH); a cell that verifies also needs
liquid-fixpoint and z3 (`needs_solver`); a cell that runs ffmpeg needs ffmpeg
and ffprobe (`needs_ffmpeg`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT  # the library is the repository root
IMAGE_TOOLS = IMAGE / "tools"
TIMEOUT_S = 300
UNFAITHFUL = Path(__file__).resolve().parent / "fixtures" / "image_lib_2" / "unfaithful_llmll.py"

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
    """S3. With no root Y4M module, contracts.py reads holed/<m>.llmll: all 78
    functions of 20 modules match (the eight PNG skeletons too: pngf,
    at-pngf, at-avgk, at-avg, pngunf, at-paeth, at-paethr and pngfilt), plus the
    functions split from pngunf's hole (holes.splits), which the root
    pngunf.llmll holds once it is filled. Without holed/ it is a read error
    (exit 2) naming y4m-hdr."""
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(IMAGE / "CONTRACTS.md", src / "CONTRACTS.md")
    for f in IMAGE.glob("*.llmll"):
        if f.stem not in Y4M:
            shutil.copy(f, src / f.name)
    shutil.copytree(IMAGE_TOOLS, src / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(IMAGE / "holed", src / "holed")
    # fills/ names the functions split from a hole (pngunf's, holes.splits).
    shutil.copytree(IMAGE / "fills", src / "fills")
    ok = _tool("contracts.py", "--dir", str(src), tools=src / "tools")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert ok.stdout.strip().splitlines()[-1] == f"contracts: {78 + len(holes.splits(IMAGE, 'pngunf'))} functions in 20 modules match"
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


# ---------------------------------------------------------------------------
# Step 2: the hole driver, proved end to end on a toy module.

sys.path.insert(0, str(IMAGE_TOOLS))
import holes  # noqa: E402

TOY = Path(__file__).resolve().parent / "fixtures" / "image_lib_2" / "toy"
FORBIDDEN_PATHS = ("/Volumes/", "/Users/", "llmll-worktrees")

# The refuting bodies: one wrong body per function and its verdict.
_Y4M_W = ("(if (not (y4m-hdr.magic-ok buf 0)) -1 (let [(lf (y4m-hdr.find-lf buf 10))] (if (< lf 0) -2 "
          "(let [(p (y4m-hdr.find-param buf 9 lf {tag}))] (if (< p 0) -4 (y4m-hdr.field buf p lf 32))))))")
REFUTING = {
    ("y4m-hdr", "is-digit"): ("(and (>= b 48) (< b 57))", "PatchVerifyError"),
    ("y4m-hdr", "acc-digit"): ("(+ (* acc 10) b)", "PatchVerifyError"),
    ("y4m-hdr", "magic-byte"): ("(if (= i 0) 89 (if (= i 1) 85 (if (= i 2) 86 (if (= i 3) 52 (if (= i 4) 77 "
                                "(if (= i 5) 80 (if (= i 6) 69 (if (= i 7) 71 50))))))))", "PatchVerifyError"),
    ("y4m-hdr", "marker-byte"): ("(if (= i 0) 70 (if (= i 1) 82 (if (= i 2) 65 (if (= i 3) 77 (if (= i 4) 69 13)))))",
                                 "PatchVerifyError"),
    ("y4m-hdr", "is-420"): ("(and (= b1 52) (= b2 50))", "PatchVerifyError"),
    ("y4m-hdr", "frame-size"): ("(+ (* w h) (* 2 (* (/ w 2) (/ h 2))))", "PatchVerifyError"),
    ("y4m-hdr", "find-lf"): ("(if (> i (bytes-length buf)) -1 (if (= (bytes-get buf i) 10) i (find-lf buf (+ i 1))))",
                             "PatchVerifyError"),
    ("y4m-hdr", "magic-ok"): ("(if (>= i 10) true (if (>= i (bytes-length buf)) true (if (= (bytes-get buf i) "
                              "(magic-byte i)) (magic-ok buf (+ i 1)) false)))", "PatchVerifyError"),
    ("y4m-hdr", "marker-ok"): ("(if (>= i 6) true (if (>= (+ pos i) (bytes-length buf)) true (if (= (bytes-get buf "
                               "(+ pos i)) (marker-byte i)) (marker-ok buf pos (+ i 1)) false)))", "PatchVerifyError"),
    ("y4m-hdr", "find-param"): ("(if (>= pos end) -1 (if (and (= (bytes-get buf pos) 32) (= (bytes-get buf (+ pos 1)) "
                                "tag)) (+ pos 2) (find-param buf (+ pos 1) end tag)))", "PatchVerifyError"),
    ("y4m-hdr", "num-end"): ("(if (>= pos (bytes-length buf)) pos (if (not (is-digit (bytes-get buf pos))) pos "
                             "(num-end buf (+ pos 1) (+ k 1))))", "PatchVerifyError"),
    ("y4m-hdr", "num-val"): ("(if (or (< start 0) (> end (bytes-length buf))) 0 (- (bytes-get buf start) 48))",
                             "PatchVerifyError"),
    ("y4m-hdr", "field"): ("(let [(e (num-end buf pos 0))] (if (< e 0) e (if (<= e pos) -2 (num-val buf pos e))))",
                           "PatchVerifyError"),
    ("y4m", "y4m-w"): (_Y4M_W.format(tag=87), "PatchVerifyError"),
    ("y4m", "y4m-h"): (_Y4M_W.format(tag=72), "PatchVerifyError"),
    ("y4m", "y4m-fn"): ("(if (not (y4m-hdr.magic-ok buf 0)) -1 (let [(lf (y4m-hdr.find-lf buf 10))] (if (< lf 0) -2 "
                        "(let [(p (y4m-hdr.find-param buf 9 lf 70))] (if (< p 0) -6 (y4m-hdr.field buf p lf 58))))))",
                        "PatchVerifyError"),
    ("y4m", "y4m-fd"): ("(if (not (y4m-hdr.magic-ok buf 0)) -1 (let [(lf (y4m-hdr.find-lf buf 10))] (if (< lf 0) -2 "
                        "(let [(p (y4m-hdr.find-param buf 9 lf 70))] (if (< p 0) -6 (let [(e (y4m-hdr.num-end buf p 0))] "
                        "(if (or (<= e p) (>= e lf)) -6 (y4m-hdr.field buf (+ e 1) lf 32))))))))", "PatchVerifyError"),
    ("y4m", "header-end"): ("(if (not (y4m-hdr.magic-ok buf 0)) -1 (let [(lf (y4m-hdr.find-lf buf 10))] "
                            "(if (< lf 0) -2 (+ lf 2))))", "PatchVerifyError"),
    ("y4m", "frame-count"): ("(let [(he (header-end buf))] (- (bytes-length buf) he))", "PatchVerifyError"),
    ("y4m", "frame-start"): ("(let [(he (header-end buf))] (if (< he 0) he (+ he (+ (* k 9) 6))))", "PatchVerifyError"),
    ("y4m", "frame"): ("(let [(s (frame-start buf k))] (if (< s 0) (bytes-slice buf 0 0) (bytes-slice buf s (+ s 3))))",
                       "PatchVerifyError"),
    ("y4m", "luma"): ("(let [(s (frame-start buf k)) (w (y4m-w buf)) (h (y4m-h buf))] (if (< s 0) (bytes-slice buf 0 0) "
                      "(bytes-slice buf s (+ s (* w h)))))", "PatchVerifyError"),
    ("y4m", "dec"): ("(bytes-make 10 48)", "PatchNotProved"),
    ("y4m", "frames-out"): ("(if (>= pos (bytes-length buf)) (bytes-slice buf 0 0) (bytes-concat (bytes-make 6 10) "
                            "(frames-out buf fs (bytes-length buf))))", "PatchNotProved"),
    ("y4m", "encode"): ("(bytes-concat (dec w) (dec h))", "PatchNotProved"),
}

BYTE_IS = ("(def-shell byte-is [buf: bytes j: int v: int] -> bool (pre (and (>= j 0) (< j (bytes-length buf)))) "
           "(post (= result (= (bytes-get buf j) v))) ?byte-is-body)")
MAGIC_OK_REFINE = ("(if (>= i 10) true (if (>= i (bytes-length buf)) false (if (byte-is buf i (magic-byte i)) "
                   "(magic-ok buf (+ i 1)) false)))\n" + BYTE_IS + "\n")
NUM_VAL_VACUOUS = ("(if (or (< start 0) (> end (bytes-length buf))) 0 (num-val-ok buf start end))\n"
                   "(def-shell num-val-ok [buf: bytes start: int end: int] -> int "
                   "(pre (and (< start end) (<= end (+ start 9)))) "
                   "(post (and (>= result 0) (< result 1000000000))) ?num-val-ok-body)\n")


def _holes(d: Path, *args: str, docs: Path | None = None, extra_env: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if docs is not None:
        env["LLMLL_DOCS"] = str(docs)
    env.update(extra_env or {})
    return subprocess.run(["python3", "-I", str(IMAGE_TOOLS / "holes.py"), "--dir", str(d), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_S, env=env)


def _holed_copy(d: Path) -> Path:
    d.mkdir(parents=True)
    shutil.copy(IMAGE / "CONTRACTS.md", d / "CONTRACTS.md")
    shutil.copytree(IMAGE / "holed", d / "holed")
    return d


def _open(sb: Path, module: str) -> dict[str, str]:
    return holes.open_holes(json.loads((sb / f"{module}.ast.json").read_text())["statements"])


def _log(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()] if path.exists() else []


def _result(p: subprocess.CompletedProcess) -> str | None:
    for ln in p.stdout.splitlines():
        if ln.startswith("{"):
            return json.loads(ln).get("result")
    return None


def _refute(d: Path, module: str, fn: str, base: Path | None) -> dict:
    """One S4 case: a sandbox of FN and a try of its refuting body."""
    sb = d / "sb" / fn
    args = ["sandbox", module, fn, "--at", str(sb)] + (["--base", str(base)] if base else [])
    s = _holes(d, *args)
    if s.returncode != 0:
        return {"sandbox": s.returncode, "out": s.stdout + s.stderr}
    before = _open(sb, module)
    text = (sb / f"{module}.llmll").read_text()
    body = d / f"body-{fn}.sexp"
    body.write_text(REFUTING[(module, fn)][0] + "\n")
    t = _holes(d, "try", module, fn, str(body), str(sb), "--agent", "s4")
    return {"sandbox": 0, "exit": t.returncode, "result": _result(t), "out": t.stdout + t.stderr,
            "same_holes": _open(sb, module) == before, "same_text": (sb / f"{module}.llmll").read_text() == text,
            "holes": len(before)}


@pytest.fixture(scope="module")
def y4m_import_base(tmp_path_factory):
    """`holes.py base y4m BASE`: the imports of y4m (y4m-hdr, the skeleton until
    step 4, then the filled root), verified once per session."""
    base = tmp_path_factory.mktemp("y4m-base") / "base"
    p = _tool("holes.py", "base", "y4m", str(base))
    assert p.returncode == 0, p.stdout + p.stderr
    assert (base / "y4m-hdr.llmll.verified.json").exists()
    return base


@pytest.fixture(scope="module")
def y4m_refutations(tmp_path_factory, y4m_import_base):
    """The 12 y4m sandbox --base + try pairs of S4, in a 3-worker pool, each in
    its own sandbox (A4)."""
    d = _holed_copy(tmp_path_factory.mktemp("y4m-s4") / "lib")
    fns = [fn for (m, fn) in REFUTING if m == "y4m"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        got = list(pool.map(lambda fn: _refute(d, "y4m", fn, y4m_import_base), fns))
    return dict(zip(fns, got))


@needs_solver
@pytest.mark.parametrize("module,fn", list(REFUTING), ids=[f"{m}.{f}" for m, f in REFUTING])
def test_s4_refuting_body_is_rejected(module, fn, tmp_path, request):
    """S4. Every Y4M contract rejects a plausible wrong body before any right
    body exists: `try` exits 1 with the table's verdict (PatchVerifyError, or
    PatchNotProved where the check depends on an abstracted bytes result), and
    the sandbox keeps every hole and its source."""
    if module == "y4m":
        r = request.getfixturevalue("y4m_refutations")[fn]
    else:
        r = _refute(_holed_copy(tmp_path / "lib"), module, fn, None)
    assert r["sandbox"] == 0, r["out"]
    assert (r["exit"], r["result"]) == (1, REFUTING[(module, fn)][1]), r["out"]
    assert r["same_holes"] and r["same_text"], r["out"]
    assert r["holes"] == (13 if module == "y4m-hdr" else 12)


@needs_solver
def test_s5_attempts_count_across_sandboxes(tmp_path):
    """S5. Attempt numbers count per (module, fn) across sandboxes: a second
    sandbox of is-digit continues at attempt 3 after the first is merged. A
    rejected try keeps the token. `--at` an existing path and `--base` without
    the imports are tool errors."""
    d = _holed_copy(tmp_path / "lib")
    s = _holes(d, "sandbox", "y4m-hdr", "is-digit")
    assert s.returncode == 0, s.stdout + s.stderr
    assert s.stdout.splitlines()[0] == "work/swarm/y4m-hdr/is-digit-r1"
    sb = d / "work/swarm/y4m-hdr/is-digit-r1"
    wrong, right = tmp_path / "wrong.sexp", tmp_path / "right.sexp"
    wrong.write_text(REFUTING[("y4m-hdr", "is-digit")][0] + "\n")
    right.write_text("(and (>= b 48) (<= b 57))\n")
    token = json.loads((sb / "checkout-is-digit.json").read_text())["token"]
    t1 = _holes(d, "try", "y4m-hdr", "is-digit", str(wrong), "work/swarm/y4m-hdr/is-digit-r1", "--agent", "a1")
    assert t1.returncode == 1, t1.stdout + t1.stderr
    t2 = _holes(d, "try", "y4m-hdr", "is-digit", str(right), "work/swarm/y4m-hdr/is-digit-r1", "--agent", "a1")
    assert t2.returncode == 0, t2.stdout + t2.stderr
    reqs = sorted(sb.glob("req-is-digit-*.json"))
    assert [json.loads(r.read_text())["token"] for r in reqs] == [token, token]
    recs = _log(sb / "log.jsonl")
    assert [(r["attempt"], r["result"], r["phase"], r["agent"]) for r in recs] == [
        (1, "PatchVerifyError", "swarm", "a1"), (2, "PatchSuccess", "swarm", "a1")]
    m = _holes(d, "merge", "work/swarm/y4m-hdr/is-digit-r1")
    assert m.returncode == 0, m.stdout + m.stderr
    s2 = _holes(d, "sandbox", "y4m-hdr", "is-digit")
    assert s2.returncode == 0 and s2.stdout.splitlines()[0] == "work/swarm/y4m-hdr/is-digit-r2", s2.stdout + s2.stderr
    t3 = _holes(d, "try", "y4m-hdr", "is-digit", str(wrong), "work/swarm/y4m-hdr/is-digit-r2", "--agent", "a2")
    assert t3.returncode == 1
    assert [r["attempt"] for r in _log(d / "work/swarm/y4m-hdr/is-digit-r2/log.jsonl")] == [3]
    at = _holes(d, "sandbox", "y4m-hdr", "is-digit", "--at", "work/swarm/y4m-hdr/is-digit-r1")
    assert at.returncode == 2, at.stdout + at.stderr
    (tmp_path / "empty").mkdir()
    nb = _holes(d, "sandbox", "y4m", "y4m-w", "--at", str(tmp_path / "nb"), "--base", str(tmp_path / "empty"))
    assert nb.returncode == 2 and "y4m-hdr" in nb.stderr, nb.stdout + nb.stderr


@needs_solver
def test_s7_refine_splits_a_hole(tmp_path):
    """S7. The measured refine of magic-ok spawns byte-is at depth 1
    (/statements/14/body), whose fill closes the subtree; the sandbox source
    emits the patched JSON-AST, the log keeps the spawn's literal post, and
    `accept` writes the refine fragment. A vacuous sub-contract is refused by
    llmll and leaves the sandbox as it was."""
    d = _holed_copy(tmp_path / "lib")
    assert _holes(d, "sandbox", "y4m-hdr", "magic-ok").returncode == 0
    sbr = "work/swarm/y4m-hdr/magic-ok-r1"
    sb = d / sbr
    req = tmp_path / "refine.sexp"
    req.write_text(MAGIC_OK_REFINE)
    r = _holes(d, "refine", "y4m-hdr", "magic-ok", str(req), sbr, "--agent", "r1")
    assert r.returncode == 0 and _result(r) == "PatchSuccess", r.stdout + r.stderr
    st = _holes(d, "status", sbr)
    assert st.returncode == 1 and "?byte-is-body byte-is depth 1 /statements/14/body" in st.stdout, st.stdout
    hs = subprocess.run([*holes.llmll_cmd(), "--json", "holes", "y4m-hdr.ast.json"], cwd=sb,
                        capture_output=True, text=True, timeout=TIMEOUT_S)
    listed = json.loads(next(ln for ln in hs.stdout.splitlines() if ln.startswith("[")))
    assert len(listed) == 13
    assert {"message": "hole: ?byte-is-body", "pointer": "/statements/14/body"}.items() <= \
        next(h for h in listed if h["pointer"] == "/statements/14/body").items()
    assert _holes(d, "checkout", "y4m-hdr", "byte-is", sbr).returncode == 0
    body = tmp_path / "byte-is.sexp"
    body.write_text("(= (bytes-get buf j) v)\n")
    t = _holes(d, "try", "y4m-hdr", "byte-is", str(body), sbr, "--agent", "r1")
    assert t.returncode == 0, t.stdout + t.stderr
    assert _holes(d, "status", sbr).returncode == 0
    assert holes._same_statements((sb / "y4m-hdr.llmll").read_text(), "y4m-hdr", sb)
    ref = [x for x in _log(sb / "log.jsonl") if x["op"] == "refine"]
    assert len(ref) == 1 and ref[0]["spawns"][0]["post"] == "(= result (= (bytes-get buf j) v))"
    a = _holes(d, "accept", "y4m-hdr", "magic-ok", sbr)
    assert a.returncode == 0, a.stdout + a.stderr
    part = (d / "work/parts/y4m-hdr/magic-ok.sexp").read_text().splitlines()
    assert part[0] == ";; ?magic-ok-body refine" and ";; spawn" in part and ";; ?byte-is-body" in part
    assert part.index(";; spawn") < part.index(";; ?byte-is-body")

    assert _holes(d, "sandbox", "y4m-hdr", "num-val").returncode == 0
    sbv = d / "work/swarm/y4m-hdr/num-val-r1"
    text = (sbv / "y4m-hdr.llmll").read_text()
    vac = tmp_path / "vacuous.sexp"
    vac.write_text(NUM_VAL_VACUOUS)
    v = _holes(d, "refine", "y4m-hdr", "num-val", str(vac), "work/swarm/y4m-hdr/num-val-r1", "--agent", "r2")
    assert v.returncode == 1 and _result(v) == "PatchApplyError" and "vacuous" in v.stdout, v.stdout + v.stderr
    assert len(_open(sbv, "y4m-hdr")) == 13 and (sbv / "y4m-hdr.llmll").read_text() == text

    # The unfaithful case (A8): a stub llmll reports body_faithful false in
    # every refine response. refine must exit 1 with RefineNotFaithful,
    # leave the sandbox's source and JSON-AST byte-identical, check
    # magic-ok out again under a new token and list its hole again; a later
    # real refine with that token succeeds.
    assert _holes(d, "sandbox", "y4m-hdr", "magic-ok").returncode == 0
    sbu_rel = "work/swarm/y4m-hdr/magic-ok-r2"
    sbu = d / sbu_rel
    before = {n: (sbu / n).read_bytes() for n in ("y4m-hdr.llmll", "y4m-hdr.ast.json")}
    tok0 = holes._token(sbu, "magic-ok")
    stub = {"LLMLL_BIN": f"python3 -I {UNFAITHFUL}", "ADV_REAL_LLMLL": " ".join(holes.llmll_cmd())}
    u = _holes(d, "refine", "y4m-hdr", "magic-ok", str(req), sbu_rel, "--agent", "r3", extra_env=stub)
    assert u.returncode == 1 and _result(u) == "RefineNotFaithful", u.stdout + u.stderr
    assert {n: (sbu / n).read_bytes() for n in before} == before
    tok1 = holes._token(sbu, "magic-ok")
    assert tok1 != tok0
    stu = _holes(d, "status", sbu_rel)
    assert stu.returncode == 1 and "?magic-ok-body magic-ok depth 0" in stu.stdout, stu.stdout
    assert [x["result"] for x in _log(sbu / "log.jsonl") if x["op"] == "refine"] == ["RefineNotFaithful"]
    ok = _holes(d, "refine", "y4m-hdr", "magic-ok", str(req), sbu_rel, "--agent", "r3")
    assert ok.returncode == 0 and _result(ok) == "PatchSuccess", ok.stdout + ok.stderr


@needs_solver
def test_s8_split_depth_cap_and_def_parent(tmp_path):
    """S8. `refine` refuses, before it calls llmll (exit 2, log unchanged): a
    hole at depth 2 (`depth cap 2`), a `def` parent, and more than 3 new
    functions."""
    d = _holed_copy(tmp_path / "lib")
    assert _holes(d, "sandbox", "y4m-hdr", "magic-ok").returncode == 0
    sbr = "work/swarm/y4m-hdr/magic-ok-r1"
    sb = d / sbr
    req = tmp_path / "refine.sexp"
    req.write_text(MAGIC_OK_REFINE)
    assert _holes(d, "refine", "y4m-hdr", "magic-ok", str(req), sbr, "--agent", "r1").returncode == 0
    meta = json.loads((sb / "meta.json").read_text())
    meta["depths"]["byte-is"] = 2
    (sb / "meta.json").write_text(json.dumps(meta))
    log = (sb / "log.jsonl").read_text()
    sub = tmp_path / "sub.sexp"
    sub.write_text("(byte-is2 buf j v)\n(def-shell byte-is2 [buf: bytes j: int v: int] -> bool "
                   "(pre (and (>= j 0) (< j (bytes-length buf)))) (post (= result (= (bytes-get buf j) v))) "
                   "?byte-is2-body)\n")
    p = _holes(d, "refine", "y4m-hdr", "byte-is", str(sub), sbr, "--agent", "r1")
    assert p.returncode == 2 and "depth cap 2" in p.stderr, p.stdout + p.stderr
    assert (sb / "log.jsonl").read_text() == log
    assert _holes(d, "sandbox", "y4m-hdr", "is-digit").returncode == 0
    dig = tmp_path / "dig.sexp"
    dig.write_text("(dig-p b)\n(def-shell dig-p [b: int] -> bool (pre (and (>= b 0) (<= b 255))) "
                   "(post (= result (and (>= b 48) (<= b 57)))) ?dig-p-body)\n")
    p = _holes(d, "refine", "y4m-hdr", "is-digit", str(dig), "work/swarm/y4m-hdr/is-digit-r1", "--agent", "r2")
    assert p.returncode == 2 and "def" in p.stderr, p.stdout + p.stderr
    assert not (d / "work/swarm/y4m-hdr/is-digit-r1/log.jsonl").exists()
    assert _holes(d, "sandbox", "y4m-hdr", "find-lf").returncode == 0
    four = "(if (f1 buf i) (f2 buf i) (if (f3 buf i) (f4 buf i) -1))\n" + "".join(
        f"(def-shell f{k} [buf: bytes i: int] -> int (post (= result i)) ?f{k}-body)\n" for k in range(1, 5))
    many = tmp_path / "four.sexp"
    many.write_text(four)
    p = _holes(d, "refine", "y4m-hdr", "find-lf", str(many), "work/swarm/y4m-hdr/find-lf-r1", "--agent", "r3")
    assert p.returncode == 2 and "4 new functions" in p.stderr, p.stdout + p.stderr


def _fake_sandbox(d: Path, module: str, fn: str, name: str, records: list[dict]) -> Path:
    sb = d / "work" / "swarm" / module / name
    sb.mkdir(parents=True)
    (sb / "meta.json").write_text(json.dumps({"module": module, "root": fn, "depths": {fn: 0},
                                              "parents": {fn: None}, "attempt_base": {fn: 0}}))
    (sb / "log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    return sb


def test_s9_merge_once_and_notes(tmp_path):
    """S9. `merge` never appends a sandbox's records twice: a second merge with
    nothing new exits 2 and leaves fills/hole-log.jsonl unchanged. `note`
    appends one note record; `merge-all` merges exactly the unmerged sandbox."""
    d = _holed_copy(tmp_path / "lib")
    rec = {"module": "y4m-hdr", "fn": "is-digit", "root": "is-digit", "phase": "swarm", "op": "patch",
           "attempt": 1, "result": "PatchVerifyError", "body": "x", "sandbox": "is-digit-r1",
           "diagnostics": [{"message": f"see {d}/work/swarm/y4m-hdr/is-digit-r1/req.json"}]}
    _fake_sandbox(d, "y4m-hdr", "is-digit", "is-digit-r1", [rec])
    log = d / "fills" / "hole-log.jsonl"
    m1 = _holes(d, "merge", "work/swarm/y4m-hdr/is-digit-r1")
    assert m1.returncode == 0, m1.stdout + m1.stderr
    once = log.read_text()
    assert len(_log(log)) == 1 and str(d) not in once and "$REPO/work/swarm/y4m-hdr/is-digit-r1" in once
    m2 = _holes(d, "merge", "work/swarm/y4m-hdr/is-digit-r1")
    assert m2.returncode == 2 and log.read_text() == once, m2.stdout + m2.stderr
    n = _holes(d, "note", "y4m-hdr", "is-digit", "--phase", "crosscheck", "--result", "CrossCheckFailed",
               "--detail", "x")
    assert n.returncode == 0, n.stdout + n.stderr
    recs = _log(log)
    assert len(recs) == 2 and recs[-1]["op"] == "note" and recs[-1]["detail"] == "x"
    assert recs[-1]["attempt"] is None and recs[-1]["phase"] == "crosscheck"
    _fake_sandbox(d, "y4m-hdr", "acc-digit", "acc-digit-r1", [{**rec, "fn": "acc-digit", "root": "acc-digit",
                                                                "sandbox": "acc-digit-r1"}])
    ma = _holes(d, "merge-all", "y4m-hdr")
    assert ma.returncode == 0, ma.stdout + ma.stderr
    assert ma.stdout.strip() == "merge: work/swarm/y4m-hdr/acc-digit-r1: 1 records"
    assert [r["fn"] for r in _log(log)] == ["is-digit", "is-digit", "acc-digit"]


def test_s10_requests_carry_the_right_ops(tmp_path):
    """S10. `try` sends a `test` op (the hole node at P) before its `replace`;
    `refine` sends `replace` and then only `add /statements/-`; `apply` sends
    the same `test` op as `try`."""
    d = tmp_path / "lib"
    shutil.copytree(TOY, d)
    assert _holes(d, "sandbox", "toy", "inc").returncode == 0
    p = _holes(d, "try", "toy", "inc", "bodies/inc.sexp", "work/swarm/toy/inc-r1", "--agent", "x", "--dry-run")
    assert p.returncode == 0, p.stdout + p.stderr
    req = json.loads(p.stdout)
    assert req["patch"][0] == {"op": "test", "path": "/statements/1/body",
                               "value": {"kind": "hole-named", "name": "inc-body"}}
    assert req["patch"][1]["op"] == "replace" and req["patch"][1]["path"] == "/statements/1/body"
    assert len(req["patch"]) == 2 and not _log(d / "work/swarm/toy/inc-r1/log.jsonl")
    assert _holes(d, "sandbox", "toy", "ok3").returncode == 0
    p = _holes(d, "refine", "toy", "ok3", "bodies/ok3-refine.sexp", "work/swarm/toy/ok3-r1", "--agent", "y",
               "--dry-run")
    assert p.returncode == 0, p.stdout + p.stderr
    ops = json.loads(p.stdout)["patch"]
    assert ops[0]["op"] == "replace" and ops[0]["path"] == "/statements/2/body"
    assert [(o["op"], o["path"]) for o in ops[1:]] == [("add", "/statements/-")]
    assert ops[1]["value"]["name"] == "is-three"
    one = tmp_path / "one"
    (one / "holed").mkdir(parents=True)
    (one / "holed" / "one.llmll").write_text(
        "(module one\n  (export inc)\n  (def inc [x: int] -> int\n    (pre (>= x 0))\n"
        "    (post (= result (+ x 1)))\n    ?inc-body))\n")
    (one / "fills").mkdir()
    (one / "fills" / "one.sexp").write_text(";; one patch entry\n;; ?inc-body\n(+ x 1)\n")
    a = _holes(one, "apply", "one", "work/apply/one", "--dry-run")
    assert a.returncode == 0, a.stdout + a.stderr
    sent = json.loads((one / "work/apply/one/requests/1.json").read_text())["patch"]
    assert sent[0] == {"op": "test", "path": "/statements/1/body",
                       "value": {"kind": "hole-named", "name": "inc-body"}}
    assert sent[1]["op"] == "replace"


def _toy_run(t: Path, docs: Path) -> dict:
    """The S11 witnesses on T, in order; returns the outputs to assert on."""
    def h(*args):
        return _holes(t, *args, docs=docs)

    out = {}
    out["sandbox_inc"] = h("sandbox", "toy", "inc")
    out["brief_inc"] = h("brief", "toy", "inc", "work/swarm/toy/inc-r1", "--agent", "t01")
    out["try_wrong"] = h("try", "toy", "inc", "bodies/inc-wrong.sexp", "work/swarm/toy/inc-r1", "--agent", "t01")
    out["try_inc"] = h("try", "toy", "inc", "bodies/inc.sexp", "work/swarm/toy/inc-r1", "--agent", "t01")
    out["accept_inc"] = h("accept", "toy", "inc", "work/swarm/toy/inc-r1")
    out["sandbox_ok3"] = h("sandbox", "toy", "ok3")
    out["brief_ok3"] = h("brief", "toy", "ok3", "work/swarm/toy/ok3-r1", "--agent", "t02")
    out["refine"] = h("refine", "toy", "ok3", "bodies/ok3-refine.sexp", "work/swarm/toy/ok3-r1", "--agent", "t02")
    out["status_open"] = h("status", "work/swarm/toy/ok3-r1")
    out["checkout"] = h("checkout", "toy", "is-three", "work/swarm/toy/ok3-r1")
    out["try_three"] = h("try", "toy", "is-three", "bodies/is-three.sexp", "work/swarm/toy/ok3-r1", "--agent", "t02")
    out["status_done"] = h("status", "work/swarm/toy/ok3-r1")
    out["accept_ok3"] = h("accept", "toy", "ok3", "work/swarm/toy/ok3-r1")
    out["assemble"] = h("assemble", "toy")
    out["apply"] = h("apply", "toy", "work/apply/toy", "--log", "fills/hole-log.jsonl", "--install")
    out["refill"] = h("refill", "toy")
    out["splits"] = h("splits", "toy")
    out["report"] = h("report")
    out["audit"] = h("audit", "toy")
    return out


def _edit_log(t: Path, change) -> None:
    path = t / "fills" / "hole-log.jsonl"
    recs = change(_log(path))
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in recs))


@needs_solver
def test_s11_toy_module_end_to_end(tmp_path, monkeypatch, capsys):
    """S11. The whole workflow on the toy module: sandbox, brief,
    try (rejected, then accepted), accept, refine, checkout of the split hole,
    try, accept, assemble, apply --log --install, refill, splits, report,
    audit. No machine path reaches the saved brief or the log. Each audit
    check (a) to (f) fails once on a copy, and `apply` refuses a generated
    text that does not emit the patched JSON-AST."""
    t = tmp_path / "T"
    shutil.copytree(TOY, t)
    docs = tmp_path / "llmll-docs"
    docs.mkdir()
    o = _toy_run(t, docs)
    assert o["sandbox_inc"].returncode == 0, o["sandbox_inc"].stderr
    assert o["sandbox_inc"].stdout.splitlines()[0] == "work/swarm/toy/inc-r1"
    assert o["brief_inc"].returncode == 0, o["brief_inc"].stderr
    saved = (t / "fills/briefs/toy/inc-r1.txt").read_text()
    assert "$REPO" in saved and "$LLMLL_BIN" in saved and "$LLMLL_DOCS/LLMLL.md" in saved
    for s in ("/Volumes/", "/Users/", "/var/", "/private/", str(t), str(t.resolve())):
        assert s not in saved, s
    block = saved.split(holes.CONTRACT_BEGIN)[1].split(holes.CONTRACT_END)[0]
    assert "fills/toy.sexp" in block and "From `examples/" not in block
    printed = (saved.replace("$LLMLL_DOCS", str(docs)).replace("$LLMLL_BIN", " ".join(holes.llmll_cmd()))
               .replace("$REPO", str(t)))
    assert printed == o["brief_inc"].stdout
    assert (o["try_wrong"].returncode, _result(o["try_wrong"])) == (1, "PatchVerifyError")
    assert o["try_inc"].returncode == 0, o["try_inc"].stdout + o["try_inc"].stderr
    assert o["accept_inc"].returncode == 0, o["accept_inc"].stderr
    assert o["refine"].returncode == 0 and _result(o["refine"]) == "PatchSuccess", o["refine"].stdout
    assert o["status_open"].returncode == 1 and "is-three depth 1" in o["status_open"].stdout
    assert o["checkout"].returncode == 0, o["checkout"].stderr
    assert o["try_three"].returncode == 0, o["try_three"].stdout + o["try_three"].stderr
    assert o["status_done"].returncode == 0
    assert o["accept_ok3"].returncode == 0, o["accept_ok3"].stderr
    assert o["assemble"].returncode == 0, o["assemble"].stderr
    heads = [ln for ln in (t / "fills/toy.sexp").read_text().splitlines()
             if ln.startswith(";; ?") or ln == ";; spawn"]
    assert heads == [";; ?inc-body", ";; ?ok3-body refine", ";; spawn", ";; ?is-three-body"]
    assert o["apply"].returncode == 0, o["apply"].stdout + o["apply"].stderr
    assert (t / "toy.llmll").read_text().startswith(";; GENERATED by tools/holes.py")
    log = _log(t / "fills/hole-log.jsonl")
    ap = [r for r in log if r["phase"] == "apply"]
    assert len(ap) == 3 and {r["apply_run"] for r in ap} == {1} and {r["result"] for r in ap} == {"PatchSuccess"}
    assert o["refill"].returncode == 0, o["refill"].stdout + o["refill"].stderr
    assert o["splits"].stdout.strip() == "split: toy.is-three ok3 1"
    assert o["report"].returncode == 0
    rows = [ln for ln in (t / "fills/HOLES.md").read_text().splitlines() if ln.startswith("| toy |")]
    assert [r.split(" | ")[1] for r in rows] == ["inc", "ok3", "is-three"]
    assert "is-three" in rows[1] and "(= result (= (bytes-get buf j) 3))" in rows[1]
    assert o["audit"].returncode == 0, o["audit"].stdout + o["audit"].stderr
    raw = (t / "fills/hole-log.jsonl").read_text()
    for s in {str(t), str(t.resolve()), str(tmp_path), str(tmp_path.resolve())}:
        assert s not in raw, s

    def swarm(recs, fn):
        return [r for r in recs if r["phase"] == "swarm" and r["fn"] == fn]

    def a(recs):
        recs.remove(next(r for r in recs if r["phase"] == "apply"))
        return recs

    def b(recs):
        swarm(recs, "inc")[-1]["body"] = "(+ 1 x)"
        return recs

    def c(recs):
        swarm(recs, "inc")[1]["attempt"] = 1
        return recs

    def dd(recs):
        for r in swarm(recs, "ok3"):
            r["agent"] = "t01"
        return recs

    def f(recs):
        next(r for r in recs if r["op"] == "refine" and r["phase"] == "swarm")["spawns"][0]["post"] = "(= result true)"
        return recs

    cases = {"a": a, "b": b, "c": c, "d": dd, "e": None, "f": f}
    for letter, change in cases.items():
        cp = tmp_path / f"audit-{letter}"
        shutil.copytree(t, cp)
        if change is None:
            brief = cp / "fills/briefs/toy/ok3-r1.txt"
            _edit(brief, holes.CONTRACT_END + "\n", holes.CONTRACT_END + "\nsee pnmhdr.llmll\n")
        else:
            _edit_log(cp, change)
        p = _holes(cp, "audit", "toy")
        assert p.returncode == 1 and p.stdout.startswith(f"audit: ({letter}"), (letter, p.stdout + p.stderr)

    orig = holes.render_module

    def bad(skeleton, entries):
        entries = [dict(e) for e in entries]
        entries[-1]["body"] = entries[-1]["body"][:-1]
        return orig(skeleton, entries)

    monkeypatch.setattr(holes, "render_module", bad)
    capsys.readouterr()
    rc = holes.main(["--dir", str(t), "apply", "toy", str(tmp_path / "W")])
    err = capsys.readouterr().err
    assert rc == 1 and "generated text differs from the patched JSON-AST" in err, err


CONTRACT_ENTRY_LINE = ("- pre:", "- post:", "- sig:")


def test_s12_audit_brief_ignores_the_contract_block(tmp_path):
    """S12. The forbidden strings are checked outside the
    contract block only, and (e3) outside the checkout block too: the
    is-digit brief, whose intro names fills/y4m-hdr.sexp, passes; with
    pnmhdr.llmll after the block it fails (e2), with examples/ inside the
    block (e1). A num-end brief whose checkout text holds is-digit's post
    passes with is-digit's body in the log, and fails (e3) when that body is
    appended after the retry header. render_entry keeps every pre, post and
    sig line of the 25 Y4M functions."""
    co = json.dumps({"pointer": holes.hole_pointer(IMAGE, "y4m-hdr", "is-digit"), "token": "t"})
    text = holes.render_brief(IMAGE, "y4m-hdr", "is-digit", "work/swarm/y4m-hdr/is-digit-r1", "t01", co)
    block = text.split(holes.CONTRACT_BEGIN)[1].split(holes.CONTRACT_END)[0]
    assert "fills/y4m-hdr.sexp" in block and "examples/" not in block
    assert holes.audit_brief(IMAGE, "y4m-hdr", "is-digit", text) is None
    bad = text.replace(holes.CONTRACT_END + "\n", holes.CONTRACT_END + "\nsee pnmhdr.llmll\n")
    assert (holes.audit_brief(IMAGE, "y4m-hdr", "is-digit", bad) or "").startswith("(e2)")
    bad = text.replace(holes.CONTRACT_END + "\n", "from examples/y4m\n" + holes.CONTRACT_END + "\n")
    assert (holes.audit_brief(IMAGE, "y4m-hdr", "is-digit", bad) or "").startswith("(e1)")

    d = _holed_copy(tmp_path / "lib")
    body = "(and (>= b 48) (<= b 57))"
    (d / "fills").mkdir()
    (d / "fills" / "hole-log.jsonl").write_text(json.dumps(
        {"module": "y4m-hdr", "fn": "is-digit", "root": "is-digit", "phase": "swarm", "op": "patch",
         "attempt": 1, "result": "PatchSuccess", "body": body}) + "\n")
    co = json.dumps({"pointer": holes.hole_pointer(d, "y4m-hdr", "num-end"), "token": "t",
                     "available_functions": [{"name": "is-digit", "post": f"(= result {body})"}]})
    ok = holes.render_brief(d, "y4m-hdr", "num-end", "work/swarm/y4m-hdr/num-end-r1", "t05", co)
    assert body in ok and holes.audit_brief(d, "y4m-hdr", "num-end", ok) is None
    leak = holes.render_brief(d, "y4m-hdr", "num-end", "work/swarm/y4m-hdr/num-end-r1", "t05", co,
                              retry=f"- attempt 1 on num-end (patch): PatchVerifyError\n    {body}")
    assert holes.RETRY_HEADER in leak
    assert (holes.audit_brief(d, "y4m-hdr", "num-end", leak) or "").startswith("(e3)")

    lines = (IMAGE / "CONTRACTS.md").read_text().splitlines()
    n = 0
    for module in Y4M:
        sec = holes._section(IMAGE, module)
        for fn in holes.skeleton_fns(IMAGE, module):
            entry = holes.render_entry(IMAGE, module, fn).splitlines()
            k = sec.index(f"### {fn}")
            want = [ln for ln in sec[k + 1:k + 6] if ln.startswith(CONTRACT_ENTRY_LINE)]
            assert len(want) == 3 and all(w in lines for w in want)
            assert all(w in entry for w in want), (module, fn)
            n += 1
    assert n == 25


def machine_path_files(root: Path) -> list[Path]:
    """Every file under ROOT/holed/ and ROOT/fills/ that holds a machine path."""
    hits = []
    for sub in ("holed", "fills"):
        for f in sorted((root / sub).rglob("*")) if (root / sub).exists() else []:
            if f.is_file() and any(s in f.read_text(errors="replace") for s in FORBIDDEN_PATHS):
                hits.append(f)
    return hits


def test_s13_no_machine_paths_in_committed_hole_files(tmp_path):
    """S13. No committed file under holed/ or fills/ holds
    /Volumes/, /Users/ or llmll-worktrees; the check finds one that does; and
    scrub maps the repository root to $REPO."""
    assert machine_path_files(IMAGE) == []
    f = tmp_path / "fills" / "briefs" / "x" / "y.txt"
    f.parent.mkdir(parents=True)
    f.write_text("read /Users/a/b\n")
    assert machine_path_files(tmp_path) == [f]
    assert holes.scrub(f"{IMAGE}/work/swarm/a", IMAGE) == "$REPO/work/swarm/a"


# ---------------------------------------------------------------------------
# Step 3: the ffmpeg harness (tools/y4mff.py), the sentinel table and ffmpeg
# in CI. ffmpeg is the oracle for valid streams; the header-level cases it
# cannot judge are the fixed rows of SENTINELS, each citing its CONTRACTS.md
# clause.

import y4mff  # noqa: E402

FIXTURES_2 = Path(__file__).resolve().parent / "fixtures" / "image_lib_2"
FFSTUB = FIXTURES_2 / "ffstub.py"
C420P10 = FIXTURES_2 / "c420p10-2x2-2frames.y4m"


def P(n: int) -> bytes:
    return bytes(range(n))


# (name, input bytes, [(function, extra args, exact value)], the CONTRACTS.md
# clause the row follows from). T22 is step 1's finding (the -7 clause for
# ffmpeg's 10-bit C420p10, measured on a real ffmpeg stream).
SENTINELS = [
    ("T01 bad-magic", b"YUV4MPEG3 W2 H2 F1:1\n",
     [("y4m-w", [], -1), ("header-end", [], -1)],
     "`-1` not a YUV4MPEG2 stream"),
    ("T02 no-lf", b"YUV4MPEG2 W2 H2 F1:1",
     [("y4m-w", [], -2), ("header-end", [], -2)],
     "`-2` a malformed header (no LF;"),
    ("T03 width-not-a-number", b"YUV4MPEG2 W2x H2 F1:1\n",
     [("y4m-w", [], -2), ("y4m-h", [], 2), ("y4m-fn", [], 1), ("header-end", [], -2)],
     "or followed by a byte other than a space or the LF"),
    ("T04 ten-digit-width", b"YUV4MPEG2 W1234567890 H2 F1:1\n",
     [("y4m-w", [], -3), ("header-end", [], -3)],
     "`-3` a `W` or `H` value of ten or more digits"),
    ("T05 ten-digit-height", b"YUV4MPEG2 W2 H0000000001 F1:1\n",
     [("y4m-w", [], 2), ("y4m-h", [], -3)],
     "`-3` a `W` or `H` value of ten or more digits"),
    ("T06 nine-digit-width", b"YUV4MPEG2 W000000002 H1 F1:1\n" + b"FRAME\n" + P(4),
     [("y4m-w", [], 2), ("header-end", [], 29), ("frame-count", [], 1), ("frame-start", [0], 35)],
     "at most 9 digits in all"),
    ("T07 no-width", b"YUV4MPEG2 H2 F1:1\n",
     [("y4m-w", [], -4), ("header-end", [], -4)],
     "`-4` no `W` or no `H`"),
    ("T08 width-0", b"YUV4MPEG2 W0 H2 F1:1\n",
     [("y4m-w", [], -5), ("header-end", [], -5)],
     "`-5` a width or height of 0"),
    ("T09 no-rate", b"YUV4MPEG2 W2 H2\n",
     [("y4m-fn", [], -6), ("header-end", [], -6)],
     "`-6` no `F`"),
    ("T10 rate-no-colon", b"YUV4MPEG2 W2 H2 F30\n",
     [("y4m-fn", [], -6), ("y4m-fd", [], -6)],
     "an `F` that is not `<n>:<d>`"),
    ("T11 rate-zero-den", b"YUV4MPEG2 W2 H2 F30:0\n",
     [("y4m-fn", [], 30), ("y4m-fd", [], -6)],
     "with `n`, `d` in `1..999999999`"),
    ("T12 c444", b"YUV4MPEG2 W2 H2 F1:1 C444\n",
     [("header-end", [], -7)],
     "`-7` a `C` value that does not start with `420`"),
    ("T13 c42-short", b"YUV4MPEG2 W2 H2 F1:1 C42\n",
     [("header-end", [], -7)],
     "`-7` a `C` value that does not start with `420`"),
    ("T14 above-cap", b"YUV4MPEG2 W16384 H16384 F1:1\n",
     [("y4m-w", [], 16384), ("header-end", [], -8), ("frame-count", [], -8)],
     "`-8` a frame size above the cap 2^28"),
    ("T15 declared-larger-than-file", b"YUV4MPEG2 W8000 H8000 F1:1\nFRAME\n" + bytes(10),
     [("header-end", [], -9), ("frame-start", [0], -9)],
     "makes the size check (`-8`, `-9`) before it returns an offset"),
    ("T16 short-payload", b"YUV4MPEG2 W2 H2 F1:1\nFRAME\n" + bytes(5),
     [("header-end", [], -9)],
     "`-9` the bytes after the header are not a whole number of frames"),
    ("T17 frame-index", b"YUV4MPEG2 W2 H2 F25:1\n" + b"FRAME\n" + P(6),
     [("header-end", [], 22), ("frame-count", [], 1), ("frame-start", [1], -10),
      ("frame-start", [-1], -10), ("frame", [0], [0, 1, 2, 3, 4, 5]), ("luma", [0], [0, 1, 2, 3])],
     "`-10` a frame index out of range"),
    ("T18 bad-marker", b"YUV4MPEG2 W2 H2 F1:1\nFRAMX\n" + bytes(6),
     [("frame-count", [], 1), ("frame-start", [0], -11), ("frame", [0], [])],
     "`-11` a frame marker other than exactly `FRAME` LF"),
    ("T19 frame-param", b"YUV4MPEG2 W2 H2 F1:1\nFRAME Ip\n" + bytes(3),
     [("frame-count", [], 1), ("frame-start", [0], -11)],
     "including frame parameters"),
    ("T20 zero-frames", b"YUV4MPEG2 W3 H3 F1:1 C420\n",
     [("header-end", [], 26), ("frame-count", [], 0), ("frame-start", [0], -10)],
     "-9 unless `(bytes-length buf) - (lf + 1)` is a multiple of `fs + 6`"),
    ("T21 first-wins", b"YUV4MPEG2 W2 H2 F1:1 W5 Ip A1:1 XYSCSS=420JPEG\n" + b"FRAME\n" + P(6),
     [("y4m-w", [], 2), ("header-end", [], 47), ("frame-count", [], 1)],
     "the first occurrence of a tag wins"),
    ("T22 c420p10", C420P10.read_bytes(),
     [("header-end", [], -7), ("frame-count", [], -7)],
     "or that starts with `420p` and a digit"),
]

# The 7x5, 2-frame ffmpeg case. The y4m length is not pinned: it
# depends on the header ffmpeg's version writes; F2 computes it from the LF.
FF_EXPECT_7X5 = {"yuv": 118, "luma": 70, "probe": {"w": 7, "h": 5, "fn": 30000, "fd": 1001, "frames": 2}}

Y4M_EXPORTS = ("y4m-w", "y4m-h", "y4m-fn", "y4m-fd", "header-end", "frame-count", "frame-start",
               "frame", "luma", "dec", "frames-out", "encode")


def _ffmpeg_ci_problem(env, which) -> str | None:
    """A message when the run is in CI (env has CI) and ffmpeg or ffprobe is
    missing: CI must have the Y4M oracle, so no ffmpeg cell may skip there."""
    if env.get("CI") and (which("ffmpeg") is None or which("ffprobe") is None):
        return "CI is set but ffmpeg or ffprobe is not on PATH: the ffmpeg cells would skip"
    return None


def _chroma(n: int) -> int:
    return (n + 1) // 2


def _stub(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", "-I", str(FFSTUB), *args], capture_output=True, text=True,
                          timeout=TIMEOUT_S, env=env)


@pytest.fixture(scope="module")
def ff_gen(tmp_path_factory):
    d = tmp_path_factory.mktemp("ffgen")
    p = _tool("y4mff.py", "gen", str(d))
    return d, p


def test_f1_ffmpeg_is_present_in_ci():
    """F1. In CI (CI set), ffmpeg and ffprobe are on PATH, so the ffmpeg
    cells cannot skip there; the check itself gives a message for a CI with
    no ffmpeg and none outside CI."""
    assert _ffmpeg_ci_problem({"CI": "1"}, lambda n: None) is not None
    assert _ffmpeg_ci_problem({}, lambda n: None) is None
    assert _ffmpeg_ci_problem({"CI": "1"}, lambda n: "/bin/" + n) is None
    problem = _ffmpeg_ci_problem(os.environ, shutil.which)
    assert problem is None, problem


@needs_ffmpeg
def test_f2_gen_writes_ffmpeg_streams(ff_gen):
    """F2. `gen` writes each case's stream, its yuv420p and luma decodes and
    its probe. Every length is computed here from the case's w, h and frames,
    not by the harness; the y4m length from the first LF."""
    d, p = ff_gen
    assert p.returncode == 0, p.stdout + p.stderr
    assert (d / "7x5-2f.yuv").stat().st_size == FF_EXPECT_7X5["yuv"]
    assert (d / "7x5-2f.luma").stat().st_size == FF_EXPECT_7X5["luma"]
    assert json.loads((d / "7x5-2f.json").read_text()) == FF_EXPECT_7X5["probe"]
    for name, w, h, frames, rate in y4mff.FF_CASES:
        fs = w * h + 2 * _chroma(w) * _chroma(h)
        y4m = (d / f"{name}.y4m").read_bytes()
        assert len(y4m) == (y4m.index(b"\n") + 1) + frames * (fs + 6), name
        assert (d / f"{name}.yuv").stat().st_size == frames * fs, name
        assert (d / f"{name}.luma").stat().st_size == frames * w * h, name
        fn, _, fd = rate.partition("/")
        assert json.loads((d / f"{name}.json").read_text()) == {
            "w": w, "h": h, "fn": int(fn), "fd": int(fd or 1), "frames": frames}, name


@needs_ffmpeg
def test_f3_rows_cut_ffmpeg_output(ff_gen, tmp_path):
    """F3. `rows` on gen's output: per case the stream's bytes, the 5 header
    checks against the probe, and frame and luma at each k; frame k is the
    stub's (ffmpeg's) y4m-frame output at k."""
    d, _ = ff_gen
    out = tmp_path / "rows.json"
    p = _tool("y4mff.py", "rows", str(d), str(out))
    assert p.returncode == 0, p.stdout + p.stderr
    rows = json.loads(out.read_text())
    assert [r["name"] for r in rows] == [c[0] for c in y4mff.FF_CASES]
    for r, (name, w, h, frames, _) in zip(rows, y4mff.FF_CASES):
        assert bytes(r["data"]) == (d / f"{name}.y4m").read_bytes()
        probe = json.loads((d / f"{name}.json").read_text())
        checks = r["checks"]
        assert len(checks) == 5 + 2 * frames, name
        assert checks[:5] == [["y4m-w", [], probe["w"]], ["y4m-h", [], probe["h"]], ["y4m-fn", [], probe["fn"]],
                              ["y4m-fd", [], probe["fd"]], ["frame-count", [], probe["frames"]]]
        for k in range(frames):
            f = tmp_path / f"{name}.{k}"
            s = _stub("y4m-frame", str(d / f"{name}.y4m"), str(f), str(k))
            assert s.returncode == 0, s.stderr
            assert checks[5 + 2 * k] == ["frame", [k], list(f.read_bytes())], (name, k)
            assert checks[6 + 2 * k][:2] == ["luma", [k]]
            assert len(checks[6 + 2 * k][2]) == w * h, (name, k)


@needs_ffmpeg
def test_f4_exe_check_passes_a_right_and_fails_a_wrong_tool(tmp_path):
    """F4. `exe` against the ffmpeg stub: every command is the same; with
    FFSTUB_FLIP=1 (the last byte of every output flipped) it fails and names
    the encode of 7x5-2f (found only by decoding the encoded stream)."""
    cmd = f"python3 -I {FFSTUB}"
    m = sum(2 * frames + 2 for _, _, _, frames, _ in y4mff.FF_CASES)
    ok = _tool("y4mff.py", "exe", cmd, str(tmp_path / "ok"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert f"y4mff: exe: {m} of {m} the same" in ok.stdout
    env = {**os.environ, "FFSTUB_FLIP": "1"}
    bad = subprocess.run(["python3", "-I", str(IMAGE_TOOLS / "y4mff.py"), "exe", cmd, str(tmp_path / "bad")],
                         capture_output=True, text=True, timeout=TIMEOUT_S, env=env)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "7x5-2f" in bad.stdout
    assert "DIFFERENT: 7x5-2f y4m-encode" in bad.stdout.splitlines()


def test_f5_checks_text(tmp_path):
    """F5. `checks` writes one LLMLL check per (row, check), named by the row
    and the function, with the args only when there are any (no ffmpeg)."""
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps({"name": "r", "data": [1, 2],
                                "checks": [["frame-count", [], -9], ["frame", [0], [7]]]}))
    out = tmp_path / "out.llmll"
    env = {**os.environ, "PATH": "/nonexistent"}
    p = subprocess.run([sys.executable, "-I", str(IMAGE_TOOLS / "y4mff.py"), "checks", str(rows), str(out)],
                       capture_output=True, text=True, timeout=TIMEOUT_S, env=env)
    assert p.returncode == 0, p.stdout + p.stderr
    text = out.read_text()
    assert text.count("(check ") == 2
    assert "(import y4m)" in text
    assert ('(check "r frame-count" (for-all [x: int] (match (bytes-from-list [1 2]) '
            "((Success b) (= (y4m.frame-count b) -9)) ((Error e) false))))") in text
    assert ('(check "r frame 0" (for-all [x: int] (match (bytes-from-list [1 2]) '
            "((Success b) (= (bytes-to-list (y4m.frame b 0)) [7])) ((Error e) false))))") in text
    # Every other command needs ffmpeg: with none on PATH, `gen` exits 2.
    g = subprocess.run([sys.executable, "-I", str(IMAGE_TOOLS / "y4mff.py"), "gen", str(tmp_path / "w")],
                       capture_output=True, text=True, timeout=TIMEOUT_S, env=env)
    assert g.returncode == 2
    assert "y4mff: no ffmpeg on PATH" in g.stderr


def _collapse(s: str) -> str:
    return " ".join(s.split())


def test_f6_sentinel_table():
    """F6. SENTINELS covers every code -1 to -11, cites a clause that is in
    CONTRACTS.md (whitespace collapsed), has unique row names, and names only
    the 12 exports of y4m."""
    exports = re.search(r"\(export ([^)]*)\)", (IMAGE / "holed" / "y4m.llmll").read_text()).group(1).split()
    assert tuple(exports) == Y4M_EXPORTS
    contracts = _collapse((IMAGE / "CONTRACTS.md").read_text())
    names = [r[0] for r in SENTINELS]
    assert len(names) == len(set(names))
    codes = {v for _, _, checks, _ in SENTINELS for _, _, v in checks if isinstance(v, int)}
    assert set(range(-11, 0)) <= codes, sorted(set(range(-11, 0)) - codes)
    for name, data, checks, clause in SENTINELS:
        assert isinstance(data, bytes) and checks, name
        assert _collapse(clause) in contracts, (name, clause)
        for fn, args, _ in checks:
            assert fn in Y4M_EXPORTS, (name, fn)
            assert all(isinstance(a, int) for a in args), (name, fn)


# ---------------------------------------------------------------------------
# Step 4: y4m-hdr, filled hole by hole by the swarm (holes.py sandbox, brief,
# try/refine, accept, assemble, apply). y4m-hdr.llmll is generated from
# holed/ and fills/; these cells check the classes, the replay, the hole log
# and the briefs, the witnesses of tests/fixtures/image_lib_2/hdrcheck.llmll,
# the ratchet's F1 exemption of the drivers, build.sh's class check and
# refill, and the mutants of the six kernels.

import mutants  # noqa: E402
import ratchet  # noqa: E402

HDR_KERNELS = ("is-digit", "acc-digit", "magic-byte", "marker-byte", "is-420", "frame-size")
HDR_DRIVERS = ("find-lf", "magic-ok", "marker-ok", "find-param", "num-end", "num-val", "field")
HDRCHECK = FIXTURES_2 / "hdrcheck.llmll"


def _hole_copy(d: Path) -> Path:
    """CONTRACTS.md, holed/, fills/ and the root y4m-hdr.llmll in D."""
    d.mkdir(parents=True)
    shutil.copy(IMAGE / "CONTRACTS.md", d / "CONTRACTS.md")
    for sub in ("holed", "fills"):
        shutil.copytree(IMAGE / sub, d / sub)
    shutil.copy(IMAGE / "y4m-hdr.llmll", d / "y4m-hdr.llmll")
    return d


def _change_is_digit_body(path: Path) -> None:
    """Change one byte of is-digit's body (the first 48 after its post) in
    PATH, a generated y4m-hdr.llmll."""
    text = path.read_text()
    start = text.index("(def is-digit")
    body = text.index("(post", start)
    body = text.index("\n", body)
    k = text.index("48", body)
    assert k < text.index("(def acc-digit"), "is-digit's body has no 48"
    path.write_text(text[:k] + "47" + text[k + 2:])


def _hdr_classes(tmp: Path) -> dict[str, str]:
    p = _tool("classify.py", "--work", str(tmp / "classify"), "--json", "y4m-hdr")
    assert p.returncode == 0, p.stdout + p.stderr
    return {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}


@needs_solver
def test_h1_y4m_hdr_classes(tmp_path):
    """H1. contracts.py y4m-hdr matches the root module, and classify gives
    the six kernels covered, the seven drivers shape-verified and every
    split function covered or shape-verified."""
    c = _tool("contracts.py", "y4m-hdr")
    assert c.returncode == 0, c.stdout + c.stderr
    got = _hdr_classes(tmp_path)
    sp = holes.splits(IMAGE, "y4m-hdr")
    want = {f"y4m-hdr.{f}" for f in HDR_KERNELS + HDR_DRIVERS} | {f"y4m-hdr.{f}" for f in sp}
    assert set(got) == want, got
    for f in HDR_KERNELS:
        assert got[f"y4m-hdr.{f}"] == "covered", (f, got)
    for f in HDR_DRIVERS:
        assert got[f"y4m-hdr.{f}"] == "shape-verified", (f, got)
    for f in sp:
        assert got[f"y4m-hdr.{f}"] in ("covered", "shape-verified"), (f, got)


@needs_solver
def test_h2_y4m_hdr_replays(tmp_path):
    """H2. `holes.py refill y4m-hdr` replays holed/ and fills/ into the root
    module byte for byte; with one body changed in a copy it exits 1 naming
    y4m-hdr."""
    ok = _holes(IMAGE, "refill", "y4m-hdr", "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "refill: y4m-hdr: y4m-hdr.llmll equals the replay" in ok.stdout
    d = _hole_copy(tmp_path / "lib")
    _change_is_digit_body(d / "y4m-hdr.llmll")
    bad = _holes(d, "refill", "y4m-hdr", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "refill y4m-hdr" in bad.stderr


def test_h3_y4m_hdr_hole_log_and_briefs(tmp_path):
    """H3. `holes.py audit y4m-hdr` passes on the repository, HOLES.md has a
    row per node, and the audit fails on copies: one node's swarm records
    removed (b), another root's accepted body appended to a brief after the
    checkout block (e3), and a second apply run with one record missing (a);
    the same second run complete passes."""
    ok = _holes(IMAGE, "audit", "y4m-hdr")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    nodes = [e["fn"] for e in holes._entries(IMAGE, "y4m-hdr")]
    assert len(nodes) == 13 + len(holes.splits(IMAGE, "y4m-hdr"))
    rows = [ln.split(" | ")[1] for ln in (IMAGE / "fills" / "HOLES.md").read_text().splitlines()
            if ln.startswith("| y4m-hdr |")]
    assert sorted(rows) == sorted(nodes)

    def audit_of(name: str, change) -> subprocess.CompletedProcess:
        d = _hole_copy(tmp_path / name)
        change(d)
        return _holes(d, "audit", "y4m-hdr")

    def drop_swarm(d: Path) -> None:
        _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r["fn"] == "is-digit")])

    p = audit_of("no-swarm", drop_swarm)
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) is-digit"), p.stdout

    def leak(d: Path) -> None:
        body = next(e["body"] for e in holes._entries(d, "y4m-hdr") if e["fn"] == "find-lf")
        swarm = [r for r in _log(d / "fills" / "hole-log.jsonl") if r.get("phase") == "swarm" and r["fn"] == "num-end"]
        brief = d / "fills" / "briefs" / "y4m-hdr" / f"{swarm[-1]['sandbox']}.txt"
        brief.write_text(brief.read_text() + "\n" + body + "\n")

    p = audit_of("leak", leak)
    assert p.returncode == 1 and p.stdout.startswith("audit: (e3)"), p.stdout

    def second_run(drop: bool):
        def change(d: Path) -> None:
            def edit(recs):
                ap = [r for r in recs if r.get("phase") == "apply" and r["module"] == "y4m-hdr"]
                last = max(r["apply_run"] for r in ap)
                new = [dict(r, apply_run=last + 1) for r in ap if r["apply_run"] == last]
                return recs + (new[:-1] if drop else new)
            _edit_log(d, edit)
        return change

    p = audit_of("short-run", second_run(True))
    assert p.returncode == 1 and p.stdout.startswith("audit: (a)"), p.stdout
    p = audit_of("full-run", second_run(False))
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.fixture(scope="module")
def hdr_verified(tmp_path_factory):
    """y4m-hdr verified once in a scratch directory, with hdrcheck.llmll."""
    d = tmp_path_factory.mktemp("hdr") / "v"
    d.mkdir()
    shutil.copy(IMAGE / "y4m-hdr.llmll", d / "y4m-hdr.llmll")
    v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "y4m-hdr.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    assert v.returncode == 0, v.stdout + v.stderr
    return d


def _hdrcheck(d: Path, text: str) -> dict:
    (d / "hdrcheck.llmll").write_text(text)
    p = subprocess.run([*holes.llmll_cmd(), "--json", "test", "hdrcheck.llmll"], cwd=d,
                       capture_output=True, text=True, timeout=TIMEOUT_S)
    return json.loads(p.stdout)


@needs_solver
def test_h4_y4m_hdr_scan_witnesses(hdr_verified):
    """H4. The hdrcheck witnesses: 13 checks, one per y4m-hdr contract
    function, all PBTPassed, none skipped."""
    d = _hdrcheck(hdr_verified, HDRCHECK.read_text())
    rs = d["results"]
    assert len(rs) == 13, rs
    assert all(r["status"] == "PBTPassed" for r in rs), rs
    assert not d.get("failed") and not d.get("skipped"), d
    for f in HDR_KERNELS + HDR_DRIVERS:
        assert sum(r["description"].startswith(f + ":") for r in rs) == 1, (f, rs)


@needs_solver
def test_h5_a_wrong_witness_fails(hdr_verified):
    """H5. hdrcheck with field's -3 witness expecting 1234567890: that check
    is PBTFailed (the witnesses can fail)."""
    old = '(= (field (lf-ended "W1234567890 ") 1 12 32) -3)'
    text = HDRCHECK.read_text()
    assert text.count(old) == 1
    rs = _hdrcheck(hdr_verified, text.replace(old, old[:-3] + "1234567890)"))["results"]
    st = {r["description"].split(":")[0]: r["status"] for r in rs}
    assert st["field"] == "PBTFailed", rs
    assert all(v == "PBTPassed" for k, v in st.items() if k != "field"), rs


def test_h6_ratchet_exempts_the_y4m_hdr_drivers(tmp_path):
    """H6. ratchet.exempt is true for each y4m-hdr driver and false for each
    kernel; a split of field (x-part) inherits field's exemption; a kernel
    measured shape-verified fails check_classes, named."""
    for f in HDR_DRIVERS:
        assert ratchet.exempt(f"y4m-hdr.{f}"), f
    for f in HDR_KERNELS:
        assert not ratchet.exempt(f"y4m-hdr.{f}"), f
    (tmp_path / "fills").mkdir()
    (tmp_path / "fills" / "y4m-hdr.sexp").write_text(
        ";; a split of field\n;; ?field-body refine\n(x-part buf pos end t)\n;; spawn\n"
        "(def-shell x-part [buf: bytes pos: int end: int t: int] -> int (pre true) "
        "(post (= result -2)) ?x-part-body)\n")
    assert ratchet.exempt("y4m-hdr.x-part", tmp_path)
    assert not ratchet.exempt("y4m-hdr.x-part", tmp_path / "nowhere")
    fails, _ = ratchet.check_classes({"y4m-hdr.is-digit": "shape-verified"}, {}, {"y4m-hdr"})
    assert any(f.startswith("y4m-hdr.is-digit:") for f in fails), fails


def _build(lib: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(lib / "build.sh"), *args], capture_output=True, text=True,
                          timeout=3 * TIMEOUT_S)


@needs_solver
def test_h7_build_sh_stage_y4m_checks_classes(tmp_path):
    """H7. `build.sh --stage y4m` passes on a copy, with the y4m-hdr class
    lines and no --require-covered run; with is-digit's post weakened in the
    skeleton, the root module and CONTRACTS.md (so the contracts still
    match), it exits 1 naming y4m-hdr.is-digit."""
    lib = _repo_copy(tmp_path / "image")
    ok = _build(lib, "--stage", "y4m")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "y4m-hdr.is-digit covered" in ok.stdout and "y4m-hdr.field shape-verified" in ok.stdout
    assert "verify: y4m-hdr" in ok.stdout and "verify: px" not in ok.stdout
    post = "(post (= result (and (>= b 48) (<= b 57))))"
    weak = "(post (or result (not result)))"
    for f in ("holed/y4m-hdr.llmll", "y4m-hdr.llmll"):
        _edit(lib / f, post, weak)
    # Only y4m-hdr's is-digit: pnmhdr.is-digit has the same post.
    c = (lib / "CONTRACTS.md").read_text()
    k = c.index("## y4m-hdr\n")
    k = c.index("- post: `(= result (and (>= b 48) (<= b 57)))`", k)
    (lib / "CONTRACTS.md").write_text(c[:k] + "- post: `(or result (not result))`"
                                      + c[k + len("- post: `(= result (and (>= b 48) (<= b 57)))`"):])
    bad = _build(lib, "--stage", "y4m")
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "classify: y4m-hdr.is-digit is shape-verified, want covered" in bad.stdout, bad.stdout


@needs_solver
def test_h8_apply_checks_text_against_ast(tmp_path, monkeypatch, capsys):
    """H8. `apply` refuses a generated text that does not emit the patched
    JSON-AST: with the text renderer dropping the last body's final
    character, apply y4m-hdr exits 1 and says so."""
    d = _hole_copy(tmp_path / "lib")
    orig = holes.render_module

    def bad(skeleton, entries):
        entries = [dict(e) for e in entries]
        entries[-1]["body"] = entries[-1]["body"][:-1]
        return orig(skeleton, entries)

    monkeypatch.setattr(holes, "render_module", bad)
    capsys.readouterr()
    rc = holes.main(["--dir", str(d), "apply", "y4m-hdr", str(tmp_path / "W")])
    err = capsys.readouterr().err
    assert rc == 1 and "generated text differs from the patched JSON-AST" in err, err


@needs_solver
def test_h9_build_sh_refill_replays(tmp_path):
    """H9. `build.sh --refill --stage y4m` on a copy with one body of
    y4m-hdr.llmll changed exits non-zero and names y4m-hdr before any
    verify line."""
    lib = _repo_copy(tmp_path / "image")
    _change_is_digit_body(lib / "y4m-hdr.llmll")
    p = _build(lib, "--refill", "--stage", "y4m")
    out = p.stdout + p.stderr
    assert p.returncode != 0, out
    assert "refill y4m-hdr" in p.stderr, out
    assert "verify:" not in p.stdout, out


@pytest.fixture(scope="module")
def hdr_mutants(tmp_path_factory):
    """One mutants.py run (A2): the default selection of the six y4m-hdr
    kernels and every split function, in a copy; the parsed mutants.jsonl."""
    t = tmp_path_factory.mktemp("hdr-mutants")
    lib = _repo_copy(t / "lib")
    only = [f"y4m-hdr.{f}" for f in HDR_KERNELS] + [f"y4m-hdr.{f}" for f in holes.splits(IMAGE, "y4m-hdr")]
    p = subprocess.run(["python3", "-I", str(lib / "tools" / "mutants.py"), "--dir", str(lib),
                        "--work", str(t / "w"), "--only", *only, "y4m-hdr"],
                       capture_output=True, text=True, timeout=12 * TIMEOUT_S)
    assert p.returncode in (0, 1), p.stdout + p.stderr
    recs = _log(t / "w" / "mutants.jsonl")
    equiv = set(mutants.equivalents(IMAGE / "EQUIVALENT.md"))
    return recs, equiv


def _mutants_of(recs, equiv, name: str) -> None:
    mine = [r for r in recs if f"{r['module']}.{r['function']}" == name]
    assert any(r["outcome"] == "refuted" for r in mine), (name, mine)
    alarm = [r for r in mine if r["outcome"] == "verified" and (name, r["source"]) not in equiv]
    assert not alarm, alarm


@needs_solver
@pytest.mark.parametrize("fn", HDR_KERNELS)
def test_m1_each_y4m_hdr_kernel_has_a_refuted_mutant(fn, hdr_mutants):
    """M1. Each y4m-hdr kernel has a refuted mutant, and no verified mutant
    that EQUIVALENT.md does not list."""
    recs, equiv = hdr_mutants
    _mutants_of(recs, equiv, f"y4m-hdr.{fn}")


@needs_solver
def test_m1s_covered_split_functions_have_a_refuted_mutant(hdr_mutants):
    """M1s. The same for every split function classify gives covered (none
    when no split is covered)."""
    recs, equiv = hdr_mutants
    for name in sorted({f"{r['module']}.{r['function']}" for r in recs if r.get("class") == "covered"}
                       - {f"y4m-hdr.{f}" for f in HDR_KERNELS}):
        _mutants_of(recs, equiv, name)


# ---------------------------------------------------------------------------
# Step 5: y4m, filled hole by hole by the swarm, checked against the sentinel
# table, against ffmpeg (valid streams) and by the y4mprops round trip. The
# y4m-hdr and y4m modules are verified once (y4m_built); one `llmll test` run
# serves the 22 sentinel cells (sentinel_results) and one the 6 ffmpeg cells
# (ff_results).

import sexp  # noqa: E402

Y4M_DECODE = ("y4m-w", "y4m-h", "y4m-fn", "y4m-fd", "header-end", "frame-count", "frame-start", "frame", "luma")
ALLOCATORS = {"bytes-make", "bytes-tabulate", "bytes-concat", "bytes-concat-many", "bytes-from-string",
              "bytes-from-list"}
Y4MPROPS = IMAGE / "y4mprops.llmll"
Y7_OLD = "(= (y4m.frame-count f) n)"


def _y4m_copy(d: Path) -> Path:
    """CONTRACTS.md, holed/, fills/ and the root y4m-hdr.llmll and y4m.llmll in D."""
    _hole_copy(d)
    shutil.copy(IMAGE / "y4m.llmll", d / "y4m.llmll")
    return d


def _y4m_classes(tmp: Path) -> dict[str, str]:
    p = _tool("classify.py", "--work", str(tmp / "classify"), "--json", "y4m-hdr", "y4m")
    assert p.returncode == 0, p.stdout + p.stderr
    return {f"{r['module']}.{r['function']}": r["class"] for r in json.loads(p.stdout)}


@needs_solver
def test_y1_y4m_classes(tmp_path):
    """Y1. contracts.py y4m-hdr y4m matches the root modules, and classify
    gives y4m-hdr its step-4 classes and every y4m function (and every split
    function of either module) its class: y4m all shape-verified (F1)."""
    c = _tool("contracts.py", "y4m-hdr", "y4m")
    assert c.returncode == 0, c.stdout + c.stderr
    got = _y4m_classes(tmp_path)
    hsp, ysp = holes.splits(IMAGE, "y4m-hdr"), holes.splits(IMAGE, "y4m")
    want = ({f"y4m-hdr.{f}" for f in HDR_KERNELS + HDR_DRIVERS + tuple(hsp)}
            | {f"y4m.{f}" for f in Y4M_EXPORTS + tuple(ysp)})
    assert set(got) == want, got
    for f in HDR_KERNELS:
        assert got[f"y4m-hdr.{f}"] == "covered", (f, got)
    for f in HDR_DRIVERS:
        assert got[f"y4m-hdr.{f}"] == "shape-verified", (f, got)
    for f in Y4M_EXPORTS:
        assert got[f"y4m.{f}"] == "shape-verified", (f, got)
    for name in [f"y4m-hdr.{f}" for f in hsp] + [f"y4m.{f}" for f in ysp]:
        assert got[name] in ("covered", "shape-verified"), (name, got)


@needs_solver
def test_y2_y4m_replays(tmp_path):
    """Y2. `holes.py refill y4m-hdr y4m` replays holed/ and fills/ into both
    root modules byte for byte; with one body of y4m.llmll changed in a copy
    (y4m-w's W tag 87 made 88) it exits 1 naming y4m."""
    ok = _holes(IMAGE, "refill", "y4m-hdr", "y4m", "--work", str(tmp_path / "w1"))
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "refill: y4m: y4m.llmll equals the replay" in ok.stdout
    d = _y4m_copy(tmp_path / "lib")
    text = (d / "y4m.llmll").read_text()
    a = text.index("(def-shell y4m-w ")
    k = text.index(" 87", text.index("(post", a))
    assert k < text.index("(def-shell y4m-h "), "y4m-w's body has no 87"
    (d / "y4m.llmll").write_text(text[:k] + " 88" + text[k + 3:])
    bad = _holes(d, "refill", "y4m-hdr", "y4m", "--work", str(tmp_path / "w2"))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "refill y4m" in bad.stderr and "refill y4m-hdr" not in bad.stderr, bad.stderr


def test_y3_y4m_hole_log_and_briefs(tmp_path):
    """Y3. `holes.py audit y4m` passes on the repository, HOLES.md has a row
    per y4m node, and the audit fails on copies: y4m-w's swarm records
    removed (b), another root's accepted body (encode's) appended to a brief
    after the checkout block (e3, A1), and a second apply run with one record
    missing (a); the same second run complete passes."""
    ok = _holes(IMAGE, "audit", "y4m")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    nodes = [e["fn"] for e in holes._entries(IMAGE, "y4m")]
    assert len(nodes) == 12 + len(holes.splits(IMAGE, "y4m"))
    rows = [ln.split(" | ")[1] for ln in (IMAGE / "fills" / "HOLES.md").read_text().splitlines()
            if ln.startswith("| y4m |")]
    assert sorted(rows) == sorted(nodes)

    def audit_of(name: str, change) -> subprocess.CompletedProcess:
        d = _y4m_copy(tmp_path / name)
        change(d)
        return _holes(d, "audit", "y4m")

    def drop_swarm(d: Path) -> None:
        _edit_log(d, lambda recs: [r for r in recs if not (r.get("phase") == "swarm" and r["module"] == "y4m"
                                                          and r["fn"] == "y4m-w")])

    p = audit_of("no-swarm", drop_swarm)
    assert p.returncode == 1 and p.stdout.startswith("audit: (b) y4m-w"), p.stdout

    def leak(d: Path) -> None:
        body = next(e["body"] for e in holes._entries(d, "y4m") if e["fn"] == "encode")
        assert len(holes._ws(body)) >= 12, body
        swarm = [r for r in _log(d / "fills" / "hole-log.jsonl")
                 if r.get("phase") == "swarm" and r["module"] == "y4m" and r["fn"] == "y4m-w"]
        brief = d / "fills" / "briefs" / "y4m" / f"{swarm[-1]['sandbox']}.txt"
        brief.write_text(brief.read_text() + "\n" + body + "\n")

    p = audit_of("leak", leak)
    assert p.returncode == 1 and p.stdout.startswith("audit: (e3)"), p.stdout

    def second_run(drop: bool):
        def change(d: Path) -> None:
            def edit(recs):
                ap = [r for r in recs if r.get("phase") == "apply" and r["module"] == "y4m"]
                last = max(r["apply_run"] for r in ap)
                new = [dict(r, apply_run=last + 1) for r in ap if r["apply_run"] == last]
                return recs + (new[:-1] if drop else new)
            _edit_log(d, edit)
        return change

    p = audit_of("short-run", second_run(True))
    assert p.returncode == 1 and p.stdout.startswith("audit: (a)"), p.stdout
    p = audit_of("full-run", second_run(False))
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.fixture(scope="module")
def y4m_built(tmp_path_factory):
    """y4m-hdr and y4m verified once, leaf first, with y4mprops.llmll beside
    them; a cell copies the directory, sidecars included."""
    d = tmp_path_factory.mktemp("y4m-built") / "base"
    d.mkdir()
    for m in ("y4m-hdr", "y4m"):
        shutil.copy(IMAGE / f"{m}.llmll", d / f"{m}.llmll")
        v = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", f"{m}.llmll"], cwd=d,
                           capture_output=True, text=True, timeout=2 * TIMEOUT_S)
        assert v.returncode == 0, v.stdout + v.stderr
    shutil.copy(Y4MPROPS, d / "y4mprops.llmll")
    return d


def _llmll_test(d: Path, name: str) -> dict:
    p = subprocess.run([*holes.llmll_cmd(), "--json", "test", name], cwd=d, capture_output=True, text=True,
                       timeout=2 * TIMEOUT_S)
    return json.loads(p.stdout)


@pytest.fixture(scope="module")
def sentinel_results(tmp_path_factory, y4m_built):
    """One rows file with every SENTINELS row, its checks written by
    `y4mff.py checks` and run by one `llmll --json test` (no ffmpeg needed):
    the results."""
    t = tmp_path_factory.mktemp("sentinels")
    src = shutil.copytree(y4m_built, t / "src")
    rows = [{"name": n, "data": list(data), "checks": [[fn, args, v] for fn, args, v in checks]}
            for n, data, checks, _ in SENTINELS]
    (t / "rows.json").write_text(json.dumps(rows))
    p = _tool("y4mff.py", "checks", str(t / "rows.json"), str(src / "y4mrows.llmll"))
    assert p.returncode == 0, p.stdout + p.stderr
    return _llmll_test(src, "y4mrows.llmll")["results"]


@needs_solver
@pytest.mark.parametrize("row", [r[0] for r in SENTINELS])
def test_y4_sentinel_row(row, sentinel_results):
    """Y4. Every check of the row (named "<row> <fn> [args]") is PBTPassed,
    and there is one result per check of the row."""
    checks = next(c for n, _, c, _ in SENTINELS if n == row)
    mine = [r for r in sentinel_results if r["description"].startswith(row + " ")]
    assert len(mine) == len(checks), (row, mine)
    bad = [r for r in mine if r["status"] != "PBTPassed"]
    assert not bad, bad


@pytest.fixture(scope="module")
def ff_results(tmp_path_factory, y4m_built):
    """One `gen`, one `rows` and one `run --json` over the 6 ffmpeg cases:
    {check name: status}."""
    t = tmp_path_factory.mktemp("ff")
    src = shutil.copytree(y4m_built, t / "src")
    g = _tool("y4mff.py", "gen", str(t / "ff"))
    assert g.returncode == 0, g.stdout + g.stderr
    r = _tool("y4mff.py", "rows", str(t / "ff"), str(t / "rows.json"))
    assert r.returncode == 0, r.stdout + r.stderr
    p = subprocess.run(["python3", "-I", str(IMAGE_TOOLS / "y4mff.py"), "run", str(src), str(t / "rows.json"),
                        "--json", str(t / "res.json")], capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    assert (t / "res.json").exists(), p.stdout + p.stderr
    return json.loads((t / "res.json").read_text())


@needs_solver
@needs_ffmpeg
@pytest.mark.parametrize("case", [c[0] for c in y4mff.FF_CASES])
def test_y5_ffmpeg_decode(case, ff_results):
    """Y5. The case's ffmpeg stream decodes as ffmpeg decodes it: every check
    named "<case> ..." is PBTPassed (w, h, fn, fd and frame count against
    ffprobe; frame and luma at each k against ffmpeg's yuv420p and Y plane),
    5 + 2 * frames of them."""
    frames = next(c[3] for c in y4mff.FF_CASES if c[0] == case)
    mine = {k: v for k, v in ff_results.items() if k.startswith(case + " ")}
    assert len(mine) == 5 + 2 * frames, mine
    bad = {k: v for k, v in mine.items() if v != "PBTPassed"}
    assert not bad, bad


@needs_solver
def test_y6_round_trip_properties(y4m_built, tmp_path):
    """Y6. `llmll --json test y4mprops.llmll` in a copy of y4m_built: the
    four round-trip properties, all PBTPassed."""
    d = shutil.copytree(y4m_built, tmp_path / "y")
    res = _llmll_test(d, "y4mprops.llmll")
    rs = res["results"]
    assert len(rs) == 4, rs
    assert all(r["status"] == "PBTPassed" for r in rs), rs
    assert not res.get("failed"), res


@needs_solver
def test_y7_a_wrong_property_fails(y4m_built, tmp_path):
    """Y7. y4mprops with the frame count expected one higher: that property
    is PBTFailed and the other three pass (the properties can fail)."""
    d = shutil.copytree(y4m_built, tmp_path / "y")
    text = Y4MPROPS.read_text()
    assert text.count(Y7_OLD) == 1
    (d / "y4mprops.llmll").write_text(text.replace(Y7_OLD, "(= (y4m.frame-count f) (+ n 1))"))
    rs = _llmll_test(d, "y4mprops.llmll")["results"]
    st = {r["description"]: r["status"] for r in rs}
    assert st["encode then decode gives the header numbers back"] == "PBTFailed", rs
    assert len(st) == 4 and sum(v == "PBTPassed" for v in st.values()) == 3, rs


def _allocating(lib: Path) -> list[str]:
    """Every y4m-hdr function, and every y4m decode function and split
    function of one (followed to its root by holes.splits), whose form calls
    an allocating builtin (rule 3)."""
    bad = []
    for mod in ("y4m-hdr", "y4m"):
        forms = sexp.parse((lib / f"{mod}.llmll").read_text())
        m = next(f for f in forms if isinstance(f, sexp.Lst) and f and f[0] == "module")
        sp = holes.splits(lib, mod)

        def root(fn: str) -> str:
            while fn in sp:
                fn = sp[fn][0]
            return fn

        for f in list(m[2:]) + [x for x in forms if x is not m]:
            if isinstance(f, sexp.Lst) and f and f[0] in ("def", "def-shell"):
                if (mod == "y4m-hdr" or root(f[1]) in Y4M_DECODE) and sexp.tokens(sexp.Lst(f[2:])) & ALLOCATORS:
                    bad.append(f"{mod}.{f[1]}")
    return sorted(bad)


def _close(text: str, k: int) -> int:
    """The index just after the form that opens at text[k]."""
    depth = 0
    for i in range(k, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return i + 1
    raise ValueError("unbalanced")


def test_y8_decode_never_allocates(tmp_path):
    """Y8. No decode function of y4m (nor a split function of one) and no
    y4m-hdr function calls bytes-make, bytes-tabulate, bytes-concat,
    bytes-concat-many, bytes-from-string or bytes-from-list; with luma's
    slice wrapped in (bytes-concat (bytes-slice buf 0 0) ...) in a copy, the
    check names y4m.luma."""
    assert _allocating(IMAGE) == []
    d = _y4m_copy(tmp_path / "lib")
    text = (d / "y4m.llmll").read_text()
    a = text.index("(def-shell luma ")
    k = text.index("(bytes-slice ", text.index("(post", a))
    assert k < _close(text, a), "luma's body has no bytes-slice"
    e = _close(text, k)
    (d / "y4m.llmll").write_text(text[:k] + "(bytes-concat (bytes-slice buf 0 0) " + text[k:e] + ")" + text[e:])
    assert _allocating(d) == ["y4m.luma"]


def test_y9_ratchet_exempts_y4m(tmp_path):
    """Y9. ratchet.exempt is true for y4m.header-end and y4m.encode (F1, the
    whole module); y4mprops is not a library module; a y4m function measured
    shape-verified passes check_classes, and y4mprops' helpers are never
    classified as library functions."""
    assert ratchet.exempt("y4m.header-end")
    assert ratchet.exempt("y4m.encode")
    assert "y4mprops" in ratchet.NOT_LIBRARY
    libs = ratchet.library_modules(IMAGE)
    assert "y4m" in libs and "y4mprops" not in libs and "props" not in libs
    fails, _ = ratchet.check_classes({"y4m.encode": "shape-verified", "y4m.header-end": "shape-verified"},
                                     {}, {"y4m"})
    assert fails == [], fails
    fails, _ = ratchet.check_classes({"y4mprops.fill-at": "covered", "y4mprops.size": "uncovered"}, {},
                                     {"y4mprops"})
    assert any(f.startswith("y4mprops.size:") for f in fails), fails


@needs_solver
def test_y10_apply_requires_proof(tmp_path):
    """Y10. A copy whose fills/y4m.sexp gives dec the refuting body
    (bytes-make 10 48): `holes.py apply y4m` exits 1 with PatchNotProved
    (apply patches with --require-proof)."""
    d = _y4m_copy(tmp_path / "lib")
    f = d / "fills" / "y4m.sexp"
    lines = f.read_text().splitlines()
    # dec may have been refined: its record, and those of its split
    # functions, run up to the next skeleton hole's record.
    k = next(i for i, x in enumerate(lines) if x.split(" ")[:2] == [";;", "?dec-body"])
    split = set(holes.splits(d, "y4m"))
    e = next(i for i in range(k + 1, len(lines))
             if lines[i].startswith(";; ?") and lines[i].split(" ")[1][1:-len("-body")] not in split)
    f.write_text("\n".join(lines[:k] + [";; ?dec-body", "(bytes-make 10 48)"] + lines[e:]) + "\n")
    p = _holes(d, "apply", "y4m", str(tmp_path / "W"))
    assert p.returncode == 1, p.stdout + p.stderr
    assert "PatchNotProved" in p.stdout + p.stderr, p.stdout + p.stderr


Y11_STUB = 'import sys\nopen({log!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")\nsys.exit({code})\n'


@needs_solver
@needs_ffmpeg
def test_y11_build_sh_runs_props_and_ffmpeg(tmp_path):
    """Y11. `build.sh --stage y4m` runs the y4mprops round trip and the
    ffmpeg decode check: in a copy where tools/y4mff.py is a stub that logs
    its argv and exits 0, the build exits 0, the stub was called with
    `decode`, and the output has the 4 props lines; with the stub exiting 1
    the build fails."""
    lib = _repo_copy(tmp_path / "image")
    log = tmp_path / "argv.log"
    (lib / "tools" / "y4mff.py").write_text(Y11_STUB.format(log=str(log), code=0))
    ok = _build(lib, "--stage", "y4m")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert any(ln.startswith("decode ") for ln in log.read_text().splitlines()), log.read_text()
    props = [ln for ln in ok.stdout.splitlines() if ln.startswith("props: ")]
    assert len(props) == 4 and all(ln.startswith("props: PBTPassed ") for ln in props), ok.stdout
    (lib / "tools" / "y4mff.py").write_text(Y11_STUB.format(log=str(log), code=1))
    bad = _build(lib, "--stage", "y4m")
    assert bad.returncode != 0, bad.stdout + bad.stderr


def test_y12_contracts_read_a_sized_split_return(tmp_path):
    """Y12. contracts.split_contracts reads a split whose
    return type is sized: in fills/y4m.sexp, `dec-digits9 [n: int] ->
    bytes[9]` gives the sig `[n: int] -> bytes[9]` (the `[9]` is the return
    type's size, not a second parameter list) and keeps its pre and post.
    A form with a second bracket list before `->` is still refused."""
    import contracts  # tools/ is on sys.path (step 2 section)
    d = tmp_path / "lib"
    (d / "fills").mkdir(parents=True)
    shutil.copy(IMAGE / "fills" / "y4m.sexp", d / "fills" / "y4m.sexp")
    got = contracts.split_contracts(d, "y4m")
    for fn in ("dec-digits9", "dec-zero9"):
        assert got[fn]["sig"] == "[n: int] -> bytes[9]", got[fn]
        assert got[fn]["pre"] == "(and (>= n 0) (<= n 999999999))", got[fn]
        assert got[fn]["post"] == "(= (bytes-length result) 9)", got[fn]
    _edit(d / "fills" / "y4m.sexp", "(def-shell dec-zero9 [n: int] -> bytes[9]",
          "(def-shell dec-zero9 [n: int] [m: int] -> bytes[9]")
    with pytest.raises(ValueError, match="dec-zero9: expected one parameter list"):
        contracts.split_contracts(d, "y4m")



# ---------------------------------------------------------------------------
# Step 6 (the E cells): the Y4M commands of the second shell (video.llmll:
# y4m-frame, y4m-luma, y4m-encode; apart from main, because a
# build's top-level names share one scope, LLMLL.md 8.5), checked end to end
# with ffmpeg. video is built once (video_built): a copy of y4m_built (y4m-hdr
# and y4m verified) with video.llmll, verified, then `llmll build video.llmll`
# (not a full build.sh).

VIDEO_USAGE = ("usage: video y4m-frame IN OUT K\n"
               "       video y4m-luma IN OUT K\n"
               "       video y4m-encode IN OUT W H RN RD")


@pytest.fixture(scope="module")
def video_built(tmp_path_factory, y4m_built):
    """The built video executable: y4m_built plus video.llmll, video verified
    and built."""
    t = tmp_path_factory.mktemp("video")
    src = shutil.copytree(y4m_built, t / "src")
    shutil.copy(IMAGE / "video.llmll", src / "video.llmll")
    p = subprocess.run([*holes.llmll_cmd(), "verify", "--trust-report", "video.llmll"],
                       cwd=src, capture_output=True, text=True, timeout=3 * TIMEOUT_S)
    assert p.returncode == 0, p.stdout + p.stderr
    out = t / "video-build"
    p = subprocess.run([*holes.llmll_cmd(), "build", "video.llmll", "-o", str(out)], cwd=src,
                       capture_output=True, text=True, timeout=6 * TIMEOUT_S)
    assert p.returncode == 0, p.stdout + p.stderr
    root = subprocess.run(["stack", "path", "--local-install-root"], cwd=out,
                          capture_output=True, text=True, check=True).stdout.strip()
    exe = Path(root) / "bin" / "video"
    assert exe.exists(), exe
    return exe


def _sentinel_bytes(row: str) -> bytes:
    (data,) = [d for n, d, _, _ in SENTINELS if n.startswith(row + " ")]
    return data


def _run_exe(exe: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=TIMEOUT_S)


@needs_solver
@needs_ffmpeg
def test_e1_shell_round_trips_through_ffmpeg(video_built, tmp_path):
    """E1. `y4mff.py exe VIDEO WORK` on the built video: y4m-frame and
    y4m-luma of every frame of every ffmpeg stream equal ffmpeg's planes, an
    index one past the end is refused with no OUT, and y4m-encode's output
    decodes (by ffmpeg) to its input: exit 0, `y4mff: exe: M of M the same`."""
    p = _tool("y4mff.py", "exe", str(video_built), str(tmp_path / "w"))
    assert p.returncode == 0, p.stdout + p.stderr
    m = re.search(r"^y4mff: exe: (\d+) of (\d+) the same$", p.stdout, re.M)
    assert m and m.group(1) == m.group(2) and int(m.group(2)) > 0, p.stdout


@needs_solver
def test_e2_shell_reports_sentinels_and_writes_nothing(video_built, tmp_path):
    """E2. A decode sentinel is reported as `IN: <message>` (exit 1, no OUT):
    T01 (bad magic, -1) and T15 (declared larger than the file, -9). y4m-encode
    refuses, with no OUT, a 5-byte input of 2x2 frames (fs = 6) and a W of 0."""
    cases = [
        (["y4m-frame"], _sentinel_bytes("T01"), ["0"], "{IN}: not a YUV4MPEG2 stream"),
        (["y4m-frame"], _sentinel_bytes("T15"), ["0"], "{IN}: not a whole number of frames"),
        (["y4m-encode"], bytes(5), ["2", "2", "25", "1"],
         "y4m-encode: the input is not a whole number of W x H 4:2:0 frames"),
        (["y4m-encode"], bytes(6), ["0", "2", "25", "1"], "y4m-encode: W, H, RN and RD must be in 1..999999999"),
    ]
    for i, (op, data, rest, want) in enumerate(cases):
        src, out = tmp_path / f"in{i}", tmp_path / f"out{i}"
        src.write_bytes(data)
        p = _run_exe(video_built, *op, str(src), str(out), *rest)
        assert p.returncode == 1, (i, p.stdout, p.stderr)
        assert p.stderr.strip() == want.format(IN=str(src)), (i, p.stderr)
        assert not out.exists(), i


@needs_solver
def test_e3_usage_names_the_y4m_commands(video_built):
    """E3. video with no arguments: exit 1 and its usage, VIDEO_USAGE (3
    lines), which names y4m-frame, y4m-luma and y4m-encode."""
    assert len(VIDEO_USAGE.splitlines()) == 3
    assert all(f"video {c} " in VIDEO_USAGE for c in ("y4m-frame", "y4m-luma", "y4m-encode"))
    p = _run_exe(video_built)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stderr.strip() == VIDEO_USAGE
    assert not p.stdout


def test_e4_build_sh_runs_the_end_to_end_check():
    """E4 (static, no solver). build.sh's main block verifies, class-checks
    (shell) and builds video, then runs `tools/y4mff.py exe "$VIDEO_EXE"` on
    the video executable (not main), guarded by ffmpeg on PATH, an error under
    CI otherwise. video is a shell: every function is def-shell, and main.llmll
    imports neither Y4M module."""
    text = (IMAGE / "build.sh").read_text()
    start = text.index('  *" main "*)')
    block = text[start:text.index("\n    ;;", start)]
    call = 'tools/y4mff.py exe "$VIDEO_EXE"'
    assert call in block, block
    assert 'tools/y4mff.py exe "$EXE"' not in block
    i = block.index(call)
    assert 'VIDEO_EXE=$(cd work/video-build && stack path --local-install-root)/bin/video' in block
    order = ['echo "build: main"', "tools/ref.py edgecheck", "verify --trust-report --determinacy video.llmll",
             "tools/classify.py --require-class shell video", "build video.llmll -o ../video-build"]
    at = [block.index(x) for x in order]
    assert at == sorted(at) and at[-1] < i, at
    assert 'if [ -n "$CI" ]; then exit 1; fi' in block[i:]
    (m,) = [f for f in sexp.parse((IMAGE / "video.llmll").read_text()) if f and f[0] == "module"]
    defs = [f for f in m[2:] if isinstance(f, list) and f and f[0] in ("def", "def-shell")]
    assert defs and {f[0] for f in defs} == {"def-shell"}
    imports = {f[1] for f in m[2:] if isinstance(f, list) and f and f[0] == "import"}
    assert {"y4m-hdr", "y4m"} <= imports and not imports & {"pnm", "pnmhdr", "ops"}, imports
    main_text = (IMAGE / "main.llmll").read_text()
    assert "(import y4m" not in main_text and "y4m-" not in main_text


@needs_solver
def test_e5_video_refuses_bad_arguments_with_its_usage(video_built, tmp_path):
    """E5. video's own argument checks (the L25 of main, for video): an
    unknown op prints the usage, a wrong argument count names the op and
    prints the usage, a K that is not a non-negative integer is refused; each
    exits 1 and writes no OUT."""
    src, out = tmp_path / "in", tmp_path / "out"
    src.write_bytes(bytes(6))
    nonneg = ": numeric arguments must be non-negative integers"
    cases = [
        (["invert", str(src), str(out)], VIDEO_USAGE),
        (["y4m-frame", str(src), str(out)], "y4m-frame: wrong number of arguments\n" + VIDEO_USAGE),
        (["y4m-encode", str(src), str(out), "2", "2", "25"], "y4m-encode: wrong number of arguments\n" + VIDEO_USAGE),
        (["y4m-luma", str(src), str(out), "-1"], "y4m-luma" + nonneg),
        (["y4m-encode", str(src), str(out), "2", "x", "25", "1"], "y4m-encode" + nonneg),
    ]
    for args, want in cases:
        p = _run_exe(video_built, *args)
        assert p.returncode == 1, (args, p.stdout, p.stderr)
        assert p.stderr.strip() == want, (args, p.stderr)
        assert not out.exists(), args


# Proposed by the step-6 adversary (attempt 2). Append these cells to
# tests/test_image_lib_2.py after the E cells: they use its `video_built`
# fixture, `_sentinel_bytes`, `_run_exe` and `needs_solver`, and keep these
# names. They pin, end to end, every branch of video.llmll whose wrong
# behaviour the E cells do not see (the class: a shell branch reached only by
# an input the E cells never send).

# The y4m sentinel each SENTINELS row gives at frame index k, and the message
# video prints for it (plan step 6, y4m-problem). Row, k, code.
ADV6_SENTINEL_CODES = [
    ("T01", 0, -1), ("T02", 0, -2), ("T03", 0, -2), ("T04", 0, -3), ("T05", 0, -3),
    ("T07", 0, -4), ("T08", 0, -5), ("T09", 0, -6), ("T10", 0, -6), ("T11", 0, -6),
    ("T12", 0, -7), ("T13", 0, -7), ("T14", 0, -8), ("T15", 0, -9), ("T16", 0, -9),
    ("T17", 1, -10), ("T18", 0, -11), ("T19", 0, -11), ("T20", 0, -10), ("T22", 0, -7),
]
ADV6_MESSAGES = {
    -1: "not a YUV4MPEG2 stream", -2: "malformed YUV4MPEG2 header",
    -3: "a header number has more than 9 digits", -4: "no W or no H in the header",
    -5: "the width or the height is 0", -6: "bad or missing frame rate F",
    -7: "not 4:2:0 (C must start with 420)",
    -8: "the frame size is above the cap of 268435456 bytes",
    -9: "not a whole number of frames", -10: "frame index out of range",
    -11: "bad frame marker (only FRAME LF is supported)",
}


@needs_solver
def test_adv6_video_reports_every_sentinel_for_frame_and_luma(video_built, tmp_path):
    """Every y4m sentinel -1..-11, through both y4m-frame and y4m-luma: exit 1,
    stderr `IN: <message>`, no OUT. Kills a wrong or missing y4m-problem arm
    and a luma branch that skips the frame-start check."""
    assert {c for _, _, c in ADV6_SENTINEL_CODES} == set(ADV6_MESSAGES)
    for row, k, code in ADV6_SENTINEL_CODES:
        src = tmp_path / f"{row}.y4m"
        src.write_bytes(_sentinel_bytes(row))
        for op in ("y4m-frame", "y4m-luma"):
            out = tmp_path / f"{row}.{op}.out"
            p = _run_exe(video_built, op, str(src), str(out), str(k))
            assert p.returncode == 1, (row, op, p.stdout, p.stderr)
            assert p.stderr.strip() == f"{src}: {ADV6_MESSAGES[code]}", (row, op, p.stderr)
            assert not out.exists(), (row, op)


@needs_solver
def test_adv6_video_encode_checks_every_number_range(video_built, tmp_path):
    """y4m-encode refuses 0 and 1000000000 in each of W, H, RN, RD (exit 1, the
    range message, no OUT) and accepts 999999999 in each (an empty input is a
    whole number of frames). Kills a dropped conjunct of y4m-encode-problem."""
    src = tmp_path / "empty"
    src.write_bytes(b"")
    want = "y4m-encode: W, H, RN and RD must be in 1..999999999"
    for i in range(4):
        for bad in ("0", "1000000000"):
            nums = ["1", "1", "1", "1"]
            nums[i] = bad
            out = tmp_path / f"out{i}{bad}"
            p = _run_exe(video_built, "y4m-encode", str(src), str(out), *nums)
            assert p.returncode == 1, (nums, p.stdout, p.stderr)
            assert p.stderr.strip() == want, (nums, p.stderr)
            assert not out.exists(), nums
        nums = ["1", "1", "1", "1"]
        nums[i] = "999999999"
        out = tmp_path / f"ok{i}"
        p = _run_exe(video_built, "y4m-encode", str(src), str(out), *nums)
        assert p.returncode == 0, (nums, p.stdout, p.stderr)
        w, h, rn, rd = nums
        assert out.read_bytes() == f"YUV4MPEG2 W{w} H{h} F{rn}:{rd}\n".encode(), nums


@needs_solver
def test_adv6_video_refuses_signs_and_io_faults(video_built, tmp_path):
    """A sign, a hex form or a leading space in any numeric argument is refused (nat-arg's digits-only
    check), and a missing IN exits 1 with `video: ` and no OUT (the RErr arm)."""
    src = tmp_path / "in"
    src.write_bytes(bytes(6))
    nonneg = ": numeric arguments must be non-negative integers"
    # string-to-int is Haskell `reads`: it accepts `0x2`, ` 2` and `-0`; only nat-arg's `^[0-9]+$` refuses them.
    for i in range(4):
        for tok in ("+2", "0x2", " 2", "-0"):
            nums = ["2", "2", "25", "1"]
            nums[i] = tok
            out = tmp_path / f"s{i}"
            p = _run_exe(video_built, "y4m-encode", str(src), str(out), *nums)
            assert p.returncode == 1 and p.stderr.strip() == "y4m-encode" + nonneg, (nums, p.stderr)
            assert not out.exists()
    for tok in ("0x0", " 0", "-0"):
        out = tmp_path / "k"
        p = _run_exe(video_built, "y4m-frame", str(src), str(out), tok)
        assert p.returncode == 1 and p.stderr.strip() == "y4m-frame" + nonneg, (tok, p.stderr)
        assert not out.exists()
    out = tmp_path / "o"
    p = _run_exe(video_built, "y4m-luma", str(tmp_path / "nosuch"), str(out), "0")
    assert p.returncode == 1, (p.stdout, p.stderr)
    assert p.stderr.startswith("video: "), p.stderr
    assert not p.stdout and not out.exists()
