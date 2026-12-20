# llmll-raster

An 8-bit raster image library written in [LLMLL](https://github.com/machunter/llmll).
Its functions carry `pre`/`post` contracts that the LLMLL verifier proves
(liquid-fixpoint and z3), and a coverage ratchet in CI keeps the set of
verified functions, and the rate at which the verifier refutes mutants of
them, from falling. It reads and writes binary PNM (P5, P6) through a small
`image` command line, and YUV4MPEG2 video (Y4M, 4:2:0, 8-bit) through a
`video` command line. It also holds the PNG row filters (PNG specification,
section 9): reconstruction of all five filter types, and filtering with None,
Sub, Up and Average.

## Requirements

- llmll v0.48.0 or later. The build uses `llmll verify --trust-report
  --determinacy` (the `post_exact` key of the trust report), which v0.45.0
  added; the PNG modules and their hole workflow were measured on v0.48.0.
  llmll publishes no binaries; build it from source with stack:

      git clone --branch v0.48.0 https://github.com/machunter/llmll
      cd llmll/compiler && stack build
      echo "$(stack path --local-install-root)/bin/llmll"   # the LLMLL_BIN to use

- liquid-fixpoint 0.9.6.3.7 (`fixpoint` on PATH) and z3.
- stack (`build.sh` builds the `main` and `video` executables through
  `llmll build`).
- ffmpeg and ffprobe, the oracle for Y4M streams (`tools/y4mff.py`) and PNG
  files (`tools/pngff.py`). Without them those checks are skipped with a
  message; in CI (`CI` set) they are required.
- Python 3.9 or later (CI uses 3.11), and pytest for the tests.

## Build and test

Point `LLMLL_BIN` at the llmll binary (else `LLMLL`, else `llmll` on PATH):

    export LLMLL_BIN=/path/to/llmll
    sh build.sh                      # verify, check contracts, classify, build main and video
    python3 -m pytest tests/         # the test cells (about 2.5 h)
    sh build.sh --mutants            # mutants of every covered function (10-25 min)
    python3 -I tools/ratchet.py      # the coverage and refutation-rate ratchets;
                                     # reads the summary --mutants wrote

`.github/workflows/ci.yml` runs the same four commands.

The library is IMAGE-LIB-1 of the llmll roadmap; it was developed in the llmll
repository under `examples/image` and moved here with its history. The tests
of the compiler feature it depends on (`verify --determinacy`) stay there.

# The library

IMAGE-LIB-1 (design: [image-library-proposal.md](https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md) Rev 4b, Parts A
and D). An 8-bit raster is four arguments, `buf: bytes`, `w`, `h` and `c`
(1 or 3 channels), with the raster invariant as a `pre`. The goal is the most
functions `covered`: verified, with a post that fixes the result exactly.

Status: the PNM release (IMAGE-LIB-1), the Y4M modules (IMAGE-LIB-2) and the
PNG row filters (PNG-FILTER-1, and Paeth and whole-image filtering in
PNG-FILTER-2). 40 of the 121 classified functions are covered; the rest are shape-verified, exempt (F1) or
shell. The modules:

| Level | Module | Contents |
|---|---|---|
| L0 | `px.llmll` | Point kernels: `invert-v`, `threshold-v`, `gray-v`, `clamp-v`. |
| L0 | `geom.llmll` | Index arithmetic: `offset`, `row-of`, `col-of`, `chan-of`, `hflip-x`, `vflip-y`, `clamp-idx`, `scale-src`. |
| L0 | `pngf.llmll` | PNG filter kernels: `paeth-v` (the Paeth predictor, ties in the order `a`, `b`, `c`), `avg-v`, `filt-v` and `recon-v` (mod 256). Covered. |
| L1 | `at-px.llmll` | Per-index generators over a point kernel: `invert-at`, `threshold-at`, `gray-at`. |
| L1 | `at-flip.llmll` | `hflip-at`, `vflip-at`. |
| L1 | `at-crop.llmll` | `crop-at`. |
| L1 | `at-resize.llmll` | `resize-at` (nearest neighbour). |
| L1 | `at-blur.llmll` | `blur-at` (3x3 box, clamped edges). Exempt from the covered target: its body falls back. |
| L1 | `y4m-hdr.llmll` | Byte-level Y4M header scans. Kernels `is-digit`, `acc-digit`, `magic-byte`, `marker-byte`, `is-420`, `frame-size` (exact posts, covered); scan drivers `find-lf`, `magic-ok`, `marker-ok`, `find-param`, `num-end` (the 9-digit cap), `num-val`, `field` (shape-verified, F1). |
| L1 | `at-pngf.llmll` | PNG filtering, one filter type on every row: `none-at`, `sub-at`, `up-at`, byte `i` of the filtered stream (a type byte, then the row) from the raw raster. Covered. |
| L1 | `at-avgk.llmll` | `avg-k`, the Average filter where both neighbours are in the image. Covered. |
| L1 | `at-avg.llmll` | `avg-at`, the Average filter generator; calls `avg-k`. Covered. |
| L1 | `at-paeth.llmll` | `paeth-at`, the Paeth filter generator (type 4). Covered; verifies only with raised solver limits (`solver-limits.txt`). |
| L1 | `at-paethr.llmll` | `paethr-at`: `paeth-at`'s body with a byte-range post, the type-4 generator `filter` tabulates. Shape-verified (exempt, see below). |
| L1 | `pngunf.llmll` | `unfilter`: reconstruction of a filtered stream, every filter type, row by row (split by the hole workflow into `unf-fit`, `unf-chain` and `unf-one`; `unf-one` builds one row in a buffer of its own, and its post fixes every byte of types 0 to 2). No bytes when a type byte is above 4. Shape-verified (F1). |
| L1 | `pnmhdr.llmll` | Byte-level PNM header scans. Kernels `is-digit`, `is-ws`, `acc-digit` (exact posts); scan drivers `skip-ws`, `num-end` (the 9-digit cap), `num-val` (shape-verified, F1). |
| L2 | `ops.llmll` | Whole-image operations, each one `bytes-tabulate` over an `at` generator: `invert`, `threshold`, `grayscale`, `hflip`, `vflip`, `crop`, `resize`. Shape-verified: each post states the length only. |
| L2 | `pngfilt.llmll` | `filter`: the PNG filtered stream of a raster, one filter type (0 to 4) on every row, one `bytes-tabulate` over that type's generator. Shape-verified (the length; outside the covered target, as `ops`). |
| L2 | `pnm.llmll` | The PNM codec, P5 and P6 at maxval 255: `pnm-c`, `pnm-w`, `pnm-h`, `pnm-maxval`, `header-end` (every check, the size check first), `payload` (a slice), `encode`. Each fault is a negative sentinel. Shape-verified (F1). |
| L2 | `y4m.llmll` | The Y4M codec, 4:2:0 at 8 bits, `FRAME` markers without parameters: `y4m-w`, `y4m-h`, `y4m-fn`, `y4m-fd`, `header-end` (every check, the frame-size cap and the whole-frames check included, before it returns an offset), `frame-count`, `frame-start`, `frame` and `luma` (slices), `encode`. Each fault is a negative sentinel. Shape-verified (F1), except the two split functions `hdr-byte` and `size-code`, whose posts are exact (covered). |
| shell | `main.llmll` | The `image` command line, `def-shell` only: read, decode, apply one `ops` function, encode, write. |
| shell | `video.llmll` | The `video` command line, `def-shell` only: read a Y4M stream and write one frame or its Y plane, or encode raw 4:2:0 frames as Y4M. |
| test | `props.llmll` | `check`/`for-all` properties of `ops` (for example, `hflip` twice is the identity), run by `llmll test`. |
| test | `y4mprops.llmll` | Round-trip properties of `y4m` (encode, then decode), run by `llmll test`. |
| test | `pngprops.llmll` | Round trips of the PNG filter generators and of `pngfilt.filter` (types 0 to 4) through `unfilter`, and `filter` against the tabulate of each type's exact generator, run by `llmll test`. |

`main` and `video` are two programs because a build's top-level names share
one scope (LLMLL.md §8.5), and the PNM and Y4M codecs both define `is-digit`,
`acc-digit`, `num-end`, `num-val`, `encode` and `header-end`. They can become
one program when llmll gains qualified module access (its roadmap row MOD-3).

The `at` generators are five modules so that each verifies within the default
solver limits. `ops.blur` is not written yet: a `def` cannot call `blur-at`,
whose body falls back.

PNG takes a row length `s` (the bytes of one row, `w c`) where the other
modules take `w`, and `bpp = c`. The Paeth generator `paeth-at` does not
verify within the default solver limits with any body: the cost is its
post's. It verifies in about 190 s at a 3.05 GB peak, so `solver-limits.txt`
gives `at-paeth` 6144 MB and 900 s, as it gives `at-resize` 4096 MB, and
`tools/holes.py` passes those limits to every patch of the module.
The whole-image `pngfilt.filter` tabulates the generator of its filter type.
`bytes-tabulate` makes its caller prove that the generator's post gives a
byte, and llmll states that obligation with the generator's whole post:
over `paeth-at` it gave no verdict in 900 s. So type 4 tabulates
`at-paethr.paethr-at`, `paeth-at`'s pre and body, word for word, with a
byte-range post (about 1 s; `filter` about 6 s). Its exact statement is
`paeth-at`'s: a test checks that the bodies are the same, `pngprops` checks
`filter` against `paeth-at`, and `tools/pngff.py filt` checks its rows
against ffmpeg's.
`unfilter` reconstructs one row at a time and joins the rows, so a byte write
copies one row, not the raster: built, it takes 0.4 s for a 640x480 rgb24
image and 1.9 s for 1280x960 (`tools/pngff.py cost`, which times the built
code; `llmll test` runs checks in llmll's evaluator, far slower).

## Build order

Leaf first. No `def` calls a `def` in its own module, and each level calls
only lower levels. `verify` on an importer needs each import's sidecar, so
the modules verify one at a time.

    level 0: px geom pngf
    level 1: at-px at-flip at-crop at-resize at-blur pnmhdr y4m-hdr
             at-pngf at-avgk pngunf, then at-avg
    level 2: ops pnm y4m
    shell:   main, video

## How to run

    ./build.sh --stage 2   # px and geom
    ./build.sh --stage 3   # and the at generators (several minutes)
    ./build.sh --stage 4   # and ops, then llmll test props.llmll
    ./build.sh             # and pnmhdr, pnm, y4m-hdr, y4m, main and video;
                           # builds main and cross-checks it against
                           # tools/ref.py, builds video and checks it
                           # against ffmpeg
    ./build.sh --stage y4m # y4m-hdr and y4m only, their round-trip
                           # properties and the decode check against ffmpeg
    ./build.sh --stage png # the PNG modules, their round-trip properties
                           # and the unfilter check against ffmpeg
    ./build.sh --refill    # first replays the hole workflow (below)

It checks the contracts, verifies each module with `--trust-report
--determinacy` in a scratch copy under `work/`, and classifies every
function. It uses `LLMLL_BIN` (or `LLMLL`), else `llmll` on PATH.

The tools, each runnable alone:

- `python3 -I tools/contracts.py [MODULE ...]` compares each function's `pre`,
  `post` and declared signature with `CONTRACTS.md`, the normative contract
  text.
- `python3 -I tools/classify.py MODULE ...` prints each function's class:
  `covered`, `shape-verified`, `uncovered` or `shell` (Part D). It classes a
  module's own functions only, never the imported entries of its report.
  `--require-covered` (or `--require-class CLASS`) makes it exit 1 unless
  every function printed has that class.

- `python3 -I tools/ref.py ...` is the Python reference: it writes
  `samples/` (a 13x7 P5 and an 11x5 P6 file), runs each op on a file, and
  `check`s or `edgecheck`s the built `main` against itself.
- `python3 -I tools/y4mff.py ...` checks Y4M against ffmpeg: it makes streams
  with ffmpeg's `testsrc` (odd sizes included), decodes them with ffmpeg and
  compares the planes byte for byte with `y4m` (`decode`) and with the built
  `video` (`exe`), and `cost` times the built `video`'s encode at 200, 800 and
  3200 frames (`--linear` checks the growth, `--against DIR` compares the
  bytes with another tree). It holds no Y4M logic of its own. Header faults that
  ffmpeg cannot judge (each sentinel, the digit cap) are a fixed table in
  `tests/test_image_lib_2.py`, each row citing its `CONTRACTS.md` clause.
- `python3 -I tools/pngref.py contracts` is the Python reference of the PNG
  filters: it checks that every exact PNG post holds on the reference value
  and fails on wrong ones.
- `python3 -I tools/pngff.py ...` checks PNG against ffmpeg: it makes 18 PNG
  files with ffmpeg (each `-pred` mode, gray and rgb24, odd sizes), inflates
  their IDAT data with `zlib` and compares the reconstruction, by `pngref`
  (`refcheck`) or by `pngunf.unfilter` (`run`), with ffmpeg's raw decode;
  `filt` compares each filtered row with the same row of `pngfilt.filter`
  of the raw bytes with that row's type.
- `python3 -I tools/holes.py ...` drives the hole workflow (below).

## The hole workflow (Y4M, PNG)

The PNM modules were written by hand. The Y4M and PNG modules were built with
LLMLL's typed holes instead, one agent per hole:

1. Contracts first, in `CONTRACTS.md`.
2. A skeleton whose bodies are typed holes, in `holed/y4m-hdr.llmll` and
   `holed/y4m.llmll`, verified for shape.
3. Each hole filled in its own sandbox copy with `llmll checkout` and
   `llmll patch` (two `patch` runs on one module race; see llmll roadmap row
   PATCH-LOCK-1). An agent may split its hole with `llmll refine`, writing
   the sub-contracts itself: `y4m.header-end` gained `hdr-byte` and
   `size-code`, and `y4m.dec` gained `dec-digits9`, which gained `dec-zero9`.
   A fill that does not verify goes back to an agent, never to a hand edit.
4. The accepted fills, in `fills/y4m-hdr.sexp` and `fills/y4m.sexp`, are
   patched into the skeletons in sequence to give the root `y4m-hdr.llmll`
   and `y4m.llmll`.

What each hole took is kept as evidence: `fills/hole-log.jsonl` (every
verdict), `fills/HOLES.md` (one row per hole: attempts, verdicts, any split),
and `fills/briefs/` (the exact text each agent was given). Of 29 holes, 25
were filled on the first attempt. `sh build.sh --refill` replays steps 2 to 4
and fails unless the result equals the root modules byte for byte.

The PNG modules followed the same steps. The nine kernel and generator holes
were each filled on the first attempt. `pngunf.unfilter` took five sandboxes:
its first fill verified in 72 to 80 s, too close to the 120 s solver limit,
and the refill that made it faster first weakened its split posts, which a
mutant test caught; the accepted split (`unf-lines`, `unf-row`) verifies in
about 21 s with every byte of types 0 to 2 fixed. PNG-RECON-1 filled it again
(sandbox `unfilter-r6`, by the lead) row by row: `unf-fit`, `unf-join` and
`unf-one`, with the same per-byte post on each row, verify in about 11 s.
Y4M-ENCODE-1 renamed `unf-join` to `unf-chain` (sandbox `unfilter-r7`), with a
`pre` that lets `verify` check the row wiring; it verifies in about 22 to 26 s. `at-paeth.paeth-at` stopped
at the solver's memory limit in all four tries at the default limits; in
PNG-FILTER-2 the last of them, tried again in a third sandbox with the
module's raised limits, verified (186 s). `at-paethr` (a copy of that body)
and `pngfilt.filter` were filled by the lead, not a subagent, each on the
first attempt; their saved briefs say so.

## The command line

`build.sh` builds `main` into `work/main-build` and prints the executable's
path. Its usage:

    image invert|grayscale|hflip|vflip IN OUT
    image threshold IN OUT T
    image crop IN OUT X0 Y0 CW CH
    image resize IN OUT DW DH

IN and OUT are binary PNM files, P5 or P6, maxval 255. A header fault (no
P5 or P6 magic, a malformed header, a number of ten or more digits, a
comment, a zero width or height, a maxval other than 255, more than 2^28
samples, or a payload of the wrong size) prints a message and exits 1
without writing OUT.

`build.sh` also builds `video` into `work/video-build`. Its usage:

    video y4m-frame IN OUT K
    video y4m-luma IN OUT K
    video y4m-encode IN OUT W H RN RD

`y4m-frame` writes frame K (from 0) of the Y4M stream IN as raw 4:2:0 planes
(Y, then U, then V), and `y4m-luma` writes its Y plane only. `y4m-encode`
reads IN as whole W x H 4:2:0 frames and writes a Y4M stream at RN/RD frames
per second, in time linear in the number of frames (3200 frames of 320x240
in about 0.5 s). A stream fault (no `YUV4MPEG2 ` magic, a malformed header, a
number of ten or more digits, no W or H, a zero width or height, a bad or
missing frame rate, a colour space other than 4:2:0, a frame above 2^28
bytes, a payload that is not a whole number of frames, a frame marker with
parameters, or K out of range) prints a message and exits 1 without writing
OUT. Each file is read and written whole, in memory.

`work/` is scratch output and is not tracked.
