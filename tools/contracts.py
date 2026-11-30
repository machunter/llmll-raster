"""Check that each library function's `pre` and `post` match CONTRACTS.md.

    python3 -I tools/contracts.py [--dir DIR] [--contracts FILE] [MODULE ...]

Every module with a `## <module>` section in the contracts file is checked,
or only the MODULEs named. For each module, the `def`s of `DIR/<module>.llmll`
and the `###` entries of its section must be the same set, and each `pre` and
`post` must be equal after whitespace normalisation (`none` = no clause).
A parameter whose type holds an inline `where`, or names a `where`-refined
type (declared in the module or in any module it imports from DIR,
transitively, and through any chain of aliases), is a mismatch too: the
refinement is a pre the contracts file does not show. A clause given twice, or a def defined twice,
is a read error (the compiler conjoins every clause).

Exit 0 when everything matches. Exit 1 with one line per mismatch, naming
`<module>.<function>` and the clause. Exit 2 on a usage or read error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sexp  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
_CLAUSE = re.compile(r"^- (pre|post): (?:`(.*)`|(none))\s*$")


def read_contracts(path: Path) -> dict[str, dict[str, dict[str, str | None]]]:
    """{module: {function: {'pre': text|None, 'post': text|None}}}."""
    out: dict[str, dict[str, dict]] = {}
    mod = fn = None
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("## "):
            mod, fn = line[3:].strip(), None
            out.setdefault(mod, {})
        elif line.startswith("### "):
            if mod is None:
                raise ValueError(f"{path}:{n}: function entry outside a module section")
            fn = line[4:].strip()
            if fn in out[mod]:
                raise ValueError(f"{path}:{n}: {mod}.{fn} listed twice")
            out[mod][fn] = {}
        elif line.startswith("- pre:") or line.startswith("- post:"):
            m = _CLAUSE.match(line)
            if fn is None or m is None:
                raise ValueError(f"{path}:{n}: cannot read clause line")
            kind = m.group(1)
            if kind in out[mod][fn]:
                raise ValueError(f"{path}:{n}: {mod}.{fn}: {kind} given twice")
            out[mod][fn][kind] = None if m.group(3) else sexp.normalise(m.group(2))
    for mod, fns in out.items():
        for fn, cl in fns.items():
            for kind in ("pre", "post"):
                if kind not in cl:
                    raise ValueError(f"{path}: {mod}.{fn}: no {kind} line")
    return out


def refined_types(src_dir: Path, src: dict) -> set[str]:
    """The type names that carry a `where` refinement, seen from `src`.

    Types are collected from `src` and from every module it imports from
    `src_dir`, transitively. A type is refined when its right-hand side holds
    a `where`, or names (at any depth, qualified or not) a refined type, so an
    alias of an alias is resolved. Names are compared unqualified, which can
    only over-report (fail closed) when two modules share a type name.
    """
    types: dict[str, set[str]] = {}
    refined: set[str] = set()
    seen: set[str] = set()
    todo = [src]
    while todo:
        m = todo.pop()
        refined |= m["refined"]
        for name, toks in m["types"].items():
            types.setdefault(name, set()).update(toks)
        for imp in m["imports"]:
            if imp in seen:
                continue
            seen.add(imp)
            # Builtin capability modules declare no user types.
            if imp.split(".")[0] in ("wasi", "haskell"):
                continue
            # Fail closed on any import not read here: the compiler also finds
            # imports in subdirectories, in .ast.json files and in the hub
            # cache, and a `where` type there would restrict a parameter that
            # this check never sees (adversary step 2 attempt 3, F1).
            nested = src_dir.joinpath(*imp.split(".")).with_suffix(".llmll")
            flat = src_dir / f"{imp}.llmll"
            path = nested if nested.exists() else flat
            if imp.startswith("hub.") or not path.exists():
                raise ValueError(f"{src['name']}: import {imp} is not a .llmll under {src_dir}; "
                                 "a refined type there would be unseen")
            todo.append(sexp.module(path))
    changed = True
    while changed:
        changed = False
        for name, toks in types.items():
            if name not in refined and ("where" in toks or toks & refined):
                refined.add(name)
                changed = True
    return refined


def check(src_dir: Path, contracts: dict, modules: list[str]) -> list[str]:
    errors: list[str] = []
    for mod in modules:
        if mod not in contracts:
            errors.append(f"{mod}: no section in the contracts file")
            continue
        src = sexp.module(src_dir / f"{mod}.llmll")
        want, have = contracts[mod], src["defs"]
        for fn in sorted(set(want) - set(have)):
            errors.append(f"{mod}.{fn}: in the contracts file, not in {mod}.llmll")
        for fn in sorted(set(have) - set(want)):
            errors.append(f"{mod}.{fn}: in {mod}.llmll, not in the contracts file")
        refined = refined_types(src_dir, src)
        for fn in sorted(have):
            pform = sexp.parse(have[fn]["params"])
            if "where" in sexp.tokens(sexp.Lst(pform)):
                errors.append(f"{mod}.{fn}: a parameter has an inline where refinement, a pre the contracts file does not show")
            ptoks = re.split(r"[\s\[\]()]+", have[fn]["params"])
            for ty in sorted({tok.rsplit(".", 1)[-1] for tok in ptoks} & refined):
                errors.append(f"{mod}.{fn}: a parameter has the refined type {ty}, a pre the contracts file does not show")
        for fn in sorted(set(want) & set(have)):
            for kind in ("pre", "post"):
                w, h = want[fn][kind], have[fn][kind]
                if w != h:
                    errors.append(f"{mod}.{fn}: {kind} differs\n  contract: {w or 'none'}\n  source:   {h or 'none'}")
    return errors


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE, help="the directory holding the .llmll sources")
    ap.add_argument("--contracts", type=Path, default=None, help="default: DIR/CONTRACTS.md")
    ap.add_argument("modules", nargs="*")
    a = ap.parse_args(argv)
    cpath = a.contracts or a.dir / "CONTRACTS.md"
    try:
        contracts = read_contracts(cpath)
        modules = a.modules or list(contracts)
        errors = check(a.dir, contracts, modules)
    except (OSError, ValueError) as e:
        print(f"contracts: {e}", file=sys.stderr)
        return 2
    for e in errors:
        print(e)
    if errors:
        print(f"contracts: {len(errors)} mismatch(es)")
        return 1
    n = sum(len(contracts[m]) for m in modules)
    print(f"contracts: {n} functions in {len(modules)} modules match")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
