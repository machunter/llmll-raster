"""PNG-FILTER-1: ffmpeg as the outside oracle of the PNG row filters.

    python3 -I tools/pngff.py refcheck OUT   make the 18 PNG files of CASES
                                             in OUT with ffmpeg, and check
                                             that tools/pngref.py's unfilter
                                             of each file's IDAT data equals
                                             ffmpeg's raw decode

For each case ffmpeg encodes one `testsrc` frame as a PNG with the given
`-pred` mode and decodes it to raw bytes. `idat` walks the PNG chunks, joins
the IDAT data and inflates it with `zlib`; the CRC of a chunk is not checked
(CRC-32 is out of scope). This file implements no filter logic: the
reconstruction is `pngref.unfilter` here (and `pngunf.unfilter` once it is
filled). Exit 0 when every case is the same, 1 when one differs, 2 without
ffmpeg or on a usage error.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngref  # noqa: E402

CASES = [(13, 7, f, p) for f in ("gray", "rgb24") for p in ("none", "sub", "up", "avg", "paeth", "mixed")] + \
        [(w, h, f, "mixed") for (w, h) in ((1, 1), (1, 7), (13, 1)) for f in ("gray", "rgb24")]
# Each prediction mode's own row type. ffmpeg may write another type on some
# rows (the first row, and every row of `mixed`), so this is not a table of
# the exact row-type sets: those depend on the ffmpeg version.
OWN = {"none": 0, "sub": 1, "up": 2, "avg": 3, "paeth": 4}
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def case_id(w: int, h: int, fmt: str, pred: str) -> str:
    return f"{w}x{h}-{fmt}-{pred}"


def idat(png: bytes) -> tuple[int, int, int, bytes]:
    """(w, h, c, the inflated IDAT data) of an 8-bit gray or RGB PNG without
    interlace; ValueError naming the field otherwise."""
    if png[:8] != SIGNATURE:
        raise ValueError("signature: not a PNG file")
    pos, ihdr, data = 8, None, bytearray()
    while pos + 8 <= len(png):
        n = int.from_bytes(png[pos:pos + 4], "big")
        kind, body = png[pos + 4:pos + 8], png[pos + 8:pos + 8 + n]
        if len(body) != n:
            raise ValueError(f"chunk {kind!r}: truncated")
        pos += 12 + n
        if kind == b"IHDR":
            ihdr = body
        elif kind == b"IDAT":
            data += body
        elif kind == b"IEND":
            break
    if ihdr is None or len(ihdr) != 13:
        raise ValueError("IHDR: missing or not 13 bytes")
    w, h = int.from_bytes(ihdr[0:4], "big"), int.from_bytes(ihdr[4:8], "big")
    depth, colour, comp, filt, inter = ihdr[8], ihdr[9], ihdr[10], ihdr[11], ihdr[12]
    if depth != 8:
        raise ValueError(f"bit depth {depth}: only 8 is read")
    if colour not in (0, 2):
        raise ValueError(f"colour type {colour}: only 0 (gray) and 2 (RGB) are read")
    if comp != 0:
        raise ValueError(f"compression method {comp}: only 0 is read")
    if filt != 0:
        raise ValueError(f"filter method {filt}: only 0 is read")
    if inter != 0:
        raise ValueError(f"interlace method {inter}: only 0 (no interlace) is read")
    c = 1 if colour == 0 else 3
    filtered = zlib.decompress(bytes(data))
    if len(filtered) != h * (w * c + 1):
        raise ValueError(f"IDAT: {len(filtered)} bytes inflated, not h (w c + 1) = {h * (w * c + 1)}")
    return w, h, c, filtered


def make(out: Path) -> list[dict]:
    """The 18 cases, each made by ffmpeg in OUT: {id, w, h, c, s, pred, filtered,
    raw, types}, `types` the set of row type bytes of the filtered stream."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for w, h, fmt, pred in CASES:
        cid = case_id(w, h, fmt, pred)
        png, raw = out / f"{cid}.png", out / f"{cid}.raw"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={w}x{h}:rate=1",
                        "-frames:v", "1", "-pix_fmt", fmt, "-pred", pred, str(png)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-f", "rawvideo", "-pix_fmt", fmt,
                        str(raw)], check=True)
        pw, ph, c, filtered = idat(png.read_bytes())
        if (pw, ph) != (w, h):
            raise ValueError(f"{cid}: IHDR gives {pw}x{ph}")
        s = w * c
        rows.append({"id": cid, "w": w, "h": h, "c": c, "s": s, "pred": pred, "filtered": filtered,
                     "raw": raw.read_bytes(), "types": {filtered[y * (s + 1)] for y in range(h)}})
    return rows


def refcheck(out: Path) -> int:
    rows = make(out)
    same = 0
    for r in rows:
        ok = pngref.unfilter(r["filtered"], r["s"], r["h"], r["c"]) == r["raw"]
        same += ok
        print(f"pngff: {r['id']} {'same' if ok else 'DIFFERS'} (row types {sorted(r['types'])})")
    print(f"pngff: {same} of {len(rows)} the same")
    return 0 if same == len(rows) else 1


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "refcheck":
        print("usage: python3 -I tools/pngff.py refcheck OUT", file=sys.stderr)
        return 2
    if shutil.which("ffmpeg") is None:
        print("pngff: no ffmpeg on PATH: the PNG files are made with ffmpeg", file=sys.stderr)
        return 2
    return refcheck(Path(argv[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
