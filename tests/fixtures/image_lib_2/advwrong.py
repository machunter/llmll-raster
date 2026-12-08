"""A wrong image tool for tools/y4mff.py exe: ffstub.py with one fault per case.

Each fault is caught by exactly one verdict path of `exe` (adversary, step 3):
    7x5-2f  y4m-frame 0   right bytes, exit 3            -> the exit-code check
    5x3-1f  y4m-frame 0   first byte flipped             -> the plane byte compare
    9x9-2f  y4m-luma 1    first byte flipped             -> the plane byte compare
    1x1-3f  y4m-frame 3   out of range, writes OUT, exit 0 -> the out-of-range check
    2x2-1f  y4m-encode    header F25:1 rewritten F24:1   -> the ffprobe compare only
                          (the payload, and so ffmpeg's decode, is unchanged)
    8x6-2f  no fault
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

STUB = Path(__file__).resolve().parent / "ffstub.py"


def main(a: list[str]) -> int:
    cmd, case, dst = a[0], Path(a[1]).stem, Path(a[2])
    k = a[3] if cmd != "y4m-encode" else None
    if case == "1x1-3f" and cmd == "y4m-frame" and k == "3":
        dst.write_bytes(b"x")
        return 0
    rc = subprocess.run([sys.executable, "-I", str(STUB), *a]).returncode
    if rc != 0:
        return rc
    if case == "7x5-2f" and cmd == "y4m-frame" and k == "0":
        return 3
    if (case, cmd, k) in (("5x3-1f", "y4m-frame", "0"), ("9x9-2f", "y4m-luma", "1")):
        b = bytearray(dst.read_bytes())
        b[0] ^= 0xFF
        dst.write_bytes(bytes(b))
    if case == "2x2-1f" and cmd == "y4m-encode":
        b = dst.read_bytes()
        assert b.count(b"F25:1") == 1
        dst.write_bytes(b.replace(b"F25:1", b"F24:1"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
