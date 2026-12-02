# examples/image: an image library whose functions verify

IMAGE-LIB-1 (design: `docs/design/image-library-proposal.md` Rev 4b, Parts A
and D). An 8-bit raster is four arguments, `buf: bytes`, `w`, `h` and `c`
(1 or 3 channels), with the raster invariant as a `pre`. The goal is the most
functions `covered`: verified, with a post that fixes the result exactly.

Status: work in progress. Written so far:

| Level | Module | Contents |
|---|---|---|
| L0 | `px.llmll` | Point kernels: `invert-v`, `threshold-v`, `gray-v`, `clamp-v`. |
| L0 | `geom.llmll` | Index arithmetic: `offset`, `row-of`, `col-of`, `chan-of`, `hflip-x`, `vflip-y`, `clamp-idx`, `scale-src`. |
| L1 | `at-px.llmll` | Per-index generators over a point kernel: `invert-at`, `threshold-at`, `gray-at`. |
| L1 | `at-flip.llmll` | `hflip-at`, `vflip-at`. |
| L1 | `at-crop.llmll` | `crop-at`. |
| L1 | `at-resize.llmll` | `resize-at` (nearest neighbour). |
| L1 | `at-blur.llmll` | `blur-at` (3x3 box, clamped edges). Exempt from the covered target: its body falls back. |
| L2 | `ops.llmll` | Whole-image operations, each one `bytes-tabulate` over an `at` generator: `invert`, `threshold`, `grayscale`, `hflip`, `vflip`, `crop`, `resize`. Shape-verified: each post states the length only. |
| test | `props.llmll` | `check`/`for-all` properties of `ops` (for example, `hflip` twice is the identity), run by `llmll test`. |

The `at` generators are five modules so that each verifies within the default
solver limits. `ops.blur` is not written yet: a `def` cannot call `blur-at`,
whose body falls back. Still to come: `pnmhdr` and `pnm` (the PNM codec) and
the `main` shell.

## Build order

Leaf first. No `def` calls a `def` in its own module, and each level calls
only lower levels. `verify` on an importer needs each import's sidecar, so
the modules verify one at a time.

    level 0: px geom
    level 1: at-px at-flip at-crop at-resize at-blur
    level 2: ops

## How to run

    ./build.sh --stage 2   # px and geom
    ./build.sh --stage 3   # and the at generators (several minutes)
    ./build.sh --stage 4   # and ops, then llmll test props.llmll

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

`work/` is scratch output and is not tracked.
