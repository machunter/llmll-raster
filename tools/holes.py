"""The hole workflow of IMAGE-LIB-2: skeletons in holed/, bodies in fills/.

    python3 -I tools/holes.py [--dir DIR] COMMAND ...

A Y4M module is not written by hand. Its contracts go into CONTRACTS.md
first; then `DIR/holed/MODULE.llmll` holds the skeleton, every body a typed
hole `?<fn>-body`; then each hole is filled through `llmll checkout` and
`llmll patch` (or `llmll refine`, which splits a hole into new functions),
and the bodies are kept in `DIR/fills/MODULE.sexp`. The precedent is
`tools/fill.py` of llmll's `examples/y4m`.

Commands (relative path arguments are relative to DIR; every path holes.py
records is relative to DIR when it is inside DIR):
- `check MODULE ...`: the shape check of each skeleton (below).
- `splits MODULE`: `split: MODULE.<sub> <parent> <depth>` per split function
  of `DIR/fills/MODULE.sexp`; nothing when there is none.
- `base MODULE OUT`: the imports of MODULE in OUT, each verified once
  (`llmll verify --trust-report`), as `check` picks them.
- `sandbox MODULE FN [--at PATH] [--base BASE]`: a sandbox for skeleton hole
  FN (default `work/swarm/MODULE/FN-r<N>`): the skeleton, its imports (from
  BASE with their sidecars, or verified), the JSON-AST, a checkout of FN's
  hole (`checkout-FN.json`) and `meta.json` (depths, parents, attempt base).
  It runs `merge-all MODULE` first.
- `checkout MODULE FN SANDBOX`: checks out an open split hole of a sandbox.
- `try MODULE FN BODYFILE SANDBOX --agent L [--dry-run]`: one patch, with a
  `test` op (the hole is still there) and a `replace` op, through
  `llmll --json patch ... --require-proof`. Exit 0 PatchSuccess, 1 a
  rejection (or EmitError: the body does not parse or type), 3
  PatchVerifyUnavailable, 2 a tool error.
- `refine MODULE FN REQFILE SANDBOX --agent L [--dry-run]`: a split (below).
- `status SANDBOX`: the open holes of the sandbox's root subtree; exit 0 when
  none is open.
- `accept MODULE FN SANDBOX`: FN's fragment (FN and its split functions) to
  `work/parts/MODULE/FN.sexp`, then `merge SANDBOX`.
- `merge SANDBOX`: appends the sandbox's log records, each through `scrub`,
  to `fills/hole-log.jsonl`. `.merged` holds the number of records merged, so
  no record is appended twice; exit 2 when there is nothing new.
  `merge-all MODULE` merges every sandbox of MODULE with new records.
- `brief MODULE FN SANDBOX --agent L [--retry] [--case TEXT]`: the subagent
  brief (below).
- `note MODULE FN --phase P --result R --detail TEXT`: a note record.
- `assemble MODULE`: `fills/MODULE.sexp` from `work/parts/MODULE/`.
- `apply MODULE WORK [--log FILE] [--install] [--dry-run]`: the sequential
  application of `fills/MODULE.sexp` to a fresh copy of the skeleton, and the
  generated `WORK/MODULE.llmll`, whose JSON-AST must equal the patched one.
- `refill MODULE ... [--work DIR2]`: `apply` without a log, compared byte for
  byte with `DIR/MODULE.llmll`.
- `report`: `fills/HOLES.md` from the log. `audit MODULE`: checks (a)-(f).

Why sandboxes: two concurrent `llmll patch` runs on one module can both
report PatchSuccess and lose one fill, and after one fill every other open
token of the module is stale (llmll roadmap row PATCH-LOCK-1). So each
subagent fills its hole in a private copy of the skeleton, and `apply` then
patches one file in sequence. Every llmll run happens in a sandbox, under
`DIR/work/` or in a temporary directory, never in DIR itself.

Refine (measured, llmll 0.45.0): a refine request carries no `test` op (refine
answers PatchAuthError: aside from the fill, every op must be an additive
`add /statements/-`), and llmll's vacuity gate rejects a sub-contract that a
constant body satisfies (PatchApplyError, "spawned sub-contract ... is
vacuous"). `refine` refuses, before it calls llmll (exit 2): a `def` parent,
a parent at depth 2 (`depth cap 2`), more than 3 new functions, and a new
function that is not a `def-shell`, has no `post`, has a body other than
`?<name>-body` or reuses a name. It accepts only PatchSuccess with
`body_faithful: true` for FN; any other PatchSuccess restores the sandbox,
releases the old token, checks FN out again and gives RefineNotFaithful
(exit 1).

Accepted deviations from the plan (person, A8): `merge` appends only the
records newer than the stored `.merged` count and exits 2 only when nothing
is new (no record is appended twice; `sandbox` runs `merge-all` while other
sandboxes of the module are still live); `status` lists only the holes of
the sandbox's own function and its splits; relative path arguments are read
relative to DIR; a refine that fails `body_faithful` releases the old token
before it checks FN out again (a restored lock file still holds that token).

Briefs: `brief` prints the subagent's prompt and saves it to
`fills/briefs/MODULE/<sandbox>.txt` with three placeholders in place of the
machine paths: `$REPO` (the absolute DIR), `$LLMLL_BIN` (the llmll binary)
and `$LLMLL_DOCS` (the llmll checkout holding LLMLL.md and
docs/getting-started.md, from the environment variable LLMLL_DOCS; `brief`
exits 2 when it is unset). Substituting the three gives the printed prompt
byte for byte. A saved brief holds the checkout response: an expired checkout
token, a timestamp and a source hash, which are not secrets. `scrub` maps
DIR, the binary and the docs root to the placeholders and any other absolute
path to `<abs>/<last component>`; every log record passes through it before
it reaches `fills/`, and so does every free text of a saved brief (the
checkout response, `--agent`, `--case` and the retry history). `brief`
refuses (exit 2) a sandbox outside DIR, which a saved brief could not name
relative to `$REPO`. The brief's last rule is the module's: the y4m
read-and-slice rule for y4m-hdr and y4m, and for the PNG modules of
PNG-FILTER-1 and PNG-FILTER-2 (holes.PNG_MODULES) a rule that keeps the Python reference out (audit (e2) forbids
`pngref`). Audit (e2) forbids, beside the plan's strings, the
other machine roots `scrub` maps: /home/, /private/, /tmp/ and /var/.
`scrub` rewrites a machine root, and (e2) refuses one of those four, only at
the start of a path token (not after a path character), so a sandbox inside
DIR such as `work/tmp/sb` is neither refused nor rewritten; /Volumes/ and
/Users/ stay plain substrings in (e2), as the plan's list has them.

`apply --log` appends a run's records only once the run's outcome is known,
each with `run_result`: `ApplyOK` after every check of `apply` passed (no
hole left open, generated text equal to the patched JSON-AST), else the
first failure. Audit (a) accepts only a last run whose verdict is ApplyOK
and whose record bodies equal the current bodies of `fills/MODULE.sexp`,
and takes its node set from the skeleton functions plus every split of
`fills/MODULE.sexp`, not from the entries alone.

`check MODULE ...` is the shape check of each skeleton. The imports come
from `DIR/<imp>.llmll` when it exists, else from `DIR/holed/<imp>.llmll`.
In a temporary copy (never in DIR) it first verifies (`llmll verify
--trust-report`), leaf first, every module a root import imports, since
`llmll check` refuses a filled body's call into an unverified module (an
error naming the import when that verify fails); then it checks that `llmll
check` exits 0,
that the emitted JSON-AST has exactly one hole per `def`/`def-shell`, named
`?<fn>-body`, as the whole body, and that `llmll --json holes` reports an
`inferred-type` equal to the declared return type. It prints `holes: MODULE
<pointer> ?<fn>-body <type>` per hole and `holes: MODULE: N holes, one per
function`. It exits 1 naming `MODULE.<fn>` on any difference (when `llmll
check` fails, each function is checked alone to name the one at fault).

`fills/MODULE.sexp` holds `;;` header lines, then one entry per node in apply
order: `;; ?<fn>-body` and the body lines (a patch fill), or `;; ?<fn>-body
refine`, the body lines, and per new function a line `;; spawn` and one
`(def-shell <name> [...] -> T (pre ...) (post ...) ?<name>-body)` form. The
function `splits(dir, module)` lists the split functions for
tools/contracts.py, tools/ratchet.py, build.sh and the tests.

Exit 2 on a usage or read error. The llmll binary comes from LLMLL_BIN, else
LLMLL, else `llmll` on PATH (exit 2 when there is none). Every verify, patch
and refine of a module listed in DIR/solver-limits.txt runs with that
module's options (PNG-FILTER-2: at-paeth), as build.sh's verify does.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sexp  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
TIMEOUT_S = 300
FN_KINDS = ("def", "def-shell")
_ENTRY = re.compile(r"^;; \?(\S+)-body(?: (refine))?\s*$")
_SPAWN = re.compile(r"^;; spawn\s*$")


def llmll_cmd() -> list[str]:
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            return shlex.split(os.environ[var])
    found = shutil.which("llmll")
    if found:
        return [found]
    print("no llmll: set LLMLL_BIN (or LLMLL) to a built llmll (v0.45.0 or later), "
          "or put llmll on PATH", file=sys.stderr)
    sys.exit(2)


def solver_limits(dir: Path, mod: str) -> list[str]:
    """MOD's llmll global options from DIR/solver-limits.txt (the format
    build.sh and tools/classify.py read: <module> <options>), else []."""
    f = dir / "solver-limits.txt"
    if f.exists():
        for line in f.read_text().splitlines():
            parts = line.split("#", 1)[0].split()
            if parts and parts[0] == mod:
                return parts[1:]
    return []


def _llmll(cwd: Path, *args: str, lim: list[str] | None = None) -> subprocess.CompletedProcess:
    """llmll ARGS in CWD, with the global options LIM (a module's solver
    limits) first. A --time-limit in LIM extends the timeout by that much."""
    lim = list(lim or [])
    timeout = TIMEOUT_S
    if "--time-limit" in lim:
        timeout += int(lim[lim.index("--time-limit") + 1])
    return subprocess.run([*llmll_cmd(), *lim, *args], cwd=cwd, capture_output=True,
                          text=True, timeout=timeout)


# --- fills/MODULE.sexp --------------------------------------------------------

def read_fills(path: Path) -> list[dict]:
    """The entries of one fills file, in file order: {'fn', 'refine', 'body'
    (text), 'spawns': [def-shell form, ...], 'spawn_texts': [their text, ...]}."""
    entries: list[dict] = []
    cur = None  # the list of lines being collected
    for n, line in enumerate(path.read_text().splitlines(), 1):
        m = _ENTRY.match(line)
        if m:
            entries.append({"fn": m.group(1), "refine": m.group(2) is not None,
                            "body": [], "spawns": []})
            cur = entries[-1]["body"]
        elif _SPAWN.match(line):
            if not entries or not entries[-1]["refine"]:
                raise ValueError(f"{path}:{n}: a spawn line outside a refine entry")
            entries[-1]["spawns"].append([])
            cur = entries[-1]["spawns"][-1]
        elif line.startswith(";;"):
            continue
        elif cur is not None:
            cur.append(line)
        elif line.strip():
            raise ValueError(f"{path}:{n}: text before the first entry")
    for e in entries:
        e["body"] = "\n".join(e["body"]).strip()
        forms = []
        for lines in e["spawns"]:
            got = sexp.parse("\n".join(lines))
            if len(got) != 1 or not isinstance(got[0], sexp.Lst) or len(got[0]) < 2 \
                    or got[0][0] != "def-shell" or not isinstance(got[0][1], str):
                raise ValueError(f"{path}: ?{e['fn']}-body: a spawn is not one (def-shell <name> ...) form")
            forms.append(got[0])
        e["spawn_texts"] = ["\n".join(lines).strip() for lines in e["spawns"]]
        e["spawns"] = forms
    return entries


def spawn_forms(dir: Path, module: str) -> dict[str, sexp.Lst]:
    """{split function: its def-shell form} of `dir/fills/module.sexp`."""
    path = Path(dir) / "fills" / f"{module}.sexp"
    if not path.exists():
        return {}
    out: dict[str, sexp.Lst] = {}
    for e in read_fills(path):
        for form in e["spawns"]:
            if form[1] in out:
                raise ValueError(f"{path}: split function {form[1]} spawned twice")
            out[form[1]] = form
    return out


def splits(dir: Path, module: str) -> dict[str, tuple[str, int]]:
    """{split function: (parent, depth)} of `dir/fills/module.sexp`; empty
    when the file does not exist. A skeleton function has depth 0."""
    path = Path(dir) / "fills" / f"{module}.sexp"
    if not path.exists():
        return {}
    out: dict[str, tuple[str, int]] = {}
    for e in read_fills(path):
        depth = out[e["fn"]][1] if e["fn"] in out else 0
        for form in e["spawns"]:
            if form[1] in out:
                raise ValueError(f"{path}: split function {form[1]} spawned twice")
            out[form[1]] = (e["fn"], depth + 1)
    return out


# --- check --------------------------------------------------------------------

def _source(dir: Path, mod: str) -> Path:
    for p in (dir / f"{mod}.llmll", dir / "holed" / f"{mod}.llmll"):
        if p.exists():
            return p
    raise ValueError(f"{mod}: neither {dir / f'{mod}.llmll'} nor {dir / 'holed' / f'{mod}.llmll'} exists")


def _copy_imports(dir: Path, src: Path, into: Path, seen: set[str]) -> None:
    for imp in sexp.module(src)["imports"]:
        if imp in seen:
            continue
        seen.add(imp)
        p = _source(dir, imp)
        shutil.copy(p, into / f"{imp}.llmll")
        _copy_imports(dir, p, into, seen)


def _callee_imports(dir: Path, mod: str) -> list[str]:
    """The imports of `holed/mod.llmll` that `check` verifies before `llmll
    check`, leaf first: every module imported by a root (filled) import. A
    filled body that calls a `def` of another module is strict-core, and
    `llmll check` refuses the call unless the callee's module has a
    `.verified.json` (at-avg.avg-at calls at-avgk.avg-k). The skeleton's own
    bodies are holes and call nothing, and a holed import calls nothing, so
    the imports only they import need no sidecar."""
    order = _import_order(dir, mod)
    need: set[str] = set()
    for imp in order:
        src = _source(dir, imp)
        if src.parent == dir:  # a root module, not holed/
            need.update(sexp.module(src)["imports"])
    return [imp for imp in order if imp in need]


def _type(t) -> str:
    if not isinstance(t, dict):
        return "?"
    k = t.get("kind")
    if k == "primitive":
        return t["name"]
    if k == "bytes-unsized":
        return "bytes"
    if k == "bytes" and isinstance(t.get("length"), int):
        return f"bytes[{t['length']}]"
    if k == "named":
        return t["name"]
    return "?"


def _holes_in(node, ptr: str, out: list) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("kind"), str) and node["kind"].startswith("hole"):
            out.append((ptr, node))
        for k, v in node.items():
            _holes_in(v, f"{ptr}/{k}", out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _holes_in(v, f"{ptr}/{i}", out)


def _blame(work: Path, mod: str, text: str) -> list[str]:
    """When `llmll check` fails on a module: the functions that fail alone,
    each in a module of its own with the same imports."""
    forms = sexp.parse(text)
    m = next(f for f in forms if isinstance(f, sexp.Lst) and f and f[0] == "module")
    keep = [f for f in m[2:] if isinstance(f, sexp.Lst) and f and f[0] == "import"]
    bad = []
    for f in m[2:]:
        if not (isinstance(f, sexp.Lst) and f and f[0] in FN_KINDS):
            continue
        one = sexp.Lst(["module", m[1], *keep, sexp.Lst(["export", f[1]]), f])
        d = work / f"blame-{len(bad)}-{f[1]}"
        d.mkdir()
        for imp in [*work.glob("*.llmll"), *work.glob("*.llmll.verified.json")]:
            if imp.name != f"{mod}.llmll":
                shutil.copy(imp, d / imp.name)
        (d / f"{mod}.llmll").write_text(sexp.show(one) + "\n")
        if _llmll(d, "check", f"{mod}.llmll").returncode != 0:
            bad.append(f[1])
    return bad


def check_module(dir: Path, mod: str) -> tuple[list[str], list[str]]:
    """(lines to print, errors) of the shape check of `dir/holed/mod.llmll`."""
    skel = dir / "holed" / f"{mod}.llmll"
    if not skel.exists():
        raise ValueError(f"{mod}: no skeleton {skel}")
    lines: list[str] = []
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="holes-") as tmp:
        work = Path(tmp) / "src"
        work.mkdir()
        shutil.copy(skel, work / f"{mod}.llmll")
        _copy_imports(dir, skel, work, {mod})
        for imp in _callee_imports(dir, mod):
            p = _llmll(work, "verify", "--trust-report", f"{imp}.llmll", lim=solver_limits(dir, imp))
            if p.returncode != 0 or not _sidecar(work, imp).exists():
                out = (p.stdout + p.stderr).strip()[-2000:]
                return lines, [f"{mod}: verify of the import {imp} failed (exit {p.returncode}):\n{out}"]
        p = _llmll(work, "check", f"{mod}.llmll")
        if p.returncode != 0:
            out = (p.stdout + p.stderr).strip()
            blamed = _blame(work, mod, skel.read_text())
            if not blamed:
                return lines, [f"{mod}: llmll check failed (exit {p.returncode}):\n{out}"]
            return lines, [f"{mod}.{fn}: llmll check failed (exit {p.returncode}):\n{out}" for fn in blamed]
        outd = Path(tmp) / "out"
        p = _llmll(work, "build", f"{mod}.llmll", "--emit", "-o", str(outd))
        ast = outd / f"{mod}.ast.json"
        if p.returncode != 0 or not ast.exists():
            raise ValueError(f"{mod}: llmll build --emit failed (exit {p.returncode}):\n{p.stdout}{p.stderr}")
        doc = json.loads(ast.read_text())
        stmts = doc.get("statements") if isinstance(doc, dict) else None
        if not isinstance(stmts, list):
            raise ValueError(f"{mod}: the JSON-AST has no statement list")
        p = _llmll(work, "--json", "holes", str(ast))
        line = next((ln for ln in p.stdout.splitlines() if ln.strip().startswith("[")), None)
        if p.returncode != 0 or line is None:
            raise ValueError(f"{mod}: llmll --json holes failed (exit {p.returncode}):\n{p.stdout}{p.stderr}")
        reported = {h.get("pointer"): h for h in json.loads(line)}
    found: list = []
    _holes_in(stmts, "/statements", found)
    want: dict[str, tuple[str, str]] = {}  # pointer -> (fn, declared type)
    for i, st in enumerate(stmts):
        if not (isinstance(st, dict) and st.get("kind") in FN_KINDS):
            continue
        fn, ptr = st["name"], f"/statements/{i}/body"
        decl = _type(st.get("return_type"))
        want[ptr] = (fn, decl)
        body = st.get("body")
        if not (isinstance(body, dict) and isinstance(body.get("kind"), str)
                and body["kind"].startswith("hole")):
            errors.append(f"{mod}.{fn}: the body is not one typed hole")
            continue
        name = body.get("name")
        if name != f"{fn}-body":
            errors.append(f"{mod}.{fn}: the body is the hole ?{name}, not ?{fn}-body")
            continue
        h = reported.get(ptr)
        if h is None:
            errors.append(f"{mod}.{fn}: llmll holes does not report ?{fn}-body at {ptr}")
            continue
        got = h.get("inferred-type")
        if got != decl:
            errors.append(f"{mod}.{fn}: ?{fn}-body has the inferred type {got}, the declared return type is {decl}")
            continue
        lines.append(f"holes: {mod} {ptr} ?{fn}-body {got}")
    for ptr, node in found:
        if ptr not in want:
            owner = ptr.split("/")[2]
            st = stmts[int(owner)]
            who = f"{mod}.{st['name']}" if isinstance(st, dict) and st.get("name") else mod
            errors.append(f"{who}: a hole ?{node.get('name')} at {ptr}, not the whole body")
    for ptr in reported:
        if ptr not in want and ptr not in dict(found):
            errors.append(f"{mod}: llmll holes reports a hole at {ptr}, not a function body")
    if not errors and len(lines) != len(want):
        errors.append(f"{mod}: {len(lines)} holes for {len(want)} functions")
    if not errors:
        lines.append(f"holes: {mod}: {len(want)} holes, one per function")
    return lines, errors


# --- shared helpers of the workflow commands ----------------------------------

class ToolError(Exception):
    """A usage, read or tool failure: exit 2."""


_NAMECH = r"A-Za-z0-9?!_\-"
# A machine root counts only at the start of a path token: not after a path
# character, so a relative `work/tmp/sb` or `$REPO/var/x` is not one.
_ROOT_START = r"(?<![A-Za-z0-9._~$\-])"
_PATH_TOKEN = re.compile(_ROOT_START + r"/(?:Volumes|Users|home|private|tmp|var)/[^\s\"'`,;()\[\]{}<>]*")
FORBIDDEN = ("fills/", "pnmhdr.llmll", "pnm.llmll", "examples/", "/Volumes/", "/Users/",
             "llmll-worktrees", "pngref")
FORBIDDEN_ROOTS = ("/home/", "/private/", "/tmp/", "/var/")
REFINE_DEPTH_CAP = 2
REFINE_MAX_NEW = 3
CONTRACT_BEGIN, CONTRACT_END = "-- contract begin --", "-- contract end --"
CHECKOUT_BEGIN, CHECKOUT_END = "-- checkout begin --", "-- checkout end --"
RETRY_HEADER = "Earlier attempts at this hole (retry):"
CASE_HEADER = "A failing case of this hole:"
REJECTIONS = ("PatchTypeError", "PatchVerifyError", "PatchNotProved", "PatchApplyError",
              "PatchAuthError", "EmitError", "RefineNotFaithful")
NOTE_PHASES = {"crosscheck": "CrossCheckFailed", "verify": "VerifyFailed", "witness": "WitnessFailed"}


def _binary() -> str | None:
    """The llmll binary's path, or None when there is none (no exit)."""
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            first = shlex.split(os.environ[var])[0]
            return shutil.which(first) or first
    return shutil.which("llmll")


