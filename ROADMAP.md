# Roadmap

## Next

### PNG-FILTER-2: whole-image filtering

`pngfilt.filter` has a contract in `CONTRACTS.md` and a holed skeleton, but
no fill. While PNG-FILTER-1 was planned, a `filter` that tabulates over
`paeth-at` gave no verdict in 900 s (417 to 545 MB): a time cost, not a
memory one. Next: fill `filter` through the hole workflow, with a
`solver-limits.txt` line only if it needs one (a user decision, cell L11),
and add the `filter` round trip for all five types. The llmll rows are
`IMAGE-SOLVER-MEM-1` and its tabulate row.

The Paeth half is done (see Done, PNG-FILTER-2: Paeth).

### Reconstruction in linear time

`pngunf.unfilter` writes each byte with a functional `bytes-set`, a copy of
the buffer per byte, so its run time grows with the square of the raster's
size. Measured on the first fill: 280 bytes in 2 s, 2328 bytes in 146 s, and
a 64x48 rgb24 image (9264 bytes) over 1800 s (`tools/pngff.py cost`). Real
images need reconstruction in one pass per row, and inflate before that.

### Y4M encode in linear time

`y4m.frames-out` builds the output by recursion, one level per frame, each
level concatenating its frame onto the rest, so encode time grows faster than
the frame count. Measured with the built `video` on 320x240 frames: 200
frames in 0.25 s, 800 frames in 2.8 s (four times the frames, eleven times
the time). Fine for short clips. A long stream needs the frames written in
one pass, for example the whole output as one `bytes-tabulate` over a
per-index generator, as the `ops` functions are built.

### One command line

`image` (PNM) and `video` (Y4M) are two programs only because llmll puts a
build's top-level names in one scope (see the table below, MOD-3). When that
lands, merge them into one `image` program.

## Done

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
| `IMAGE-SOLVER-MEM-1` | `at-resize` needs `--solver-mem-mb 4096` (`solver-limits.txt`); refuting the L9 `crop-at` mutant needs the same. `at-paeth.paeth-at` does not verify within the default limits (PNG-FILTER-2). | Drop the raised limits from `solver-limits.txt` and L9; fill `paeth-at`. |
| `MOD-3` | A build's top-level names share one scope, so `main` cannot import both codecs (six shared names). | Merge `video` into `image`. |
