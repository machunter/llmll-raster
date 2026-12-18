"""PNG-FILTER-1: ffmpeg as the outside oracle of the PNG row filters.

    python3 -I tools/pngff.py refcheck OUT   make the 18 PNG files of CASES
                                             in OUT with ffmpeg, and check
                                             that tools/pngref.py's unfilter
                                             of each file's IDAT data equals
                                             ffmpeg's raw decode
    python3 -I tools/pngff.py run SRC OUT [--expect-wrong ID]
                                             the same 18 files, reconstructed
                                             by pngunf.unfilter: one `llmll
                                             test` check per case (module
                                             pngffcheck, written next to a
                                             copy of SRC's modules and their
                                             sidecars); --expect-wrong ID
                                             changes one expected byte of case
                                             ID (a check that must fail)
    python3 -I tools/pngff.py filt SRC OUT [--expect-wrong ID]
                                             PNG-FILTER-2: the same 18 files,
                                             filtered by pngfilt.filter of
                                             the raw bytes: one `llmll test`
                                             check per case and row type
                                             (module pngfffilt), each row of
                                             that type equal to ffmpeg's;
                                             --expect-wrong ID changes one
                                             byte of case ID's first row
    python3 -I tools/pngff.py cost SRC       the cost of pngunf.unfilter as
                                             built: `llmll build --emit-only`
                                             of SRC's pngunf, a timing program
                                             over its Lib built with stack, and
                                             one timed call per COST case
                                             (rgb24, -pred paeth, up to
                                             1280x960), its result compared
                                             with ffmpeg's raw bytes; 1800 s
                                             at most each; a measurement, not
                                             a gate

For each case ffmpeg encodes one `testsrc` frame as a PNG with the given
`-pred` mode and decodes it to raw bytes. `idat` walks the PNG chunks, joins
the IDAT data and inflates it with `zlib`; the CRC of a chunk is not checked
(CRC-32 is out of scope). This file implements no filter logic: the
reconstruction is `pngref.unfilter` (refcheck) or `pngunf.unfilter` (run,
cost), and the filter is `pngfilt.filter` (filt). ffmpeg chooses each row's
type (the first row of `-pred up`, `avg` and `paeth` is Sub, every row of
`mixed` its own), and a filtered row depends only on its own raw row and the
one above, so `filt` compares each row with the same row of `pngfilt.filter`
of the raw bytes with that row's type. Exit 0 when every case is the same, 1 when one differs, 2 without
ffmpeg or on a usage error. The llmll binary comes from LLMLL_BIN, else
LLMLL, else `llmll` on PATH.

`cost` times the built code, not `llmll test` (PNG-RECON-1). `llmll test`
runs a check in llmll's evaluator, once per generated sample, so its time
is the evaluator's: before PNG-RECON-1 it put the 64x48 case over 1800 s,
where the built code of the same unfilter takes 8 ms.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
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
# The cost cases (PNG-FILTER-1 step 3; PNG-RECON-1 adds the larger ones):
# rgb24, -pred paeth, growing sizes.
COST = [(w, h, "rgb24", "paeth") for (w, h) in
        ((1, 1), (13, 7), (32, 24), (64, 48), (320, 240), (640, 480), (1280, 960))]
COST_TIMEOUT_S = 1800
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


def make(out: Path, cases: list | None = None) -> list[dict]:
    """The 18 cases (or CASES), each made by ffmpeg in OUT: {id, w, h, c, s,
    pred, filtered, raw, types}, `types` the set of row type bytes of the
    filtered stream."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for w, h, fmt, pred in (CASES if cases is None else cases):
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


def _list(xs: bytes | list[int]) -> str:
    return "[" + " ".join(str(x) for x in xs) + "]"


def check_name(r: dict) -> str:
    return f"{r['id']} unfilter"


