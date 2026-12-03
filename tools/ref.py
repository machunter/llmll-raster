"""The Python reference for the image library's end-to-end checks.

    python3 -I tools/ref.py samples DIR          write the two sample files
    python3 -I tools/ref.py edge DIR             write the hostile-header files
    python3 -I tools/ref.py run OP IN OUT [ARG ...]
    python3 -I tools/ref.py check EXE SAMPLES WORK
    python3 -I tools/ref.py edgecheck EXE WORK

It is written apart from the LLMLL sources, from the PNM format and the
semantics in CONTRACTS.md: binary P5 (gray) and P6 (RGB), maxval 255, the
header numbers at most 9 digits, no comments, the payload exactly w*h*c bytes
and w*h*c at most 2^28.

`run` decodes IN, applies OP and writes OUT, or prints the error and exits 1
without writing OUT, as the built `main` does. `check` runs EXE (the built
`main`) and `run` on every sample with every op, and fails unless the two
output files are byte-identical, or both commands fail and neither writes OUT.
`edgecheck` writes the hostile-header files (edge cases 1, 8 and 9: width 0,
maxval 65535, a ten-digit width, w*h*c above the cap, w*h*c above the file
size) and fails unless EXE refuses each one: a non-zero exit, the message for
its sentinel on stderr, and no output file.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

CAP = 268435456
WS = b" \t\n\r"

# The sentinels of pnm.llmll, and the messages of main.llmll.
MESSAGES = {
    -1: "not a binary PNM file (P5 or P6)",
    -2: "malformed PNM header",
    -3: "a header number has more than 9 digits",
    -4: "comments in the PNM header are not supported",
    -5: "the width or the height is 0",
    -6: "maxval must be 255 (8-bit samples)",
    -7: "width*height*channels is above the cap of 268435456 samples",
    -8: "the payload size differs from width*height*channels",
}


def decode(buf: bytes):
    """(w, h, c, samples), or a negative error code (pnm.llmll's sentinels)."""
    if len(buf) < 2 or buf[0:1] != b"P" or buf[1:2] not in (b"5", b"6"):
        return -1
    c = 1 if buf[1:2] == b"5" else 3
    pos = 2
    nums = []
    for _ in range(3):
        s = pos
        while s < len(buf) and buf[s] in WS:
            s += 1
        if s == pos or s >= len(buf):
            return -2
        if buf[s] == ord("#"):
            return -4
        e = s
        while e < len(buf) and 48 <= buf[e] <= 57 and e - s < 10:
            e += 1
        if e == s:
            return -2
        if e - s == 10:
            return -3
        nums.append(int(buf[s:e]))
        pos = e
    if pos >= len(buf) or buf[pos] not in WS:
        return -2
    w, h, maxval = nums
    if w < 1 or h < 1:
        return -5
    if maxval != 255:
        return -6
    n = w * h * c
    if n > CAP:
        return -7
    if len(buf) - (pos + 1) != n:
        return -8
    return w, h, c, buf[pos + 1:]


def encode(px: bytes, w: int, h: int, c: int) -> bytes:
    return b"P%d\n%d %d\n255\n" % (5 if c == 1 else 6, w, h) + px


def _at(px: bytes, w: int, c: int, y: int, x: int, k: int) -> int:
    return px[(y * w + x) * c + k]


def _image(w: int, h: int, c: int, f) -> bytes:
    return bytes(f(y, x, k) for y in range(h) for x in range(w) for k in range(c))


def apply(op: str, args: list[str], w: int, h: int, c: int, px: bytes):
    """(out samples, w, h, c), or an error message."""
    nums = [int(a) for a in args]
    if op == "invert":
        return bytes(255 - v for v in px), w, h, c
    if op == "threshold":
        (t,) = nums
        if t > 255:
            return "threshold: T must be in 0..255"
        return bytes(255 if v >= t else 0 for v in px), w, h, c
    if op == "grayscale":
        if c != 3:
            return "grayscale: the input must be an RGB (P6) image"
        return bytes((px[3 * i] + px[3 * i + 1] + px[3 * i + 2]) // 3 for i in range(w * h)), w, h, 1
    if op == "hflip":
        return _image(w, h, c, lambda y, x, k: _at(px, w, c, y, w - 1 - x, k)), w, h, c
    if op == "vflip":
        return _image(w, h, c, lambda y, x, k: _at(px, w, c, h - 1 - y, x, k)), w, h, c
    if op == "crop":
        x0, y0, cw, ch = nums
        if not (cw >= 1 and ch >= 1 and x0 + cw <= w and y0 + ch <= h):
            return f"crop: the window {cw}x{ch}+{x0}+{y0} must be non-empty and lie inside the {w}x{h} image"
        return _image(cw, ch, c, lambda y, x, k: _at(px, w, c, y0 + y, x0 + x, k)), cw, ch, c
    if op == "resize":
        dw, dh = nums
        if not (dw >= 1 and dh >= 1 and dw * dh * c <= CAP):
            return "resize: DW and DH must be at least 1, and DW*DH*channels at most 268435456"
        return _image(dw, dh, c, lambda y, x, k: _at(px, w, c, y * h // dh, x * w // dw, k)), dw, dh, c
    raise ValueError(f"unknown op {op}")


def run(op: str, src: Path, dst: Path, args: list[str], quiet: bool = False) -> int:
    img = decode(src.read_bytes())
    if isinstance(img, int):
        if not quiet:
            print(f"{src}: {MESSAGES[img]}", file=sys.stderr)
        return 1
    out = apply(op, args, *img)
    if isinstance(out, str):
        if not quiet:
            print(out, file=sys.stderr)
        return 1
    px, w, h, c = out
    dst.write_bytes(encode(px, w, h, c))
    return 0


def _samples(w: int, h: int, c: int, seed: int) -> bytes:
    """Deterministic samples that cover 0 and 255 and vary along both axes."""
    x = seed
    out = bytearray()
    for i in range(w * h * c):
        x = (x * 1103515245 + 12345) % 2 ** 31
        out.append(0 if i % 17 == 0 else 255 if i % 19 == 0 else (x >> 16) % 256)
    return bytes(out)


SAMPLES = {"gray-13x7.pgm": (13, 7, 1, 7), "rgb-11x5.ppm": (11, 5, 3, 11)}

# Each op with its arguments, for both samples (crop and resize fit both).
OPS = [
    ("invert", []), ("threshold", ["128"]), ("threshold", ["0"]), ("grayscale", []),
    ("hflip", []), ("vflip", []), ("crop", ["2", "1", "7", "3"]), ("crop", ["0", "0", "11", "5"]),
    ("resize", ["5", "3"]), ("resize", ["23", "9"]), ("resize", ["1", "1"]),
]

# The hostile headers (edge cases 1, 8 and 9), and the code each must give.
EDGE = {
    "width-0.pgm": (b"P5\n0 4\n255\n", -5),
    "maxval-65535.pgm": (b"P5\n2 2\n65535\n" + bytes(8), -6),
    "ten-digit-width.pgm": (b"P5\n1000000000 1\n255\n" + bytes(4), -3),
    "above-cap.ppm": (b"P6\n16384 16384\n255\n" + bytes(4), -7),
    "above-file-size.pgm": (b"P5\n4000 3000\n255\n" + bytes(16), -8),
    # Each guard's other path or conjunct (soundness adversary, step 5).
    "p5-above-cap.pgm": (b"P5\n16384 16385\n255\n" + bytes(4), -7),
    "p6-above-file-size.ppm": (b"P6\n2 2\n255\n" + bytes(5), -8),
    "p6-payload-too-long.ppm": (b"P6\n1 1\n255\n" + bytes(7), -8),
    "height-0.pgm": (b"P5\n4 0\n255\n", -5),
    "no-ws-after-maxval.pgm": (b"P5\n1 1\n255AB", -2),
}

# Out-of-range op arguments on rgb-11x5.ppm: the shell's own message, not a
# run-time contract stop (soundness adversary, step 5).
BAD_ARGS = {
    "threshold-256": (["threshold", "256"], "threshold: T must be in 0..255"),
    "crop-outside": (["crop", "5", "0", "9", "3"],
                     "crop: the window 9x3+5+0 must be non-empty and lie inside the 11x5 image"),
    "resize-above-cap": (["resize", "16384", "16385"],
                         "resize: DW and DH must be at least 1, and DW*DH*channels at most 268435456"),
}


def write_samples(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for name, (w, h, c, seed) in SAMPLES.items():
        (d / name).write_bytes(encode(_samples(w, h, c, seed), w, h, c))


def write_edge(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for name, (data, code) in EDGE.items():
        assert decode(data) == code, (name, decode(data))
        (d / name).write_bytes(data)


def check(exe: str, samples: Path, work: Path) -> int:
    work.mkdir(parents=True, exist_ok=True)
    bad = 0
    n = 0
    for s in sorted(samples.iterdir()):
        for op, args in OPS:
            tag = "-".join([s.stem, op, *args])
            mine, ref = work / f"{tag}.main", work / f"{tag}.ref"
            for f in (mine, ref):
                f.unlink(missing_ok=True)
            p = subprocess.run([exe, op, str(s), str(mine), *args], capture_output=True, text=True)
            r = run(op, s, ref, args, quiet=True)
            n += 1
            if r == 0 and p.returncode == 0 and mine.read_bytes() == ref.read_bytes():
                print(f"same: {tag}")
            elif r != 0 and p.returncode != 0 and not mine.exists() and not ref.exists():
                print(f"same: {tag} (both refuse: {p.stderr.strip()})")
            else:
                bad += 1
                print(f"DIFFERENT: {tag}: main exit {p.returncode} {p.stderr.strip()!r}, ref exit {r}")
    print(f"crosscheck: {n - bad} of {n} the same")
    return 1 if bad or n == 0 else 0


def edgecheck(exe: str, work: Path) -> int:
    write_edge(work / "in")
    bad = 0
    for name, (_, code) in sorted(EDGE.items()):
        out = work / f"{name}.out"
        out.unlink(missing_ok=True)
        p = subprocess.run([exe, "invert", str(work / "in" / name), str(out)], capture_output=True, text=True)
        ok = p.returncode != 0 and MESSAGES[code] in p.stderr and not out.exists()
        bad += not ok
        print(f"{'refused' if ok else 'NOT REFUSED'}: {name}: exit {p.returncode}, "
              f"output {'written' if out.exists() else 'absent'}, {p.stderr.strip()!r}")
    print(f"edgecheck: {len(EDGE) - bad} of {len(EDGE)} refused")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["samples"] and len(argv) == 2:
        write_samples(Path(argv[1]))
        return 0
    if argv[:1] == ["edge"] and len(argv) == 2:
        write_edge(Path(argv[1]))
        return 0
    if argv[:1] == ["run"] and len(argv) >= 4:
        return run(argv[1], Path(argv[2]), Path(argv[3]), argv[4:])
    if argv[:1] == ["edgecheck"] and len(argv) == 3:
        return edgecheck(argv[1], Path(argv[2]))
    if argv[:1] == ["check"] and len(argv) == 4:
        return check(argv[1], Path(argv[2]), Path(argv[3]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
