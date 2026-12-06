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
#                          hostile headers (edge cases 1, 8 and 9)
#   ./build.sh             every stage (the same as --stage 5)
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
#   level 0: px geom
#   level 1: at-px at-flip at-crop at-resize at-blur pnmhdr
#   level 2: ops pnm
#   shell:   main
# The at generators are five modules so each verifies within the default
# solver limits; no solver limit is raised here (plan amendment 2026-11-30),
# except the modules listed in solver-limits.txt (at-resize only).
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
if [ "$1" = "--mutants" ]; then
  shift
  "$LLMLL" version
  exec python3 -I tools/mutants.py "$@"
fi
L0="px geom"
L1="at-px at-flip at-crop at-resize at-blur"
L2="ops"
L5="pnmhdr pnm main"
STAGE=all
if [ "$1" = "--stage" ]; then
  STAGE=$2
fi
case "$STAGE" in
  2) MODULES="$L0" ;;
  3) MODULES="$L0 $L1" ;;
  4) MODULES="$L0 $L1 $L2" ;;
  5|all) MODULES="$L0 $L1 $L2 $L5" ;;
  *) echo "build.sh: unknown stage $STAGE (stages: 2, 3, 4, 5)" >&2; exit 2 ;;
esac
"$LLMLL" version
# shellcheck disable=SC2086
python3 -I tools/contracts.py $(echo "$MODULES" | sed 's/ main//')
python3 -I tools/contracts.py --holed y4m-hdr y4m
python3 -I tools/holes.py check y4m-hdr y4m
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
# shellcheck disable=SC2086
python3 -I tools/classify.py --require-covered $(echo "$MODULES" | sed 's/ at-blur//; s/ ops//; s/ pnmhdr pnm main//')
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
    ;;
esac
