"""Adversary tests for IMAGE-LIB-2 step 2 (tools/holes.py), to sit beside
tests/test_image_lib_2.py (they reuse its helpers and the toy fixture).

Findings (fail on d70a7360, must pass after the fix):
- F1 (brief paths): saved briefs hold machine paths from `--case` text and
  from a sandbox outside DIR; audit (e2) does not see /var/, /private/, /tmp/.
- F2 (failed apply logged as success): `apply --log` appends all-PatchSuccess
  records before its last two checks (no open hole left, generated text ==
  patched AST), so `audit` passes on an apply run that exited 1.

Mutant kills (pass on d70a7360, fail on the named mutant):
- M26 apply without --require-proof, M27 apply refine without body_faithful,
  M28 apply without the open-hole check, M32 refill without the byte compare,
  M35/M37/M38/M40/M41/M42 audit (e1)-checkout, (e)-no-brief, (a)-result,
  (b)-spawns, (f)-depth, (f)-count, M45/M51 scrub of other absolute paths and
  of note details.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from test_image_lib_2 import TOY, _holes, _log, _edit_log, _toy_run, holes, needs_solver  # noqa: F401


@pytest.fixture(scope="module")
def toy_done(tmp_path_factory):
    """The finished toy module (the S11 witnesses), and its docs dir."""
    base = tmp_path_factory.mktemp("adv-toy")
    t = base / "T"
    shutil.copytree(TOY, t)
    docs = base / "llmll-docs"
    docs.mkdir()
    o = _toy_run(t, docs)
    assert o["audit"].returncode == 0, o["audit"].stdout + o["audit"].stderr
    return t, docs


def _copy(toy_done, tmp_path) -> tuple[Path, Path]:
    t, docs = toy_done
    cp = tmp_path / "T"
    shutil.copytree(t, cp)
    return cp, docs


def _cut_fills(t: Path, marker: str) -> None:
    p = t / "fills" / "toy.sexp"
    s = p.read_text()
    p.write_text(s[:s.index(marker)])


def _set_fills_body(t: Path, fn: str, body: str) -> None:
    p = t / "fills" / "toy.sexp"
    lines = p.read_text().splitlines()
    k = next(i for i, ln in enumerate(lines) if ln.startswith(f";; ?{fn}-body"))
    lines[k + 1] = body
    p.write_text("\n".join(lines) + "\n")


MACHINE = ("/Volumes/", "/Users/", "/home/", "/private/", "/tmp/", "/var/")


# --- F1: no machine path in a saved brief -------------------------------------

@needs_solver
def test_brief_paths_case_text_is_scrubbed(toy_done, tmp_path):
    """F1. `brief --case` text goes into fills/briefs/ unscrubbed (step 5 passes
    ffmpeg failing cases, whose files live under /var/folders or /tmp)."""
    t, docs = _copy(toy_done, tmp_path)
    case = "inc 5 differs; input /var/folders/ab/T/case-1.y4m, out /private/tmp/x/o.y4m, see /Users/a/b"
    p = _holes(t, "brief", "toy", "inc", "work/swarm/toy/inc-r1", "--agent", "t01", "--case", case, docs=docs)
    assert p.returncode == 0, p.stderr
    saved = (t / "fills/briefs/toy/inc-r1.txt").read_text()
    for s in MACHINE:
        assert s not in saved, s


@needs_solver
def test_brief_paths_sandbox_outside_dir_is_not_saved(toy_done, tmp_path):
    """F1 twin. A sandbox made with `--at` outside DIR is written into the saved
    brief as an absolute path. Either refuse (exit 2) or save no machine path."""
    t, docs = _copy(toy_done, tmp_path)
    out = tmp_path / "outside-sb"
    assert _holes(t, "sandbox", "toy", "inc", "--at", str(out), docs=docs).returncode == 0
    p = _holes(t, "brief", "toy", "inc", str(out), "--agent", "t01", docs=docs)
    saved = t / "fills/briefs/toy/outside-sb.txt"
    if p.returncode == 0:
        text = saved.read_text()
        for s in (*MACHINE, str(tmp_path), str(tmp_path.resolve())):
            assert s not in text, s
    else:
        assert p.returncode == 2 and not saved.exists()


@needs_solver
def test_brief_paths_audit_e2_sees_every_machine_root(toy_done, tmp_path):
    """F1 class, audit side: (e2) must refuse any absolute machine path outside the
    contract block, not only /Volumes/ and /Users/."""
    t, _ = _copy(toy_done, tmp_path)
    b = t / "fills/briefs/toy/ok3-r1.txt"
    b.write_text(b.read_text().replace(holes.CONTRACT_END + "\n",
                                       holes.CONTRACT_END + "\ncase file /var/folders/ab/c.y4m\n"))
    p = _holes(t, "audit", "toy")
    assert p.returncode == 1 and p.stdout.startswith("audit: (e"), p.stdout + p.stderr


# --- F2: a failed apply must not satisfy audit (a) ----------------------------

@needs_solver
def test_failed_apply_open_split_hole_fails_audit(toy_done, tmp_path):
    """F2. fills/toy.sexp without the ?is-three-body entry: apply exits 1 (holes
    with no entry), and audit must not pass on that run."""
    t, _ = _copy(toy_done, tmp_path)
    _cut_fills(t, ";; ?is-three-body")
    p = _holes(t, "apply", "toy", "work/apply/again", "--log", "fills/hole-log.jsonl")
    assert p.returncode == 1 and "holes with no entry: ?is-three-body" in p.stderr, p.stdout + p.stderr
    a = _holes(t, "audit", "toy")
    assert a.returncode == 1 and a.stdout.startswith("audit: (a)"), a.stdout + a.stderr


@needs_solver
def test_failed_apply_text_mismatch_fails_audit(toy_done, tmp_path, monkeypatch, capsys):
    """F2 twin. The renderer case of S11, with --log: apply exits 1 (generated text
    differs) and audit must not pass on that run."""
    t, _ = _copy(toy_done, tmp_path)
    orig = holes.render_module

    def bad(skeleton, entries):
        entries = [dict(e) for e in entries]
        entries[-1]["body"] = entries[-1]["body"][:-1]
        return orig(skeleton, entries)

    monkeypatch.setattr(holes, "render_module", bad)
    rc = holes.main(["--dir", str(t), "apply", "toy", "work/apply/again", "--log", "fills/hole-log.jsonl"])
    assert rc == 1 and "generated text differs" in capsys.readouterr().err
    monkeypatch.setattr(holes, "render_module", orig)
    a = _holes(t, "audit", "toy")
    assert a.returncode == 1 and a.stdout.startswith("audit: (a)"), a.stdout + a.stderr


# --- mutant kills: apply and refill -------------------------------------------

@needs_solver
def test_mut_apply_requires_proof(toy_done, tmp_path):
    """M26. A fill that passes only as assumed (an unfilled hole) is refused."""
    t, _ = _copy(toy_done, tmp_path)
    _set_fills_body(t, "inc", "(+ x ?zz)")
    p = _holes(t, "apply", "toy", "work/apply/again")
    assert p.returncode == 1 and "?inc-body /statements/1/body: PatchNotProved" in p.stdout, p.stdout + p.stderr


@needs_solver
def test_mut_apply_refine_requires_body_faithful(toy_done, tmp_path):
    """M27. A refine entry whose body is not body-faithful is refused."""
    t, _ = _copy(toy_done, tmp_path)
    _set_fills_body(t, "ok3", "(if (>= i (bytes-length buf)) false (and ?zz (is-three buf i)))")
    p = _holes(t, "apply", "toy", "work/apply/again")
    assert p.returncode == 1 and "?ok3-body /statements/2/body: RefineNotFaithful" in p.stdout, p.stdout + p.stderr


@needs_solver
def test_mut_apply_refuses_open_split_hole(toy_done, tmp_path):
    """M28. A spawned function with no fills entry leaves its hole open: exit 1."""
    t, _ = _copy(toy_done, tmp_path)
    _cut_fills(t, ";; ?is-three-body")
    p = _holes(t, "apply", "toy", "work/apply/again")
    assert p.returncode == 1 and "holes with no entry: ?is-three-body" in p.stderr, p.stdout + p.stderr


@needs_solver
def test_mut_refill_detects_an_edited_module(toy_done, tmp_path):
    """M32. refill compares DIR/MODULE.llmll with the replay byte for byte."""
    t, _ = _copy(toy_done, tmp_path)
    p = t / "toy.llmll"
    p.write_text(p.read_text().replace("(+ x 1)", "(+ 1 x)"))
    r = _holes(t, "refill", "toy")
    assert r.returncode == 1 and "differs from the replay" in r.stderr, r.stdout + r.stderr


# --- mutant kills: audit sub-checks -------------------------------------------

def _audit_letter(t: Path) -> str:
    p = _holes(t, "audit", "toy")
    assert p.returncode == 1, p.stdout + p.stderr
    return p.stdout


@needs_solver
def test_mut_audit_checkout_block_pointer(toy_done, tmp_path):
    """M35. (e1): the checkout block must hold this hole's pointer."""
    t, _ = _copy(toy_done, tmp_path)
    b = t / "fills/briefs/toy/inc-r1.txt"
    b.write_text(b.read_text().replace('"pointer":"/statements/1/body"', '"pointer":"/statements/2/body"', 1))
    assert '"/statements/2/body"' in b.read_text()
    assert _audit_letter(t).startswith("audit: (e1) the checkout block")


