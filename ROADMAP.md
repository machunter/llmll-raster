# Roadmap

## Next

### IMAGE-LIB-2: Y4M modules

The library reads and writes PNM only. The design's module table
([image-library-proposal.md](https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md)
Rev 4b, Part A) also lists two Y4M modules:

- `y4m-hdr` (level 1): byte-level header scans with `decreases` and the
  9-digit cap, reusing the core of llmll's
  [`examples/y4m`](https://github.com/machunter/llmll/tree/main/examples/y4m),
  which verifies 29 of 29 core functions (measured on llmll 0.41.1). Whether
  those posts are exact has not been measured.
- `y4m` (level 2): decode and encode as offsets and slices, negative sentinel
  errors, the size check first.

**How it is built.** Unlike the PNM half, the Y4M modules are built with
LLMLL's agent workflow: typed holes, and a swarm of agents filling them
(`llmll holes`, `checkout`, `patch`, `refine`). Contracts go into
`CONTRACTS.md` first, then a skeleton whose bodies are typed holes, then the
fills. The `holed/` and `fills/` layout of `examples/y4m` and
[`examples/netpbm-swarm`](https://github.com/machunter/llmll/tree/main/examples/netpbm-swarm)
is the precedent.

**Done when:**
- `build.sh` verifies both modules, leaf first, under the default solver limits.
- They are classified as the PNM modules are: per-byte kernels covered; scan
  drivers, decode and encode shape-verified and exempt in `tools/ratchet.py`.
- `COVERED.json` lists them, their covered functions join the mutant sample,
  and `RATE.json` is re-measured.
- The pinned test count in `.github/workflows/ci.yml` is raised.
- The holed skeleton and the fills are kept in the repository, so the hole
  workflow can be replayed.

## Waiting on the compiler

These are filed in the [llmll roadmap](https://github.com/machunter/llmll/blob/main/docs/compiler-team-roadmap.md).
Each one unblocks something here.

| llmll row | Effect here | When it lands |
|---|---|---|
| `BLUR-PRODUCT-LIMIT-1` | `blur-at` falls back: the product check refuses its nine-read contract. | Make `blur-at` covered, then write `ops.blur`. |
| `TABULATE-RESULT-LEN-1` | A one-byte-short `bytes-tabulate` under a length post falls back instead of being refuted (fail-safe). | Tighten test cell L16 to expect `refuted`. |
| `IMAGE-SOLVER-MEM-1` | `at-resize` needs `--solver-mem-mb 4096` (`solver-limits.txt`); refuting the L9 `crop-at` mutant needs the same. | Drop the raised limits from `solver-limits.txt` and L9. |
