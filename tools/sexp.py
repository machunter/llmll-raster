"""A small S-expression reader for LLMLL sources, shared by the image tools.

It reads `;` comments, string literals, `(...)` and `[...]` lists. It does not
type-check anything; it only recovers each module's `def` forms, their `pre`
and `post` clauses and the module's imports.
"""

from __future__ import annotations

import re
from pathlib import Path

_TOKEN = re.compile(r'\s+|;[^\n]*|"(?:\\.|[^"\\])*"|[()\[\]]|[^\s()\[\];"]+')


class Lst(list):
    """A list form; `bracket` is True for `[...]`."""

    def __init__(self, items, bracket=False):
        super().__init__(items)
        self.bracket = bracket


def parse(text: str) -> list:
    """Every top-level form of `text`."""
    stack: list[tuple[list, str]] = [([], "")]
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise ValueError(f"cannot read at offset {pos}")
        tok = m.group(0)
        pos = m.end()
        if tok.isspace() or tok.startswith(";"):
            continue
        if tok in "([":
            stack.append(([], tok))
        elif tok in ")]":
            items, open_ = stack.pop()
            if not stack or (open_, tok) not in (("(", ")"), ("[", "]")):
                raise ValueError(f"unbalanced {tok!r} at offset {pos}")
            stack[-1][0].append(Lst(items, bracket=(open_ == "[")))
        else:
            stack[-1][0].append(tok)
    if len(stack) != 1:
        raise ValueError("unbalanced: missing close")
    return stack[0][0]


def show(form) -> str:
    """One canonical line: single spaces, none inside the delimiters. A let
    binding is printed `(name expr)` whether the source wrote it with
    parentheses or brackets (`(let [[b x]] ...)` and `(let [(b x)] ...)`
    are one form, and the JSON-AST keeps no trace of which was written), so
    a source body prints as tools/mutants.py prints its JSON-AST."""
    if isinstance(form, Lst):
        o, c = ("[", "]") if form.bracket else ("(", ")")
        items = list(form)
        if not form.bracket and len(items) >= 2 and items[0] == "let" \
                and isinstance(items[1], Lst) and items[1].bracket:
            items[1] = Lst([Lst(b) if isinstance(b, Lst) else b for b in items[1]], bracket=True)
        return o + " ".join(show(x) for x in items) + c
    return form


def normalise(clause: str) -> str:
    """The canonical text of one clause given as source text."""
    forms = parse(clause)
    if len(forms) != 1:
        raise ValueError(f"not one form: {clause!r}")
    return show(forms[0])


def _has_where(form) -> bool:
    if isinstance(form, Lst):
        return any(x == "where" or _has_where(x) for x in form)
    return False


def tokens(form) -> set[str]:
    """Every atom of `form`, at any depth, with a qualified `m.T` also giving `T`."""
    if isinstance(form, Lst):
        out: set[str] = set()
        for x in form:
            out |= tokens(x)
        return out
    return {form, form.rsplit(".", 1)[-1]}


def module(path: Path) -> dict:
    """{'name', 'imports', 'defs', 'refined', 'types'} of one source.

    `defs` is {fn: {'kind', 'pre', 'post', 'params'}}. `pre` and `post` are
    canonical clause text, or None when absent; `params` is the canonical text
    of the parameter list. `refined` is the set of type names the source
    declares with a `where` refinement directly; `types` maps every declared
    type name to the atoms of its right-hand side (see `tokens`), so a caller
    can resolve an alias of an alias.

    The compiler treats a top-level form after the `(module ...)` form as a
    member of the module, and conjoins every `pre` (or `post`) clause of a
    def. So every top-level form is read, and a clause given twice or a def
    defined twice is a read error rather than a silently dropped clause.
    """
    forms = parse(path.read_text())
    mods = [f for f in forms if isinstance(f, Lst) and f and f[0] == "module"]
    if len(mods) != 1:
        raise ValueError(f"{path}: expected one (module ...) form")
    m = mods[0]
    out = {"name": m[1], "imports": [], "defs": {}, "refined": set(), "types": {}}
    rest = [f for f in forms if f is not m]
    for f in list(m[2:]) + rest:
        if not isinstance(f, Lst) or not f:
            continue
        if f[0] == "import":
            out["imports"].extend(x for x in f[1:] if isinstance(x, str))
        elif f[0] == "type" and len(f) > 1 and isinstance(f[1], str):
            rhs = Lst(f[2:])
            if _has_where(rhs):
                out["refined"].add(f[1])
            out["types"][f[1]] = tokens(rhs)
        elif f[0] in ("def", "def-shell"):
            if len(f) < 2 or not isinstance(f[1], str):
                raise ValueError(f"{path}: a {f[0]} without a name")
            if f[1] in out["defs"]:
                raise ValueError(f"{path}: {f[1]} defined twice")
            params = next((x for x in f[2:] if isinstance(x, Lst) and x.bracket), Lst([], bracket=True))
            entry = {"kind": f[0], "pre": None, "post": None, "params": show(params)}
            for part in f[2:]:
                if isinstance(part, Lst) and part and part[0] in ("pre", "post") and not part.bracket:
                    if len(part) != 2:
                        raise ValueError(f"{path}: {f[1]}: {part[0]} takes one clause")
                    if entry[part[0]] is not None:
                        raise ValueError(f"{path}: {f[1]}: {part[0]} given twice")
                    entry[part[0]] = show(part[1])
            out["defs"][f[1]] = entry
    return out
