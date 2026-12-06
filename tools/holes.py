"""The hole workflow of IMAGE-LIB-2: skeletons in holed/, bodies in fills/.

    python3 -I tools/holes.py [--dir DIR] check MODULE ...
    python3 -I tools/holes.py [--dir DIR] splits MODULE

A Y4M module is not written by hand. Its contracts go into CONTRACTS.md
first; then `DIR/holed/MODULE.llmll` holds the skeleton, every body a typed
hole `?<fn>-body`; then each hole is filled through `llmll checkout` and
`llmll patch` (or `llmll refine`, which splits a hole into new functions),
and the bodies are kept in `DIR/fills/MODULE.sexp`. The precedent is
`tools/fill.py` of llmll's `examples/y4m`. This commit holds the two
commands below; the sandboxes, patch, refine, the log, the briefs, the audit
and the replay come in the next commit.

`check MODULE ...` is the shape check of each skeleton. The imports come
from `DIR/<imp>.llmll` when it exists, else from `DIR/holed/<imp>.llmll`.
In a temporary copy (never in DIR) it checks that `llmll check` exits 0,
that the emitted JSON-AST has exactly one hole per `def`/`def-shell`, named
`?<fn>-body`, as the whole body, and that `llmll --json holes` reports an
`inferred-type` equal to the declared return type. It prints `holes: MODULE
<pointer> ?<fn>-body <type>` per hole and `holes: MODULE: N holes, one per
function`. It exits 1 naming `MODULE.<fn>` on any difference (when `llmll
check` fails, each function is checked alone to name the one at fault).

`splits MODULE` prints `split: MODULE.<sub> <parent> <depth>` per split
function of `DIR/fills/MODULE.sexp` (a function a `refine` entry spawned),
and nothing when there is none or the file does not exist. The function
`splits(dir, module)` does the same for tools/contracts.py and the tests.

`fills/MODULE.sexp` holds `;;` header lines, then one entry per node in apply
order: `;; ?<fn>-body` and the body lines (a patch fill), or `;; ?<fn>-body
refine`, the body lines, and per new function a line `;; spawn` and one
`(def-shell <name> [...] -> T (pre ...) (post ...) ?<name>-body)` form.

Exit 2 on a usage or read error. The llmll binary comes from LLMLL_BIN, else
LLMLL, else `llmll` on PATH (exit 2 when there is none).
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


def _llmll(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([*llmll_cmd(), *args], cwd=cwd, capture_output=True,
                          text=True, timeout=TIMEOUT_S)


# --- fills/MODULE.sexp --------------------------------------------------------

def read_fills(path: Path) -> list[dict]:
    """The entries of one fills file, in file order: {'fn', 'refine', 'body'
    (text), 'spawns': [def-shell form, ...]}."""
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
        for imp in work.glob("*.llmll"):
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
    a = ap.parse_args(argv)
    d = a.dir.resolve()
    try:
        if a.cmd == "splits":
            for fn, (parent, depth) in splits(d, a.module).items():
                print(f"split: {a.module}.{fn} {parent} {depth}")
            return 0
        failed = False
        for mod in a.modules:
            lines, errors = check_module(d, mod)
            for ln in lines:
                print(ln)
            for e in errors:
                print(f"holes: {e}")
            failed = failed or bool(errors)
        return 1 if failed else 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(f"holes: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
