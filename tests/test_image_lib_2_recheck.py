"""Re-check tests for IMAGE-LIB-2 step 2 (tools/holes.py), snapshot 1e99c004.
Copy into tests/ next to tests/test_image_lib_2_adversary.py (they reuse its
fixture and helpers).

- R1 (MEDIUM, surviving mutant R03): the `--agent` label scrub in
  render_brief is not pinned. Fails on the mutant `label=scrub(label, dir)`
  -> `label=label`; passes on 1e99c004.
- R2 (LOW, surviving mutants R06/R07/R08): audit (e2) forbids /home/,
  /private/ and /tmp/; only /var/ is tested. Each case fails on its mutant.
- R3 (LOW, new safe wrong result): a sandbox under DIR whose relative path
  has a `/tmp/` (or `/var/`, `/home/`, `/private/`) segment gives a brief that
  audit (e2) refuses. Fails on 1e99c004.
"""

from __future__ import annotations

import pytest

from test_image_lib_2 import _holes, holes, needs_solver  # noqa: F401
from test_image_lib_2_adversary import _copy, toy_done  # noqa: F401


@needs_solver
def test_recheck_brief_label_is_scrubbed(toy_done, tmp_path):
    """R1. A machine path in `--agent` must not reach fills/briefs/."""
    t, docs = _copy(toy_done, tmp_path)
    p = _holes(t, "brief", "toy", "inc", "work/swarm/toy/inc-r1", "--agent", "/Users/a/agent-x", docs=docs)
    assert p.returncode == 0, p.stderr
    saved = (t / "fills/briefs/toy/inc-r1.txt").read_text()
    assert "/Users/" not in saved


@needs_solver
@pytest.mark.parametrize("root", ["/home/", "/private/", "/tmp/", "/var/", "/Volumes/", "/Users/"])
def test_recheck_audit_e2_forbids_each_machine_root(toy_done, tmp_path, root):
    """R2. Each machine root after the contract block fails (e2)."""
    t, _ = _copy(toy_done, tmp_path)
    b = t / "fills/briefs/toy/ok3-r1.txt"
    text = b.read_text().replace(holes.CONTRACT_END + "\n", holes.CONTRACT_END + f"\ncase file {root}x/c.y4m\n")
    msg = holes.audit_brief(t, "toy", "ok3", text)
    assert msg is not None and msg.startswith("(e2)"), msg


@needs_solver
def test_recheck_sandbox_under_dir_with_tmp_segment_passes_audit_brief(toy_done, tmp_path):
    """R3. `sandbox --at work/tmp/sb` is inside DIR and holds no machine path;
    its saved brief must pass audit_brief."""
    t, docs = _copy(toy_done, tmp_path)
    assert _holes(t, "sandbox", "toy", "inc", "--at", "work/tmp/sb", docs=docs).returncode == 0
    p = _holes(t, "brief", "toy", "inc", "work/tmp/sb", "--agent", "t09", docs=docs)
    assert p.returncode == 0, p.stderr
    text = (t / "fills/briefs/toy/sb.txt").read_text()
    assert holes.audit_brief(t, "toy", "inc", text) is None


@needs_solver
def test_recheck_audit_a_ties_last_apply_bodies_to_fills(toy_done, tmp_path):
    """R4. A fill accepted and assembled after the last apply run, which no
    apply ever proved, must fail audit (a); `refill` refuses it too."""
    t, docs = _copy(toy_done, tmp_path)
    (t / "bodies/inc2.sexp").write_text("(+ 1 x)\n")
    p = _holes(t, "sandbox", "toy", "inc", docs=docs)
    assert p.returncode == 0, p.stderr
    sb = p.stdout.splitlines()[0]
    for args in (("brief", "toy", "inc", sb, "--agent", "t03"),
                 ("try", "toy", "inc", "bodies/inc2.sexp", sb, "--agent", "t03"),
                 ("accept", "toy", "inc", sb),
                 ("assemble", "toy")):
        q = _holes(t, *args, docs=docs)
        assert q.returncode == 0, (args, q.stdout, q.stderr)
    assert "(+ 1 x)" in (t / "fills/toy.sexp").read_text()
    a = _holes(t, "audit", "toy", docs=docs)
    assert a.returncode == 1, a.stdout + a.stderr
    assert a.stdout.startswith("audit: (a) apply run") and "inc" in a.stdout, a.stdout
