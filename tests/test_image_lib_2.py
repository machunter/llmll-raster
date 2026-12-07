"""IMAGE-LIB-2: the Y4M modules, built through LLMLL's hole workflow.

Design: https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md
(Rev 4b), Parts A and D.

* S cells: the contracts, the holed skeletons (holed/), tools/holes.py and
  the shape checks of build.sh; from S4 on, the hole driver (sandboxes,
  patch, refine, the log, the briefs, the audit, the replay), proved end to
  end on the toy module of tests/fixtures/image_lib_2/toy/.

Every cell works in its own temporary folder: no sidecar, `work/` or
`.ast.json` lands in the repository. A cell that runs llmll needs a built
llmll (LLMLL_BIN, else `llmll` on PATH); a cell that verifies also needs
liquid-fixpoint and z3 (`needs_solver`); a cell that runs ffmpeg needs ffmpeg
and ffprobe (`needs_ffmpeg`).
"""

from __future__ import annotations

import json
import os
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


# ---------------------------------------------------------------------------
# Step 2: the hole driver, proved end to end on a toy module.

sys.path.insert(0, str(IMAGE_TOOLS))
import holes  # noqa: E402

TOY = Path(__file__).resolve().parent / "fixtures" / "image_lib_2" / "toy"
FORBIDDEN_PATHS = ("/Volumes/", "/Users/", "llmll-worktrees")

# plan.md "The refuting bodies": one wrong body per function and its verdict.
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
    """S11 (review B4). The whole workflow on the toy module: sandbox, brief,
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
    """S12 (review B1, A1). The forbidden strings are checked outside the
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
    """S13 (review S2). No committed file under holed/ or fills/ holds
    /Volumes/, /Users/ or llmll-worktrees; the check finds one that does; and
    scrub maps the repository root to $REPO."""
    assert machine_path_files(IMAGE) == []
    f = tmp_path / "fills" / "briefs" / "x" / "y.txt"
    f.parent.mkdir(parents=True)
    f.write_text("read /Users/a/b\n")
    assert machine_path_files(tmp_path) == [f]
    assert holes.scrub(f"{IMAGE}/work/swarm/a", IMAGE) == "$REPO/work/swarm/a"
