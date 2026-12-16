"""Generate and run the image library's mutants (Part D of the image-library design).

    python3 -I tools/mutants.py [--dir DIR] [--work DIR] [--jobs N]
                                [--list] [--sample | --full] [--only MODULE.FN ...]
                                [--disable-operator K ...] [MODULE ...]

What it does, in order:

1. Copies every `.llmll` of DIR (default: the repository root) into WORK/src
   (default: DIR/work), and classifies the modules with tools/classify.py
   (which verifies them leaf first, so every module has its sidecar).
2. Parses each module with `llmll build M.llmll --emit -o WORK/emit`
   (JSON-AST), and applies the ten operators below to the body of each core
   function outside `ops`, one site at a time.
3. Writes each mutant as WORK/mut/<module>.<fn>-<n>/<module>.ast.json, next to
   copies of every other module's source and sidecar, and runs
   `llmll [solver-limits.txt options] --json verify --trust-report` there.
   The trust report gives the mutated function's own entry; the other
   functions of the module are not read.
4. Writes WORK/mutants.jsonl (one record per mutant) and prints the rate.

The operators (Part D, after Offutt et al., TOSEM 1996), applied to bodies
only, never to a `pre`, `post` or `decreases`:

 1. constant: each integer literal off by one, both directions.
 2. index: each int-typed argument of a call (a builtin such as `bytes-get`,
    or a `px`/`geom` call), other than a literal, as `(+ e 1)` and `(- e 1)`.
 3. ror: each of `<`, `<=`, `>`, `>=`, `=`, `!=` replaced by each other.
 4. aor: each of `+`, `-`, `*`, `/`, `mod` replaced by each other.
 5. factor deletion: `(* a b)` becomes `a`, and `b`.
 6. swap: each pair of same-typed arguments swapped, at each call and at
    `-`, `/` and `mod`. A swap at `+` or `*` is the same term by
    commutativity, so it is not generated.
 7. identity: the body becomes the first parameter of the result type.
 8. constant result: `0` (and `255` in the sample-valued modules px,
    at-* and pngf) for an int result; `true` and `false` for a bool result.
 9. generator: for an at-* generator, the body becomes a call to another
    at-* generator of the same signature, with the same arguments.
10. subterm: each subexpression replaced by each of its immediate
    subexpressions of the same type that is in scope at its position.

A mutant whose printed body equals the original, or another mutant of the
same function, is not generated. A mutant the compiler rejects at type check
is dropped. The outcome of the others is one of:

* refuted: the function is in `refuted_fns`.
* verified: the function's entry has the effective level `verified`.
* fallback: any other answer, including `abstraction:`.
* resource-limit: the run stopped at a solver resource limit (exit 5). It is
  a fallback, reported in its own column.

The counting (plan amendment 2026-12-03): the refutation rate is computed over
the functions the classifier calls `covered`. Every `verified` mutant of a
covered function must be listed in EQUIVALENT.md with a reason; an unlisted
one is a soundness alarm and the exit code is 1. Mutants of shape-verified
functions (the pnmhdr and y4m-hdr scan drivers, pnm and y4m) and of uncovered or exempt
functions (blur-at, F1) are reported on their own lines, with no alarm and no
entry in the rate. The run takes solver limits from solver-limits.txt only.

Which mutants run (plan amendment 2026-12-03 (b)):

* default (what `build.sh --mutants` and CI run): the first 8 mutants of
  every covered function, in the operator-then-site order `--list` prints.
  The rate it prints is the sampled rate RATE.json holds.
* `--full`: every mutant of every covered function. A local job with no
  time limit; it is what EQUIVALENT.md is completed from.
* Shape-verified functions are mutated only when named with `--only`.
  blur-at and every other function that is not covered or shape-verified
  (F1-exempt or uncovered) is never mutated, in either mode.
* `--sample`: only the fixed sample runs: the first four mutants of each of
  the ten functions of px, geom, at-px and at-blur that come first in sorted
  order. It is the one run that mutates blur-at: its four fallbacks are what
  the "count fallbacks as refuted" must-fail check needs.

With `--list`, every generated mutant is printed (`<id> <operator> <body>`),
with no selection by class, and nothing is verified. The llmll binary comes from LLMLL_BIN, else LLMLL, else
`llmll` on PATH.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classify  # noqa: E402

HERE = Path(__file__).resolve().parent.parent

# The core modules outside ops, leaf first (Part A module table, at split in
# five, y4m-hdr and y4m added by IMAGE-LIB-2, pngf, the PNG filter kernels,
# pngunf, the reconstruction (F1: only a covered split function is
# mutated), and the generators at-pngf, at-avgk and at-avg, by PNG-FILTER-1;
# at-paeth by PNG-FILTER-2, verified with its solver-limits.txt options).
# main is the shell and ops is not mutated.
MODULES = ["px", "geom", "pngf", "at-px", "at-flip", "at-crop", "at-resize", "at-blur", "at-pngf", "at-avgk", "at-avg", "at-paeth", "pnmhdr", "y4m-hdr", "pngunf", "pnm", "y4m"]
# Modules whose int results are 8-bit samples: constant result 255 too.
SAMPLE_VALUED = ("px", "at-px", "at-flip", "at-crop", "at-resize", "at-blur", "at-pngf", "at-avgk", "at-avg",
                 "at-paeth", "pngf")
# The fixed sample's modules: those that verify in seconds. Sorted, the first
# ten of their functions are blur-at (exempt, so its mutants are fallbacks or
# refuted, never in the rate), the three at-px generators and six geom ones.
SAMPLE_MODULES = ("px", "geom", "at-px", "at-blur")
SAMPLE_FNS = 10
SAMPLE_PER_FN = 4
# The default run: the first PER_FN mutants of each covered function.
PER_FN = 8
TIMEOUT_S = 900
RESOURCE_EXIT = 5

OPERATORS = {1: "constant", 2: "index", 3: "ror", 4: "aor", 5: "factor-deletion",
             6: "swap", 7: "identity", 8: "constant-result", 9: "generator", 10: "subterm"}
ROR = ["<", "<=", ">", ">=", "=", "!="]
AOR = ["+", "-", "*", "/", "mod"]
ARITH_OPS = {"+", "-", "*", "/"}
BOOL_OPS = {"<", "<=", ">", ">=", "=", "!=", "and", "or", "not"}
BUILTIN_RESULT = {"bytes-get": "int", "bytes-length": "int", "mod": "int", "max": "int", "min": "int",
                  "bytes-concat": "bytes", "bytes-make": "bytes", "bytes-slice": "bytes",
                  "bytes-from-string": "bytes"}


# --------------------------------------------------------------------------
# printing

def show(n) -> str:
    """One canonical LLMLL line for a JSON-AST expression."""
    k = n["kind"]
    if k == "var":
        return n["name"]
    if k == "lit-int":
        return str(n["value"])
    if k == "lit-bool":
        return "true" if n["value"] else "false"
    if k == "lit-string":
        return json.dumps(n["value"])
    if k == "op":
        return "(" + " ".join([n["op"], *(show(a) for a in n["args"])]) + ")"
    if k == "app":
        return "(" + " ".join([n["fn"], *(show(a) for a in n["args"])]) + ")"
    if k == "qual-app":
        return "(" + " ".join([n["qual_fn"], *(show(a) for a in n["args"])]) + ")"
    if k == "if":
        return f"(if {show(n['cond'])} {show(n['then_branch'])} {show(n['else_branch'])})"
    if k == "let":
        bs = " ".join(f"({b['name']} {show(b['expr'])})" for b in n["bindings"])
        return f"(let [{bs}] {show(n['body'])})"
    raise ValueError(f"cannot print a {k!r} node")


# --------------------------------------------------------------------------
# types

def type_name(t) -> str:
    if not isinstance(t, dict):
        return json.dumps(t, sort_keys=True)
    if t.get("kind") == "primitive":
        return t["name"]
    if str(t.get("kind", "")).startswith("bytes"):
        return "bytes"
    return json.dumps(t, sort_keys=True)


class Sigs:
    """Every library function's parameter and result types, by qualified name."""

    def __init__(self, asts: dict[str, dict]):
        self.by_name: dict[str, tuple[list[str], str, list]] = {}
        for m, ast in asts.items():
            for s in ast["statements"]:
                if s.get("kind") in ("def", "def-shell"):
                    ps = [type_name(p["param_type"]) for p in s["params"]]
                    self.by_name[f"{m}.{s['name']}"] = (ps, type_name(s["return_type"]),
                                                        [p["param_type"] for p in s["params"]])

    def result(self, module: str, n) -> str | None:
        if n["kind"] == "qual-app":
            sig = self.by_name.get(n["qual_fn"])
            return sig[1] if sig else None
        fn = n["fn"]
        if fn in BUILTIN_RESULT:
            return BUILTIN_RESULT[fn]
        sig = self.by_name.get(f"{module}.{fn}")
        return sig[1] if sig else None


