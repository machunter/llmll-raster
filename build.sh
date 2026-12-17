#!/bin/sh
# IMAGE-LIB-1: verify the image library leaf first, check its contracts
# against CONTRACTS.md and classify every function (Part D of
# the image-library design,
# https://github.com/machunter/llmll/blob/main/docs/design/image-library-proposal.md).
#
#   ./build.sh --stage 2   px and geom (level L0)
#   ./build.sh --stage 3   the at generators (level L1)
#   ./build.sh --stage 4   the whole-image operations (ops, level L2) and
#                          their properties (props.llmll, llmll test)
#   ./build.sh --stage 5   the PNM codec (pnmhdr, level L1; pnm, level L2)
#                          and the main shell; builds main and cross-checks
#                          it against tools/ref.py on samples/ and on the
#                          hostile headers (edge cases 1, 8 and 9); then
#                          the video shell (the Y4M commands), built and
#                          checked against ffmpeg (tools/y4mff.py exe;
#                          skipped with a message when ffmpeg is not on
#                          PATH, an error when CI is set)
#   ./build.sh --stage y4m the Y4M modules only: the header scans (y4m-hdr,
#                          level L1) and the codec (y4m, level L2), then the
#                          round-trip properties (y4mprops.llmll, llmll
#                          test) and the decode check against ffmpeg
#                          (tools/y4mff.py decode; skipped with a message
#                          when ffmpeg is not on PATH, an error when CI is
#                          set)
#   ./build.sh --stage png the PNG modules with a root file only (PNG-FILTER-1:
#                          pngf, the filter kernels, level L0, each required
#                          covered; pngunf, the reconstruction, level L1,
#                          required shape-verified, then checked against
#                          ffmpeg's PNG files: tools/pngff.py run; skipped
#                          with a message when ffmpeg is not on PATH, an
#                          error when CI is set; the generators at-pngf,
#                          at-avgk and at-avg, level L1, each required
#                          covered, then the generator round trip through
#                          unfilter: pngprops.llmll, llmll test)
#   ./build.sh             every stage (the same as --stage 5; y4m-hdr and
#                          y4m are verified after pnm, then the PNG modules,
#                          before main)
#   ./build.sh --refill [--stage S]
#                          first replays the hole workflow (tools/holes.py
#                          refill y4m-hdr y4m pngf pngunf at-pngf at-avgk
#                          at-avg at-paeth at-paethr pngfilt: holed/ plus fills/, patched in sequence,
#                          must give the root y4m-hdr.llmll, y4m.llmll and
#                          the PNG modules byte for byte), then the stage
#   ./build.sh --mutants [ARGS]
#                          the first 8 mutants of every covered function
#                          and the refutation rate (tools/mutants.py ARGS;
#                          --full runs every covered-function mutant,
#                          --sample the fixed 40-mutant sample). Exits
#                          1 when a mutant of a covered function verifies
#                          and is not in EQUIVALENT.md (a soundness alarm).
#
# Order matters: `verify` on an importer needs each import's
# <module>.llmll.verified.json from an earlier run, so modules verify one at
# a time, leaf first. All verify output goes to work/ (scratch, ignored).
#   level 0: px geom pngf
#   level 1: at-px at-flip at-crop at-resize at-blur pnmhdr y4m-hdr pngunf
#            at-pngf at-avgk at-avg at-paeth at-paethr (at-avg after at-avgk,
#            its import)
#   level 2: ops pnm y4m pngfilt
#   shell:   main, then video (the Y4M commands; a program apart from main
#            because a build's top-level names share one scope, LLMLL.md 8.5,
#            and the PNM and Y4M codecs share names)
# The at generators are five modules so each verifies within the default
# solver limits; no solver limit is raised here (plan amendment 2026-11-30),
# except the modules listed in solver-limits.txt (at-resize; at-paeth since
# PNG-FILTER-2, user decision 2026-12-16).
# blur-at is exempt from the covered target (F1 list): its body falls back,
# so it is classified apart, without --require-covered.
# Every ops function states the length only, so ops is required
# shape-verified. ops.blur is not in this release: a def cannot call the
# unproved blur-at (step 4 BLOCKED for ops.blur only).
# The pnmhdr kernels (is-digit, is-ws, acc-digit) are required covered; the
# scan drivers and every pnm function are required shape-verified (F1); main
# is the shell.
# IMAGE-LIB-2: every stage first checks the hole-workflow skeletons of the
# Y4M modules, before any verify:
#   python3 -I tools/contracts.py --holed y4m-hdr y4m
#                          holed/*.llmll match CONTRACTS.md
#   python3 -I tools/holes.py check y4m-hdr y4m
#                          every body of holed/ is one typed hole ?<fn>-body
#                          of the declared return type
# PNG-FILTER-1 (contracts and skeletons since step 1):
# every stage also checks the skeletons of pngf, at-pngf, at-avgk, at-avg,
# pngunf, at-paeth and pngfilt the same way, and checks their exact posts
# against the Python reference of the PNG filters:
#   python3 -I tools/pngref.py contracts
# The y4m-hdr kernels (is-digit, acc-digit, magic-byte, marker-byte, is-420,
# frame-size) are required covered, its seven scan drivers shape-verified
# (F1), and a function split from a hole (tools/holes.py splits) covered or
# shape-verified. Every y4m function is required shape-verified (F1), and a
# function split from one of its holes covered or shape-verified.
# y4m-hdr.llmll and y4m.llmll are generated by tools/holes.py from holed/ and
# fills/; edit those, not the root files.
# PNG-FILTER-1 (step 2): pngf, the PNG filter kernels (level L0, L7 below), is
# generated the same way (holed/pngf.llmll, fills/pngf.sexp) and every pngf
# function is required covered, through the covered list below. The other
# PNG modules join L7 as their holes are filled.
# PNG-FILTER-1 (step 3): pngunf, the reconstruction (level L1, imports pngf
# only), is generated the same way; unfilter is required shape-verified (F1:
# sequential, like the pnm and y4m decoders), a function split from its hole
# covered or shape-verified. Its bytes are then checked against ffmpeg's
# decode of the PNG files of tools/pngff.py CASES.
# PNG-FILTER-1 (step 4): the per-index generators of filter types 0 to 3,
# at-pngf (none-at, sub-at, up-at), at-avgk (avg-k, the Average kernel) and
# at-avg (avg-at; level L1, after at-avgk), are generated the same way and
# every one is required covered, through the covered list below. With at-avg
# and pngunf built, the round trip of each generator through unfilter runs
# (pngprops.llmll, llmll test; not a library module).
# PNG-FILTER-2: at-paeth (paeth-at, the generator of filter type 4; level
# L1) is generated the same way and required covered. It verifies only with
# its solver-limits.txt line (user decision 2026-12-16), and pngprops checks
# its round trip too.
# PNG-FILTER-2 (whole-image filtering): pngfilt.filter (level L2) tabulates
# the generator of its filter type; for type 4 that is at-paethr.paethr-at
# (level L1), paeth-at's body with a byte-range post (user decision
# 2026-12-17: over paeth-at, bytes-tabulate's obligation T3 gave no verdict in
# 900 s). Both are generated the same way and required shape-verified, not
# covered. pngprops checks filter's round trip for every type and filter type
# 4 against paeth-at; tools/pngff.py filt checks filter's rows against
# ffmpeg's.
set -e
cd "$(dirname "$0")"
# The llmll binary: LLMLL_BIN, else LLMLL, else `llmll` on PATH. It must be
# v0.45.0 or later (`verify --determinacy`).
LLMLL=${LLMLL_BIN:-${LLMLL:-$(command -v llmll || true)}}
if [ -z "$LLMLL" ]; then
  echo "build.sh: no llmll: set LLMLL_BIN (or LLMLL) to a built llmll (v0.45.0 or later), or put llmll on PATH" >&2
  exit 2