def _forms_of(path: str) -> list[str]:
    """The absolute spellings of one path: as given and resolved (macOS maps
    /tmp to /private/tmp, and a symlinked checkout has two names)."""
    out = {str(path).rstrip("/")}
    try:
        out.add(str(Path(path).resolve()).rstrip("/"))
    except OSError:
        pass
    return sorted((x for x in out if x), key=len, reverse=True)


def scrub(text: str, dir: Path = HERE) -> str:
    """`text` with the absolute DIR as `$REPO`, the llmll binary as
    `$LLMLL_BIN`, the llmll docs root (LLMLL_DOCS) as `$LLMLL_DOCS`, and every
    other absolute path token under /Volumes/, /Users/, /home/, /private/,
    /tmp/ or /var/ as `<abs>/` plus its last component."""
    pairs = [(f, "$REPO") for f in _forms_of(dir)]
    b = _binary()
    if b and b.startswith("/"):
        pairs += [(f, "$LLMLL_BIN") for f in _forms_of(b)]
    docs = os.environ.get("LLMLL_DOCS")
    if docs and docs.startswith("/"):
        pairs += [(f, "$LLMLL_DOCS") for f in _forms_of(docs)]
    for old, new in sorted(pairs, key=lambda x: len(x[0]), reverse=True):
        text = text.replace(old, new)

    def last(m: re.Match) -> str:
        parts = [x for x in m.group(0).split("/") if x]
        return "<abs>/" + (parts[-1] if parts else "")
    return _PATH_TOKEN.sub(last, text)


