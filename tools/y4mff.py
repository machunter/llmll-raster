"""The ffmpeg harness for the Y4M modules: ffmpeg is the oracle for valid streams.

    python3 -I tools/y4mff.py gen DIR
    python3 -I tools/y4mff.py rows DIR OUT.json
    python3 -I tools/y4mff.py checks ROWS.json OUT.llmll
    python3 -I tools/y4mff.py run SRC ROWS.json [--json OUT]
    python3 -I tools/y4mff.py decode SRC WORK
    python3 -I tools/y4mff.py exe EXE WORK
    python3 -I tools/y4mff.py cost SRC [--frames N,N,...] [--linear] [--against OLD]

This tool runs ffmpeg and ffprobe, cuts their raw output into equal frames,
writes LLMLL checks from rows, runs the built LLMLL checks and compares bytes.
It implements no Y4M logic: it parses and writes no YUV4MPEG2 header and no
frame marker. Every Y4M stream it reads was written by ffmpeg, every plane it
compares was decoded by ffmpeg, and every header value it expects comes from
ffprobe.

`gen DIR` writes, for each case of FF_CASES, NAME.y4m (ffmpeg's testsrc),
NAME.yuv (ffmpeg's yuv420p rawvideo decode), NAME.luma (the Y plane alone,
by extractplanes) and NAME.json (w, h, fn, fd and frames from ffprobe).

`rows DIR OUT.json` turns gen's output into one row per case:
{"name", "data": [the bytes of NAME.y4m], "checks": [[fn, [args], expected]]},
with y4m-w, y4m-h, y4m-fn, y4m-fd and frame-count against the probe, and
frame and luma at each k against slice k of NAME.yuv and NAME.luma (each file
cut into `frames` equal parts).

`checks ROWS.json OUT.llmll` writes one LLMLL `check` per (row, check), named
"<row> <fn>" plus " <args>" when there are args (no ffmpeg needed).

`run SRC ROWS.json [--json OUT]` writes SRC/y4mrows.llmll with `checks` and
runs `llmll --json test y4mrows.llmll` in SRC (SRC holds y4m-hdr and y4m with
their sidecars). It prints one line per failing check, then
`y4mff: N of M the same`, writes {"<check name>": "<status>"} to OUT with
--json, and exits 0 only when every result is PBTPassed and N = M = the number
of checks.

`decode SRC WORK` is gen WORK, rows, run SRC (used by build.sh).

`exe EXE WORK` checks the image executable's three Y4M commands against
ffmpeg (EXE is split with shlex): y4m-frame and y4m-luma at each k equal slice
k of NAME.yuv and NAME.luma, y4m-frame at k = frames exits 1 and writes
nothing, and y4m-encode NAME.yuv ENC.y4m w h fn fd exits 0 with an ENC.y4m
whose ffprobe gives w, h, fn/fd and frames and whose ffmpeg decode equals
NAME.yuv byte for byte.

`cost SRC` builds the `video` executable of SRC's modules in a temporary
folder and times y4m-encode on ffmpeg's testsrc, 320x240, at 200, 800 and 3200
frames (--frames gives other counts). Per count it prints the least wall time
of three runs after a warm-up, and whether ffmpeg's decode of the stream equals
the input. With --against OLD it also builds OLD's `video`, runs it once and
compares the two streams byte for byte. With --linear the last count may take
at most twice its proportional share of the time of the count before it (8
times for 800 to 3200). It exits 1 when bytes differ or the time is not linear,
and 2 when it cannot build or run (it needs stack). It measures built code;
`llmll test` runs an interpreter.

When ffmpeg or ffprobe is not on PATH, every command but `checks` exits 2
with `y4mff: no ffmpeg on PATH`.
"""

from __future__ import annotations

import filecmp
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# (name, w, h, frames, rate): the streams ffmpeg generates.
FF_CASES = [
    ("7x5-2f", 7, 5, 2, "30000/1001"),
    ("1x1-3f", 1, 1, 3, "1"),
    ("2x2-1f", 2, 2, 1, "25"),
    ("9x9-2f", 9, 9, 2, "24"),
    ("5x3-1f", 5, 3, 1, "30000/1001"),
    ("8x6-2f", 8, 6, 2, "25"),
]

NO_FFMPEG = "y4mff: no ffmpeg on PATH"
HEADER_FNS = ("y4m-w", "y4m-h", "y4m-fn", "y4m-fd", "frame-count")


class NoFfmpeg(Exception):
    pass


def _tools() -> tuple[str, str]:
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if ff is None or fp is None:
        raise NoFfmpeg
    return ff, fp


