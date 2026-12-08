# Roadmap

## Next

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
| `IMAGE-SOLVER-MEM-1` | `at-resize` needs `--solver-mem-mb 4096` (`solver-limits.txt`); refuting the L9 `crop-at` mutant needs the same. | Drop the raised limits from `solver-limits.txt` and L9. |
| `MOD-3` | A build's top-level names share one scope, so `main` cannot import both codecs (six shared names). | Merge `video` into `image`. |
