#!/bin/sh
# IMAGE-LIB-1: verify the image library leaf first, check its contracts
# against CONTRACTS.md and classify every function (Part D of
# docs/design/image-library-proposal.md).
#
#   ./build.sh --stage 2   px and geom (level L0)
#   ./build.sh --stage 3   the at generators (level L1)
#   ./build.sh             every stage written so far
#
# Order matters: `verify` on an importer needs each import's
# <module>.llmll.verified.json from an earlier run, so modules verify one at
# a time, leaf first. All verify output goes to work/ (scratch, ignored).
#   level 0: px geom
#   level 1: at-px at-flip at-crop at-resize at-blur
# The at generators are five modules so each verifies within the default
# solver limits; no solver limit is raised here (plan amendment 2026-11-30),
# except the modules listed in solver-limits.txt (at-resize only).
# blur-at is exempt from the covered target (F1 list): its body falls back,
# so it is classified apart, without --require-covered.
set -e
cd "$(dirname "$0")"
LLMLL=${LLMLL_BIN:-${LLMLL:-$(cd ../../compiler && stack path --local-install-root)/bin/llmll}}
export LLMLL
L0="px geom"
L1="at-px at-flip at-crop at-resize at-blur"
STAGE=all
if [ "$1" = "--stage" ]; then
  STAGE=$2
fi
case "$STAGE" in
  2) MODULES="$L0" ;;
  3|all) MODULES="$L0 $L1" ;;
  *) echo "build.sh: unknown stage $STAGE (stages so far: 2, 3)" >&2; exit 2 ;;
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
python3 -I tools/classify.py --require-covered $(echo "$MODULES" | sed 's/ at-blur//')
case " $MODULES " in
  *" at-blur "*) python3 -I tools/classify.py at-blur ;;
esac
