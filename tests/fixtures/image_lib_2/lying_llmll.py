"""A wrapper around the real llmll (ADV_REAL_LLMLL) whose `--json holes`
output is altered by ADV_LIE (tests of tools/holes.py check only):

- drop-is-digit: the entry at /statements/1/body is removed;
- retype-is-digit: that entry's inferred-type becomes "int";
- extra-hole: an entry at /statements/1/pre is added.

Every other call is passed through unchanged."""
import json
import os
import shlex
import subprocess
import sys

real = shlex.split(os.environ["ADV_REAL_LLMLL"])
args = sys.argv[1:]
p = subprocess.run([*real, *args], capture_output=True, text=True)
if args[:2] != ["--json", "holes"]:
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    sys.exit(p.returncode)
lie = os.environ.get("ADV_LIE", "")
out = []
for line in p.stdout.splitlines():
    if line.strip().startswith("["):
        holes = json.loads(line)
        if lie == "drop-is-digit":
            holes = [h for h in holes if h.get("pointer") != "/statements/1/body"]
        elif lie == "retype-is-digit":
            for h in holes:
                if h.get("pointer") == "/statements/1/body":
                    h["inferred-type"] = "int"
        elif lie == "extra-hole":
            holes.append({"agent": None, "inferred-type": "bool", "kind": "named",
                          "message": "hole: ?ghost", "pointer": "/statements/1/pre",
                          "status": "non-blocking"})
        line = json.dumps(holes)
    out.append(line)
sys.stdout.write("\n".join(out) + "\n")
sys.stderr.write(p.stderr)
sys.exit(p.returncode)