def type_of(n, env: dict[str, str], sigs: Sigs, module: str) -> str | None:
    k = n["kind"]
    if k == "var":
        return env.get(n["name"])
    if k == "lit-int":
        return "int"
    if k == "lit-bool":
        return "bool"
    if k == "lit-string":
        return "string"
    if k == "op":
        if n["op"] in BOOL_OPS:
            return "bool"
        if n["op"] in ARITH_OPS:
            return "int"
        return None
    if k in ("app", "qual-app"):
        return sigs.result(module, n)
    if k == "if":
        return type_of(n["then_branch"], env, sigs, module)
    if k == "let":
        env2 = dict(env)
        for b in n["bindings"]:
            env2[b["name"]] = type_of(b["expr"], env2, sigs, module)
        return type_of(n["body"], env2, sigs, module)
    return None


def free_vars(n, bound: frozenset = frozenset()) -> set[str]:
    k = n["kind"]
    if k == "var":
        return set() if n["name"] in bound else {n["name"]}
    if k == "let":
        out: set[str] = set()
        b2 = set(bound)
        for b in n["bindings"]:
            out |= free_vars(b["expr"], frozenset(b2))
            b2.add(b["name"])
        return out | free_vars(n["body"], frozenset(b2))
    out = set()
    for _, c in children(n):
        out |= free_vars(c, bound)
    return out