def _scrub_all(x, dir: Path):
    if isinstance(x, str):
        return scrub(x, dir)
    if isinstance(x, list):
        return [_scrub_all(v, dir) for v in x]
    if isinstance(x, dict):
        return {k: _scrub_all(v, dir) for k, v in x.items()}
    return x


def _rel(dir: Path, p: Path) -> str:
    """A path as holes.py records it: relative to DIR when inside it."""
    p = Path(p)
    for d in _forms_of(dir):
        try:
            return str(Path(os.path.abspath(p)).relative_to(d))
        except ValueError:
            continue
    return str(p)


def _at(dir: Path, p) -> Path:
    """A path argument: relative paths are relative to DIR."""
    p = Path(p)
    return p if p.is_absolute() else dir / p


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def _append_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for r in records:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def _ws(text: str) -> str:
    return " ".join(text.split())


def strip_spans(x):
    if isinstance(x, dict):
        return {k: strip_spans(v) for k, v in x.items()
                if k not in ("span", "source_span", "loc", "pos", "line", "col")}
    if isinstance(x, list):
        return [strip_spans(v) for v in x]
    return x


def node_at(doc, pointer: str):
    cur = doc
    for part in pointer.strip("/").split("/"):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def open_holes(stmts: list) -> dict[str, str]:
    """{function: pointer} of every named hole `?<fn>-body` in the statements."""
    found: list = []
    _holes_in(stmts, "/statements", found)
    out = {}
    for ptr, node in found:
        name = node.get("name") or ""
        if name.endswith("-body"):
            out[name[:-5]] = ptr
    return out


def hole_pointer(dir: Path, module: str, fn: str) -> str:
    """The pointer of FN's hole in the skeleton: `/statements/<i>/body`, i the
    position of FN's form among the module's top-level forms (no solver)."""
    forms = sexp.parse((Path(dir) / "holed" / f"{module}.llmll").read_text())
    m = next((f for f in forms if isinstance(f, sexp.Lst) and f and f[0] == "module"), None)
    if m is None:
        raise ToolError(f"{module}: no (module ...) form in holed/{module}.llmll")
    for i, f in enumerate(m[2:]):
        if isinstance(f, sexp.Lst) and len(f) > 1 and f[0] in FN_KINDS and f[1] == fn:
            return f"/statements/{i}/body"
    raise ToolError(f"{module}.{fn}: not a function of holed/{module}.llmll")


def skeleton_fns(dir: Path, module: str) -> list[str]:
    forms = sexp.parse((Path(dir) / "holed" / f"{module}.llmll").read_text())
    m = next(f for f in forms if isinstance(f, sexp.Lst) and f and f[0] == "module")
    return [f[1] for f in m[2:] if isinstance(f, sexp.Lst) and len(f) > 1 and f[0] in FN_KINDS]


# --- source text: holes, appended forms, the renderer -------------------------

def _form_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) offsets of every top-level form of `text`."""
    spans, depth, start, pos = [], 0, None, 0
    while pos < len(text):
        m = sexp._TOKEN.match(text, pos)
        if not m:
            raise ToolError(f"cannot read at offset {pos}")
        tok, s, pos = m.group(0), m.start(), m.end()
        if tok.isspace() or tok.startswith(";"):
            continue
        if tok in "([":
            if depth == 0:
                start = s
            depth += 1
        elif tok in ")]":
            depth -= 1
            if depth < 0:
                raise ToolError(f"unbalanced {tok!r} at offset {s}")
            if depth == 0:
                spans.append((start, pos))
        elif depth == 0:
            spans.append((s, pos))
    if depth:
        raise ToolError("unbalanced: missing close")
    return spans


def split_forms(text: str) -> list[str]:
    """The source text of each top-level form (`;` comments outside dropped)."""
    return [text[a:b] for a, b in _form_spans(text)]


def _module_close(text: str) -> int:
    """The offset of the closing parenthesis of the `(module ...)` form."""
    for a, b in _form_spans(text):
        if re.match(r"\(module\s", text[a:b]):
            return b - 1
    raise ToolError("no (module ...) form")


def subst_hole(text: str, fn: str, body: str) -> str:
    """`text` with the one hole `?<fn>-body` replaced by `body`; continuation
    lines are indented to the hole's column."""
    pat = re.compile(r"\?" + re.escape(fn) + r"-body(?![" + _NAMECH + r"])")
    hits = list(pat.finditer(text))
    if len(hits) != 1:
        raise ToolError(f"?{fn}-body: found {len(hits)} times in the source, not once")
    m = hits[0]
    col = m.start() - (text.rfind("\n", 0, m.start()) + 1)
    lines = body.strip().split("\n")
    rendered = "\n".join([lines[0]] + [" " * col + ln if ln.strip() else ln for ln in lines[1:]])
    return text[:m.start()] + rendered + text[m.end():]


def append_form(text: str, form: str) -> str:
    """`text` with `form` appended before the module's closing parenthesis."""
    close = _module_close(text)
    lines = form.strip().split("\n")
    rendered = "\n".join("  " + ln if ln.strip() else ln for ln in lines)
    return text[:close] + "\n" + rendered + text[close:]


def render_module(skeleton: str, entries: list[dict]) -> str:
    """The text renderer of `apply`: the skeleton with each entry's body in
    its hole and each spawned form appended, in entry order."""
    text = skeleton
    for e in entries:
        text = subst_hole(text, e["fn"], e["body"])
        for form in e["spawn_texts"]:
            text = append_form(text, form)
    return text


def generated_header(module: str) -> str:
    return (f";; GENERATED by tools/holes.py from holed/{module}.llmll and fills/{module}.sexp; "
            f"edit those, not this file.\n")


def read_body(path: Path) -> str:
    """One s-expression from a body file (`;;` comment lines allowed)."""
    text = "\n".join(ln for ln in path.read_text().splitlines() if not ln.lstrip().startswith(";"))
    forms = split_forms(text)
    if len(forms) != 1:
        raise ToolError(f"{path}: {len(forms)} s-expressions, not one")
    return forms[0].strip()


# --- llmll runs ---------------------------------------------------------------

class EmitError(Exception):
    pass


def _rename_module(text: str, module: str, new: str) -> str:
    out, n = re.subn(r"\(module\s+" + re.escape(module) + r"(?=[\s)])", f"(module {new}", text, count=1)
    if n != 1:
        raise ToolError(f"no (module {module} ...) form")
    return out


def emit_text(text: str, module: str, src_dir: Path, alt: bool = True) -> dict:
    """The JSON-AST of `text` (a source of MODULE), emitted in a temporary
    directory beside copies of the other `*.llmll` of `src_dir` (its imports).
    With `alt`, under another file and module name (the JSON-AST holds no
    module name)."""
    name = f"{module}-emit" if alt else module
    with tempfile.TemporaryDirectory(prefix="holes-emit-") as tmp:
        t = Path(tmp)
        for f in Path(src_dir).glob("*.llmll"):
            if f.name != f"{module}.llmll":
                shutil.copy(f, t / f.name)
        (t / f"{name}.llmll").write_text(_rename_module(text, module, name) if alt else text)
        p = _llmll(t, "build", f"{name}.llmll", "--emit", "-o", str(t / "out"))
        ast = t / "out" / f"{name}.ast.json"
        if p.returncode != 0 or not ast.exists():
            raise EmitError((p.stdout + p.stderr).strip()[-3000:])
        return json.loads(ast.read_text())


