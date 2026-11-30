#!/bin/sh
# IMAGE-LIB-1: verify the image library leaf first, check its contracts
# against CONTRACTS.md and classify every function (Part D of
# docs/design/image-library-proposal.md).
#
#   ./build.sh --stage 2   px and geom (level L0)
#   ./build.sh             every stage written so far
#
# Order matters: `verify` on an importer needs each import's
# <module>.llmll.verified.json from an earlier run, so modules verify one at
# a time, leaf first. All verify output goes to work/ (scratch, ignored).
#   level 0: px geom
set -e
cd "$(dirname "$0")"
LLMLL=${LLMLL_BIN:-${LLMLL:-$(cd ../../compiler && stack path --local-install-root)/bin/llmll}}
export LLMLL
STAGE=2
if [ "$1" = "--stage" ]; then
  STAGE=$2
fi
case "$STAGE" in
  2) MODULES="px geom" ;;
  *) echo "build.sh: unknown stage $STAGE (stages so far: 2)" >&2; exit 2 ;;
esac
"$LLMLL" version
python3 -I tools/contracts.py $MODULES
mkdir -p work
rm -rf work/build
mkdir work/build
cp ./*.llmll work/build/
for m in $MODULES; do
  echo "verify: $m"
  ( cd work/build && /usr/bin/time -p "$LLMLL" verify --trust-report --determinacy "$m.llmll" )
done
# shellcheck disable=SC2086
python3 -I tools/classify.py --require-covered $MODULES