@needs_solver
def test_mut_audit_missing_brief(toy_done, tmp_path):
    """M37. (e): every swarm sandbox has a saved brief."""
    t, _ = _copy(toy_done, tmp_path)
    (t / "fills/briefs/toy/inc-r1.txt").unlink()
    assert _audit_letter(t).startswith("audit: (e) no brief")


@needs_solver
def test_mut_audit_apply_result(toy_done, tmp_path):
    """M38. (a): every record of the last apply run is PatchSuccess."""
    t, _ = _copy(toy_done, tmp_path)

    def ch(recs):
        next(r for r in recs if r["phase"] == "apply" and r["fn"] == "is-three")["result"] = "PatchVerifyError"
        return recs
    _edit_log(t, ch)
    assert _audit_letter(t).startswith("audit: (a) apply run 1: not PatchSuccess")


@needs_solver
def test_mut_audit_spawn_forms(toy_done, tmp_path):
    """M40. (b): the refine record's new forms equal those of fills/toy.sexp."""
    t, _ = _copy(toy_done, tmp_path)

    def ch(recs):
        r = next(r for r in recs if r["op"] == "refine" and r["phase"] == "swarm")
        r["spawns"][0]["text"] = r["spawns"][0]["text"].replace("(>= j 0)", "(>= j 1)")
        return recs
    _edit_log(t, ch)
    assert _audit_letter(t).startswith("audit: (b) ok3: the new forms differ")