def _json_out(p: subprocess.CompletedProcess, what: str) -> dict:
    for ln in p.stdout.splitlines():
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except ValueError:
                continue
    raise ToolError(f"{what}: no JSON result (exit {p.returncode}):\n{(p.stdout + p.stderr).strip()[-2000:]}")


def _checkout(work: Path, module: str, pointer: str) -> tuple[str, dict]:
    p = _llmll(work, "--json", "checkout", f"{module}.ast.json", pointer)
    doc = _json_out(p, f"checkout {pointer}")
    if p.returncode != 0 or "token" not in doc:
        raise ToolError(f"checkout {pointer} failed (exit {p.returncode}): {p.stdout}{p.stderr}")
    return p.stdout.strip(), doc


def _release(work: Path, module: str, token: str) -> None:
    _llmll(work, "--json", "checkout", f"{module}.ast.json", "--release", token)


def _import_order(dir: Path, module: str) -> list[str]:
    """The imports of MODULE, transitively, each after its own imports."""
    out: list[str] = []

    def visit(mod: str, path: Path, stack: tuple) -> None:
        for imp in sexp.module(path)["imports"]:
            if imp in stack:
                raise ToolError(f"import cycle through {imp}")
            if imp not in out:
                visit(imp, _source(dir, imp), stack + (imp,))
                if imp not in out:
                    out.append(imp)
    visit(module, dir / "holed" / f"{module}.llmll", (module,))
    return out


def _sidecar(d: Path, mod: str) -> Path:
    return d / f"{mod}.llmll.verified.json"


def put_imports(dir: Path, module: str, out: Path, base: Path | None = None) -> None:
    """Copy MODULE's imports into OUT: from BASE with their sidecars, or from
    DIR (root module, else holed/) and verified there with --trust-report."""
    out.mkdir(parents=True, exist_ok=True)
    for imp in _import_order(dir, module):
        if base is not None:
            src, side = base / f"{imp}.llmll", _sidecar(base, imp)
            if not src.exists() or not side.exists():
                raise ToolError(f"--base {base}: {imp}.llmll or its sidecar {side.name} is missing")
            shutil.copy(src, out / src.name)
            shutil.copy(side, out / side.name)
            continue
        shutil.copy(_source(dir, imp), out / f"{imp}.llmll")
        p = _llmll(out, "verify", "--trust-report", f"{imp}.llmll", lim=solver_limits(dir, imp))
        if p.returncode != 0 or not _sidecar(out, imp).exists():
            raise ToolError(f"verify {imp} failed (exit {p.returncode}):\n{(p.stdout + p.stderr)[-2000:]}")


def _setup(dir: Path, module: str, path: Path, base: Path | None) -> None:
    """A work directory: the skeleton, its imports, and its JSON-AST."""
    path.mkdir(parents=True)
    skel = dir / "holed" / f"{module}.llmll"
    shutil.copy(skel, path / f"{module}.llmll")
    put_imports(dir, module, path, base)
    try:
        doc = emit_text(skel.read_text(), module, path, alt=False)
    except EmitError as e:
        raise ToolError(f"{module}: the skeleton does not emit:\n{e}")
    (path / f"{module}.ast.json").write_text(json.dumps(doc, indent=1))


def _same_statements(text: str, module: str, work: Path) -> bool:
    try:
        a = emit_text(text, module, work)["statements"]
    except EmitError:
        return False
    b = json.loads((work / f"{module}.ast.json").read_text())["statements"]
    return strip_spans(a) == strip_spans(b)


# --- sandboxes ----------------------------------------------------------------

def _meta(sb: Path) -> dict:
    p = sb / "meta.json"
    if not p.exists():
        raise ToolError(f"{sb}: not a sandbox (no meta.json)")
    return json.loads(p.read_text())


def _swarm_count(dir: Path, module: str, fn: str) -> int:
    return sum(1 for r in _read_jsonl(dir / "fills" / "hole-log.jsonl")
               if r.get("module") == module and r.get("fn") == fn and r.get("phase") == "swarm")


def cmd_base(dir: Path, module: str, out: Path) -> int:
    put_imports(dir, module, out)
    print(_rel(dir, out))
    return 0


