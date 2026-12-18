"""The image library's two CI ratchets (Part D of the image-library design).

    python3 -I tools/ratchet.py [--dir DIR] [--work DIR] [--summary FILE]
                                [--markdown FILE] [--modules MODULE ...]

1. **Covered set.** Classifies every library module from the compiler, on
   every run (tools/classify.py: `llmll --json verify --trust-report
   --determinacy`, leaf first, in DIR/work/ratchet). COVERED.json is the
   reviewed baseline the classes are compared with, never an input to the
   classifier. The ratchet fails (exit 1) when:

   * a function COVERED.json lists as `covered` is missing, or is not covered;
   * a core function outside `ops` is not covered, unless F1 exempts it
     (below). Listing it in COVERED.json with a non-covered class does not
     exempt it; only the lists in this file do.

   Every class that differs from COVERED.json is printed as the baseline
   diff, failing or not. A function newly covered is printed as one to add.

2. **Refutation rate.** Reads the summary `build.sh --mutants` wrote
   (default DIR/work/mutants-summary.json) and compares it with RATE.json.
   It fails (exit 1) when the summary's mode is not RATE.json's mode (the
   default sample, plan amendment 2026-12-03 (b)), when the summary is of a
   `--only` run (a subset, whatever its mode), or when the rate falls:
   refuted / non-equivalent below RATE.json's, compared as fractions. The
   outcome counts of both are printed, so a fall can be traced to
   resource-limit stops (R6).

F1 (user decision 2026-11-29) and the step-3 amendment (2026-11-30) exempt
from the covered target: every function of `pnm`, the pnmhdr scan drivers
and `blur-at`. IMAGE-LIB-2 adds the seven y4m-hdr scan drivers (find-lf,
magic-ok, marker-ok, find-param, num-end, num-val, field), by the same F1
reasoning: an exact post would need a quantifier over the bytes they scan,
and every function of `y4m` (the Y4M codec), by the F1 reasoning of `pnm`:
an exact post of a decoder would also call an imported `def` in a post
(POST-CALL-XMOD-1). PNG-FILTER-1 adds every function of `pngunf` (the PNG
reconstruction, `unfilter`), by the same reasoning: an exact post of a
decoder needs a sequential definition or an imported `def` in a post.
`y4mprops` (the round-trip properties of y4m) and, PNG-FILTER-1,
`pngprops` (the round trip of the PNG filter generators through `unfilter`)
are not library modules. A function split from a hole by the hole workflow (`tools/holes.py splits`,
read from `fills/<module>.sexp` of the source directory) takes its parent's
exemption: the split part of an F1 driver is F1 too. `ops` is outside the
target and `main` is the shell; `video` (IMAGE-LIB-2) is the
second shell, the Y4M commands, apart from `main` because a build's top-level
names share one scope (LLMLL.md 8.5). PNG-FILTER-2 puts `pngfilt` (the whole-image
filter, L2, shape-verified by design as `ops`) outside the target, and exempts
`at-paethr.paethr-at` (user decision 2026-12-17): the generator `pngfilt.filter`
tabulates for filter type 4, with `at-paeth.paeth-at`'s body and a byte-range post,
since `bytes-tabulate` over the exact `paeth-at` gave no verdict in 900 s; its
exact statement is `paeth-at`'s, which stays covered. A new function of `pnm`, `y4m` or `pngunf` is exempt; a new
function anywhere else outside `ops` must be covered, or listed here by a
reviewed edit.

A full run compares the classes with the whole of COVERED.json, so a covered
function of a deleted or renamed module fails as missing. With `--modules`,
only those modules are classified and compared, and the
output says the check is partial. CI never passes it. Exit 2 on a tool
error (a verify that gives no report, a missing or unreadable summary).
The llmll binary comes from LLMLL_BIN, else LLMLL, else `llmll` on PATH.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classify  # noqa: E402
import holes  # noqa: E402

HERE = Path(__file__).resolve().parent.parent

# Sources in DIR that are not library modules: the PBT properties of step 4
# and, IMAGE-LIB-2, the y4m round-trip properties; PNG-FILTER-1, the round
# trip of the PNG filter generators through unfilter.
NOT_LIBRARY = {"props", "y4mprops", "pngprops"}
# Outside the covered target: ops (L2, shape-verified by design), main (shell)
# and, IMAGE-LIB-2, video (the second shell, the Y4M commands); PNG-FILTER-2,
# pngfilt (the whole-image filter, L2, shape-verified by design as ops).
OUTSIDE = {"ops", "main", "video", "pngfilt"}
# F1 and the 2026-11-30 amendment: exempt from the covered target.
# PNG-FILTER-1: pngunf (the PNG reconstruction), a decoder too.
F1_MODULES = {"pnm", "y4m", "pngunf"}
F1_FUNCTIONS = {"pnmhdr.skip-ws", "pnmhdr.num-end", "pnmhdr.num-val", "at-blur.blur-at",
                # IMAGE-LIB-2: the y4m-hdr scan drivers (F1 reasoning).
                "y4m-hdr.find-lf", "y4m-hdr.magic-ok", "y4m-hdr.marker-ok", "y4m-hdr.find-param",
                "y4m-hdr.num-end", "y4m-hdr.num-val", "y4m-hdr.field",
                # PNG-FILTER-2 (user decision 2026-12-17): paeth-at's body with a
                # byte-range post, the generator pngfilt.filter tabulates (not F1:
                # the cost of bytes-tabulate's obligation T3 over paeth-at's post).
                "at-paethr.paethr-at"}


def library_modules(src: Path) -> list[str]:
    return sorted(p.name[: -len(".llmll")] for p in src.glob("*.llmll")
                  if p.name[: -len(".llmll")] not in NOT_LIBRARY)


def exempt(name: str, src: Path = HERE) -> bool:
    """True when F1 (or OUTSIDE) exempts `name` from the covered target. A
    split function (holes.splits of `src`) is exempt when its parent is."""
    module = name.split(".", 1)[0]
    if module in OUTSIDE | F1_MODULES or name in F1_FUNCTIONS:
        return True
    parent = holes.splits(Path(src), module).get(name.split(".", 1)[-1])
    return parent is not None and exempt(f"{module}.{parent[0]}", src)


def check_classes(measured: dict[str, str], baseline: dict[str, str],
                  modules: set[str], src: Path = HERE) -> tuple[list[str], list[str]]:
    """(failures, diff lines) of the covered-set ratchet over `modules`."""
    fails, diff = [], []
    base = {k: v for k, v in baseline.items() if k.split(".", 1)[0] in modules}
    for name in sorted(set(base) | set(measured)):
        was, now = base.get(name), measured.get(name)
        if was != now:
            diff.append(f"{name}: {was or '(not listed)'} -> {now or '(missing)'}")
        if was == "covered" and now is None:
            fails.append(f"{name}: covered in COVERED.json and missing from the library")
        elif was == "covered" and now != "covered":
            fails.append(f"{name}: covered in COVERED.json and now {now}")
        elif now is not None and now != "covered" and not exempt(name, src):
            # Listing a function in COVERED.json with a non-covered class does
            # not exempt it: the only exemptions are OUTSIDE and F1 above.
            fails.append(f"{name}: a new core function outside ops and not covered ({now})")
        elif now == "covered" and was != "covered":
            diff.append(f"{name}: newly covered; add it to COVERED.json")
    return fails, diff


def _counts(d: dict) -> str:
    cols = ("refuted", "fallback", "resource-limit", "verified", "dropped")
    return ", ".join(f"{d.get(c, 0)} {c}" for c in cols)


def check_rate(summary: dict, rate: dict) -> tuple[list[str], list[str]]:
    """(failures, info lines) of the refutation-rate ratchet."""
    fails, info = [], []
    got_r, got_n = summary["rate"]["refuted"], summary["rate"]["non_equivalent"]
    want_r, want_n = rate["refuted"], rate["non_equivalent"]
    info.append(f"rate: RATE.json {want_r}/{want_n} ({_counts(rate['covered'])}), mode {rate['mode']}")
    info.append(f"rate: this run {got_r}/{got_n} ({_counts(summary.get('covered') or {})}),"
                f" mode {summary.get('mode')}")
    if summary.get("only") is not None:
        fails.append(f"rate: the summary is of a --only run ({' '.join(summary['only'])}), not the default sample;"
                     " run build.sh --mutants with no --only")
        return fails, info
    if summary.get("modules") or summary.get("disabled_operators"):
        what = (f"modules {' '.join(summary['modules'])}" if summary.get("modules")
                else f"operators {' '.join(map(str, summary['disabled_operators']))} disabled")
        fails.append(f"rate: the summary is of a subset run ({what}), not the default sample;"
                     " run build.sh --mutants with no arguments")
        return fails, info
    if summary.get("mode") != rate["mode"]:
        fails.append(f"rate: the summary's mode is {summary.get('mode')!r}, RATE.json's is {rate['mode']!r};"
                     " run build.sh --mutants with no mode argument")
        return fails, info
    if not got_n:
        fails.append("rate: the run has no non-equivalent mutant")
        return fails, info
    got, want = Fraction(got_r, got_n), Fraction(want_r, want_n)
    if got < want:
        fails.append(f"rate: fell from {want_r}/{want_n} = {float(want):.4f} to {got_r}/{got_n} = {float(got):.4f}")
    elif got > want:
        info.append(f"rate: rose to {float(got):.4f}; RATE.json may be raised")
    return fails, info


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE)
    ap.add_argument("--work", type=Path, default=None, help="default: DIR/work/ratchet")
    ap.add_argument("--summary", type=Path, default=None, help="default: DIR/work/mutants-summary.json")
    ap.add_argument("--markdown", type=Path, default=None, help="append a markdown report here")
    ap.add_argument("--modules", nargs="+", default=None, help="a partial check of these modules only")
    a = ap.parse_args(argv)
    src = a.dir.resolve()
    work = (a.work or a.dir / "work" / "ratchet").resolve()
    summary_path = a.summary or a.dir / "work" / "mutants-summary.json"
    try:
        baseline = json.loads((src / "COVERED.json").read_text())["functions"]
        rate = json.loads((src / "RATE.json").read_text())
        summary = json.loads(Path(summary_path).read_text())
        modules = a.modules or library_modules(src)
        unknown = [m for m in modules if not (src / f"{m}.llmll").exists()]
        if unknown:
            raise ValueError(f"no such module: {' '.join(unknown)}")
        rows = classify.classify(src, work, modules)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"ratchet: {e}", file=sys.stderr)
        return 2
    measured = {f"{r['module']}.{r['function']}": r["class"] for r in rows}
    # A full run compares with the whole baseline, so a module deleted or
    # renamed cannot take its covered functions out of the comparison; only
    # --modules narrows it.
    scope = set(modules) if a.modules else set(modules) | {k.split(".", 1)[0] for k in baseline}
    class_fails, diff = check_classes(measured, baseline, scope, a.dir)
    try:
        rate_fails, info = check_rate(summary, rate)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        print(f"ratchet: unreadable rate summary or RATE.json: {e}", file=sys.stderr)
        return 2
    fails = class_fails + rate_fails
    covered = sorted(k for k, v in measured.items() if v == "covered")
    lines = []
    if a.modules:
        lines.append(f"ratchet: PARTIAL check of {' '.join(modules)} only")
    lines.append(f"ratchet: {len(covered)} covered of {len(measured)} functions classified")
    lines += [f"ratchet: COVERED.json diff: {d}" for d in diff] or ["ratchet: COVERED.json diff: none"]
    lines += [f"ratchet: {i}" for i in info]
    lines += [f"ratchet: FAIL {f}" for f in fails]
    lines.append("ratchet: " + ("FAILED" if fails else "passed"))
    print("\n".join(lines))
    if a.markdown:
        md = ["### IMAGE-LIB-1 ratchets", "", f"{len(covered)} covered of {len(measured)} functions.", "",
              "COVERED.json diff (baseline -> this run):", "", "```"]
        md += diff or ["none"]
        md += ["```", ""] + [f"- {i}" for i in info] + [f"- **FAIL** {f}" for f in fails]
        md.append("")
        md.append("Result: " + ("**failed**" if fails else "passed"))
        with open(a.markdown, "a") as f:
            f.write("\n".join(md) + "\n")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
