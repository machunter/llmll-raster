"""Adversary tests for IMAGE-LIB-2 step 4 (y4m-hdr through typed holes).
Each test names the finding or surviving mutant it kills (see report.md).

They follow tests/test_image_lib_2.py: every case works in tmp_path, runs the
tools and build.sh of a copy of the repository, and never writes into the
repository. Copy this file to tests/.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGE = REPO_ROOT
IMAGE_TOOLS = IMAGE / "tools"
TIMEOUT_S = 300

solver = [
    pytest.mark.skipif(not os.environ.get("LLMLL_BIN"), reason="set LLMLL_BIN to a built llmll"),
    pytest.mark.skipif(shutil.which("liquid-fixpoint") is None and shutil.which("fixpoint") is None,
                       reason="needs liquid-fixpoint on PATH"),
    pytest.mark.skipif(shutil.which("z3") is None, reason="the native recheck needs z3 on PATH"),
]


def needs_solver(f):
    for m in solver:
        f = m(f)
    return f


def _repo_copy(dst: Path) -> Path:
    shutil.copytree(IMAGE, dst, ignore=shutil.ignore_patterns(
        ".git", ".github", "tests", "work", "build", "*.verified.json", "*.ast.json", "__pycache__"))
    return dst


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def _build(lib: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(lib / "build.sh"), *args], capture_output=True, text=True,
                          timeout=3 * TIMEOUT_S)


def _hdr_stage_only(lib: Path) -> None:
    """Step 5 made --stage y4m build y4m-hdr and y4m. A cell that breaks a
    y4m-hdr function y4m calls (or whose post y4m's proofs use) keeps
    testing y4m-hdr's class gate alone: the copy's build.sh stages y4m-hdr
    only, as it did when this cell was written."""
    _edit(lib / "build.sh", 'L6="y4m-hdr y4m"\n', 'L6="y4m-hdr"\n')


# ---------------------------------------------------------------------------
# F1 (MEDIUM): build.sh's y4m-hdr class gate is tested on one reject branch
# only (a kernel downgraded, H7). Its other three reject branches -- a
# function missing, a driver of the wrong class, a split of the wrong class --
# can each be deleted with every cell passing (mutants B9, B10, B11).


@needs_solver
def test_adv4_class_gate_refuses_a_missing_y4m_hdr_function(tmp_path):
    """Kills B9 (build.sh without the `missing` test). `field` removed from
    the root module, the skeleton and CONTRACTS.md together (contracts still
    match): build.sh --stage y4m must exit 1 naming the missing function."""
    lib = _repo_copy(tmp_path / "image")
    for f in ("y4m-hdr.llmll", "holed/y4m-hdr.llmll"):
        p = lib / f
        t = p.read_text().replace(" num-val field)", " num-val)")
        p.write_text(t[:t.index("  (def-shell field ")].rstrip() + ")\n")
    c = (lib / "CONTRACTS.md").read_text()
    a = c.index("### field\n")
    (lib / "CONTRACTS.md").write_text(c[:a] + c[c.index("## y4m\n", a):])
    _hdr_stage_only(lib)
    p = _build(lib, "--stage", "y4m")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "classify: missing ['y4m-hdr.field']" in p.stdout, p.stdout


@needs_solver
def test_adv4_class_gate_refuses_an_uncovered_y4m_hdr_driver(tmp_path):
    """Kills B10 (a driver accepted in any class). find-lf's post removed in
    the root module, the skeleton and CONTRACTS.md (`- post: none`): verify
    exits 0 and the contracts match, but find-lf is uncovered, so build.sh
    --stage y4m must exit 1 naming it."""
    lib = _repo_copy(tmp_path / "image")
    post = "    (post (or (= result -1) (and (>= result i) (< result (bytes-length buf)))))\n"
    for f in ("y4m-hdr.llmll", "holed/y4m-hdr.llmll"):
        _edit(lib / f, post, "")
    c = (lib / "CONTRACTS.md").read_text()
    old = "- post: `(or (= result -1) (and (>= result i) (< result (bytes-length buf))))`"
    k = c.index(old, c.index("### find-lf\n"))
    (lib / "CONTRACTS.md").write_text(c[:k] + "- post: none" + c[k + len(old):])
    _hdr_stage_only(lib)
    p = _build(lib, "--stage", "y4m")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "classify: y4m-hdr.find-lf is uncovered, want shape-verified" in p.stdout, p.stdout


@needs_solver
def test_adv4_class_gate_refuses_an_uncovered_split(tmp_path):
    """Kills B11 (a split function accepted in any class). field's fills
    entry made a refine that spawns x-part (no post), and x-part added to
    the root module with the same contract: contracts match, verify exits
    0, x-part is uncovered, so build.sh --stage y4m must exit 1 naming it."""
    lib = _repo_copy(tmp_path / "image")
    f = lib / "fills" / "y4m-hdr.sexp"
    t = f.read_text()
    k = t.index(";; ?field-body\n")
    body = t[k + len(";; ?field-body\n"):]
    f.write_text(t[:k] + ";; ?field-body refine\n" + body.rstrip() + "\n;; spawn\n"
                 "(def-shell x-part [buf: bytes pos: int] -> int (pre (>= pos 0)) ?x-part-body)\n")
    p = lib / "y4m-hdr.llmll"
    s = p.read_text().replace(" num-val field)", " num-val field x-part)")
    p.write_text(s.rstrip()[:-1] + "\n  (def-shell x-part [buf: bytes pos: int] -> int\n"
                 "    (pre (>= pos 0))\n    0))\n")
    r = _build(lib, "--stage", "y4m")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "classify: y4m-hdr.x-part is uncovered, want covered or shape-verified" in r.stdout, r.stdout


# ---------------------------------------------------------------------------
# F2 (MEDIUM): build.sh's stage selection is untested where this step
# changed it: the default build may drop y4m-hdr (B4), and --refill may stop
# shifting so `--refill --stage y4m` builds every stage (B2).


def _modules_of(tmp: Path, *args: str) -> dict[str, str]:
    """MODULES and REFILL as build.sh computes them for ARGS: a copy of
    build.sh that prints them just before its first llmll call and exits."""
    lib = _repo_copy(tmp)
    b = lib / "build.sh"
    t = b.read_text()
    marker = '"$LLMLL" version\nif [ -n "$REFILL" ]'
    assert t.count(marker) == 1, "build.sh changed shape; update this cell"
    b.write_text(t.replace(marker, 'echo "MODULES=$MODULES"; echo "REFILL=$REFILL"; exit 0\n' + marker))
    env = dict(os.environ, LLMLL_BIN=os.environ.get("LLMLL_BIN") or "llmll")
    p = subprocess.run(["sh", str(b), *args], capture_output=True, text=True, timeout=60, env=env)
    assert p.returncode == 0, p.stdout + p.stderr
    return dict(ln.split("=", 1) for ln in p.stdout.splitlines() if "=" in ln)


def test_adv4_stage_selection(tmp_path):
    """Kills B4 (5|all without $L6) and B2 (--refill without its shift): the
    default build and --stage 5 verify y4m-hdr after pnm and before main;
    --stage y4m and --refill --stage y4m verify y4m-hdr and y4m alone
    (y4m from step 5)."""
    for i, args in enumerate([(), ("--stage", "5")]):
        mods = _modules_of(tmp_path / f"a{i}", *args)["MODULES"].split()
        assert "y4m-hdr" in mods and mods.index("pnm") < mods.index("y4m-hdr") < mods.index("main"), mods
    got = _modules_of(tmp_path / "y", "--stage", "y4m")
    assert got["MODULES"].split() == ["y4m-hdr", "y4m"] and got["REFILL"] == "", got
    got = _modules_of(tmp_path / "r", "--refill", "--stage", "y4m")
    assert got["MODULES"].split() == ["y4m-hdr", "y4m"] and got["REFILL"] == "1", got


# ---------------------------------------------------------------------------
# F3 (LOW): ratchet's split inheritance is tested only in the accepting
# direction. R10 (any split exempt, whatever its parent) and R9
# (check_classes ignores its src) survive H6; neither is reachable today
# (every def-shell parent of y4m-hdr is F1-exempt, and ratchet main passes
# a.dir).


def test_adv4_ratchet_split_inherits_only_an_exempt_parent(tmp_path):
    """Kills R10 and R9. A split of a non-exempt parent (a kernel name) is
    not exempt; check_classes with src = a copy holding a split of field
    accepts it shape-verified, and without that src (no fills) refuses it."""
    sys.path.insert(0, str(IMAGE_TOOLS))
    import ratchet
    (tmp_path / "fills").mkdir()
    (tmp_path / "fills" / "y4m-hdr.sexp").write_text(
        ";; a split of field and one of is-digit\n"
        ";; ?field-body refine\n(x-part buf pos end t)\n;; spawn\n"
        "(def-shell x-part [buf: bytes pos: int end: int t: int] -> int (pre true) "
        "(post (= result -2)) ?x-part-body)\n"
        ";; ?is-digit-body refine\n(y-part b)\n;; spawn\n"
        "(def-shell y-part [b: int] -> bool (pre true) (post (= result true)) ?y-part-body)\n")
    assert ratchet.exempt("y4m-hdr.x-part", tmp_path)
    assert not ratchet.exempt("y4m-hdr.y-part", tmp_path)
    fails, _ = ratchet.check_classes({"y4m-hdr.x-part": "shape-verified"}, {}, {"y4m-hdr"}, tmp_path)
    assert not fails, fails
    fails, _ = ratchet.check_classes({"y4m-hdr.x-part": "shape-verified"}, {}, {"y4m-hdr"},
                                     tmp_path / "nowhere")
    assert any(f.startswith("y4m-hdr.x-part:") for f in fails), fails


# ---------------------------------------------------------------------------
# F4 (LOW): the seven drivers are shape-verified, so their `- does:` prose
# is checked only by hdrcheck's few witnesses. A differential cell: a
# Python reading of each does line, on seeded adversarial buffers, against
# the verified module run by `llmll test`.

MAGIC = b"YUV4MPEG2 "
MARK = b"FRAME\n"
ALPH = list(b"0123456789") * 3 + [32, 10, 87, 72, 70, 58, 67, 0, 255, 47, 57, 48, 120] + list(MAGIC) + list(MARK)


def _isd(b):
    return 48 <= b <= 57


def _find_lf(buf, i):
    return next((j for j in range(i, len(buf)) if buf[j] == 10), -1)


def _magic_ok(buf, i):
    return all(j < len(buf) and buf[j] == MAGIC[j] for j in range(i, 10))


def _marker_ok(buf, pos, i):
    return all(pos + j < len(buf) and buf[pos + j] == MARK[j] for j in range(i, 6))


def _find_param(buf, pos, end, tag):
    return next((j + 2 for j in range(pos, end) if j + 1 < end and buf[j] == 32 and buf[j + 1] == tag), -1)


def _num_end(buf, pos, k):
    e = pos
    while e < len(buf) and _isd(buf[e]):
        e += 1
    return -1 if e - pos >= 10 - k else e


def _num_val(buf, s, e):
    if s < 0 or e > len(buf) or not all(_isd(buf[j]) for j in range(s, e)):
        return 0
    return int(buf[s:e].decode())


def _field(buf, pos, end, t):
    e = _num_end(buf, pos, 0)
    if e == -1:
        return -3
    if e == pos or e > end or (e == end and t != 32) or (e < end and buf[e] != t):
        return -2
    return _num_val(buf, pos, e)


def _bx(buf):
    if not buf:
        return "(bytes-make 0 0)"
    s = "(bytes-make 1 %d)" % buf[-1]
    for b in reversed(buf[:-1]):
        s = "(bytes-concat (bytes-make 1 %d) %s)" % (b, s)
    return s


def _rbuf(rng):
    mode = rng.random()
    if mode < 0.15:
        # Repeated tags: the first occurrence wins (find-param, T21).
        ps = [rng.choice(["W", "H", "F", "C", "X"]) + str(rng.randint(0, 99)) for _ in range(rng.randint(2, 5))]
        return MAGIC + " ".join(ps).encode() + b"\n"
    if mode < 0.35:
        b = bytearray(MAGIC + b"W" + str(rng.randint(0, 10 ** rng.randint(1, 11))).encode() + b" H12 F30:1")
        b = bytearray(b[:rng.randint(0, len(b))])
        for _ in range(rng.randint(0, 2)):
            if b:
                b[rng.randrange(len(b))] = rng.choice(ALPH)
        if rng.random() < 0.6:
            b.append(10)
        return bytes(b)
    if mode < 0.45:
        b = bytearray(b"x" * rng.randint(0, 3) + MARK)
        for _ in range(rng.randint(0, 1)):
            b[rng.randrange(len(b))] = rng.choice(ALPH)
        return bytes(b[:rng.randint(0, len(b))])
    return bytes(rng.choice(ALPH) for _ in range(rng.randint(0, 14)))


def _cases(seed, n):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        buf = _rbuf(rng)
        L = len(buf)
        i = rng.randint(0, L)
        out.append(("find-lf", f"(find-lf {_bx(buf)} {i})", _find_lf(buf, i)))
        i = rng.randint(0, min(10, L))
        out.append(("magic-ok", f"(magic-ok {_bx(buf)} {i})", _magic_ok(buf, i)))
        pos = rng.randint(0, L)
        i = rng.randint(0, min(6, L - pos))
        out.append(("marker-ok", f"(marker-ok {_bx(buf)} {pos} {i})", _marker_ok(buf, pos, i)))
        end = rng.randint(0, L)
        pos = rng.randint(0, end)
        if rng.random() < 0.5 and L > 9:
            pos, end = 9, (_find_lf(buf, 9) if _find_lf(buf, 9) >= 0 else L)
        tag = rng.choice([87, 72, 70, 67, 32, 48])
        out.append(("find-param", f"(find-param {_bx(buf)} {pos} {end} {tag})", _find_param(buf, pos, end, tag)))
        pos = rng.randint(0, L)
        k = rng.choice([0, 0, 0, 1, 5, 8, 9])
        out.append(("num-end", f"(num-end {_bx(buf)} {pos} {k})", _num_end(buf, pos, k)))
        s = rng.randint(-2, L)
        e = s + rng.randint(1, 9)
        out.append(("num-val", f"(num-val {_bx(buf)} {s} {e})", _num_val(buf, s, e)))
        if L >= 1:
            end = rng.randint(0, L - 1)
            pos = rng.randint(0, end)
            t = rng.choice([32, 58, 32])
            out.append(("field", f"(field {_bx(buf)} {pos} {end} {t})", _field(buf, pos, end, t)))
    return out


def _module_text(cases):
    lines = ["(module hdrdiff", "  (import y4m-hdr)", "  (open y4m-hdr)"]
    for n, (f, call, exp) in enumerate(cases):
        if isinstance(exp, bool):
            body = call if exp else f"(not {call})"
        else:
            body = f"(= {call} {exp})"
        lines.append(f'  (check "{f}: case {n} expect {exp}" :subject {f}\n    (for-all [x: int] {body}))')
    return "\n".join(lines) + ")\n"


@needs_solver
def test_adv4_drivers_match_their_does_lines(tmp_path):
    """F4. ~1100 seeded cases of the seven drivers against a Python reading
    of their CONTRACTS.md `does` lines: every check PBTPassed. A wrong
    expectation planted in one case is PBTFailed (the cell can fail)."""
    llmll = [os.environ.get("LLMLL_BIN") or "llmll"]
    shutil.copy(IMAGE / "y4m-hdr.llmll", tmp_path / "y4m-hdr.llmll")
    v = subprocess.run([*llmll, "verify", "y4m-hdr.llmll"], cwd=tmp_path, capture_output=True,
                       text=True, timeout=TIMEOUT_S)
    assert v.returncode == 0, v.stdout + v.stderr
    first = b"YUV4MPEG2 W2 H3 W5 H7\n"
    cases = [("find-param", f"(find-param {_bx(first)} 9 21 87)", 11),
             ("find-param", f"(find-param {_bx(first)} 9 21 72)", 14)] + _cases(20261207, 160)

    def run(cs):
        (tmp_path / "hdrdiff.llmll").write_text(_module_text(cs))
        p = subprocess.run([*llmll, "--json", "test", "hdrdiff.llmll"], cwd=tmp_path,
                           capture_output=True, text=True, timeout=TIMEOUT_S)
        return json.loads(p.stdout)["results"]

    rs = run(cases)
    assert len(rs) == len(cases), (len(rs), len(cases))
    bad = [r for r in rs if r["status"] != "PBTPassed"]
    assert not bad, bad[:10]
    k = next(i for i, c in enumerate(cases) if c[0] == "find-lf")
    wrong = list(cases)
    wrong[k] = (wrong[k][0], wrong[k][1], wrong[k][2] + 7)
    st = [r["status"] for r in run(wrong)]
    assert st[k] == "PBTFailed" and st.count("PBTFailed") == 1, st