def cmd_sandbox(dir: Path, module: str, fn: str, at: Path | None, base: Path | None) -> int:
    if fn not in skeleton_fns(dir, module):
        raise ToolError(f"{module}.{fn}: not a skeleton function of holed/{module}.llmll")
    cmd_merge_all(dir, module, quiet=True)
    if at is not None:
        path = at
        if path.exists():
            raise ToolError(f"{_rel(dir, path)} exists")
    else:
        root = dir / "work" / "swarm" / module
        ns = [int(m.group(1)) for p in root.glob(f"{fn}-r*")
              if (m := re.fullmatch(re.escape(fn) + r"-r(\d+)", p.name))] if root.exists() else []
        path = root / f"{fn}-r{max(ns, default=0) + 1}"
    _setup(dir, module, path, base)
    stmts = json.loads((path / f"{module}.ast.json").read_text())["statements"]
    ptr = open_holes(stmts).get(fn)
    if ptr is None:
        raise ToolError(f"{module}.{fn}: no hole ?{fn}-body in the skeleton")
    raw, _ = _checkout(path, module, ptr)
    (path / f"checkout-{fn}.json").write_text(raw + "\n")
    meta = {"module": module, "root": fn, "depths": {fn: 0}, "parents": {fn: None},
            "attempt_base": {fn: _swarm_count(dir, module, fn)}}
    (path / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(_rel(dir, path))
    print(raw)
    return 0


def cmd_checkout(dir: Path, module: str, fn: str, sb: Path) -> int:
    meta = _meta(sb)
    if fn not in meta["depths"]:
        raise ToolError(f"{fn}: not a node of this sandbox")
    stmts = json.loads((sb / f"{module}.ast.json").read_text())["statements"]
    ptr = open_holes(stmts).get(fn)
    if ptr is None:
        raise ToolError(f"{module}.{fn}: no open hole ?{fn}-body in {_rel(dir, sb)}")
    raw, _ = _checkout(sb, module, ptr)
    (sb / f"checkout-{fn}.json").write_text(raw + "\n")
    print(raw)
    return 0


def _record(meta: dict, sb_name: str | None, fn: str, **kw) -> dict:
    r = {"module": meta["module"], "fn": fn, "root": meta["root"],
         "parent": meta["parents"].get(fn), "depth": meta["depths"].get(fn),
         "hole": f"?{fn}-body", "pointer": None, "phase": "swarm", "op": "patch",
         "sandbox": sb_name, "apply_run": None, "agent": None, "attempt": None,
         "result": None, "exit": None, "secs": None, "verification": None,
         "diagnostics": None, "body": None, "spawns": None, "detail": None}
    r.update(kw)
    return r


def _next_attempt(sb: Path, meta: dict, fn: str) -> int:
    n = sum(1 for r in _read_jsonl(sb / "log.jsonl") if r.get("fn") == fn)
    return meta["attempt_base"].get(fn, 0) + n + 1


def _exit_of(result: str | None) -> int:
    if result == "PatchSuccess":
        return 0
    if result == "PatchVerifyUnavailable":
        return 3
    if result in REJECTIONS:
        return 1
    return 2


def _token(sb: Path, fn: str) -> str:
    p = sb / f"checkout-{fn}.json"
    if not p.exists():
        raise ToolError(f"no checkout of {fn} in this sandbox: run `holes.py checkout`")
    return json.loads(p.read_text())["token"]


def cmd_try(dir: Path, module: str, fn: str, bodyfile: Path, sb: Path, agent: str, dry: bool) -> int:
    meta = _meta(sb)
    if meta["module"] != module or fn not in meta["depths"]:
        raise ToolError(f"{module}.{fn}: not a node of this sandbox")
    body = read_body(bodyfile)
    src = (sb / f"{module}.llmll").read_text()
    stmts = json.loads((sb / f"{module}.ast.json").read_text())
    ptr = open_holes(stmts["statements"]).get(fn)
    if ptr is None:
        raise ToolError(f"{module}.{fn}: no open hole ?{fn}-body")
    new = subst_hole(src, fn, body)
    attempt = _next_attempt(sb, meta, fn)
    rec = _record(meta, sb.name, fn, pointer=ptr, agent=agent, attempt=attempt, body=body)
    try:
        value = node_at(emit_text(new, module, sb), ptr)
    except (EmitError, KeyError, IndexError) as e:
        if dry:
            raise ToolError(f"the body does not emit: {e}")
        rec.update(result="EmitError", exit=1, secs=0, diagnostics=[{"message": str(e)}])
        _append_jsonl(sb / "log.jsonl", [rec])
        print(json.dumps({"result": "EmitError", "diagnostics": rec["diagnostics"]}))
        return 1
    req = {"token": _token(sb, fn), "patch": [
        {"op": "test", "path": ptr, "value": node_at(stmts, ptr)},
        {"op": "replace", "path": ptr, "value": value}]}
    if dry:
        print(json.dumps(req))
        return 0
    n = attempt
    (sb / f"req-{fn}-{n}.json").write_text(json.dumps(req))
    t0 = time.time()
    p = _llmll(sb, "--json", "patch", f"{module}.ast.json", f"req-{fn}-{n}.json", "--require-proof",
               lim=solver_limits(dir, module))
    res = _json_out(p, "patch")
    result = res.get("result")
    code = _exit_of(result)
    rec.update(result=result, exit=code, secs=round(time.time() - t0, 1),
               verification=res.get("verification"), diagnostics=res.get("diagnostics"))
    _append_jsonl(sb / "log.jsonl", [rec])
    print(json.dumps(res))
    if code == 0:
        (sb / f"{module}.llmll").write_text(new)
        if not _same_statements(new, module, sb):
            print(f"holes: {_rel(dir, sb)}/{module}.llmll does not emit the patched JSON-AST", file=sys.stderr)
            return 2
    return code


def _spawn_record(form: sexp.Lst, text: str) -> dict:
    name = form[1]
    params = next((x for x in form[2:] if isinstance(x, sexp.Lst) and x.bracket), None)
    ret = None
    for k, x in enumerate(form):
        if x == "->" and k + 1 < len(form):
            ret = sexp.show(form[k + 1])
    clauses = {c[0]: sexp.show(c[1]) for c in form[2:]
               if isinstance(c, sexp.Lst) and not c.bracket and len(c) == 2
               and c[0] in ("pre", "post", "decreases")}
    return {"name": name, "sig": f"{sexp.show(params) if params is not None else '[]'} -> {ret}",
            "pre": clauses.get("pre"), "post": clauses.get("post"),
            "decreases": clauses.get("decreases"), "text": text.strip()}


def _defined_names(dir: Path, sb: Path) -> set[str]:
    names: set[str] = set()
    for f in [*dir.glob("*.llmll"), *(dir / "holed").glob("*.llmll"), *sb.glob("*.llmll")]:
        try:
            names |= set(sexp.module(f)["defs"])
        except (ValueError, OSError):
            continue
    for f in (dir / "fills").glob("*.sexp") if (dir / "fills").exists() else []:
        names |= set(spawn_forms(dir, f.stem))
    return names


def _check_spawns(dir: Path, sb: Path, fn: str, meta: dict, texts: list[str]) -> list[sexp.Lst]:
    src = sexp.module(sb / f"{meta['module']}.llmll")
    kind = src["defs"].get(fn, {}).get("kind")
    if kind != "def-shell":
        raise ToolError(f"{fn} is a {kind}, not a def-shell: a def body calls no function of its "
                        f"module, so its hole cannot be split")
    if meta["depths"].get(fn, 0) >= REFINE_DEPTH_CAP:
        raise ToolError(f"{fn}: depth cap {REFINE_DEPTH_CAP} (it is at depth {meta['depths'][fn]})")
    if not 1 <= len(texts) <= REFINE_MAX_NEW:
        raise ToolError(f"{len(texts)} new functions; a refine adds 1 to {REFINE_MAX_NEW}")
    taken = _defined_names(dir, sb)
    forms, seen = [], set()
    for t in texts:
        got = sexp.parse(t)
        f = got[0] if len(got) == 1 else None
        if not (isinstance(f, sexp.Lst) and len(f) > 2 and f[0] == "def-shell" and isinstance(f[1], str)):
            raise ToolError(f"a new function is not one (def-shell NAME ...) form: {t.strip()[:80]}")
        name = f[1]
        if not any(isinstance(c, sexp.Lst) and not c.bracket and c and c[0] == "post" for c in f):
            raise ToolError(f"{name}: no post")
        if f[-1] != f"?{name}-body":
            raise ToolError(f"{name}: the body must be exactly ?{name}-body")
        if name in taken or name in seen:
            raise ToolError(f"{name}: the name is already defined")
        seen.add(name)
        forms.append(f)
    return forms


def cmd_refine(dir: Path, module: str, fn: str, reqfile: Path, sb: Path, agent: str, dry: bool) -> int:
    meta = _meta(sb)
    if meta["module"] != module or fn not in meta["depths"]:
        raise ToolError(f"{module}.{fn}: not a node of this sandbox")
    text = "\n".join(ln for ln in reqfile.read_text().splitlines() if not ln.lstrip().startswith(";"))
    parts = split_forms(text)
    if not parts:
        raise ToolError(f"{reqfile}: empty")
    body, new_texts = parts[0].strip(), [t.strip() for t in parts[1:]]
    forms = _check_spawns(dir, sb, fn, meta, new_texts)
    src = (sb / f"{module}.llmll").read_text()
    doc = json.loads((sb / f"{module}.ast.json").read_text())
    ptr = open_holes(doc["statements"]).get(fn)
    if ptr is None:
        raise ToolError(f"{module}.{fn}: no open hole ?{fn}-body")
    new = subst_hole(src, fn, body)
    for t in new_texts:
        new = append_form(new, t)
    attempt = _next_attempt(sb, meta, fn)
    spawns = [_spawn_record(f, t) for f, t in zip(forms, new_texts)]
    rec = _record(meta, sb.name, fn, op="refine", pointer=ptr, agent=agent, attempt=attempt,
                  body=body, spawns=spawns)
    try:
        emitted = emit_text(new, module, sb)
        value = node_at(emitted, ptr)
        added = emitted["statements"][-len(forms):]
    except (EmitError, KeyError, IndexError) as e:
        if dry:
            raise ToolError(f"the refine does not emit: {e}")
        rec.update(result="EmitError", exit=1, secs=0, diagnostics=[{"message": str(e)}])
        _append_jsonl(sb / "log.jsonl", [rec])
        print(json.dumps({"result": "EmitError", "diagnostics": rec["diagnostics"]}))
        return 1
    req = {"token": _token(sb, fn), "patch": [{"op": "replace", "path": ptr, "value": value}]
           + [{"op": "add", "path": "/statements/-", "value": d} for d in added]}
    if dry:
        print(json.dumps(req))
        return 0
    lock = sb / f"{module}.llmll-lock.json"
    snap = {p: p.read_bytes() for p in (sb / f"{module}.ast.json", sb / f"{module}.llmll", lock)
            if p.exists()}
    (sb / f"refine-req-{fn}-{attempt}.json").write_text(json.dumps(req))
    t0 = time.time()
    p = _llmll(sb, "--json", "refine", f"{module}.ast.json", f"refine-req-{fn}-{attempt}.json",
               lim=solver_limits(dir, module))
    res = _json_out(p, "refine")
    result = res.get("result")
    faithful = any(isinstance(v, dict) and v.get("fn") == fn and v.get("body_faithful") is True
                   for v in res.get("verification") or [])
    if result == "PatchSuccess" and not faithful:
        for path in (sb / f"{module}.ast.json", sb / f"{module}.llmll", lock):
            if path in snap:
                path.write_bytes(snap[path])
            elif path.exists():
                path.unlink()
        _release(sb, module, req["token"])
        raw, _ = _checkout(sb, module, ptr)
        (sb / f"checkout-{fn}.json").write_text(raw + "\n")
        result = "RefineNotFaithful"
    code = _exit_of(result)
    rec.update(result=result, exit=code, secs=round(time.time() - t0, 1),
               verification=res.get("verification"), diagnostics=res.get("diagnostics"))
    _append_jsonl(sb / "log.jsonl", [rec])
    print(json.dumps({**res, "result": result}))
    if code != 0:
        return code
    (sb / f"{module}.llmll").write_text(new)
    for f in forms:
        meta["depths"][f[1]] = meta["depths"][fn] + 1
        meta["parents"][f[1]] = fn
        meta["attempt_base"][f[1]] = _swarm_count(dir, module, f[1])
    (sb / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    if not _same_statements(new, module, sb):
        print(f"holes: {_rel(dir, sb)}/{module}.llmll does not emit the refined JSON-AST", file=sys.stderr)
        return 2
    return 0


def _subtree(meta: dict, fn: str) -> list[str]:
    """FN and its split functions, depth first, each parent before its children
    and children in spawn order."""
    kids: dict[str, list[str]] = {}
    for name, parent in meta["parents"].items():
        if parent is not None:
            kids.setdefault(parent, []).append(name)
    out: list[str] = []

    def walk(n: str) -> None:
        out.append(n)
        for k in kids.get(n, []):
            walk(k)
    walk(fn)
    return out


def cmd_status(dir: Path, sb: Path) -> int:
    meta = _meta(sb)
    stmts = json.loads((sb / f"{meta['module']}.ast.json").read_text())["statements"]
    holes = open_holes(stmts)
    open_ = [(n, meta["depths"][n], holes[n]) for n in _subtree(meta, meta["root"]) if n in holes]
    for n, d, ptr in open_:
        print(f"status: ?{n}-body {n} depth {d} {ptr}")
    if not open_:
        print(f"status: {meta['module']}.{meta['root']}: no open hole")
    return 1 if open_ else 0


def _entry_text(fn: str, body: str, spawn_texts: list[str]) -> str:
    out = [f";; ?{fn}-body refine" if spawn_texts else f";; ?{fn}-body", body.strip()]
    for t in spawn_texts:
        out += [";; spawn", t.strip()]
    return "\n".join(out) + "\n"


def cmd_accept(dir: Path, module: str, fn: str, sb: Path) -> int:
    meta = _meta(sb)
    if meta["module"] != module or meta["depths"].get(fn) != 0:
        raise ToolError(f"{module}.{fn}: not the root of this sandbox")
    if cmd_status(dir, sb) != 0:
        print(f"holes: {module}.{fn}: a hole of its subtree is still open", file=sys.stderr)
        return 1
    last: dict[str, dict] = {}
    for r in _read_jsonl(sb / "log.jsonl"):
        if r.get("result") == "PatchSuccess":
            last[r["fn"]] = r
    parts = []
    for n in _subtree(meta, fn):
        r = last.get(n)
        if r is None:
            raise ToolError(f"{n}: no successful record in {_rel(dir, sb)}/log.jsonl")
        parts.append(_entry_text(n, r["body"], [s["text"] for s in r.get("spawns") or []]))
    out = dir / "work" / "parts" / module / f"{fn}.sexp"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(parts))
    print(_rel(dir, out))
    if _merge(dir, sb) is None:
        print(f"holes: {_rel(dir, sb)}: nothing new to merge")
    return 0


def _merge(dir: Path, sb: Path) -> int | None:
    """Append the not yet merged records of SANDBOX/log.jsonl, scrubbed, to
    DIR/fills/hole-log.jsonl. `.merged` holds the number of records merged so
    far. None (nothing appended) when the marker exists and no record is new."""
    marker = sb / ".merged"
    recs = _read_jsonl(sb / "log.jsonl")
    done = int(marker.read_text().strip() or 0) if marker.exists() else None
    if done is not None and done >= len(recs):
        return None
    new = recs[done or 0:]
    _append_jsonl(dir / "fills" / "hole-log.jsonl", [_scrub_all(r, dir) for r in new])
    marker.write_text(f"{len(recs)}\n")
    return len(new)


def cmd_merge(dir: Path, sb: Path) -> int:
    _meta(sb)
    n = _merge(dir, sb)
    if n is None:
        print(f"holes: {_rel(dir, sb)}: already merged (.merged), nothing new", file=sys.stderr)
        return 2
    print(f"merge: {_rel(dir, sb)}: {n} records")
    return 0


def cmd_merge_all(dir: Path, module: str, quiet: bool = False) -> int:
    root = dir / "work" / "swarm" / module
    for sb in sorted(root.iterdir()) if root.exists() else []:
        if (sb / "meta.json").exists():
            n = _merge(dir, sb)
            if n is not None and not quiet:
                print(f"merge: {_rel(dir, sb)}: {n} records")
    return 0


def cmd_note(dir: Path, module: str, fn: str, phase: str, result: str, detail: str) -> int:
    if NOTE_PHASES.get(phase) != result:
        raise ToolError(f"--phase {phase} takes --result {NOTE_PHASES.get(phase)}")
    sp = splits(dir, module)
    root, depth, parent = fn, 0, None
    if fn in sp:
        parent, depth = sp[fn]
        root = parent
        while root in sp:
            root = sp[root][0]
    rec = _record({"module": module, "root": root, "parents": {fn: parent}, "depths": {fn: depth}},
                  None, fn, phase=phase, op="note", result=result, detail=detail)
    _append_jsonl(dir / "fills" / "hole-log.jsonl", [_scrub_all(rec, dir)])
    print(f"note: {module}.{fn} {phase} {result}")
    return 0


def cmd_assemble(dir: Path, module: str) -> int:
    parts = []
    for fn in skeleton_fns(dir, module):
        p = dir / "work" / "parts" / module / f"{fn}.sexp"
        if not p.exists():
            print(f"holes: {module}.{fn}: no accepted part (work/parts/{module}/{fn}.sexp)", file=sys.stderr)
            return 1
        parts.append(p.read_text())
    out = dir / "fills" / f"{module}.sexp"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f";; The bodies of holed/{module}.llmll, filled through llmll checkout, patch and\n"
                   f";; refine (tools/holes.py), in apply order. Replay: sh build.sh --refill.\n\n"
                   + "\n".join(parts))
    print(_rel(dir, out))
    return 0