fi
export LLMLL
REFILL=
if [ "$1" = "--refill" ]; then
  REFILL=1
  shift
fi
if [ "$1" = "--mutants" ]; then
  shift
  "$LLMLL" version
  exec python3 -I tools/mutants.py "$@"
fi
L0="px geom"
L1="at-px at-flip at-crop at-resize at-blur"
L2="ops"
L5="pnmhdr pnm"
L6="y4m-hdr y4m"
L7="pngf pngunf at-pngf at-avgk at-avg at-paeth at-paethr pngfilt"
STAGE=all
if [ "$1" = "--stage" ]; then
  STAGE=$2
fi
case "$STAGE" in
  2) MODULES="$L0" ;;
  3) MODULES="$L0 $L1" ;;
  4) MODULES="$L0 $L1 $L2" ;;
  5|all) MODULES="$L0 $L1 $L2 $L5 $L6 $L7 main" ;;
  y4m) MODULES="$L6" ;;
  png) MODULES="$L7" ;;
  *) echo "build.sh: unknown stage $STAGE (stages: 2, 3, 4, 5, y4m, png)" >&2; exit 2 ;;
esac
"$LLMLL" version
if [ -n "$REFILL" ]; then
  # shellcheck disable=SC2086
  python3 -I tools/holes.py refill $L6 $L7
