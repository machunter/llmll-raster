# examples/image: an image library whose functions verify

IMAGE-LIB-1 (design: `docs/design/image-library-proposal.md` Rev 4b, Parts A
and D). An 8-bit raster is four arguments, `buf: bytes`, `w`, `h` and `c`
(1 or 3 channels), with the raster invariant as a `pre`. The goal is the most
functions `covered`: verified, with a post that fixes the result exactly.

Status: the PNM release (F2: y4m is deferred to IMAGE-LIB-2). The modules:

| Level | Module | Contents |
|---|---|---|
| L0 | `px.llmll` | Point kernels: `invert-v`, `threshold-v`, `gray-v`, `clamp-v`. |
| L0 | `geom.llmll` | Index arithmetic: `offset`, `row-of`, `col-of`, `chan-of`, `hflip-x`, `vflip-y`, `clamp-idx`, `scale-src`. |
| L1 | `at-px.llmll` | Per-index generators over a point kernel: `invert-at`, `threshold-at`, `gray-at`. |
| L1 | `at-flip.llmll` | `hflip-at`, `vflip-at`. |
| L1 | `at-crop.llmll` | `crop-at`. |
| L1 | `at-resize.llmll` | `resize-at` (nearest neighbour). |
| L1 | `at-blur.llmll` | `blur-at` (3x3 box, clamped edges). Exempt from the covered target: its body falls back. |
| L1 | `pnmhdr.llmll` | Byte-level PNM header scans. Kernels `is-digit`, `is-ws`, `acc-digit` (exact posts); scan drivers `skip-ws`, `num-end` (the 9-digit cap), `num-val` (shape-verified, F1). |
| L2 | `ops.llmll` | Whole-image operations, each one `bytes-tabulate` over an `at` generator: `invert`, `threshold`, `grayscale`, `hflip`, `vflip`, `crop`, `resize`. Shape-verified: each post states the length only. |
| L2 | `pnm.llmll` | The PNM codec, P5 and P6 at maxval 255: `pnm-c`, `pnm-w`, `pnm-h`, `pnm-maxval`, `header-end` (every check, the size check first), `payload` (a slice), `encode`. Each fault is a negative sentinel. Shape-verified (F1). |
| shell | `main.llmll` | The `image` command line, `def-shell` only: read, decode, apply one `ops` function, encode, write. |
| test | `props.llmll` | `check`/`for-all` properties of `ops` (for example, `hflip` twice is the identity), run by `llmll test`. |

The `at` generators are five modules so that each verifies within the default
solver limits. `ops.blur` is not written yet: a `def` cannot call `blur-at`,
whose body falls back.

## Build order

Leaf first. No `def` calls a `def` in its own module, and each level calls
only lower levels. `verify` on an importer needs each import's sidecar, so
the modules verify one at a time.

    level 0: px geom
    level 1: at-px at-flip at-crop at-resize at-blur pnmhdr
    level 2: ops pnm
    shell:   main

## How to run

    ./build.sh --stage 2   # px and geom
    ./build.sh --stage 3   # and the at generators (several minutes)
    ./build.sh --stage 4   # and ops, then llmll test props.llmll
    ./build.sh             # and pnmhdr, pnm and main; builds main and
                           # cross-checks it against tools/ref.py

It checks the contracts, verifies each module with `--trust-report
--determinacy` in a scratch copy under `work/`, and classifies every
function. It uses `LLMLL_BIN` (or `LLMLL`), else the stack build in
`../../compiler`; the `llmll` on PATH may be stale.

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

`work/` is scratch output and is not tracked.
