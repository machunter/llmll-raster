# Roadmap

## Next

### PNG reconstruction, the rest of the copying

`pngunf` still builds a row with one `bytes-set` per byte, and `unf-chain`
joins the rows one `bytes-concat` at a time. Y4M-ENCODE-1 measured the join's
copying at about 3% of the time at 1280x960, so the per-byte row build is the
larger part. A list-built row would be linear, but llmll 0.48.0 refuses
`list-prepend` in a verified body (body-outside-fragment).

### One command line

`image` (PNM) and `video` (Y4M) are two programs only because llmll puts a
build's top-level names in one scope (see the table below, MOD-3). When that
lands, merge them into one `image` program.

## Done

### Y4M-ENCODE-1: Y4M encode in linear time

`y4m.frames-out` now calls a new split function, `frames-tree`, which joins
the frames in a balanced tree instead of one frame onto the rest (round
`frames-out-r2`, by the lead). The output is byte for byte the same.
`tools/y4mff.py cost` times the built `video` and compares its output with
ffmpeg and, with `--against`, with another tree:

| Frames (320x240) | Before | After |
|---|---|---|
| 200 | 0.55 s | 0.05 s |
| 800 | 2.13 s | 0.14 s |
| 3200 | 38.9 s | 0.53 s |

A single `bytes-tabulate` over the output also verifies, but was measured
about five times slower than the old code at 800 frames, so it was not used.
`cost --linear` (run by `tests/test_y4m_encode_linear_built.py`) fails when
3200 frames take more than twice the proportional share of 800.

The same item closed the two findings of an adversary attack on PNG-RECON-1:

- `unfilter`'s Paeth tie order is now tested (`tests/test_paeth_tie_unfilter.py`,
  `tests/test_paeth_near_tie_unfilter.py`). Before, two tie-order mutants of
  `unf-one` verified and passed every test.
- `unf-join` is now `unf-chain` (round `unfilter-r7`), whose `pre` ties the row
  offset to the row number and the row above to the filtered stream. `verify`
  again refutes a wrong row stride or a wrong row hand-off, which it did not
  after PNG-RECON-1. That is with z3 4.15.4. CI's z3 4.8.12 cannot decide the
  product in the `pre`, so there the wrong wiring falls back to "assumed, not
  proved" instead: still not proved, and `tests/test_y4m_encode_1.py` E4
  accepts either verdict. The order of the rows and the first row's `prev` are
  still caught by the tests only. `pngunf` now verifies in about 22 to 26 s,
  up from about 12 s.

40 of 121 functions are covered; the mutant rate is unchanged (308 of 309).

### PNG-RECON-1: reconstruction row by row

`pngunf` is filled again (round `unfilter-r6`, by the lead, every node on the
first patch). `unf-join` (now `unf-chain`, Y4M-ENCODE-1) reconstructs each row with `unf-one` in a buffer of
its own, from the filtered row and the row above, and joins the rows with
`bytes-concat`; `unf-fit` gives no bytes unless the result is the whole
raster. A byte write now copies one row, not the raster. `unf-one`'s post
fixes every byte of types 0 to 2, as `unf-row`'s did (the store mutants of
`tests/test_png_filter_1_adv4.py` are still refuted). It verifies in about
11 s at the default limits; all four functions are shape-verified.

- Built code, rgb24 Paeth (`tools/pngff.py cost`, which now times the code
  `llmll build` generates):

  | Image | Filtered bytes | Before | After |
  |---|---|---|---|
  | 64x48 | 9,264 | 0.008 s | 0.004 s |
  | 320x240 | 230,640 | 1.5 s | 0.09 s |
  | 640x480 | 922,080 | 23 s | 0.39 s |
  | 1280x960 | 3,687,360 | 411 s | 1.9 s |

- The earlier entry's numbers (64x48 over 1800 s) came from `llmll test`,
  which runs a check in llmll's evaluator once per sample, not from built
  code. `cost` used it until this change.
- Not strictly linear: a row is still built by one `bytes-set` per byte, and
  the rows by one `bytes-concat` each. A list-built row would be linear, but
  llmll 0.48.0 refuses `list-prepend` in a verified body (body-outside-fragment).

### PNG-FILTER-2: whole-image filtering

`pngfilt.filter` is filled and shape-verified (its post is the length, as
`ops`): one `bytes-tabulate` over the generator of the filter type.

- Over `at-paeth.paeth-at`, `filter` gives no verdict: 900 s at about
  440 MB for the type-4 branch alone, while types 0 to 3 verify in 6 s.
  `bytes-tabulate`'s obligation T3 (the generator's post implies a byte) is
  stated with the generator's whole post, one 640 KB formula for
  `paeth-at`, and stating the range first in that post does not help.
- So type 4 tabulates `at-paethr.paethr-at`: `paeth-at`'s pre and body,
  word for word, with the post `0 <= result <= 255` (user decision
  2026-12-17). It verifies in about 1 s, `filter` in about 6 s, at the
  default limits. `tools/ratchet.py` exempts it by name, and puts `pngfilt`
  outside the target with `ops`.
- What `paethr-at` computes is stated by `paeth-at`'s post and tied to it by
  tests, not by proof: cell W1 checks that the two bodies are the same,
  `pngprops` checks `filter` against the tabulate of each type's exact
  generator (and its round trip through `unfilter`, every type), and
  `tools/pngff.py filt` checks every row of ffmpeg's 18 PNG files against
  `filter` with that row's type (32 checks, types 0 to 4).