# --------------------------------------------------------------------------
# traversal

def children(n):
    """(key, child) pairs in source order. A key is a field name, an
    (field, index) pair, or ('bindings', index)."""
    k = n["kind"]
    if k in ("op", "app", "qual-app"):
        return [(("args", i), a) for i, a in enumerate(n["args"])]
    if k == "if":
        return [("cond", n["cond"]), ("then_branch", n["then_branch"]), ("else_branch", n["else_branch"])]
    if k == "let":
        return [(("bindings", i), b["expr"]) for i, b in enumerate(n["bindings"])] + [("body", n["body"])]
    return []


def get_at(n, path):
    for key in path:
        n = n[key[0]][key[1]]["expr"] if isinstance(key, tuple) and key[0] == "bindings" else \
            (n[key[0]][key[1]] if isinstance(key, tuple) else n[key])
    return n


def replace_at(body, path, new):
    if not path:
        return copy.deepcopy(new)
    root = copy.deepcopy(body)
    parent = get_at(root, path[:-1])
    key = path[-1]
    if isinstance(key, tuple) and key[0] == "bindings":
        parent["bindings"][key[1]]["expr"] = copy.deepcopy(new)
    elif isinstance(key, tuple):
        parent[key[0]][key[1]] = copy.deepcopy(new)
    else:
        parent[key] = copy.deepcopy(new)
    return root


def typed_sites(body, env, sigs, module):
    """As `sites`, with each let-bound name typed."""
    out = []

    def go(n, path, env):
        out.append((path, n, env))
        if n["kind"] == "let":
            env2 = dict(env)
            for i, b in enumerate(n["bindings"]):
                go(b["expr"], path + [("bindings", i)], dict(env2))
                env2[b["name"]] = type_of(b["expr"], env2, sigs, module)
            go(n["body"], path + ["body"], env2)
        else:
            for key, c in children(n):
                go(c, path + [key], env)

    go(body, [], env)
    return out


def lit(v: int) -> dict:
    return {"kind": "lit-int", "value": v}


def op(o: str, *args) -> dict:
    if o == "mod":
        return {"kind": "app", "fn": "mod", "args": list(args)}
    return {"kind": "op", "op": o, "args": list(args)}


