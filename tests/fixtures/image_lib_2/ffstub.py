"""A stand-in for the image executable's three Y4M commands, built on ffmpeg.

    ffstub.py y4m-frame IN.y4m OUT k     the 4:2:0 planes of frame k
    ffstub.py y4m-luma IN.y4m OUT k      the Y plane of frame k
    ffstub.py y4m-encode IN.yuv OUT.y4m w h fn fd

y4m-frame and y4m-luma decode IN with ffmpeg and cut the raw output into
equal frames; a k outside 0..frames-1 exits 1 and writes nothing. y4m-encode
runs ffmpeg's yuv4mpegpipe muxer. With FFSTUB_FLIP=1 the last byte of every
OUT is flipped (a wrong tool, for tools/y4mff.py exe to catch).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def ff(*args: str) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True).stdout


def frames(src: str) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                          "-show_entries", "stream=nb_read_frames", "-of", "json", src],
                         check=True, capture_output=True, text=True).stdout
    return int(json.loads(out)["streams"][0]["nb_read_frames"])


def main(argv: list[str]) -> int:
    cmd, args = argv[0], argv[1:]
    if cmd in ("y4m-frame", "y4m-luma"):
        src, dst, k = args[0], Path(args[1]), int(args[2])
        n = frames(src)
        if not 0 <= k < n:
            print(f"ffstub: frame {k} out of range", file=sys.stderr)
            return 1
        vf = [] if cmd == "y4m-frame" else ["-vf", "extractplanes=y"]
        fmt = "yuv420p" if cmd == "y4m-frame" else "gray"
        data = ff("-i", src, *vf, "-f", "rawvideo", "-pix_fmt", fmt, "-")
        size = len(data) // n
        out = data[k * size:(k + 1) * size]
        dst.write_bytes(out)
    elif cmd == "y4m-encode":
        src, dst, w, h, fn, fd = args
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t) / "out.y4m"
            ff("-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}", "-r", f"{fn}/{fd}",
               "-i", src, "-f", "yuv4mpegpipe", str(tmp))
            Path(dst).write_bytes(tmp.read_bytes())
        dst = Path(dst)
    else:
        print(f"ffstub: unknown command {cmd}", file=sys.stderr)
        return 2
    if os.environ.get("FFSTUB_FLIP") == "1":
        b = bytearray(dst.read_bytes())
        b[-1] ^= 0xFF
        dst.write_bytes(bytes(b))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