fi
# shellcheck disable=SC2086
python3 -I tools/contracts.py $(echo "$MODULES" | sed 's/ main//')
python3 -I tools/contracts.py --holed y4m-hdr y4m
python3 -I tools/holes.py check y4m-hdr y4m
python3 -I tools/contracts.py --holed pngf at-pngf at-avgk at-avg pngunf at-paeth at-paethr pngfilt
python3 -I tools/holes.py check pngf at-pngf at-avgk at-avg pngunf at-paeth at-paethr pngfilt
python3 -I tools/pngref.py contracts
mkdir -p work
rm -rf work/build
mkdir work/build
cp ./*.llmll work/build/
for m in $MODULES; do
  echo "verify: $m"
  lim=$(awk -v m="$m" '$1 == m { $1 = ""; print }' solver-limits.txt)
  [ -n "$lim" ] && echo "solver limits for $m:$lim (solver-limits.txt)"
  # shellcheck disable=SC2086
  ( cd work/build && /usr/bin/time -p "$LLMLL" $lim verify --trust-report --determinacy "$m.llmll" )
done
# The covered list: the modules of MODULES outside at-blur, ops, the codecs
# and main (each of those has its own class check below).
COVERED=
for m in $MODULES; do
  case "$m" in
    at-blur|ops|pnmhdr|pnm|y4m-hdr|y4m|pngunf|at-paethr|pngfilt|main) ;;
    *) COVERED="$COVERED $m" ;;
  esac
done
if [ -n "$COVERED" ]; then
  # shellcheck disable=SC2086
  python3 -I tools/classify.py --require-covered $COVERED
fi
case " $MODULES " in
  *" at-blur "*) python3 -I tools/classify.py at-blur ;;
esac
case " $MODULES " in
  *" ops "*)
    python3 -I tools/classify.py --require-class shape-verified ops
    echo "test: props"
    # The JSON check below decides: every property must pass, none skipped.
    ( cd work/build && "$LLMLL" --json test props.llmll ) > work/props.json || true
    python3 -I -c 'import json, sys
d = json.load(open(sys.argv[1]))
rs = d["results"]
for r in rs:
    print("props:", r["status"], r["description"])
bad = [r for r in rs if r["status"] != "PBTPassed"]
sys.exit(1 if bad or not rs or d["failed"] else 0)' work/props.json
    ;;
esac
case " $MODULES " in
  *" y4m-hdr "*)
    # The Y4M modules of MODULES (y4m only with y4m-hdr, its import).
    Y4=y4m-hdr
    case " $MODULES " in *" y4m "*) Y4="y4m-hdr y4m" ;; esac
    # shellcheck disable=SC2086
    python3 -I tools/classify.py --json $Y4 > work/classify-y4m-hdr.json
    python3 -I -c 'import json, sys
sys.path.insert(0, "tools")
import holes
mods = sys.argv[2:]
want = {}
for f in ("is-digit", "acc-digit", "magic-byte", "marker-byte", "is-420", "frame-size"):
    want["y4m-hdr." + f] = ("covered",)
for f in ("find-lf", "magic-ok", "marker-ok", "find-param", "num-end", "num-val", "field"):
    want["y4m-hdr." + f] = ("shape-verified",)
for f in holes.splits(holes.Path("."), "y4m-hdr"):
    want["y4m-hdr." + f] = ("covered", "shape-verified")
if "y4m" in mods:
    for f in ("y4m-w", "y4m-h", "y4m-fn", "y4m-fd", "header-end", "frame-count", "frame-start",
              "frame", "luma", "dec", "frames-out", "encode"):
        want["y4m." + f] = ("shape-verified",)
    for f in holes.splits(holes.Path("."), "y4m"):
        want["y4m." + f] = ("covered", "shape-verified")
rows = json.load(open(sys.argv[1]))
got = {r["module"] + "." + r["function"]: r["class"] for r in rows}
bad = 0
for k, v in sorted(got.items()):
    print(k, v)
    if v not in want.get(k, ()):
        print("classify: " + k + " is " + v + ", want " + " or ".join(want.get(k, ("(not a " + k.split(".")[0] + " function)",))))
        bad += 1
missing = sorted(set(want) - set(got))
print("classify: missing", missing) if missing else None
sys.exit(1 if bad or missing else 0)' work/classify-y4m-hdr.json $Y4
    ;;
esac
case " $MODULES " in
  *" y4m "*)
    echo "test: y4mprops"
    # The JSON check below decides: every round-trip property must pass,
    # none skipped, at least the four of y4mprops.llmll.
    ( cd work/build && "$LLMLL" --json test y4mprops.llmll ) > work/y4mprops.json || true
    python3 -I -c 'import json, sys
d = json.load(open(sys.argv[1]))
rs = d["results"]
for r in rs:
    print("props:", r["status"], r["description"])
bad = [r for r in rs if r["status"] != "PBTPassed"]
sys.exit(1 if bad or len(rs) < 4 or d["failed"] else 0)' work/y4mprops.json
    if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
      rm -rf work/y4mff
      python3 -I tools/y4mff.py decode work/build work/y4mff
    else
      echo "y4mff: skipped: no ffmpeg on PATH"
      if [ -n "$CI" ]; then exit 1; fi
    fi
    ;;
esac
case " $MODULES " in
  *" pngunf "*)
    # unfilter shape-verified (F1), a split function covered or shape-verified.
    python3 -I tools/classify.py --json pngunf > work/classify-pngunf.json
    python3 -I -c 'import json, sys
sys.path.insert(0, "tools")
import holes
want = {"pngunf.unfilter": ("shape-verified",)}
for f in holes.splits(holes.Path("."), "pngunf"):
    want["pngunf." + f] = ("covered", "shape-verified")
rows = json.load(open(sys.argv[1]))
got = {r["module"] + "." + r["function"]: r["class"] for r in rows}
bad = 0
for k, v in sorted(got.items()):
    print(k, v)
    if v not in want.get(k, ()):
        print("classify: " + k + " is " + v + ", want " + " or ".join(want.get(k, ("(not a pngunf function)",))))
        bad += 1
missing = sorted(set(want) - set(got))
print("classify: missing", missing) if missing else None
sys.exit(1 if bad or missing else 0)' work/classify-pngunf.json
    # unfilter against ffmpeg: the IDAT data of each PNG of tools/pngff.py
    # CASES, reconstructed by pngunf.unfilter, equals ffmpeg's raw decode.
    if command -v ffmpeg >/dev/null 2>&1; then
      rm -rf work/pngff
      python3 -I tools/pngff.py run work/build work/pngff
    else
      echo "pngff: skipped: no ffmpeg on PATH"
      if [ -n "$CI" ]; then exit 1; fi
    fi
    ;;
esac
case " $MODULES " in
  *" pngfilt "*)
    # PNG-FILTER-2: filter and the type-4 generator it tabulates, shape-verified.
    python3 -I tools/classify.py --require-class shape-verified at-paethr pngfilt
    # filter against ffmpeg: every row of each PNG of tools/pngff.py CASES
    # equals the same row of pngfilt.filter with that row's type.
    if command -v ffmpeg >/dev/null 2>&1; then
      rm -rf work/pngff-filt
      python3 -I tools/pngff.py filt work/build work/pngff-filt
    else
      echo "pngff: skipped: no ffmpeg on PATH"
      if [ -n "$CI" ]; then exit 1; fi
    fi
    ;;
esac
case " $MODULES " in
  *" pngfilt "*)
    case " $MODULES " in
      *" pngunf "*)
        echo "test: pngprops"
        # The JSON check below decides: every round-trip property must
        # pass, none skipped, at least the twelve of pngprops.llmll.
        ( cd work/build && "$LLMLL" --json test pngprops.llmll ) > work/pngprops.json || true
        python3 -I -c 'import json, sys
d = json.load(open(sys.argv[1]))
rs = d["results"]
for r in rs:
    print("props:", r["status"], r["description"])
bad = [r for r in rs if r["status"] != "PBTPassed"]
sys.exit(1 if bad or len(rs) < 12 or d["failed"] else 0)' work/pngprops.json
        ;;
    esac
    ;;
esac
case " $MODULES " in
  *" main "*)
    python3 -I tools/classify.py --json pnmhdr pnm main > work/classify-pnm.json
    python3 -I -c 'import json, sys
want = {"pnmhdr.is-digit": "covered", "pnmhdr.is-ws": "covered", "pnmhdr.acc-digit": "covered",
        "pnmhdr.skip-ws": "shape-verified", "pnmhdr.num-end": "shape-verified",
        "pnmhdr.num-val": "shape-verified"}
for f in ("pnm-c", "pnm-w", "pnm-h", "pnm-maxval", "header-end", "payload", "encode"):
    want["pnm." + f] = "shape-verified"
rows = json.load(open(sys.argv[1]))
got = {r["module"] + "." + r["function"]: r["class"] for r in rows}
bad = 0
for k, v in got.items():
    print(k, v)
    if k.startswith("main."):
        bad += v != "shell"
    else:
        bad += want.get(k) != v
missing = sorted(set(want) - set(got))
print("classify: missing", missing) if missing else None
sys.exit(1 if bad or missing or not any(k.startswith("main.") for k in got) else 0)' work/classify-pnm.json
    echo "build: main"
    rm -rf work/main-build
    ( cd work/build && /usr/bin/time -p "$LLMLL" build main.llmll -o ../main-build )
    EXE=$(cd work/main-build && stack path --local-install-root)/bin/main
    echo "executable: $EXE"
    rm -rf work/samples work/cross work/edge
    python3 -I tools/ref.py samples work/samples
    for f in samples/*; do cmp "$f" "work/samples/$(basename "$f")"; done
    python3 -I tools/ref.py check "$EXE" samples work/cross
    python3 -I tools/ref.py edgecheck "$EXE" work/edge
    # The second shell, video (the Y4M commands; it imports y4m-hdr and y4m
    # only): verified after y4m, every function shell, then built.
    echo "verify: video"
    ( cd work/build && /usr/bin/time -p "$LLMLL" verify --trust-report --determinacy video.llmll )
    python3 -I tools/classify.py --require-class shell video
    echo "build: video"
    rm -rf work/video-build
    ( cd work/build && /usr/bin/time -p "$LLMLL" build video.llmll -o ../video-build )
    VIDEO_EXE=$(cd work/video-build && stack path --local-install-root)/bin/video
    echo "executable: $VIDEO_EXE"
    # The Y4M commands end to end: y4m-frame, y4m-luma and y4m-encode of the
    # video executable against ffmpeg (skipped with a message when ffmpeg is
    # not on PATH, an error when CI is set).
    if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
      rm -rf work/y4mff-exe
      python3 -I tools/y4mff.py exe "$VIDEO_EXE" work/y4mff-exe
    else
      echo "y4mff: exe skipped: no ffmpeg on PATH"
      if [ -n "$CI" ]; then exit 1; fi
    fi
    ;;
esac