def arith_op(n) -> str | None:
    if n["kind"] == "op" and n["op"] in ARITH_OPS:
        return n["op"]
    if n["kind"] == "app" and n["fn"] == "mod" and len(n["args"]) == 2:
        return "mod"
    return None


# --------------------------------------------------------------------------
# the operators

def site_mutants(module, fdef, path, n, env, sigs, enabled):
    """(operator, replacement node) pairs for one site."""
    out = []
    ty = lambda x: type_of(x, env, sigs, module)  # noqa: E731
    k = n["kind"]
    if 1 in enabled and k == "lit-int":
        out += [(1, lit(n["value"] + 1)), (1, lit(n["value"] - 1))]
    if 2 in enabled and k in ("app", "qual-app"):
        for i, a in enumerate(n["args"]):
            if a["kind"] != "lit-int" and ty(a) == "int":
                for o in ("+", "-"):
                    m = copy.deepcopy(n)
                    m["args"][i] = op(o, a, lit(1))
                    out.append((2, m))
    if 3 in enabled and k == "op" and n["op"] in ROR:
        for o in ROR:
            if o != n["op"]:
                out.append((3, {**n, "op": o}))
    a_op = arith_op(n)
    if 4 in enabled and a_op:
        for o in AOR:
            if o != a_op:
                out.append((4, op(o, *n["args"])))
    if 5 in enabled and a_op == "*":
        out += [(5, n["args"][0]), (5, n["args"][1])]
    if 6 in enabled and (k in ("app", "qual-app") or a_op in ("-", "/", "mod")):
        args = n["args"]
        for i in range(len(args)):
            for j in range(i + 1, len(args)):
                ti, tj = ty(args[i]), ty(args[j])
                if ti is not None and ti == tj and show(args[i]) != show(args[j]):
                    m = copy.deepcopy(n)
                    m["args"][i], m["args"][j] = copy.deepcopy(args[j]), copy.deepcopy(args[i])
                    out.append((6, m))
    if not path:
        params = fdef["params"]
        rty = type_name(fdef["return_type"])
        if 7 in enabled:
            first = next((p for p in params if type_name(p["param_type"]) == rty), None)
            if first is not None:
                out.append((7, {"kind": "var", "name": first["name"]}))
        if 8 in enabled:
            if rty == "int":
                out.append((8, lit(0)))
                if module in SAMPLE_VALUED:
                    out.append((8, lit(255)))
            elif rty == "bool":
                out += [(8, {"kind": "lit-bool", "value": True}), (8, {"kind": "lit-bool", "value": False})]
        if 9 in enabled and module.startswith("at-"):
            me = sigs.by_name[f"{module}.{fdef['name']}"]
            for qn in sorted(sigs.by_name):
                mod2, fn2 = qn.split(".", 1)
                if not mod2.startswith("at-") or qn == f"{module}.{fdef['name']}":
                    continue
                ps, r, raw = sigs.by_name[qn]
                if raw == me[2] and r == me[1]:
                    args = [{"kind": "var", "name": p["name"]} for p in params]
                    call = ({"kind": "app", "fn": fn2, "args": args} if mod2 == module
                            else {"kind": "qual-app", "qual_fn": qn, "args": args})
                    out.append((9, call))
    if 10 in enabled:
        t = ty(n)
        if k == "let":
            env2 = dict(env)
            subs = []
            for b in n["bindings"]:
                subs.append((b["expr"], dict(env2)))
                env2[b["name"]] = type_of(b["expr"], env2, sigs, module)
            subs.append((n["body"], env2))
        else:
            subs = [(c, env) for _, c in children(n)]
        for c, cenv in subs:
            if t is not None and type_of(c, cenv, sigs, module) == t and free_vars(c) <= set(env):
                out.append((10, c))
    return out


