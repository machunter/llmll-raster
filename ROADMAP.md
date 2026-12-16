# Roadmap

## Next

### PNG-FILTER-2: Paeth and whole-image filtering

`at-paeth.paeth-at` (filter type 4) and `pngfilt.filter` have contracts in
`CONTRACTS.md` and holed skeletons, but no fill. Under the default solver
limits (2048 MB, 120 s), every try of `paeth-at` stopped at liquid-fixpoint's
memory limit (about 2.2 GB after 87 to 93 s), and so does the constant body
`4`: the cost is the post's, not a body's. With raised limits (16384 MB,
1500 s) the planning body verified exact in 791 s at 6.27 GB, and three
splits of the body each stopped at the default. A `filter` that tabulates
over `paeth-at` gave no verdict in 900 s. The evidence is in
`fills/hole-log.jsonl` and `fills/HOLES.md`; the llmll row is
`IMAGE-SOLVER-MEM-1`. Ways forward: a Paeth contract the solver can handle
within the defaults (a contract change, so a design decision first), a
`solver-limits.txt` line, or a compiler change. Then fill `pngfilt.filter`
and add the `filter` round trip for all five types.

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
- **Paeth: no**, see PNG-FILTER-2.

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
