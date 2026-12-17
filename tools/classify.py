"""Classify each image-library function (Part D of the image-library design).

    python3 -I tools/classify.py [--dir DIR] [--work DIR] [--json]
                                 [--require-covered | --require-class CLASS]
                                 MODULE ...

Copies every `.llmll` of DIR (default: the repository root) into a fresh work copy
(default: DIR/work/classify), verifies the imports of each MODULE leaf first,
then runs `llmll --json verify --trust-report --determinacy MODULE.llmll` and
prints one line per function the module itself defines:

    <module>.<function> <class>

The classes, recomputed from the compiler on every run:

* covered: effective level `verified`, not in `refuted_fns`, no
  `depends-on-refuted` drift, not termination-assumed, not overflow-tainted,
  and `post_exact` is true.
* shape-verified: as covered, except that the post is not exact.
* uncovered: every other core function (no post, a fallback, a refutation).
* shell: every function of a module at the shell level of the module table.

Only the module's own functions are classified, never the `<import>.*`
entries an importer's report also lists. With `--require-covered`, the exit
code is 1 unless every function printed is covered; with `--require-class
CLASS`, unless every function printed has that class (the `ops` functions,
whose posts state the length only, are required `shape-verified`). The llmll binary comes
from LLMLL_BIN, else LLMLL, else `llmll` on PATH (exit 2 when there is none).
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sexp  # noqa: E402

HERE = Path(__file__).resolve().parent.parent

# The module table of Part A, with `at` split into five modules (plan
# amendment 2026-11-30) and the Y4M modules of IMAGE-LIB-2 (y4m-hdr at L1,
# y4m at L2; F2 had deferred them from IMAGE-LIB-1). A module not listed is core at an
# unknown level; only `shell` changes the class.
LEVELS = {
    "px": "L0", "geom": "L0",
    "at-px": "L1", "at-flip": "L1", "at-crop": "L1", "at-resize": "L1", "at-blur": "L1",
    "pnmhdr": "L1", "y4m-hdr": "L1",
    "ops": "L2", "pnm": "L2", "y4m": "L2",
    "main": "shell",
    # IMAGE-LIB-2: the second shell, the Y4M commands.
    "video": "shell",
    # PNG-FILTER-1: the PNG filter kernels (L0), the generators and the
    # reconstruction (L1), the filter (L2).
    "pngf": "L0",
    "pngunf": "L1", "at-pngf": "L1", "at-avgk": "L1", "at-avg": "L1", "at-paeth": "L1",
    # PNG-FILTER-2: the type-4 generator pngfilt.filter tabulates.
    "at-paethr": "L1",
    "pngfilt": "L2",
}
TIMEOUT_S = 600


def llmll_cmd() -> list[str]:
    for var in ("LLMLL_BIN", "LLMLL"):
        if os.environ.get(var):
            return shlex.split(os.environ[var])
    found = shutil.which("llmll")
    if found:
        return [found]
    print("no llmll: set LLMLL_BIN (or LLMLL) to a built llmll (v0.45.0 or later), "
          "or put llmll on PATH", file=sys.stderr)
    sys.exit(2)


def order(work: Path, modules: list[str]) -> list[str]:
    """The modules and their transitive imports, imports first."""
    seen: list[str] = []
    stack: set[str] = set()

    def visit(m: str) -> None:
        if m in seen:
            return
        if m in stack:
            raise ValueError(f"import cycle through {m}")
        stack.add(m)
        for imp in sexp.module(work / f"{m}.llmll")["imports"]:
            if (work / f"{imp}.llmll").exists():
                visit(imp)
        stack.discard(m)
        seen.append(m)

    for m in modules:
        visit(m)
    return seen


def _json(stdout: str) -> dict:
    for ln in stdout.splitlines():
        if ln.strip().startswith("{"):
            return json.loads(ln)
    raise ValueError("no JSON object in the verify output")


def _names(xs) -> set[str]:
    out = set()
    for x in xs or []:
        if isinstance(x, str):
            out.add(x)
        elif isinstance(x, dict):
            out.add(x.get("name") or x.get("fn") or "")
    return out


def class_of(entry: dict, report: dict) -> str:
    name = entry["name"]
    if not str(entry.get("effective_level") or "").startswith("verified"):
        return "uncovered"
    if entry.get("post_level") is None:
        return "uncovered"
    if name in _names(report.get("refuted_fns")):
        return "uncovered"
    if name in _names(report.get("termination_assumed_fns")):
        return "uncovered"
    # The compiler writes a per-entry `overflow_tainted` (ObligationAssembly);
    # the report-level list is read too, as a backup.
    if entry.get("overflow_tainted") or name in _names(report.get("overflow_tainted_fns")):
        return "uncovered"
    if "depends-on-refuted" in json.dumps(entry.get("drifts") or []):
        return "uncovered"
    return "covered" if entry.get("post_exact") is True else "shape-verified"


def solver_limits(src: Path) -> dict[str, list[str]]:
    """Per-module llmll global options from solver-limits.txt (at-resize,
    user decision 2026-11-30; at-paeth, 2026-12-16). A module not listed uses the default limits."""
    f = src / "solver-limits.txt"
    out: dict[str, list[str]] = {}
    if f.exists():
        for line in f.read_text().splitlines():
            parts = line.split("#", 1)[0].split()
            if parts:
                out[parts[0]] = parts[1:]
    return out


def classify(src: Path, work: Path, modules: list[str]) -> list[dict]:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for f in src.glob("*.llmll"):
        shutil.copy(f, work / f.name)
    cmd = llmll_cmd()
    limits = solver_limits(src)
    rows: list[dict] = []
    for m in order(work, modules):
        if m not in modules:
            p = subprocess.run([*cmd, *limits.get(m, []), "verify", f"{m}.llmll"], cwd=work,
                               capture_output=True, text=True, timeout=TIMEOUT_S)
            if p.returncode != 0:
                raise RuntimeError(f"verify of the import {m} failed (exit {p.returncode}):\n{p.stdout}{p.stderr}")
            continue
        own = sexp.module(work / f"{m}.llmll")["defs"]
        p = subprocess.run([*cmd, *limits.get(m, []), "--json", "verify", "--trust-report", "--determinacy", f"{m}.llmll"],
                           cwd=work, capture_output=True, text=True, timeout=TIMEOUT_S)
        doc = _json(p.stdout)
        report = doc.get("trust_report") if isinstance(doc, dict) else None
        if not isinstance(report, dict) or not isinstance(report.get("entries"), list):
            raise ValueError(f"verify of {m} gave no trust report (exit {p.returncode}):\n{p.stdout}{p.stderr}")
        entries = {e["name"]: e for e in report["entries"] if e["name"] in own}
        # Backup for the reader: an unqualified entry the reader did not see
        # is still the module's own function. It is listed, and never covered.
        unseen = sorted({e["name"] for e in report["entries"]
                         if "." not in e["name"] and e["name"] not in own})
        shell = LEVELS.get(m) == "shell"
        for fn in unseen:
            rows.append({"module": m, "function": fn, "level": LEVELS.get(m, "?"), "class": "uncovered",
                         "effective_level": None, "post_exact": None,
                         "note": "in the trust report, not read from the source"})
        for fn in own:
            e = entries.get(fn)
            cls = "shell" if shell else ("uncovered" if e is None else class_of(e, report))
            rows.append({"module": m, "function": fn, "level": LEVELS.get(m, "?"), "class": cls,
                         "effective_level": e.get("effective_level") if e else None,
                         "post_exact": e.get("post_exact") if e else None})
    return rows


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=HERE)
    ap.add_argument("--work", type=Path, default=None, help="default: DIR/work/classify")
    ap.add_argument("--json", action="store_true", help="print the rows as one JSON list")
    req = ap.add_mutually_exclusive_group()
    req.add_argument("--require-covered", action="store_const", const="covered", dest="require")
    req.add_argument("--require-class", choices=("covered", "shape-verified", "uncovered", "shell"),
                     dest="require")
    ap.add_argument("modules", nargs="+")
    a = ap.parse_args(argv)
    work = a.work or a.dir / "work" / "classify"
    try:
        rows = classify(a.dir.resolve(), work.resolve(), a.modules)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"classify: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['module']}.{r['function']} {r['class']}")
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["class"]] = counts.get(r["class"], 0) + 1
        print("classify: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    if a.require and any(r["class"] != a.require for r in rows):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