def function_mutants(module, fdef, sigs, enabled):
    """The mutants of one function, in order: operators 1 to 10, and for each
    operator the sites in pre-order. Each is a dict with the operator, the
    new body and its printed source."""
    env = {p["name"]: type_name(p["param_type"]) for p in fdef["params"]}
    body = fdef["body"]
    seen = {show(body)}
    found = []
    for path, n, senv in typed_sites(body, env, sigs, module):
        for o, new in site_mutants(module, fdef, path, n, senv, sigs, enabled):
            found.append((o, path, new))
    out = []
    # sorted() is stable: within one operator the pre-order of sites stays.
    for o, path, new in sorted(found, key=lambda t: t[0]):
        mb = replace_at(body, path, new)
        txt = show(mb)
        if txt in seen:
            continue
        seen.add(txt)
        out.append({"operator": o, "operator_name": OPERATORS[o], "body": mb, "source": txt,
                    "new_import": new.get("qual_fn", "").split(".")[0] if o == 9 and new["kind"] == "qual-app" else None})
    return out


# --------------------------------------------------------------------------
# running

def emit(cmd, src: Path, out: Path, modules) -> dict[str, dict]:
    out.mkdir(parents=True, exist_ok=True)
    asts = {}
    for m in modules:
        p = subprocess.run([*cmd, "build", f"{m}.llmll", "--emit", "-o", str(out)], cwd=src,
                           capture_output=True, text=True, timeout=TIMEOUT_S)
        f = out / f"{m}.ast.json"
        if p.returncode != 0 or not f.exists():
            raise RuntimeError(f"build --emit of {m} failed (exit {p.returncode}):\n{p.stdout}{p.stderr}")
        asts[m] = json.loads(f.read_text())
    return asts


def generate(asts, sigs, modules, enabled):
    muts = []
    for m in modules:
        for s in asts[m]["statements"]:
            if s.get("kind") not in ("def", "def-shell"):
                continue
            for n, mu in enumerate(function_mutants(m, s, sigs, enabled), start=1):
                muts.append({"id": f"{m}.{s['name']}-{n}", "module": m, "function": s["name"], "n": n, **mu})
    return muts


def sample_of(muts):
    fns = sorted({f"{m['module']}.{m['function']}" for m in muts if m["module"] in SAMPLE_MODULES})[:SAMPLE_FNS]
    return [m for m in muts if f"{m['module']}.{m['function']}" in fns and m["n"] <= SAMPLE_PER_FN]


def select(muts, classes, only, full):
    """The mutants a default or --full run verifies: those of covered
    functions, and of shape-verified functions named with --only; never
    those of an uncovered or F1-exempt function (blur-at). Without --full,
    the first PER_FN of each function."""
    out = []
    for mu in muts:
        c = classes.get(f"{mu['module']}.{mu['function']}", "uncovered")
        named = only is not None and f"{mu['module']}.{mu['function']}" in only
        if (c == "covered" or c == "shape-verified" and named) and (full or mu["n"] <= PER_FN):
            out.append(mu)
    return out


def outcome(proc: subprocess.CompletedProcess, fn: str) -> tuple[str, str]:
    """(outcome, detail) for the mutated function."""
    if proc.returncode == RESOURCE_EXIT:
        return "resource-limit", "exit 5"
    try:
        doc = classify._json(proc.stdout)
    except (ValueError, json.JSONDecodeError):
        return "fallback", f"no JSON (exit {proc.returncode})"
    if doc.get("phase") in ("parse", "typecheck") or (doc.get("success") is False and "trust_report" not in doc
                                                       and any(d.get("severity") == "error" for d in doc.get("diagnostics", []))
                                                       and doc.get("phase") != "lh-fixpoint"):
        return "dropped", "; ".join(d.get("message", "") for d in doc.get("diagnostics", []))[:300]
    report = doc.get("trust_report") or {}
    refuted = classify._names(report.get("refuted_fns")) | classify._names(doc.get("refuted_fns"))
    if fn in refuted:
        return "refuted", ""
    entry = next((e for e in report.get("entries", []) if e.get("name") == fn), None)
    if entry is not None and str(entry.get("effective_level") or "").startswith("verified"):
        return "verified", str(entry.get("effective_level"))
    causes = (doc.get("body_fallback_causes") or {}).get(fn)
    return "fallback", json.dumps(causes) if causes else f"exit {proc.returncode}"


