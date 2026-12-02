#!/bin/sh
# IMAGE-LIB-1: verify the image library leaf first, check its contracts
# against CONTRACTS.md and classify every function (Part D of
# docs/design/image-library-proposal.md).
#
#   ./build.sh --stage 2   px and geom (level L0)
#   ./build.sh --stage 3   the at generators (level L1)
#   ./build.sh --stage 4   the whole-image operations (ops, level L2) and
#                          their properties (props.llmll, llmll test)
#   ./build.sh             every stage written so far
#
# Order matters: `verify` on an importer needs each import's
# <module>.llmll.verified.json from an earlier run, so modules verify one at
# a time, leaf first. All verify output goes to work/ (scratch, ignored).
#   level 0: px geom
#   level 1: at-px at-flip at-crop at-resize at-blur
#   level 2: ops
# The at generators are five modules so each verifies within the default
# solver limits; no solver limit is raised here (plan amendment 2026-11-30),
# except the modules listed in solver-limits.txt (at-resize only).
# blur-at is exempt from the covered target (F1 list): its body falls back,
# so it is classified apart, without --require-covered.
# Every ops function states the length only, so ops is required
# shape-verified. ops.blur is not in this release: a def cannot call the
# unproved blur-at (step 4 BLOCKED for ops.blur only).
set -e
cd "$(dirname "$0")"
LLMLL=${LLMLL_BIN:-${LLMLL:-$(cd ../../compiler && stack path --local-install-root)/bin/llmll}}
export LLMLL
L0="px geom"
L1="at-px at-flip at-crop at-resize at-blur"
L2="ops"
STAGE=all
if [ "$1" = "--stage" ]; then
  STAGE=$2
fi
case "$STAGE" in
  2) MODULES="$L0" ;;
  3) MODULES="$L0 $L1" ;;
  4|all) MODULES="$L0 $L1 $L2" ;;
  *) echo "build.sh: unknown stage $STAGE (stages so far: 2, 3, 4)" >&2; exit 2 ;;
esac
"$LLMLL" version
# shellcheck disable=SC2086
python3 -I tools/contracts.py $MODULES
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
python3 -I tools/classify.py --require-covered $(echo "$MODULES" | sed 's/ at-blur//; s/ ops//')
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
