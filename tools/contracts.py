"""Check that each library function's `pre` and `post` match CONTRACTS.md.

    python3 -I tools/contracts.py [--dir DIR] [--contracts FILE] [--holed] [MODULE ...]

Every module with a `## <module>` section in the contracts file is checked,
or only the MODULEs named. Each module is read through the compiler's own
parse: `llmll build DIR/<module>.llmll --emit -o TMP` writes its JSON-AST, and
every check below reads that JSON-AST, not the source text.

A module built through the hole workflow (IMAGE-LIB-2, tools/holes.py) has a
skeleton `DIR/holed/<module>.llmll` whose bodies are typed holes. With
`--holed`, every module is read from `DIR/holed/<module>.llmll` (the skeleton
must match the contracts file before any hole is filled). Without it, a
module whose `DIR/<module>.llmll` does not exist yet is read from
`DIR/holed/<module>.llmll` when that exists; when neither exists it is a read
error naming both paths. A function of `DIR/<module>.llmll` that
`holes.splits(DIR, module)` lists (a split function, spawned by `llmll
refine`) is not in the contracts file: its sig, `pre` and `post` are matched
against its `def-shell` form in `DIR/fills/<module>.sexp` instead, and the
final count includes it.

For each module, the `def`s and `def-shell`s of the JSON-AST and the `###`
entries of its section must be the same set, and each `pre` and `post` must
equal the contract clause after whitespace normalisation (`none` = no clause).
Each entry also records the signature as declared, on one line
``- sig: `[p1: T1 ... pn: Tn] -> R` ``: the parameter names, their order,
their types and the return type must equal the source's, as the compiler
parses them (plan amendment 2026-12-01: a `bytes[n]` type is a length pre, so
retyping a parameter must show in the contracts file). An entry without a sig
line is a mismatch.
Every parameter type and the return type of a listed function must be a
builtin (`int`, `bool`, `bytes`, `bytes[n]`) or a type of the same module
whose declaration is written verbatim in the section, as a line
``- type: `(type Name ...)` `` before the first entry. No alias and no import
is followed: any other type (a `where` type, a named type the section does not
define, an imported type) is a mismatch, since its refinement would be a pre
the contracts file does not show.

A clause or sig given twice, a def defined twice, a statement kind other than
`import`, `export`, `type-decl`, `def` and `def-shell`, or a source with other
than one `(module ...)` form is a read error (the compiler conjoins every
clause and merges every module form). So is an expression or type the
renderer does not know: the check fails closed.

Exit 0 when everything matches. Exit 1 with one line per mismatch, naming
`<module>.<function>` and the clause. Exit 2 on a usage or read error. The
llmll binary comes from LLMLL_BIN, else LLMLL, else `llmll` on PATH (exit 2
when there is none).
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
import holes  # noqa: E402
import sexp  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
_CLAUSE = re.compile(r"^- (pre|post|type): (?:`(.*)`|(none))\s*$")
_SIG = re.compile(r"^- sig: `(.+)`\s*$")
TIMEOUT_S = 120
FN_KINDS = ("def", "def-shell")
OTHER_KINDS = ("import", "export", "type-decl")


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


def read_contracts(path: Path) -> dict[str, dict]:
    """{module: {'fns': {function: {'pre': text|None, 'post': text|None,
    'sig': text (when given)}}, 'types': {name: text}}}."""
    out: dict[str, dict] = {}
    mod = fn = None
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("## "):
            mod, fn = line[3:].strip(), None
            out.setdefault(mod, {"fns": {}, "types": {}})
        elif line.startswith("### "):
            if mod is None:
                raise ValueError(f"{path}:{n}: function entry outside a module section")
            fn = line[4:].strip()
            if fn in out[mod]["fns"]:
                raise ValueError(f"{path}:{n}: {mod}.{fn} listed twice")
            out[mod]["fns"][fn] = {}
        elif line.startswith("- type:"):
            m = _CLAUSE.match(line)
            if mod is None or fn is not None or m is None or m.group(2) is None:
                raise ValueError(f"{path}:{n}: a type line must hold one `(type ...)` before the first entry")
            form = sexp.parse(m.group(2))
            if len(form) != 1 or not isinstance(form[0], sexp.Lst) or len(form[0]) < 3 \
                    or form[0][0] != "type" or not isinstance(form[0][1], str):
                raise ValueError(f"{path}:{n}: cannot read type line")
            name = form[0][1]
            if name in out[mod]["types"]:
                raise ValueError(f"{path}:{n}: {mod}: type {name} given twice")
            out[mod]["types"][name] = sexp.show(form[0])
        elif line.startswith("- sig:"):
            m = _SIG.match(line)
            if fn is None or m is None:
                raise ValueError(f"{path}:{n}: cannot read sig line")
            if "sig" in out[mod]["fns"][fn]:
                raise ValueError(f"{path}:{n}: {mod}.{fn}: sig given twice")
            out[mod]["fns"][fn]["sig"] = " ".join(m.group(1).split())
        elif line.startswith("- pre:") or line.startswith("- post:"):
            m = _CLAUSE.match(line)
            if fn is None or m is None:
                raise ValueError(f"{path}:{n}: cannot read clause line")
            kind = m.group(1)
            if kind in out[mod]["fns"][fn]:
                raise ValueError(f"{path}:{n}: {mod}.{fn}: {kind} given twice")
            out[mod]["fns"][fn][kind] = None if m.group(3) else sexp.normalise(m.group(2))
    for mod, sec in out.items():
        for fn, cl in sec["fns"].items():
            for kind in ("pre", "post"):
                if kind not in cl:
                    raise ValueError(f"{path}: {mod}.{fn}: no {kind} line")
    return out


# --- the JSON-AST, rendered as canonical clause text -------------------------

def render(node) -> str:
    """One expression or type of the JSON-AST as `sexp.show` text.

    Only the forms a contract of this library uses are known; anything else
    is a read error, so an unknown construct can never compare equal."""
    if not isinstance(node, dict):
        raise ValueError(f"cannot render {node!r}")
    k = node.get("kind")
    if k == "op":
        return "(" + " ".join([node["op"], *(render(a) for a in node["args"])]) + ")"
    if k in ("app", "qual-app"):
        fn = node.get("fn")
        if not isinstance(fn, str):
            raise ValueError(f"cannot render a {k} without a function name: {node!r}")
        return "(" + " ".join([fn, *(render(a) for a in node["args"])]) + ")"
    if k == "var":
        return node["name"]
    if k == "lit-int" and isinstance(node.get("value"), int) and not isinstance(node["value"], bool):
        return str(node["value"])
    if k == "lit-bool" and isinstance(node.get("value"), bool):
        return "true" if node["value"] else "false"
    # types
    if k == "primitive":
        return node["name"]
    if k == "bytes-unsized":
        return "bytes"
    if k == "bytes" and isinstance(node.get("length"), int):
        return f"bytes[{node['length']}]"
    if k == "named":
        return node["name"]
    if k == "where":
        return f"(where [{node['binding']}: {render(node['base_type'])}] {render(node['predicate'])})"
    raise ValueError(f"cannot render the JSON-AST kind {k!r}")


BUILTIN = re.compile(r"^(int|bool|bytes|bytes\[[0-9]+\])$")


def source(src_dir: Path, mod: str, holed: bool) -> Path:
    """The file `mod` is read from: `src_dir/holed/<mod>.llmll` with
    `holed`; else `src_dir/<mod>.llmll`, or the skeleton when that is
    missing."""
    root, skel = src_dir / f"{mod}.llmll", src_dir / "holed" / f"{mod}.llmll"
    if holed:
        if not skel.exists():
            raise ValueError(f"{mod}: no {skel}")
        return skel
    if root.exists():
        return root
    if skel.exists():
        return skel
    raise ValueError(f"{mod}: neither {root} nor {skel} exists")


def emit(path: Path, mod: str) -> list[dict]:
    """The statements of the source `path` of `mod`, as the compiler parses them."""
    if not path.exists():
        raise ValueError(f"{mod}: no {path}")
    # The compiler merges every (module ...) form of a file into one module
    # and the JSON-AST drops the form, so the count is read from the text.
    mods = [f for f in sexp.parse(path.read_text())
            if isinstance(f, sexp.Lst) and f and f[0] == "module"]
    if len(mods) != 1:
        raise ValueError(f"{path}: expected one (module ...) form")
    with tempfile.TemporaryDirectory(prefix="contracts-") as tmp:
        p = subprocess.run([*llmll_cmd(), "build", str(path), "--emit", "-o", tmp],
                           capture_output=True, text=True, timeout=TIMEOUT_S)
        out = Path(tmp) / f"{mod}.ast.json"
        if p.returncode != 0 or not out.exists():
            raise ValueError(f"{mod}: llmll build --emit failed (exit {p.returncode}):\n{p.stdout}{p.stderr}")
        doc = json.loads(out.read_text())
    stmts = doc.get("statements") if isinstance(doc, dict) else None
    if not isinstance(stmts, list):
        raise ValueError(f"{mod}: the JSON-AST has no statement list")
    return stmts


def clause(fn: str, st: dict, kind: str) -> str | None:
    """The one `pre` or `post` of a def, rendered; None when absent."""
    many = st.get(f"{kind}_clauses")
    if many is not None:
        if len(many) != 1 or kind in st:
            raise ValueError(f"{fn}: {kind} given twice")
        return render(many[0]["expr"])
    return render(st[kind]) if st.get(kind) is not None else None


def signature(st: dict) -> str:
    """The declared signature of a def, `[p1: T1 ... pn: Tn] -> R`, rendered
    from the JSON-AST. A parameter or return without a type renders as `?`,
    which never equals a contract (type_errors reports it too)."""
    def ty(t) -> str:
        return "?" if t is None else render(t)
    params = " ".join(f"{p.get('name')}: {ty(p.get('param_type'))}" for p in st.get("params") or [])
    return f"[{params}] -> {ty(st.get('return_type'))}"


def type_errors(mod: str, fn: str, st: dict, decls: dict, listed: dict) -> list[str]:
    """One line per parameter or return type that is not builtin and not a
    module type written verbatim in the contracts section."""
    errors: list[str] = []

    def named_ok(name: str, seen: set[str]) -> str | None:
        """None when `name` is listed verbatim (and every type it names is
        too), else the reason."""
        if name in seen:
            return None
        seen.add(name)
        if name not in listed:
            return f"{name} is not builtin and not defined in the contracts file"
        if name not in decls:
            return f"{name} is in the contracts file but not declared in {mod}.llmll"
        have = f"(type {name} {render(decls[name])})"
        if have != listed[name]:
            return f"type {name} differs\n  contract: {listed[name]}\n  source:   {have}"
        for sub in _named(decls[name]):
            if not BUILTIN.match(sub):
                why = named_ok(sub, seen)
                if why:
                    return why
        return None

    sigs = [(f"parameter {p.get('name')}", p.get("param_type")) for p in st.get("params") or []]
    sigs.append(("return type", st.get("return_type")))
    for what, ty in sigs:
        if ty is None:
            errors.append(f"{mod}.{fn}: the {what} has no type")
            continue
        text = render(ty)
        if BUILTIN.match(text):
            continue
        if ty.get("kind") == "where":
            errors.append(f"{mod}.{fn}: a {what.split()[0]} has an inline where refinement, "
                          "a pre the contracts file does not show")
            continue
        if ty.get("kind") == "named":
            why = named_ok(ty["name"], set())
            if why is None:
                continue
            tail = ty["name"].rsplit(".", 1)[-1]
            errors.append(f"{mod}.{fn}: a {what.split()[0]} has the refined type {tail}, or may have: {why}")
            continue
        errors.append(f"{mod}.{fn}: the {what} {text} is not builtin and not defined in the contracts file")
    return errors


def _named(ty) -> set[str]:
    """Every type name a type mentions."""
    out: set[str] = set()
    if isinstance(ty, dict):
        if ty.get("kind") == "named":
            out.add(ty["name"])
        for v in ty.values():
            out |= _named(v)
    elif isinstance(ty, list):
        for v in ty:
            out |= _named(v)
    return out


def split_contracts(src_dir: Path, mod: str) -> dict[str, dict]:
    """{split function: {'pre', 'post', 'sig'}} from its def-shell form in
    `src_dir/fills/<mod>.sexp`, as canonical text."""
    out: dict[str, dict] = {}
    for fn, form in holes.spawn_forms(src_dir, mod).items():
        # The parameter list is the one bracket list before `->`; the return
        # type is the form after `->`, with a following `[n]` when sized
        # (`bytes[9]` reads as the atom `bytes` and the list `[9]`).
        items = list(form)
        arrow = next((k for k, x in enumerate(items) if k >= 2 and x == "->"), None)
        params = [x for x in items[2:arrow] if isinstance(x, sexp.Lst) and x.bracket]
        if arrow is None or len(params) != 1:
            raise ValueError(f"fills/{mod}.sexp: {fn}: expected one parameter list")
        i = arrow - 1
        if items[i] is not params[0] or len(form) < i + 3:
            raise ValueError(f"fills/{mod}.sexp: {fn}: no return type")
        ret, rest = sexp.show(form[i + 2]), i + 3
        if isinstance(form[i + 2], str) and len(form) > rest \
                and isinstance(form[rest], sexp.Lst) and form[rest].bracket:
            ret, rest = ret + sexp.show(form[rest]), rest + 1
        entry = {"pre": None, "post": None,
                 "sig": f"{sexp.show(params[0])} -> {ret}"}
        seen = set()
        for part in form[rest:]:
            if isinstance(part, sexp.Lst) and not part.bracket and part and part[0] in ("pre", "post"):
                if part[0] in seen or len(part) != 2:
                    raise ValueError(f"fills/{mod}.sexp: {fn}: {part[0]} given twice or not one clause")
                seen.add(part[0])
                entry[part[0]] = sexp.show(part[1])
        out[fn] = entry
    return out


def check(src_dir: Path, contracts: dict, modules: list[str], holed: bool = False) -> list[str]:
    errors: list[str] = []
    for mod in modules:
        if mod not in contracts:
            errors.append(f"{mod}: no section in the contracts file")
            continue
        want, listed = dict(contracts[mod]["fns"]), contracts[mod]["types"]
        path = source(src_dir, mod, holed)
        if path == src_dir / f"{mod}.llmll":
            split = split_contracts(src_dir, mod)
            for fn in sorted(set(split) & set(want)):
                errors.append(f"{mod}.{fn}: a split function in fills/{mod}.sexp has a name of the contracts file")
            want.update({fn: c for fn, c in split.items() if fn not in want})
        else:
            split = {}
        have: dict[str, dict] = {}
        decls: dict[str, dict] = {}
        for st in emit(path, mod):
            k = st.get("kind") if isinstance(st, dict) else None
            if k in FN_KINDS:
                if st["name"] in have:
                    raise ValueError(f"{mod}.llmll: {st['name']} defined twice")
                have[st["name"]] = st
            elif k == "type-decl":
                if st["name"] in decls:
                    raise ValueError(f"{mod}.llmll: type {st['name']} defined twice")
                decls[st["name"]] = st["body"]
            elif k not in OTHER_KINDS:
                raise ValueError(f"{mod}.llmll: a statement of kind {k!r}, which this check does not read")
        for fn in sorted(set(want) - set(have)):
            where = f"fills/{mod}.sexp" if fn in split else "the contracts file"
            errors.append(f"{mod}.{fn}: in {where}, not in {path.name}")
        for fn in sorted(set(have) - set(want)):
            errors.append(f"{mod}.{fn}: in {mod}.llmll, not in the contracts file")
        for fn in sorted(have):
            errors.extend(type_errors(mod, fn, have[fn], decls, listed))
        for fn in sorted(set(want) & set(have)):
            w, h = want[fn].get("sig"), signature(have[fn])
            if w != h:
                errors.append(f"{mod}.{fn}: sig differs\n  contract: {w or 'none'}\n  source:   {h}")
            for kind in ("pre", "post"):
                w, h = want[fn][kind], clause(f"{mod}.{fn}", have[fn], kind)
                if w != h:
                    errors.append(f"{mod}.{fn}: {kind} differs\n  contract: {w or 'none'}\n  source:   {h or 'none'}")
    return errors


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE, help="the directory holding the .llmll sources")
    ap.add_argument("--contracts", type=Path, default=None, help="default: DIR/CONTRACTS.md")
    ap.add_argument("--holed", action="store_true",
                    help="read every module from DIR/holed/<module>.llmll (the hole-workflow skeleton)")
    ap.add_argument("modules", nargs="*")
    a = ap.parse_args(argv)
    cpath = a.contracts or a.dir / "CONTRACTS.md"
    try:
        contracts = read_contracts(cpath)
        modules = a.modules or list(contracts)
        errors = check(a.dir, contracts, modules, a.holed)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(f"contracts: {e}", file=sys.stderr)
        return 2
    for e in errors:
        print(e)
    if errors:
        print(f"contracts: {len(errors)} mismatch(es)")
        return 1
    n = sum(len(contracts[m]["fns"]) for m in modules)
    if not a.holed:  # the split functions, matched against fills/<m>.sexp
        n += sum(len(holes.splits(a.dir, m)) for m in modules if (a.dir / f"{m}.llmll").exists())
    print(f"contracts: {n} functions in {len(modules)} modules match")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