def _entries(dir: Path, module: str) -> list[dict]:
    path = dir / "fills" / f"{module}.sexp"
    if not path.exists():
        raise ToolError(f"no {_rel(dir, path)}")
    return read_fills(path)


RUN_OK = "ApplyOK"


def _log_run(log: Path | None, records: list[dict], verdict: str, dir: Path) -> None:
    """Append an apply run's records once its outcome is known, each carrying
    the run's verdict (`run_result`): ApplyOK only after every check of
    `apply` passed, else the first failure (an llmll result, OpenHoles or
    TextDiffers). Audit (a) accepts only a run whose verdict is ApplyOK."""
    if log is not None and records:
        _append_jsonl(log, [_scrub_all(dict(r, run_result=verdict), dir) for r in records])


def cmd_apply(dir: Path, module: str, work: Path, log: Path | None, install: bool, dry: bool) -> int:
    entries = _entries(dir, module)
    sp = splits(dir, module)
    tops = [e["fn"] for e in entries if e["fn"] not in sp]
    skel = skeleton_fns(dir, module)
    if sorted(tops) != sorted(skel) or len(tops) != len(set(tops)):
        print(f"holes: {module}: the skeleton holes {skel} and the fills entries {tops} differ",
              file=sys.stderr)
        return 1
    if work.exists():
        inside = any(str(Path(os.path.abspath(work))).startswith(d + "/") for d in _forms_of(dir / "work"))
        if any(work.iterdir()) and not inside:
            raise ToolError(f"{work} exists and is not under DIR/work/")
        shutil.rmtree(work)
    _setup(dir, module, work, None)
    text = (work / f"{module}.llmll").read_text()
    skeleton = text
    run = None
    if log is not None:
        run = 1 + max((r.get("apply_run") or 0 for r in _read_jsonl(log)
                       if r.get("module") == module and r.get("phase") == "apply"), default=0)
    parents = dict(sp)
    records, n = [], 0
    for e in entries:
        fn = e["fn"]
        parent, depth = parents.get(fn, (None, 0))
        meta = {"module": module, "root": fn, "parents": {fn: parent}, "depths": {fn: depth}}
        root = fn
        while root in sp:
            root = sp[root][0]
        meta["root"] = root
        doc = json.loads((work / f"{module}.ast.json").read_text())
        ptr = open_holes(doc["statements"]).get(fn)
        if ptr is None:
            print(f"holes: {module}: the entry ?{fn}-body has no hole", file=sys.stderr)
            return 1
        new = subst_hole(text, fn, e["body"])
        for t in e["spawn_texts"]:
            new = append_form(new, t)
        try:
            emitted = emit_text(new, module, work)
        except EmitError as err:
            print(f"holes: {module}.{fn}: the fill does not emit:\n{err}", file=sys.stderr)
            return 1
        n += 1
        token = "DRY-RUN" if dry else _checkout(work, module, ptr)[1]["token"]
        value = node_at(emitted, ptr)
        if e["refine"]:
            ops = [{"op": "replace", "path": ptr, "value": value}] + \
                  [{"op": "add", "path": "/statements/-", "value": d}
                   for d in emitted["statements"][-len(e["spawns"]):]]
        else:
            ops = [{"op": "test", "path": ptr, "value": node_at(doc, ptr)},
                   {"op": "replace", "path": ptr, "value": value}]
        req = {"token": token, "patch": ops}
        reqs = work / "requests"
        reqs.mkdir(exist_ok=True)
        (reqs / f"{n}.json").write_text(json.dumps(req))
        if dry:
            text = new
            (work / f"{module}.ast.json").write_text(json.dumps(emitted, indent=1))
            continue
        t0 = time.time()
        verb = "refine" if e["refine"] else "patch"
        args = ["--json", verb, f"{module}.ast.json", f"requests/{n}.json"]
        if not e["refine"]:
            args.append("--require-proof")
        res = _json_out(_llmll(work, *args, lim=solver_limits(dir, module)), verb)
        result = res.get("result")
        if e["refine"] and result == "PatchSuccess" and not any(
                isinstance(v, dict) and v.get("fn") == fn and v.get("body_faithful") is True
                for v in res.get("verification") or []):
            result = "RefineNotFaithful"
        rec = _record(meta, None, fn, phase="apply", op=verb, pointer=ptr, apply_run=run,
                      result=result, exit=_exit_of(result), secs=round(time.time() - t0, 1),
                      verification=res.get("verification"), diagnostics=res.get("diagnostics"),
                      body=e["body"],
                      spawns=[_spawn_record(f, t) for f, t in zip(e["spawns"], e["spawn_texts"])] or None)
        records.append(rec)
        print(f"apply: {module} ?{fn}-body {ptr}: {result}")
        if result != "PatchSuccess":
            _release(work, module, token)
            _log_run(log, records, result, dir)
            print(json.dumps(res)[:3000], file=sys.stderr)
            return 1
        text = new
    if dry:
        print(_rel(dir, work / "requests"))
        return 0
    left = open_holes(json.loads((work / f"{module}.ast.json").read_text())["statements"])
    if left:
        _log_run(log, records, "OpenHoles", dir)
        print(f"holes: {module}: holes with no entry: {', '.join('?' + h + '-body' for h in left)}",
              file=sys.stderr)
        return 1
    out = generated_header(module) + render_module(skeleton, entries)
    (work / f"{module}.llmll").write_text(out)
    if not _same_statements(out, module, work):
        _log_run(log, records, "TextDiffers", dir)
        print(f"holes: {module}: generated text differs from the patched JSON-AST", file=sys.stderr)
        return 1
    _log_run(log, records, RUN_OK, dir)
    if install:
        shutil.copy(work / f"{module}.llmll", dir / f"{module}.llmll")
    print(f"apply: {module}: {n} nodes; {_rel(dir, work / f'{module}.llmll')}")
    return 0


def cmd_refill(dir: Path, modules: list[str], work: Path | None) -> int:
    for m in modules:
        w = (work or dir / "work" / "refill") / m
        if cmd_apply(dir, m, w, None, False, False) != 0:
            print(f"holes: refill {m}: the replay failed", file=sys.stderr)
            return 1
        root = dir / f"{m}.llmll"
        if not root.exists() or root.read_bytes() != (w / f"{m}.llmll").read_bytes():
            print(f"holes: refill {m}: {m}.llmll differs from the replay of holed/ and fills/",
                  file=sys.stderr)
            return 1
        print(f"refill: {m}: {m}.llmll equals the replay")
    return 0


# --- briefs -------------------------------------------------------------------

BRIEF = """\
You fill one typed hole of the LLMLL module {module} of the llmll-raster
library: the hole ?{fn}-body, the body of {fn}. Your label is {label}.

The contract (normative; you may not change it):
-- contract begin --
{intro}
{entry}
-- contract end --

The checkout response for this hole (token, typing context, the contracts
of the functions in scope):
-- checkout begin --
{checkout}
-- checkout end --

Run every command from the directory $REPO (cd there first) with
LLMLL_BIN=$LLMLL_BIN set. Your sandbox is {sandbox}, a path relative to $REPO.
Write files only inside {sandbox}.

To fill a hole: write one s-expression to {sandbox}/body-{fn}.sexp and run
  python3 -I tools/holes.py try {module} {fn} {sandbox}/body-{fn}.sexp {sandbox} --agent {label}
Exit 0 (PatchSuccess) fills it. On exit 1, read the diagnostics in the
result, change the body and try again.

To split a hole whose body is too large to prove (def-shell holes only):
write {sandbox}/refine-{fn}.sexp with the body first, then 1 to 3 new
functions that the body calls, each as
  (def-shell NAME [params] -> TYPE (pre ...) (post ...) ?NAME-body)
with (decreases ...) before the hole when NAME calls itself. Run
  python3 -I tools/holes.py refine {module} {fn} {sandbox}/refine-{fn}.sexp {sandbox} --agent {label}
then, for each new function, run
  python3 -I tools/holes.py checkout {module} NAME {sandbox}
and fill its hole as above (use body-NAME.sexp). A new function's post
must pin its result, as an equation or a biconditional: a post that a
constant or identity body satisfies is rejected as vacuous. A new hole
may be split once more; deeper splits are refused.
  python3 -I tools/holes.py status {sandbox}
lists the open holes; the task is done when it lists none.

Limits: at most 5 tries per hole, and 15 try or refine runs in all.

For the language, read only these line ranges:
- $LLMLL_DOCS/LLMLL.md lines 509-598 (def, def-shell,
  recursion, result), 1131-1274 (verification scope, body-faithful
  verification), 1342-1387 (holes), 2464-2645 (hole delegation,
  JSON-Patch, checkout), 3524-3577 (bytes operations)
- $LLMLL_DOCS/docs/getting-started.md lines 714-835
  (checkout, patch, refine)
Besides these, read only {sandbox}/{module}.llmll and the files you write.

Rules:
- The body must be proved, not assumed: try uses --require-proof.
- A def body calls no function of its own module. A def-shell body may
  call the functions the checkout response lists, its own new functions,
  and itself; the skeleton's decreases clause is fixed.
- Guard every bytes-get and bytes-slice with the bound its precondition
  needs. A run-time guard that repeats what a callee's post states is
  allowed.
- Write no string literal with an escape sequence; write a LF byte as
  (bytes-make 1 10). fn is a reserved word.
{rule}{extra}
Report: the holes still open (none on success), the last verdict per
hole, the number of runs, and every new function you added.
"""