def checks(rows: list[dict]) -> str:
    """Module pngffcheck: per case, pngunf.unfilter of the filtered stream
    equals the raw bytes (written as tools/y4mff.py checks_text does)."""
    lines = [";; Generated by tools/pngff.py: one check per ffmpeg PNG case. Do not edit.",
             "(module pngffcheck", "  (import pngunf)"]
    for r in rows:
        call = f"(pngunf.unfilter f {r['s']} {r['h']} {r['c']})"
        lines.append(f'  (check "{check_name(r)}" (for-all [x: int] (match (bytes-from-list '
                     f"{_list(r['filtered'])}) ((Success f) (= (bytes-to-list {call}) {_list(r['raw'])})) "
                     "((Error e) false))))")
    lines[-1] += ")"
    return "\n".join(lines) + "\n"


def filt_name(r: dict, ft: int) -> str:
    return f"{r['id']} filter type {ft}"


def filt_checks(rows: list[dict]) -> tuple[str, list[str]]:
    """(module pngfffilt, its check names in order): per case and row type
    ft, every row of type ft of the filtered stream equals the same row of
    pngfilt.filter of the raw bytes with type ft."""
    lines = [";; Generated by tools/pngff.py filt: one check per ffmpeg PNG case and row type. Do not edit.",
             "(module pngfffilt", "  (import pngfilt)"]
    names = []
    for r in rows:
        n = r["s"] + 1
        for ft in sorted(r["types"]):
            eqs = [f"(= (bytes-to-list (bytes-slice o {y * n} {(y + 1) * n})) {_list(r['filtered'][y * n:(y + 1) * n])})"
                   for y in range(r["h"]) if r["filtered"][y * n] == ft]
            body = eqs[-1]
            for e in reversed(eqs[:-1]):  # and takes two arguments
                body = f"(and {e} {body})"
            names.append(filt_name(r, ft))
            lines.append(f'  (check "{names[-1]}" (for-all [x: int] (match (bytes-from-list {_list(r["raw"])}) '
                         f"((Success b) (let [(o (pngfilt.filter b {r['s']} {r['h']} {r['c']} {ft}))] {body})) "
                         "((Error e) false))))")
    lines[-1] += ")"
    return "\n".join(lines) + "\n", names


def _llmll() -> str:
    return os.environ.get("LLMLL_BIN") or os.environ.get("LLMLL") or shutil.which("llmll") or "llmll"


def _copy_src(src: Path, dst: Path) -> None:
    """SRC's .llmll files and their sidecars (<m>.llmll.verified.json) in DST."""
    for f in Path(src).glob("*.llmll"):
        shutil.copy(f, dst / f.name)
        side = f.with_name(f.name + ".verified.json")
        if side.exists():
            shutil.copy(side, dst / side.name)


def _test(d: Path, rows: list[dict], timeout: float | None = None) -> list[str]:
    """The status of each row's check (in order) by `llmll --json test` in D;
    'no result' for a check without one."""
    (d / "pngffcheck.llmll").write_text(checks(rows))
    p = subprocess.run([_llmll(), "--json", "test", "pngffcheck.llmll"], cwd=d, capture_output=True,
                       text=True, timeout=timeout)
    try:
        results = json.loads(p.stdout)["results"]
    except (ValueError, KeyError, TypeError):
        print(f"pngff: llmll test gave no JSON results (exit {p.returncode}): {p.stdout[-2000:]}{p.stderr[-2000:]}")
        results = []
    pending: dict[str, list[str]] = {}
    for r in results:
        pending.setdefault(r.get("description"), []).append(r.get("status"))
    return [pending[n].pop(0) if pending.get(n) else "no result" for n in (check_name(r) for r in rows)]


def _statuses(p: subprocess.CompletedProcess, names: list[str]) -> list[str]:
    """The status of each check of NAMES (in order) in `llmll --json test`
    output P; 'no result' for a check without one."""
    try:
        results = json.loads(p.stdout)["results"]
    except (ValueError, KeyError, TypeError):
        print(f"pngff: llmll test gave no JSON results (exit {p.returncode}): {p.stdout[-2000:]}{p.stderr[-2000:]}")
        results = []
    pending: dict[str, list[str]] = {}
    for r in results:
        pending.setdefault(r.get("description"), []).append(r.get("status"))
    return [pending[n].pop(0) if pending.get(n) else "no result" for n in names]


