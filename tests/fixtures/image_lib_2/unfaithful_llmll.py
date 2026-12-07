"""A wrapper around the real llmll (ADV_REAL_LLMLL) that reports every
refined function as unfaithful (tests of tools/holes.py refine only): in the
JSON response of `--json refine`, each `body_faithful: true` becomes false.

llmll 0.45.0 verifies a refined body itself, so no real refine was found that
gives PatchSuccess with `body_faithful: false`; this stub stands in for one.
Every other call is passed through unchanged."""
import json
import os
import shlex
import subprocess
import sys

real = shlex.split(os.environ["ADV_REAL_LLMLL"])
args = sys.argv[1:]
p = subprocess.run([*real, *args], capture_output=True, text=True)
if args[:2] != ["--json", "refine"]:
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    sys.exit(p.returncode)


def lie(v):
    if isinstance(v, dict):
        return {k: (False if k == "body_faithful" and x is True else lie(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [lie(x) for x in v]
    return v


out = []
for line in p.stdout.splitlines():
    if line.strip().startswith("{"):
        line = json.dumps(lie(json.loads(line)))
    out.append(line)
sys.stdout.write("\n".join(out) + ("\n" if out else ""))
sys.stderr.write(p.stderr)
sys.exit(p.returncode)