@needs_solver
def test_mut_audit_refine_depth(toy_done, tmp_path):
    """M41. (f): a refine of a depth-2 parent is refused."""
    t, _ = _copy(toy_done, tmp_path)

    def ch(recs):
        next(r for r in recs if r["op"] == "refine" and r["phase"] == "swarm")["depth"] = 2
        return recs
    _edit_log(t, ch)
    assert _audit_letter(t).startswith("audit: (f) ok3: a refine at depth 2")


@needs_solver
def test_mut_audit_refine_count(toy_done, tmp_path):
    """M42. (f): a refine with more than 3 new functions is refused (a rejected
    refine record, so (b) does not see it first)."""
    t, _ = _copy(toy_done, tmp_path)

    def ch(recs):
        r = dict(next(r for r in recs if r["op"] == "refine" and r["phase"] == "swarm"))
        r.update(result="PatchVerifyError", attempt=99, spawns=[r["spawns"][0]] * 4)
        return recs + [r]
    _edit_log(t, ch)
    assert _audit_letter(t).startswith("audit: (f) ok3: 4 new functions")


# --- mutant kills: scrub ------------------------------------------------------

def test_mut_scrub_maps_other_absolute_paths(tmp_path):
    """M45. scrub maps every absolute path under the machine roots, not only DIR."""
    got = holes.scrub("a /home/u/x.y4m b /private/var/f/y.txt c /tmp/z", tmp_path / "repo")
    assert got == "a <abs>/x.y4m b <abs>/y.txt c <abs>/z"


@needs_solver
def test_mut_note_detail_is_scrubbed(toy_done, tmp_path):
    """M51. A note's detail reaches fills/ scrubbed."""
    t, _ = _copy(toy_done, tmp_path)
    p = _holes(t, "note", "toy", "inc", "--phase", "crosscheck", "--result", "CrossCheckFailed",
               "--detail", f"ffmpeg differs on /var/folders/ab/c.y4m in {t}/work/x")
    assert p.returncode == 0, p.stderr
    rec = _log(t / "fills/hole-log.jsonl")[-1]
    assert rec["detail"] == "ffmpeg differs on <abs>/c.y4m in $REPO/work/x", rec["detail"]