def _ffmpeg(*args: str) -> None:
    ff, _ = _tools()
    subprocess.run([ff, "-v", "error", "-y", *args], check=True, capture_output=True)


def probe(path: Path) -> dict:
    """w, h, fn, fd and frames of a stream, as ffprobe reads them."""
    _, fp = _tools()
    out = subprocess.run(
        [fp, "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
         "stream=width,height,nb_read_frames,r_frame_rate", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    s = json.loads(out)["streams"][0]
    fn, fd = s["r_frame_rate"].split("/")
    return {"w": int(s["width"]), "h": int(s["height"]), "fn": int(fn), "fd": int(fd),
            "frames": int(s["nb_read_frames"])}


def raw(src: Path, dst: Path) -> None:
    """dst: ffmpeg's yuv420p rawvideo decode of src."""
    _ffmpeg("-i", str(src), "-f", "rawvideo", "-pix_fmt", "yuv420p", str(dst))


def raw_luma(src: Path, dst: Path) -> None:
    """dst: the Y plane of every frame of src, by ffmpeg's extractplanes."""
    _ffmpeg("-i", str(src), "-vf", "extractplanes=y", "-f", "rawvideo", "-pix_fmt", "gray", str(dst))


def cut(data: bytes, frames: int) -> list[bytes]:
    """data cut into `frames` equal parts."""
    n = len(data) // frames
    return [data[k * n:(k + 1) * n] for k in range(frames)]


def gen(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for name, w, h, frames, rate in FF_CASES:
        y4m = d / f"{name}.y4m"
        _ffmpeg("-f", "lavfi", "-i", f"testsrc=size={w}x{h}:rate={rate}", "-frames:v", str(frames),
                "-pix_fmt", "yuv420p", str(y4m))
        raw(y4m, d / f"{name}.yuv")
        raw_luma(y4m, d / f"{name}.luma")
        (d / f"{name}.json").write_text(json.dumps(probe(y4m)) + "\n")


def rows(d: Path) -> list[dict]:
    out = []
    for name, *_ in FF_CASES:
        p = json.loads((d / f"{name}.json").read_text())
        frames = p["frames"]
        checks = [[fn, [], p[k]] for fn, k in zip(HEADER_FNS, ("w", "h", "fn", "fd", "frames"))]
        yuv = cut((d / f"{name}.yuv").read_bytes(), frames)
        luma = cut((d / f"{name}.luma").read_bytes(), frames)
        for k in range(frames):
            checks.append(["frame", [k], list(yuv[k])])
            checks.append(["luma", [k], list(luma[k])])
        out.append({"name": name, "data": list((d / f"{name}.y4m").read_bytes()), "checks": checks})
    return out


def _load_rows(path: Path) -> list[dict]:
    r = json.loads(path.read_text())
    return [r] if isinstance(r, dict) else r


def check_name(row: str, fn: str, args: list) -> str:
    return " ".join([row, fn, *(str(a) for a in args)])


def _list(xs: list[int]) -> str:
    return "[" + " ".join(str(x) for x in xs) + "]"


def checks_text(rs: list[dict]) -> str:
    lines = [";; Generated by tools/y4mff.py checks: one check per (row, check). Do not edit.",
             "(module y4mrows", "  (import y4m)"]
    for r in rs:
        data = _list(r["data"])
        for fn, args, want in r["checks"]:
            call = " ".join([f"(y4m.{fn} b", *(str(a) for a in args)]) + ")"
            if isinstance(want, list):
                cmp = f"(= (bytes-to-list {call}) {_list(want)})"
            else:
                cmp = f"(= {call} {want})"
            lines.append(f'  (check "{check_name(r["name"], fn, args)}" (for-all [x: int] '
                         f"(match (bytes-from-list {data}) ((Success b) {cmp}) ((Error e) false))))")
    lines[-1] += ")"
    return "\n".join(lines) + "\n"


def _llmll() -> str:
    return os.environ.get("LLMLL_BIN") or os.environ.get("LLMLL") or shutil.which("llmll") or "llmll"


def run(src: Path, rows_path: Path, json_out: Path | None) -> int:
    _tools()
    rs = _load_rows(rows_path)
    names = [check_name(r["name"], fn, args) for r in rs for fn, args, _ in r["checks"]]
    (src / "y4mrows.llmll").write_text(checks_text(rs))
    p = subprocess.run([_llmll(), "--json", "test", "y4mrows.llmll"], cwd=src, capture_output=True, text=True)
    try:
        results = json.loads(p.stdout)["results"]
    except (ValueError, KeyError, TypeError):
        print(f"y4mff: llmll test gave no JSON results (exit {p.returncode}): {p.stdout[-2000:]}{p.stderr[-2000:]}")
        results = []
    # Pair each check with one result of its name, in order, so two checks
    # with one name (and one result each) are judged one by one.
    pending: dict[str, list[str]] = {}
    for r in results:
        pending.setdefault(r.get("description"), []).append(r.get("status"))
    status: dict[str, str] = {}
    same = 0
    for n in names:
        got = pending[n].pop(0) if pending.get(n) else "no result"
        if got == "PBTPassed":
            same += 1
        else:
            print(f"DIFFERENT: {n}: {got}")
        if status.get(n, "PBTPassed") == "PBTPassed":
            status[n] = got
    print(f"y4mff: {same} of {len(names)} the same")
    if json_out is not None:
        json_out.write_text(json.dumps(status, indent=1) + "\n")
    ok = bool(names) and same == len(names) == len(results)
    return 0 if ok else 1


def exe(cmd: str, work: Path) -> int:
    argv = shlex.split(cmd)
    gen(work)
    out = work / "exe"
    out.mkdir(exist_ok=True)
    bad, n = [], 0

    def fail(*what: object) -> None:
        bad.append(" ".join(str(w) for w in what))

    for name, *_ in FF_CASES:
        p = json.loads((work / f"{name}.json").read_text())
        frames, y4m = p["frames"], work / f"{name}.y4m"
        planes = {"y4m-frame": cut((work / f"{name}.yuv").read_bytes(), frames),
                  "y4m-luma": cut((work / f"{name}.luma").read_bytes(), frames)}
        for command, want in planes.items():
            for k in range(frames):
                o = out / f"{name}.{command}.{k}"
                o.unlink(missing_ok=True)
                r = subprocess.run([*argv, command, str(y4m), str(o), str(k)], capture_output=True)
                n += 1
                if r.returncode != 0 or not o.exists() or o.read_bytes() != want[k]:
                    fail(name, command, k)
        o = out / f"{name}.y4m-frame.{frames}"
        o.unlink(missing_ok=True)
        r = subprocess.run([*argv, "y4m-frame", str(y4m), str(o), str(frames)], capture_output=True)
        n += 1
        if r.returncode != 1 or o.exists():
            fail(name, "y4m-frame", frames)
        enc, dec = out / f"{name}.enc.y4m", out / f"{name}.enc.yuv"
        enc.unlink(missing_ok=True)
        dec.unlink(missing_ok=True)
        r = subprocess.run([*argv, "y4m-encode", str(work / f"{name}.yuv"), str(enc),
                            str(p["w"]), str(p["h"]), str(p["fn"]), str(p["fd"])], capture_output=True)
        n += 1
        try:
            ok = r.returncode == 0 and enc.exists() and probe(enc) == p
            if ok:
                raw(enc, dec)
                ok = dec.read_bytes() == (work / f"{name}.yuv").read_bytes()
        except subprocess.CalledProcessError:
            ok = False
        if not ok:
            fail(name, "y4m-encode")
    for b in bad:
        print(f"DIFFERENT: {b}")
    print(f"y4mff: exe: {n - len(bad)} of {n} the same")
    return 1 if bad or n == 0 else 0


# Y4M-ENCODE-1: the stream of `cost` and the runs timed per frame count.
# Measured 2026-12-20 with llmll 0.48.0, seconds at 200, 800 and 3200 frames:
# 0.15, 2.03 and 31.70 with the frames joined one by one (03c1abf), and
# 0.04, 0.11 and 0.45 with the balanced join of y4m.frames-tree.
COST_W, COST_H, COST_FRAMES, COST_RUNS = 320, 240, (200, 800, 3200), 3
LINEAR_MAX = 8.0  # per four times the frames: a linear encode gives about 4, a quadratic one 14 to 18


def not_linear(times: list[tuple[int, float]]) -> str | None:
    """None when the time of the last frame count is at most LINEAR_MAX / 4 of
    the proportional time of the one before it, else the message."""
    (n0, t0), (n1, t1) = times[-2], times[-1]
    ratio = t1 / t0
    return None if ratio <= LINEAR_MAX / 4 * n1 / n0 else f"{n1} frames take {ratio:.1f} times {n0} frames"


def _video(src: Path, d: Path) -> Path:
    """The `video` executable of the modules of SRC, built in D."""
    d.mkdir()
    for f in src.glob("*.llmll"):
        shutil.copy(f, d / f.name)
    for cmd in (["verify", "y4m-hdr.llmll"], ["verify", "y4m.llmll"], ["build", "video.llmll", "-o", "out"]):
        p = subprocess.run([_llmll(), *cmd], cwd=d, capture_output=True, text=True)
        if p.returncode != 0:
            raise ValueError(f"llmll {' '.join(cmd)} in {src}: exit {p.returncode}: {(p.stdout + p.stderr)[-1500:]}")
    root = subprocess.run(["stack", "path", "--local-install-root"], cwd=d / "out", capture_output=True,
                          text=True, check=True).stdout.strip()
    return Path(root) / "bin" / "video"


def _encode(exe_: Path, src: Path, dst: Path, runs: int) -> float:
    """The least wall time of RUNS runs of y4m-encode after one warm-up run."""
    best = None
    for k in range(runs + 1):
        dst.unlink(missing_ok=True)
        t0 = time.monotonic()
        subprocess.run([str(exe_), "y4m-encode", str(src), str(dst), str(COST_W), str(COST_H), "25", "1"],
                       check=True, capture_output=True)
        t = time.monotonic() - t0
        if k or not runs:
            best = t if best is None else min(best, t)
    return best


def cost(src: Path, against: Path | None, frames: tuple[int, ...], linear: bool) -> int:
    if shutil.which("stack") is None:
        print("y4mff: no stack on PATH: cost builds the video executable", file=sys.stderr)
        return 2
    bad, times = 0, []
    with tempfile.TemporaryDirectory(prefix="y4mff-cost-") as tmp:
        d = Path(tmp)
        try:
            new = _video(src, d / "new")
            old = _video(against, d / "old") if against else None
            for n in frames:
                yuv, enc, ref, dec = d / "in.yuv", d / "new.y4m", d / "old.y4m", d / "dec.yuv"
                _ffmpeg("-f", "lavfi", "-i", f"testsrc=size={COST_W}x{COST_H}:rate=25", "-frames:v", str(n),
                        "-f", "rawvideo", "-pix_fmt", "yuv420p", str(yuv))
                secs = _encode(new, yuv, enc, COST_RUNS)
                times.append((n, secs))
                raw(enc, dec)
                ok = filecmp.cmp(dec, yuv, shallow=False)
                bad += not ok
                print(f"y4mff: cost {n} {secs:.2f} ({'same' if ok else 'DIFFERS'})", flush=True)
                if old:
                    t = _encode(old, yuv, ref, 0)
                    ok = filecmp.cmp(enc, ref, shallow=False)
                    bad += not ok
                    print(f"y4mff: cost {n} against {t:.2f} ({'same' if ok else 'DIFFERS'})", flush=True)
        except (ValueError, subprocess.CalledProcessError) as e:
            print(f"y4mff: cost: {e}", file=sys.stderr)
            return 2
    msg = not_linear(times) if linear else None
    if msg:
        print(f"y4mff: cost: not linear: {msg}")
    return 1 if bad or msg else 0


def main(argv: list[str]) -> int:
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    try:
        if cmd == "checks" and len(args) == 2:
            Path(args[1]).write_text(checks_text(_load_rows(Path(args[0]))))
            return 0
        if cmd in ("gen", "rows", "run", "decode", "exe"):
            _tools()
        if cmd == "gen" and len(args) == 1:
            gen(Path(args[0]))
            return 0
        if cmd == "rows" and len(args) == 2:
            Path(args[1]).write_text(json.dumps(rows(Path(args[0]))) + "\n")
            return 0
        if cmd == "run" and len(args) in (2, 4) and (len(args) == 2 or args[2] == "--json"):
            return run(Path(args[0]), Path(args[1]), Path(args[3]) if len(args) == 4 else None)
        if cmd == "decode" and len(args) == 2:
            work = Path(args[1])
            gen(work)
            (work / "rows.json").write_text(json.dumps(rows(work)) + "\n")
            return run(Path(args[0]), work / "rows.json", None)
        if cmd == "exe" and len(args) == 2:
            return exe(args[0], Path(args[1]))
        if cmd == "cost" and args:
            _tools()
            rest, against, frames, linear = args[1:], None, COST_FRAMES, False
            while rest:
                if rest[0] == "--linear":
                    linear, rest = True, rest[1:]
                elif rest[0] == "--against" and len(rest) > 1:
                    against, rest = Path(rest[1]), rest[2:]
                elif rest[0] == "--frames" and len(rest) > 1:
                    frames, rest = tuple(int(x) for x in rest[1].split(",")), rest[2:]
                else:
                    raise SystemExit(2)
            if linear and len(frames) < 2:
                print("y4mff: cost --linear needs two frame counts", file=sys.stderr)
                return 2
            return cost(Path(args[0]), against, frames, linear)
    except NoFfmpeg:
        print(NO_FFMPEG, file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