Y4M_RULE = """\
- No y4m-hdr function and no y4m decode function (y4m-w, y4m-h, y4m-fn,
  y4m-fd, header-end, frame-count, frame-start, frame, luma), and none of
  their new functions, calls bytes-make, bytes-tabulate, bytes-concat,
  bytes-concat-many, bytes-from-string or bytes-from-list: they read and
  slice only.
"""
# PNG-FILTER-1: the rule names no FORBIDDEN string (audit_brief refuses one
# outside the contract block, and the rule is rendered there).
PNG_RULE = ("- Do not read the Python reference, the tests or other fills: the contract above is "
            "the specification. The PNG modules take s, the bytes of one row, not a width.\n")
Y4M_RULE_MODULES = ("y4m-hdr", "y4m")
PNG_MODULES = ("pngf", "at-pngf", "at-avgk", "at-avg", "pngunf", "at-paeth", "at-paethr", "pngfilt")


def module_rule(module: str) -> str:
    """The brief's module rule: the y4m rule for y4m-hdr and y4m, the PNG rule
    for the PNG modules, none for any other module."""
    if module in Y4M_RULE_MODULES:
        return Y4M_RULE
    if module in PNG_MODULES:
        return PNG_RULE
    return ""


def _section(dir: Path, module: str) -> list[str]:
    lines = (Path(dir) / "CONTRACTS.md").read_text().splitlines()
    try:
        start = lines.index(f"## {module}")
    except ValueError:
        raise ToolError(f"CONTRACTS.md has no section ## {module}")
    end = next((k for k in range(start + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    return lines[start:end]


def _drop_examples(lines: list[str]) -> str:
    """The lines with every sentence that names `examples/` removed. A heading,
    a blank line, a list item (`- ...` and its continuation lines) and a
    paragraph are separate blocks; `- pre:`, `- post:` and `- sig:` items are
    kept unchanged. A sentence ends at a `.` followed by whitespace or the end
    of the line; a block left empty is dropped."""
    blocks: list[list[str]] = []
    for ln in lines:
        cont = (blocks and ln.strip() and not ln.startswith(("- ", "#"))
                and blocks[-1][-1].strip() and not blocks[-1][0].startswith("#"))
        if cont:
            blocks[-1].append(ln)
        else:
            blocks.append([ln])
    out: list[str] = []
    for b in blocks:
        text = "\n".join(b)
        if "examples/" not in text or re.match(r"- (pre|post|sig):", text):
            out.append(text)
            continue
        pieces = re.split(r"(?<=\.)(?=\s|$)", text, flags=re.M)
        kept = "".join(p for p in pieces if "examples/" not in p)
        kept = "\n".join(ln.rstrip() for ln in kept.strip().split("\n"))
        if kept:
            out.append(kept)
    return "\n".join(out).strip("\n")


def render_intro(dir: Path, module: str) -> str:
    """The `## MODULE` heading and intro of CONTRACTS.md (up to the first
    `###`), every sentence naming `examples/` removed."""
    sec = _section(dir, module)
    end = next((k for k, ln in enumerate(sec) if ln.startswith("### ")), len(sec))
    return _drop_examples(sec[:end])


def render_entry(dir: Path, module: str, fn: str) -> str:
    """The `### FN` block of `## MODULE` in CONTRACTS.md, every sentence
    naming `examples/` removed; its pre, post and sig lines unchanged."""
    sec = _section(dir, module)
    try:
        start = sec.index(f"### {fn}")
    except ValueError:
        raise ToolError(f"CONTRACTS.md ## {module} has no ### {fn}")
    end = next((k for k in range(start + 1, len(sec)) if sec[k].startswith("### ")), len(sec))
    return _drop_examples(sec[start:end])


def render_retry(dir: Path, module: str, fn: str) -> str:
    """FN's subtree records of DIR/fills/hole-log.jsonl (never another root's)."""
    out = []
    for r in _read_jsonl(dir / "fills" / "hole-log.jsonl"):
        if r.get("module") != module or r.get("root") != fn or r.get("phase") == "apply":
            continue
        if r.get("op") == "note":
            out.append(f"- note on {r['fn']} ({r.get('phase')}): {r.get('result')}: {r.get('detail')}")
            continue
        out.append(f"- attempt {r.get('attempt')} on {r['fn']} ({r.get('op')}): {r.get('result')}")
        for d in r.get("diagnostics") or []:
            msg = d.get("message") if isinstance(d, dict) else str(d)
            out.append(f"    {msg}")
        for s in r.get("spawns") or []:
            out.append(f"    split into {s['name']} {s['sig']} (pre {s['pre']}) (post {s['post']})"
                       + (f" (decreases {s['decreases']})" if s.get("decreases") else ""))
    return "\n".join(out) if out else "- none recorded"


def render_brief(dir: Path, module: str, fn: str, sandbox: str, label: str, checkout_text: str,
                 retry: str | None = None, case: str | None = None) -> str:
    """The saved brief: placeholders `$REPO`, `$LLMLL_BIN` and `$LLMLL_DOCS`."""
    extra = ""
    if retry is not None:
        extra += f"\n{RETRY_HEADER}\n{scrub(retry.rstrip(), dir)}\n"
    if case is not None:
        extra += f"\n{CASE_HEADER}\n{scrub(case.rstrip(), dir)}\n"
    if Path(sandbox).is_absolute():
        raise ToolError(f"the sandbox {sandbox} is not under DIR: a saved brief names it relative to $REPO")
    return BRIEF.format(module=module, fn=fn, label=scrub(label, dir), sandbox=sandbox,
                        intro=render_intro(dir, module), entry=render_entry(dir, module, fn),
                        checkout=scrub(checkout_text.strip(), dir), rule=module_rule(module), extra=extra)


def substitute(saved: str, dir: Path) -> str:
    """The printed prompt of a saved brief."""
    docs = os.environ.get("LLMLL_DOCS")
    if not docs:
        raise ToolError("LLMLL_DOCS is not set: the llmll checkout that holds LLMLL.md and "
                        "docs/getting-started.md (no default)")
    return (saved.replace("$LLMLL_DOCS", docs).replace("$LLMLL_BIN", shlex.join(llmll_cmd()))
            .replace("$REPO", str(dir)))


def cmd_brief(dir: Path, module: str, fn: str, sb: Path, label: str, retry: bool, case: str | None) -> int:
    if not os.environ.get("LLMLL_DOCS"):
        raise ToolError("LLMLL_DOCS is not set: the llmll checkout that holds LLMLL.md and "
                        "docs/getting-started.md (no default)")
    meta = _meta(sb)
    if meta["module"] != module or meta["root"] != fn:
        raise ToolError(f"{_rel(dir, sb)} is not a sandbox of {module}.{fn}")
    if Path(_rel(dir, sb)).is_absolute():
        raise ToolError(f"{sb} is not under DIR: a saved brief names its sandbox relative to $REPO")
    co = sb / f"checkout-{fn}.json"
    saved = render_brief(dir, module, fn, _rel(dir, sb), label, co.read_text(),
                         render_retry(dir, module, fn) if retry else None, case)
    out = dir / "fills" / "briefs" / module / f"{sb.name}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(saved)
    sys.stdout.write(substitute(saved, dir))
    return 0


def _cut(text: str, begin: str, end: str) -> tuple[str | None, str]:
    """(the text between the marker lines, the text without that block)."""
    m = re.search(r"^" + re.escape(begin) + r"\n(.*?)^" + re.escape(end) + r"$", text, re.S | re.M)
    if not m:
        return None, text
    return m.group(1), text[:m.start()] + text[m.end():]


def _other_bodies(dir: Path, module: str, root: str) -> set[str]:
    """Every node body of another root of MODULE (fills file and log), whitespace
    normalized, of 12 characters or more."""
    out: set[str] = set()
    path = dir / "fills" / f"{module}.sexp"
    if path.exists():
        sp = splits(dir, module)
        for e in read_fills(path):
            r = e["fn"]
            while r in sp:
                r = sp[r][0]
            if r != root:
                out.add(_ws(e["body"]))
    for r in _read_jsonl(dir / "fills" / "hole-log.jsonl"):
        if r.get("module") == module and r.get("root") not in (None, root) and r.get("body"):
            out.add(_ws(r["body"]))
    return {b for b in out if len(b) >= 12}


def audit_brief(dir: Path, module: str, fn: str, text: str) -> str | None:
    """Checks (e1) to (e3) of one saved brief of skeleton hole FN; None when
    they pass, else a message starting with the check's letter."""
    block, rest = _cut(text, CONTRACT_BEGIN, CONTRACT_END)
    want = render_intro(dir, module) + "\n" + render_entry(dir, module, fn)
    if block is None or _ws(block) != _ws(want):
        return f"(e1) the contract block is not render_intro + render_entry of {module}.{fn}"
    co, rest2 = _cut(rest, CHECKOUT_BEGIN, CHECKOUT_END)
    try:
        doc = json.loads(co) if co is not None else None
    except ValueError:
        doc = None
    ptr = hole_pointer(dir, module, fn)
    if not isinstance(doc, dict) or doc.get("pointer") != ptr:
        return f"(e1) the checkout block is not a JSON checkout response with the pointer {ptr}"
    for s in FORBIDDEN:
        if s in rest:
            return f"(e2) {s!r} outside the contract block"
    for s in FORBIDDEN_ROOTS:
        if re.search(_ROOT_START + re.escape(s), rest):
            return f"(e2) {s!r} outside the contract block"
    norm = _ws(rest2)
    for b in sorted(_other_bodies(dir, module, fn)):
        if b in norm:
            return f"(e3) another root's fill body {b[:60]!r}"
    return None


# --- audit and report ---------------------------------------------------------

def audit(dir: Path, module: str) -> str | None:
    log = [r for r in _read_jsonl(dir / "fills" / "hole-log.jsonl") if r.get("module") == module]
    entries = _entries(dir, module)
    nodes = [e["fn"] for e in entries]
    by_fn = {e["fn"]: e for e in entries}
    sp = splits(dir, module)
    # (a)
    want = sorted(set(skeleton_fns(dir, module)) | set(sp))
    if sorted(nodes) != want:
        return f"(a) the fills entries {sorted(nodes)} are not the skeleton functions and splits {want}"
    runs = [r.get("apply_run") or 0 for r in log if r.get("phase") == "apply"]
    if not runs:
        return "(a) no apply record"
    last = max(runs)
    recs = [r for r in log if r.get("phase") == "apply" and (r.get("apply_run") or 0) == last]
    got = sorted(r["fn"] for r in recs)
    if got != sorted(nodes):
        return f"(a) apply run {last} has records for {got}, the nodes are {sorted(nodes)}"
    bad = [r["fn"] for r in recs if r.get("result") != "PatchSuccess"]
    if bad:
        return f"(a) apply run {last}: not PatchSuccess: {bad}"
    failed = sorted({str(r.get("run_result")) for r in recs if r.get("run_result") != RUN_OK})
    if failed:
        return f"(a) apply run {last} did not pass every check of apply: {failed}"
    stale = [r["fn"] for r in recs if _ws(r.get("body") or "") != _ws(by_fn[r["fn"]]["body"])]
    if stale:
        return f"(a) apply run {last}: the applied body is not the body of fills/{module}.sexp: {stale}"
    # (b)
    swarm = [r for r in log if r.get("phase") == "swarm" and r.get("op") in ("patch", "refine")]
    for n in nodes:
        mine = [r for r in swarm if r["fn"] == n]
        if not mine:
            return f"(b) {n}: no swarm record"
        ok = [r for r in mine if r.get("result") == "PatchSuccess"]
        if not ok:
            return f"(b) {n}: no successful swarm record"
        r = ok[-1]
        if _ws(r.get("body") or "") != _ws(by_fn[n]["body"]):
            return f"(b) {n}: the last successful swarm body is not the body of fills/{module}.sexp"
        want = [sexp.show(f) for f in by_fn[n]["spawns"]]
        have = [sexp.normalise(s["text"]) for s in r.get("spawns") or []]
        if want != have:
            return f"(b) {n}: the new forms differ from fills/{module}.sexp"
    # (c)
    seen: dict[str, int] = {}
    for r in log:
        a = r.get("attempt")
        if a is None:
            continue
        if r["fn"] in seen and a <= seen[r["fn"]]:
            return f"(c) {r['fn']}: attempt {a} after attempt {seen[r['fn']]}"
        seen[r["fn"]] = a
    # (d)
    roots_of: dict[str, set] = {}
    for r in swarm:
        roots_of.setdefault(r.get("agent"), set()).add(r.get("root"))
    for agent, roots in roots_of.items():
        if len(roots) > 1:
            return f"(d) the agent {agent} worked on the roots {sorted(roots)}"
    # (e)
    for sbn, root in sorted({(r.get("sandbox"), r.get("root")) for r in swarm}):
        b = dir / "fills" / "briefs" / module / f"{sbn}.txt"
        if not b.exists():
            return f"(e) no brief fills/briefs/{module}/{sbn}.txt"
        msg = audit_brief(dir, module, root, b.read_text())
        if msg:
            return f"{msg} in fills/briefs/{module}/{sbn}.txt"
    # (f)
    fill_spawns = {f[1]: f for e in entries for f in e["spawns"]}
    for r in log:
        if r.get("op") != "refine":
            continue
        if (r.get("depth") or 0) > REFINE_DEPTH_CAP - 1:
            return f"(f) {r['fn']}: a refine at depth {r.get('depth')}"
        if len(r.get("spawns") or []) > REFINE_MAX_NEW:
            return f"(f) {r['fn']}: {len(r['spawns'])} new functions"
        if r.get("result") != "PatchSuccess":
            continue
        for s in r.get("spawns") or []:
            f = fill_spawns.get(s["name"])
            if f is None:
                continue
            want = _spawn_record(f, "")
            for k in ("pre", "post"):
                if (sexp.normalise(s[k]) if s.get(k) else None) != want[k]:
                    return f"(f) {s['name']}: the {k} of the refine record differs from fills/{module}.sexp"
    _ = sp
    return None


def cmd_audit(dir: Path, module: str) -> int:
    msg = audit(dir, module)
    if msg:
        print(f"audit: {msg}")
        return 1
    print(f"audit: {module}: ok")
    return 0


def cmd_report(dir: Path) -> int:
    log = _read_jsonl(dir / "fills" / "hole-log.jsonl")
    modules = list(dict.fromkeys(r["module"] for r in log))
    rows = ["# The hole log, by node",
            "",
            "Written by `tools/holes.py report` from `fills/hole-log.jsonl`. One row per node",
            "(a skeleton hole, depth 0, or a split function). Verdicts in order.",
            "",
            "| module | node | depth | parent | swarm attempts | verdicts | agents | sandboxes | refine | last apply |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for m in modules:
        recs = [r for r in log if r["module"] == m]
        path = dir / "fills" / f"{m}.sexp"
        nodes = [e["fn"] for e in read_fills(path)] if path.exists() else \
            list(dict.fromkeys(r["fn"] for r in recs))
        for n in nodes:
            mine = [r for r in recs if r["fn"] == n]
            sw = [r for r in mine if r.get("phase") == "swarm"]
            first = mine[0] if mine else {}
            refines = [s for r in sw if r.get("op") == "refine" and r.get("result") == "PatchSuccess"
                       for s in r.get("spawns") or []]
            ref = "; ".join(f"{s['name']}: pre `{s['pre']}`, post `{s['post']}`" for s in refines) or "none"
            ap = [r for r in mine if r.get("phase") == "apply"]
            last = ap[-1]["result"] if ap else "-"
            verdicts = ", ".join(str(r.get("result")) for r in mine if r.get("phase") != "apply")
            rows.append("| " + " | ".join([
                m, n, str(first.get("depth", "-")), str(first.get("parent") or "-"), str(len(sw)),
                verdicts or "-", ", ".join(dict.fromkeys(str(r.get("agent")) for r in sw)) or "-",
                ", ".join(dict.fromkeys(str(r.get("sandbox")) for r in sw)) or "-",
                ref.replace("|", "\\|"), str(last)]) + " |")
    out = dir / "fills" / "HOLES.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(scrub("\n".join(rows) + "\n", dir))
    print(_rel(dir, out))
    return 0


# --- main ---------------------------------------------------------------------

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE,
                    help="the directory holding holed/, fills/, CONTRACTS.md and the root modules")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="the shape check of holed/MODULE.llmll")
    c.add_argument("modules", nargs="+")
    s = sub.add_parser("splits", help="the split functions of fills/MODULE.sexp")
    s.add_argument("module")
    s = sub.add_parser("base", help="the verified imports of MODULE in OUT")
    s.add_argument("module")
    s.add_argument("out")
    s = sub.add_parser("sandbox", help="a sandbox for one skeleton hole")
    s.add_argument("module")
    s.add_argument("fn")
    s.add_argument("--at")
    s.add_argument("--base")
    s = sub.add_parser("checkout", help="check out an open split hole of a sandbox")
    s.add_argument("module")
    s.add_argument("fn")
    s.add_argument("sandbox")
    for name in ("try", "refine"):
        s = sub.add_parser(name)
        s.add_argument("module")
        s.add_argument("fn")
        s.add_argument("file")
        s.add_argument("sandbox")
        s.add_argument("--agent", required=True)
        s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("sandbox")
    s = sub.add_parser("accept")
    s.add_argument("module")
    s.add_argument("fn")
    s.add_argument("sandbox")
    s = sub.add_parser("merge")
    s.add_argument("sandbox")
    s = sub.add_parser("merge-all")
    s.add_argument("module")
    s = sub.add_parser("brief")
    s.add_argument("module")
    s.add_argument("fn")
    s.add_argument("sandbox")
    s.add_argument("--agent", required=True)
    s.add_argument("--retry", action="store_true")
    s.add_argument("--case")
    s = sub.add_parser("note")
    s.add_argument("module")
    s.add_argument("fn")
    s.add_argument("--phase", required=True, choices=sorted(NOTE_PHASES))
    s.add_argument("--result", required=True)
    s.add_argument("--detail", required=True)
    s = sub.add_parser("assemble")
    s.add_argument("module")
    s = sub.add_parser("apply")
    s.add_argument("module")
    s.add_argument("work")
    s.add_argument("--log")
    s.add_argument("--install", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("refill")
    s.add_argument("modules", nargs="+")
    s.add_argument("--work")
    sub.add_parser("report")
    s = sub.add_parser("audit")
    s.add_argument("module")
    a = ap.parse_args(argv)
    d = Path(os.path.abspath(a.dir))
    at = (lambda p: _at(d, p) if p is not None else None)
    try:
        if a.cmd == "splits":
            for fn, (parent, depth) in splits(d, a.module).items():
                print(f"split: {a.module}.{fn} {parent} {depth}")
            return 0
        if a.cmd == "check":
            failed = False
            for mod in a.modules:
                lines, errors = check_module(d, mod)
                for ln in lines:
                    print(ln)
                for e in errors:
                    print(f"holes: {e}")
                failed = failed or bool(errors)
            return 1 if failed else 0
        if a.cmd == "base":
            return cmd_base(d, a.module, at(a.out))
        if a.cmd == "sandbox":
            return cmd_sandbox(d, a.module, a.fn, at(a.at), at(a.base))
        if a.cmd == "checkout":
            return cmd_checkout(d, a.module, a.fn, at(a.sandbox))
        if a.cmd == "try":
            return cmd_try(d, a.module, a.fn, at(a.file), at(a.sandbox), a.agent, a.dry_run)
        if a.cmd == "refine":
            return cmd_refine(d, a.module, a.fn, at(a.file), at(a.sandbox), a.agent, a.dry_run)
        if a.cmd == "status":
            return cmd_status(d, at(a.sandbox))
        if a.cmd == "accept":
            return cmd_accept(d, a.module, a.fn, at(a.sandbox))
        if a.cmd == "merge":
            return cmd_merge(d, at(a.sandbox))
        if a.cmd == "merge-all":
            return cmd_merge_all(d, a.module)
        if a.cmd == "brief":
            return cmd_brief(d, a.module, a.fn, at(a.sandbox), a.agent, a.retry, a.case)
        if a.cmd == "note":
            return cmd_note(d, a.module, a.fn, a.phase, a.result, a.detail)
        if a.cmd == "assemble":
            return cmd_assemble(d, a.module)
        if a.cmd == "apply":
            return cmd_apply(d, a.module, at(a.work), at(a.log), a.install, a.dry_run)
        if a.cmd == "refill":
            return cmd_refill(d, a.modules, at(a.work))
        if a.cmd == "report":
            return cmd_report(d)
        if a.cmd == "audit":
            return cmd_audit(d, a.module)
        raise ToolError(f"unknown command {a.cmd}")
    except (ToolError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(f"holes: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
