# Roadmap

## Next

### PNG-FILTER-1: PNG row filters (a step towards PNG)

Why: the Rust `png` crate, Chromium's PNG decoder since M139, is the natural
comparison for this library, but PNM and Y4M have none of the parts where PNG
decoders go wrong: inflate and the row filters. The filters come first. They
are small integer kernels like `px`, so they can be covered, and they give a
first number for the comparison. Inflate is a separate, later item.

The filters (PNG spec, section 9). `a` is the byte `bpp` to the left, `b` the
byte above, `c` the byte above and to the left. Each is 0 off the image's
edge. `bpp` is the bytes per complete pixel, at least 1.

| Type | Name | Predictor |
|---|---|---|
| 0 | None | 0 |
| 1 | Sub | `a` |
| 2 | Up | `b` |
| 3 | Average | `(a + b) / 2`, rounded down |
| 4 | Paeth | the one of `a`, `b`, `c` nearest `a + b - c`, ties in that order |

Filtering computes `x - pred` mod 256 from raw bytes. Reconstruction (unfilter)
computes `x + pred` mod 256, where `a` and `c` are already reconstructed.

Modules (contracts in `CONTRACTS.md`, skeletons in `holed/`; step 1 done):

- **`pngf` (L0), kernels, target covered.** `paeth-v`, `avg-v`, `filt-v`
  and `recon-v` (mod 256, always of a nonnegative dividend). Paeth's
  distances simplify: `|p - a| = |b - c|`, `|p - b| = |a - c|`,
  `|p - c| = |a + b - 2c|`. No `pred-v`: no def may call a def of its own
  module, so the dispatch on the filter type lives in the callers.
- **`at-pngf` (L1), filter generators, target covered.** `none-at`,
  `sub-at`, `up-at`, `avg-at`: byte `i` of the filtered stream (one type
  byte, then the row) from the raw raster, one filter type on every row.
  Every input is a raw byte, so filtering is a `bytes-tabulate` over a
  per-index generator, the same shape as the `at` modules. The edges fold
  into the posts: on the first row the predictor of Paeth is `a`, in the
  first `c` columns it is `b`.
- **`at-paeth` (L1), `paeth-at`, target covered.** Its own module: its post
  is the largest of the item, and the `at` modules showed that one module per
  heavy generator keeps each within the default solver limits.
- **`pngfilt` (L2).** `filter` (a `bytes-tabulate` over the generator of
  `ft`, shape-verified, like `ops`) and `unfilter` (`def-shell`,
  shape-verified, F1). Unlike filtering, reconstruction is sequential: Sub,
  Average and Paeth read the reconstructed byte to the left. Expect
  `unfilter` to be the hard hole, and possibly a `refine` into a per-row
  function. A type byte above 4 gives no bytes.

`tools/pngref.py` is the Python reference of the filters. `pngref.py
contracts` evaluates every exact post on it: each must hold on the reference
byte and fail on wrong ones (tests P3, P4).

The question this item answers: under the default solver limits, does the
per-index generator verify with an exact post, and does reconstruction verify
at all? That says whether the parts of PNG past the header are in reach.

Plan, as for IMAGE-LIB-2: contracts in `CONTRACTS.md` first, then a holed
skeleton, then agent fills with `tools/holes.py`, logged in `fills/`.

Checks, with no new dependency:

- Oracle: PngSuite images (each filter type, `bpp` 1 to 8, widths 1 to 3).
  Python's `zlib` inflates the IDAT data, `png-unfilter` reconstructs it, and
  the result must match ffmpeg's decode (`-f rawvideo`) byte for byte. A
  round trip, `filt-at` then `png-unfilter`, must be the identity
  (`check`/`for-all` in a props module).
- Mutants of the covered kernels join the `RATE.json` sample. Paeth's tie
  order is where equivalent mutants are most likely, and where the post is
  most likely to be too weak.
- Report covered share, refutation rate and decode speed beside the `png`
  crate's (a short Rust bench, outside CI).

Out of scope: inflate, CRC-32, Adam7 interlacing, palettes, 16-bit samples,
APNG.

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