def filt(src: Path, out: Path, expect_wrong: str | None = None) -> int:
    rows = make(out)
    if expect_wrong is not None:
        hit = [r for r in rows if r["id"] == expect_wrong]
        if not hit:
            print(f"pngff: --expect-wrong: no case {expect_wrong}", file=sys.stderr)
            return 2
        f = bytearray(hit[0]["filtered"])
        f[1] = (f[1] + 1) % 256
        hit[0]["filtered"] = bytes(f)
    text, names = filt_checks(rows)
    with tempfile.TemporaryDirectory(prefix="pngff-filt-") as tmp:
        d = Path(tmp)
        _copy_src(Path(src), d)
        (d / "pngfffilt.llmll").write_text(text)
        p = subprocess.run([_llmll(), "--json", "test", "pngfffilt.llmll"], cwd=d, capture_output=True, text=True)
        status = _statuses(p, names)
    same = 0
    for n, st in zip(names, status):
        ok = st == "PBTPassed"
        same += ok
        print(f"pngff: {n} {'same' if ok else 'DIFFERS'} ({st})")
    print(f"pngff: {same} of {len(names)} the same")
    return 0 if names and same == len(names) else 1


def run(src: Path, out: Path, expect_wrong: str | None = None) -> int:
    rows = make(out)
    if expect_wrong is not None:
        hit = [r for r in rows if r["id"] == expect_wrong]
        if not hit:
            print(f"pngff: --expect-wrong: no case {expect_wrong}", file=sys.stderr)
            return 2
        raw = bytearray(hit[0]["raw"])
        raw[0] = (raw[0] + 1) % 256
        hit[0]["raw"] = bytes(raw)
    with tempfile.TemporaryDirectory(prefix="pngff-") as tmp:
        d = Path(tmp)
        _copy_src(Path(src), d)
        status = _test(d, rows)
    same = 0
    for r, st in zip(rows, status):
        ok = st == "PBTPassed"
        same += ok
        print(f"pngff: {r['id']} {'same' if ok else 'DIFFERS'} ({st})")
    print(f"pngff: {same} of {len(rows)} the same")
    return 0 if rows and same == len(rows) else 1


# PNG-RECON-1: the timing program of `cost`. It reads the filtered stream
# and the expected raw bytes, times one call of the generated unfilter, and
# prints `<seconds> same|DIFFERS`.
BENCH_HS = """import qualified Data.ByteString as BS
import Lib (unfilter)
import System.Environment (getArgs)
import Data.Time.Clock (getCurrentTime, diffUTCTime)

main :: IO ()
main = do
  [fin, fraw, s, h, c] <- getArgs
  f <- BS.readFile fin
  raw <- BS.readFile fraw
  BS.length f `seq` BS.length raw `seq` return ()
  t0 <- getCurrentTime
  let r = unfilter f (read s) (read h) (read c)
  BS.length r `seq` return ()
  t1 <- getCurrentTime
  putStrLn (show (realToFrac (diffUTCTime t1 t0) :: Double) ++ (if r == raw then " same" else " DIFFERS"))
"""