- Both holes were filled by the lead, not a subagent, each on the first
  attempt.

40 of 119 functions are covered (the two new ones are shape-verified); the
mutant rate is unchanged (neither is in the covered target).

### PNG-FILTER-2: Paeth

The Paeth filter generator `at-paeth.paeth-at` (filter type 4) is covered.
It stops at the default solver limits with any body, the constant `4`
included, because the cost is its post's; on a quiet machine the PNG-FILTER-1
r2 body verifies exact in 185 s at a 3.03 GB peak. So:

- `solver-limits.txt` gives `at-paeth` 6144 MB and 900 s (user decision
  2026-12-16, cell L11), about twice the memory and five times the time
  measured, and `tools/holes.py` now passes a module's limits to every
  verify, patch and refine of that module.
- The fill is the r2 body of agent k01r2, tried again in sandbox
  `paeth-at-r3` (PatchSuccess, 186 s, 3.05 GB with another loop running);
  `build.sh --refill` replays it byte for byte, and without the limits line
  the replay stops at the solver's limit (cell Q2L).
- It equals `tools/pngref.py` at every index of the 33 test rasters, and
  `pngprops` round-trips type 4 through `unfilter`.
- `tools/mutants.py` mutates `at-paeth` (it had a fixed module list without
  it). Of the first 8 mutants, 7 are refuted and one, a guard that differs
  only where both branches give index 0, is equivalent (`EQUIVALENT.md`).

40 of 117 functions are covered; `RATE.json` is 308 of 309 non-equivalent
mutants refuted (11 equivalent); the pinned test count is 484. Each Paeth
verify takes about 3 GB and three minutes, so CI is about an hour longer.

### PNG-FILTER-1: PNG row filters

The PNG row filters (PNG specification, section 9, 8-bit, `bpp = c`), built
through LLMLL's typed holes, one agent per hole (README, "The hole
workflow"). The question was whether, under the default solver limits, a
per-index filter generator verifies with an exact post, and whether
reconstruction verifies at all:

- **Filter types 0 to 3: yes.** `pngf`'s four kernels and the generators
  `none-at`, `sub-at`, `up-at` and `avg-at` (with the kernel `avg-k`) are
  covered and match the Python reference `tools/pngref.py` byte for byte.
  The generator modules verify in 15 s or less.
- **Reconstruction: yes.** `pngunf.unfilter` verifies (shape-verified, F1) in
  about 21 s, and its split functions fix every byte of types 0 to 2. It
  equals `pngref` and ffmpeg's decode of 18 PNG files (`tools/pngff.py`), and
  `pngprops` round-trips types 0 to 3 through it.
- **Paeth: no** at the default limits; done in PNG-FILTER-2 with raised ones.

Changed from the first design: the PNG modules take the row length `s` in
place of `w` (with `w`, `sub-at` alone needed more than 2048 MB), Average is
split into `at-avgk` and `at-avg`, and `unfilter` is in its own module,
`pngunf`. The oracle is ffmpeg's PNG files, not PngSuite. 39 of 116 functions
are covered (30 before); `RATE.json` is 301 of 302 non-equivalent mutants
refuted (10 equivalent); CI builds llmll v0.48.0, and the pinned test count is
476. The `png` crate comparison waits for Paeth and inflate.

### IMAGE-LIB-2: Y4M modules

`y4m-hdr` (level 1) and `y4m` (level 2), built through LLMLL's typed holes,
one agent per hole (README, "The hole workflow"):

- `build.sh` verifies both modules, leaf first, under the default solver
  limits, and `build.sh --refill` replays the hole workflow from `holed/`
  and `fills/`.
- Classified as the PNM modules are: the six `y4m-hdr` kernels and the two
  exact split functions of `y4m` are covered; the scan drivers, decode and
  encode are shape-verified and exempt in `tools/ratchet.py` (F1). 30 of 104
  functions are covered (22 before).
- `COVERED.json` lists them, their covered functions joined the mutant
  sample, and `RATE.json` was re-measured: 230 of 231 non-equivalent mutants
  refuted (8 equivalent, listed in `EQUIVALENT.md`).
- Checked against ffmpeg: decode, and the `video` executable end to end. CI
  installs ffmpeg, and the pinned test count is 376.

## Waiting on the compiler

These are filed in the [llmll roadmap](https://github.com/machunter/llmll/blob/main/docs/compiler-team-roadmap.md).
Each one unblocks something here.

| llmll row | Effect here | When it lands |
|---|---|---|
| `BLUR-PRODUCT-LIMIT-1` | `blur-at` falls back: the product check refuses its nine-read contract. | Make `blur-at` covered, then write `ops.blur`. |
| `TABULATE-RESULT-LEN-1` | A one-byte-short `bytes-tabulate` under a length post falls back instead of being refuted (fail-safe). | Tighten test cell L16 to expect `refuted`. |
| `IMAGE-SOLVER-MEM-1` | `at-resize` needs `--solver-mem-mb 4096` (`solver-limits.txt`); refuting the L9 `crop-at` mutant needs the same. `at-paeth.paeth-at` does not verify within the default limits (PNG-FILTER-2), and `bytes-tabulate` over it gives no verdict in 900 s. | Drop the raised limits from `solver-limits.txt` and L9; tabulate `paeth-at` in `pngfilt.filter` and remove `at-paethr`. |
| `MOD-3` | A build's top-level names share one scope, so `main` cannot import both codecs (six shared names). | Merge `video` into `image`. |