def run_one(cmd, limits, base: Path, mut_root: Path, asts, mu) -> dict:
    d = mut_root / mu["id"]
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    m = mu["module"]
    for f in base.iterdir():
        if f.name.endswith(".llmll") and f.name != f"{m}.llmll" or \
                f.name.endswith(".llmll.verified.json") and f.name != f"{m}.llmll.verified.json":
            shutil.copy(f, d / f.name)
    ast = copy.deepcopy(asts[m])
    for s in ast["statements"]:
        if s.get("kind") in ("def", "def-shell") and s["name"] == mu["function"]:
            s["body"] = mu["body"]
    if mu.get("new_import") and mu["new_import"] != m and not any(
            s.get("kind") == "import" and s.get("path") == mu["new_import"] for s in ast["statements"]):
        ast["statements"].insert(0, {"kind": "import", "path": mu["new_import"]})
    (d / f"{m}.ast.json").write_text(json.dumps(ast))
    t0 = time.monotonic()
    try:
        p = subprocess.run([*cmd, *limits.get(m, []), "--json", "verify", "--trust-report", f"{m}.ast.json"],
                           cwd=d, capture_output=True, text=True, timeout=TIMEOUT_S)
        res, detail = outcome(p, mu["function"])
        code = p.returncode
    except subprocess.TimeoutExpired:
        res, detail, code = "resource-limit", f"timeout {TIMEOUT_S} s", None
    return {k: v for k, v in mu.items() if k != "body"} | {
        "outcome": res, "detail": detail, "exit": code, "seconds": round(time.monotonic() - t0, 2)}


EQUIV_LINE = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|\s*$")


def equivalents(path: Path) -> dict[tuple[str, str], str]:
    """(module.fn, printed body) -> reason, from the EQUIVALENT.md table."""
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            m = EQUIV_LINE.match(line)
            if m and m.group(3) and not set(m.group(3)) <= set("-: "):
                out[(m.group(1), m.group(2))] = m.group(3)
    return out