def _bench(d: Path) -> Path:
    """The timing program over SRC's pngunf, built in D/hs; ValueError naming
    the step that failed."""
    for m in ("pngf", "pngunf"):
        if not (d / f"{m}.llmll.verified.json").exists():
            p = subprocess.run([_llmll(), "verify", f"{m}.llmll"], cwd=d, capture_output=True, text=True)
            if p.returncode != 0:
                raise ValueError(f"llmll verify {m}.llmll: exit {p.returncode}: {(p.stdout + p.stderr)[-1500:]}")
    hs = d / "hs"
    p = subprocess.run([_llmll(), "build", "pngunf.llmll", "-o", str(hs), "--emit-only"], cwd=d,
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise ValueError(f"llmll build --emit-only: exit {p.returncode}: {(p.stdout + p.stderr)[-1500:]}")
    pkg = next(ln.split(":", 1)[1].strip() for ln in (hs / "package.yaml").read_text().splitlines()
               if ln.startswith("name:"))
    (hs / "bench").mkdir()
    (hs / "bench" / "Main.hs").write_text(BENCH_HS)
    with open(hs / "package.yaml", "a") as f:
        f.write(f"\nexecutables:\n  bench:\n    main: Main.hs\n    source-dirs: bench\n"
                f"    dependencies: [{pkg}, bytestring, time]\n")
    p = subprocess.run(["stack", "build"], cwd=hs, capture_output=True, text=True)
    if p.returncode != 0:
        raise ValueError(f"stack build: exit {p.returncode}: {(p.stdout + p.stderr)[-1500:]}")
    root = subprocess.run(["stack", "path", "--local-install-root"], cwd=hs, capture_output=True,
                          text=True, check=True).stdout.strip()
    return Path(root) / "bin" / "bench"


def cost(src: Path) -> int:
    """One timed call of the built pngunf.unfilter per COST case; prints
    `pngff: cost <id> <filtered bytes> <seconds>|timeout (same|DIFFERS)`.
    Exit 1 when a call that finished gave other bytes than ffmpeg's, 2 when
    the timing program cannot be built (no stack on PATH, a failed build)."""
    if shutil.which("stack") is None:
        print("pngff: no stack on PATH: cost builds the generated Haskell", file=sys.stderr)
        return 2
    bad = 0
    with tempfile.TemporaryDirectory(prefix="pngff-cost-") as tmp:
        d = Path(tmp)
        rows = make(d / "png", COST)
        _copy_src(Path(src), d)
        try:
            bench = _bench(d)
        except (ValueError, subprocess.CalledProcessError) as e:
            print(f"pngff: cost: {e}", file=sys.stderr)
            return 2
        for r in rows:
            fin, fraw = d / f"{r['id']}.filt", d / f"{r['id']}.raw"
            fin.write_bytes(bytes(r["filtered"]))
            fraw.write_bytes(bytes(r["raw"]))
            try:
                p = subprocess.run([str(bench), str(fin), str(fraw), str(r["s"]), str(r["h"]), str(r["c"])],
                                   capture_output=True, text=True, timeout=COST_TIMEOUT_S)
                out = p.stdout.split()
                secs, st = (f"{float(out[0]):.3f}", out[1]) if p.returncode == 0 and len(out) == 2 \
                    else ("error", f"exit {p.returncode}: {p.stderr.strip()[-300:]}")
            except subprocess.TimeoutExpired:
                secs, st = "timeout", "timeout"
            bad += st not in ("same", "timeout")
            print(f"pngff: cost {r['id']} {len(r['filtered'])} {secs} ({st})", flush=True)
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    ok = ((cmd == "refcheck" and len(args) == 1) or (cmd == "cost" and len(args) == 1)
          or (cmd in ("run", "filt") and (len(args) == 2 or (len(args) == 4 and args[2] == "--expect-wrong"))))
    if not ok:
        print("usage: python3 -I tools/pngff.py refcheck OUT | run SRC OUT [--expect-wrong ID]"
              " | filt SRC OUT [--expect-wrong ID] | cost SRC",
              file=sys.stderr)
        return 2
    if shutil.which("ffmpeg") is None:
        print("pngff: no ffmpeg on PATH: the PNG files are made with ffmpeg", file=sys.stderr)
        return 2
    if cmd == "refcheck":
        return refcheck(Path(args[0]))
    if cmd == "filt":
        return filt(Path(args[0]), Path(args[1]), args[3] if len(args) == 4 else None)
    if cmd == "run":
        return run(Path(args[0]), Path(args[1]), args[3] if len(args) == 4 else None)
    return cost(Path(args[0]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
