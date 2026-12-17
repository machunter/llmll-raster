"""PNG-FILTER-1: the Python reference for PNG row filters, and an evaluator
that checks the contracts of CONTRACTS.md against it.

    python3 -I tools/pngref.py contracts     every exact post of pngf,
                                             at-pngf, at-avgk, at-avg and
                                             at-paeth holds on the reference
                                             value and fails on wrong ones

The reference follows the PNG specification, section 9, at 8 bits per sample
with `bpp = c`: filter types 0 None, 1 Sub, 2 Up, 3 Average, 4 Paeth, where
`a` is the byte `c` to the left, `b` the byte above, `c` the byte above left,
each 0 off the image's edge. A raster is `h` rows of `s` bytes, `s` the bytes
of one row (`w c`), as the PNG modules (pngf, at-pngf, at-avgk, at-avg,
pngunf, at-paeth, at-paethr, pngfilt) take it. It holds no llmll code: it is the oracle
the contracts are written against, the oracle of `pngunf` and `pngfilt`, and
`tools/pngff.py refcheck` checks its `unfilter` against ffmpeg's PNG files.
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sexp  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
GENERATORS = ["none-at", "sub-at", "up-at", "avg-at", "paeth-at"]


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _pred(ft: int, a: int, b: int, c: int) -> int:
    return [0, a, b, (a + b) // 2, paeth(a, b, c)][ft]


def filter_raster(buf: bytes, s: int, h: int, c: int, ft: int) -> bytes:
    """`h` rows of a type byte `ft`, then the row of `s` bytes filtered with `ft`."""
    out = bytearray()
    for y in range(h):
        out.append(ft)
        for k in range(s):
            a = buf[y * s + k - c] if k >= c else 0
            b = buf[(y - 1) * s + k] if y >= 1 else 0
            cc = buf[(y - 1) * s + k - c] if y >= 1 and k >= c else 0
            out.append((buf[y * s + k] - _pred(ft, a, b, cc)) % 256)
    return bytes(out)


def unfilter(f: bytes, s: int, h: int, c: int) -> bytes:
    """The raster (`h` rows of `s` bytes) of the filtered stream `f`; no bytes
    when a type byte is above 4."""
    raw = bytearray()
    for y in range(h):
        ft = f[y * (s + 1)]
        if ft > 4:
            return b""
        for k in range(s):
            a = raw[y * s + k - c] if k >= c else 0
            b = raw[(y - 1) * s + k] if y >= 1 else 0
            cc = raw[(y - 1) * s + k - c] if y >= 1 and k >= c else 0
            raw.append((f[y * (s + 1) + 1 + k] + _pred(ft, a, b, cc)) % 256)
    return bytes(raw)


# The evaluator: the integer and byte fragment the PNG-FILTER-1 contracts use.
# `/` and `mod` must see a nonnegative dividend and a positive divisor, and a
# `bytes-get` must be in bounds; `=>` evaluates its consequent only when its
# guard holds, so a guarded read is checked only where the guard allows it.

def ev(e, env: dict):
    if isinstance(e, str):
        if re.fullmatch(r"-?\d+", e):
            return int(e)
        if e not in env:
            raise ValueError(f"unknown name {e}")
        return env[e]
    op, *a = e
    v = lambda x: ev(x, env)  # noqa: E731
    if op == "and":
        return all(v(x) for x in a)
    if op == "or":
        return any(v(x) for x in a)
    if op == "not":
        return not v(a[0])
    if op == "=>":
        return (not v(a[0])) or v(a[1])
    if op == "=":
        return v(a[0]) == v(a[1])
    if op in ("<", "<=", ">", ">="):
        x, y = v(a[0]), v(a[1])
        return {"<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]
    if op in ("+", "-", "*", "max"):
        x, y = v(a[0]), v(a[1])
        return {"+": x + y, "-": x - y, "*": x * y, "max": max(x, y)}[op]
    if op in ("/", "mod"):
        x, y = v(a[0]), v(a[1])
        if x < 0 or y <= 0:
            raise ValueError(f"{op} of {x} by {y}: a negative dividend or a nonpositive divisor")
        return x // y if op == "/" else x % y
    if op == "bytes-get":
        b, i = v(a[0]), v(a[1])
        if not 0 <= i < len(b):
            raise ValueError(f"bytes-get {i} out of bounds of {len(b)}")
        return b[i]
    if op == "bytes-length":
        return len(v(a[0]))
    raise ValueError(f"the evaluator does not know {op!r}")


def clauses(contracts: Path = HERE / "CONTRACTS.md") -> dict[str, tuple]:
    """{function: (pre, post)} of the PNG-FILTER-1 sections, parsed."""
    text = contracts.read_text()
    out = {}
    for m in re.finditer(r"### (\S+)\n- pre: `([^`]*)`\n- post: `([^`]*)`", text[text.index("\n## pngf\n"):]):
        out[m.group(1)] = (sexp.parse(m.group(2))[0], sexp.parse(m.group(3))[0])
    return out


def exact(cl: dict, fn: str, env: dict, ref: int) -> str | None:
    """None when the pre holds and the post holds on `ref` and on no wrong value
    tried; a clause the evaluator cannot evaluate (an unknown name, an
    out-of-bounds read, a negative dividend) is an error, not a crash."""
    pre, post = cl[fn]
    try:
        if not ev(pre, env):
            return f"{fn}: the pre fails on {_show(env)}"
        for r in sorted({ref, ref - 1, ref + 1, 0, 255, (ref + 128) % 256, -1, 256}):
            if ev(post, {**env, "result": r}) != (r == ref):
                return f"{fn}: the post {'fails on the reference' if r == ref else 'holds on the wrong value'} {r} at {_show(env)}"
    except ValueError as e:
        return f"{fn}: the clause is undefined at {_show(env)}: {e}"
    return None


def _show(env: dict) -> str:
    return " ".join(f"{k}={list(x) if isinstance(x, bytes) else x}" for k, x in env.items())


def check_contracts(contracts: Path = HERE / "CONTRACTS.md", seed: int = 7) -> list[str]:
    cl, errors = clauses(contracts), []
    vals = sorted(set(range(0, 256, 15)) | {1, 2, 127, 128, 254, 255})
    for a in vals:
        for b in vals:
            errors += [exact(cl, "avg-v", {"a": a, "b": b}, (a + b) // 2),
                       exact(cl, "filt-v", {"x": a, "p": b}, (a - b) % 256),
                       exact(cl, "recon-v", {"f": a, "p": b}, (a + b) % 256)]
            errors += [exact(cl, "paeth-v", {"a": a, "b": b, "c": c}, paeth(a, b, c)) for c in vals]
    for buf, s, h, c in rasters(seed):
        for ft, g in enumerate(GENERATORS):
            out = filter_raster(buf, s, h, c, ft)
            if unfilter(out, s, h, c) != buf:
                errors.append(f"reference: unfilter of filter type {ft} is not the identity")
            errors += [exact(cl, g, {"buf": buf, "s": s, "h": h, "c": c, "i": i}, out[i])
                       for i in range(len(out))]
        errors += [exact(cl, "avg-k", {"buf": buf, "s": s, "c": c, "k": k},
                         (buf[k] - (buf[k - c] + buf[k - s]) // 2) % 256)
                   for k in range(max(s, c), len(buf))]
    return [e for e in errors if e]


SHAPES = sorted({(w * c, c) for w in (1, 2, 3, 5) for c in (1, 3)} | {(2, 3), (4, 3), (5, 3)})


def rasters(seed: int = 7) -> list[tuple[bytes, int, int, int]]:
    """The test rasters `(buf, s, h, c)`: every (s, c) of SHAPES (`s = w c`, and
    three rows shorter than or not a multiple of `c`) at `h` 1, 2 and 3, the
    bytes drawn with the edge values 0, 1, 254 and 255 favoured."""
    rnd, out = random.Random(seed), []
    for s, c in SHAPES:
        for h in (1, 2, 3):
            out.append((bytes(rnd.choice([0, 1, 254, 255, rnd.randrange(256)]) for _ in range(s * h)), s, h, c))
    return out


def main(argv: list[str]) -> int:
    if argv != ["contracts"]:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    errors = check_contracts()
    for e in errors[:20]:
        print(f"pngref: {e}")
    if errors:
        return 1
    print("pngref: every PNG-FILTER-1 post holds on the reference and fails on wrong values")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