def summarise(results, classes, equiv) -> tuple[dict, list]:
    groups = {"covered": [], "shape-verified": [], "other": []}
    for r in results:
        c = classes.get(f"{r['module']}.{r['function']}", "uncovered")
        groups[c if c in ("covered", "shape-verified") else "other"].append(r)
    alarms = [r for r in groups["covered"] if r["outcome"] == "verified"
              and (f"{r['module']}.{r['function']}", r["source"]) not in equiv]
    summary = {}
    for g, rs in groups.items():
        cnt = {o: sum(1 for r in rs if r["outcome"] == o)
               for o in ("refuted", "fallback", "resource-limit", "verified", "dropped")}
        summary[g] = cnt
    cov = summary["covered"]
    equivalent = cov["verified"] - len(alarms)
    denom = cov["refuted"] + cov["fallback"] + cov["resource-limit"] + len(alarms)
    summary["rate"] = {"refuted": cov["refuted"], "non_equivalent": denom, "equivalent": equivalent,
                       "rate": round(cov["refuted"] / denom, 4) if denom else None}
    return summary, alarms


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE)
    ap.add_argument("--work", type=Path, default=None, help="default: DIR/work")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--list", action="store_true")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", help="the fixed 40-mutant sample")
    mode.add_argument("--full", action="store_true", help="every mutant of every covered function")
    ap.add_argument("--only", nargs="*", default=None, help="MODULE.FN to run")
    ap.add_argument("--disable-operator", type=int, action="append", default=[])
    ap.add_argument("modules", nargs="*")
    a = ap.parse_args(argv)
    src_dir = a.dir.resolve()
    work = (a.work or a.dir / "work").resolve()
    modules = a.modules or MODULES
    if a.sample:
        modules = [m for m in MODULES if m in SAMPLE_MODULES]
    bad = [m for m in modules if m not in MODULES]
    if bad:
        print(f"mutants: not a core module outside ops: {' '.join(bad)}", file=sys.stderr)
        return 2
    enabled = set(OPERATORS) - set(a.disable_operator)
    cmd = classify.llmll_cmd()
    t0 = time.monotonic()
    try:
        src = work / "src"
        if src.exists():
            shutil.rmtree(src)
        src.mkdir(parents=True)
        for f in src_dir.glob("*.llmll"):
            shutil.copy(f, src / f.name)
        emitted = emit(cmd, src, work / "emit", MODULES)
        sigs = Sigs(emitted)
        muts = generate(emitted, sigs, modules, enabled)
        if a.sample:
            muts = sample_of(muts)
        only = set(a.only) if a.only is not None else None
        if only is not None:
            muts = [m for m in muts if f"{m['module']}.{m['function']}" in only]
        if a.list:
            for mu in muts:
                print(f"{mu['id']} {mu['operator_name']} {mu['source']}")
            print(f"mutants: {len(muts)}")
            return 0
        # Classify (and so verify, leaf first) in the work copy; the verified
        # sources and sidecars are the base every mutant directory copies.
        base = work / "classify"
        # A generator mutant of an at-* function calls another at-* module,
        # so the modules the selected mutants call are verified too.
        need = modules + sorted({mu["new_import"] for mu in muts if mu.get("new_import")} - set(modules))
        rows = [r for r in classify.classify(src_dir, base, need) if r["module"] in modules]
        classes = {f"{r['module']}.{r['function']}": r["class"] for r in rows}
        if not a.sample:
            muts = select(muts, classes, only, a.full)
        for m in classify.order(base, need):
            if not (base / f"{m}.llmll.verified.json").exists():
                raise RuntimeError(f"no sidecar for {m} after classify")
        limits = classify.solver_limits(src_dir)
        mut_root = work / "mut"
        if mut_root.exists():
            shutil.rmtree(mut_root)
        mut_root.mkdir()
        # Each result is appended to mutants.partial.jsonl as it finishes, so
        # an interrupted run still shows how far it got and how long it took.
        partial = work / "mutants.partial.jsonl"
        results = [None] * len(muts)
        with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex, open(partial, "w") as pf:
            futs = {ex.submit(run_one, cmd, limits, base, mut_root, emitted, mu): i for i, mu in enumerate(muts)}
            for fut in as_completed(futs):
                r = fut.result()
                results[futs[fut]] = r
                pf.write(json.dumps({**r, "elapsed_s": round(time.monotonic() - t0, 1)}) + "\n")
                pf.flush()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"mutants: {e}", file=sys.stderr)
        return 2
    for r in results:
        r["class"] = classes.get(f"{r['module']}.{r['function']}", "uncovered")
    with open(work / "mutants.jsonl", "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    equiv = equivalents(src_dir / "EQUIVALENT.md")
    summary, alarms = summarise(results, classes, equiv)
    wall = round(time.monotonic() - t0, 1)
    for r in results:
        print(f"{r['id']} {r['class']} {r['operator_name']} {r['outcome']} {r['seconds']}s {r['source']}")
    cols = ("refuted", "fallback", "resource-limit", "verified", "dropped")
    labels = {"covered": "covered", "shape-verified": "shape-verified (pnmhdr and y4m-hdr drivers, pnm, y4m; no rate)",
              "other": "uncovered or exempt (blur-at, F1; no rate)"}
    for g in ("covered", "shape-verified", "other"):
        print(f"mutants: {labels[g]}: " + ", ".join(f"{summary[g][c]} {c}" for c in cols))
    rt = summary["rate"]
    rate_txt = f"{rt['rate']:.4f}" if rt["rate"] is not None else "n/a"
    print(f"mutants: refutation rate {rt['refuted']} of {rt['non_equivalent']} non-equivalent = {rate_txt}"
          f" ({rt['equivalent']} equivalent, listed in EQUIVALENT.md)")
    run_mode = "sample" if a.sample else ("full" if a.full else f"first {PER_FN} per covered function")
    print(f"mutants: wall time {wall} s, {len(results)} mutants, jobs {a.jobs}, mode {run_mode}")
    (work / "mutants-summary.json").write_text(json.dumps({**summary, "wall_s": wall, "mutants": len(results),
                                                           "mode": run_mode,
                                                           "only": sorted(only) if only is not None else None,
                                                           # a run over named modules or with operators off is a
                                                           # subset too; the rate ratchet refuses it (step 7 adversary A3-F1)
                                                           "modules": sorted(a.modules) if a.modules else None,
                                                           "disabled_operators": sorted(a.disable_operator) or None}))
    for r in alarms:
        print(f"mutants: SOUNDNESS ALARM: {r['id']} verified and not in EQUIVALENT.md: {r['source']}")
    return 1 if alarms else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
