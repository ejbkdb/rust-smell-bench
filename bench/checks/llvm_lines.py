"""Monomorphization bloat from cargo-llvm-lines: total LLVM IR lines and how many
copies generic functions get. "own_*" metrics count only functions defined in the
crate itself (not std/dependencies)."""
from __future__ import annotations

import re
from collections import defaultdict

from ..common import CheckError, Context, sh

NAME = "llvm_lines"
ROW_RE = re.compile(r"^\s*(\d+)\s+\(([\d.]+)%,\s*[\d.]+%\)\s+(\d+)\s+\(([\d.]+)%,\s*[\d.]+%\)\s+(.*)$")
TOTAL_RE = re.compile(r"^\s*(\d+)\s+(\d+)\s+\(TOTAL\)")


def parse(out: str, crate: str, allow_empty: bool = False) -> dict:
    total_lines = total_copies = 0
    rows = []
    for line in out.splitlines():
        if m := TOTAL_RE.match(line):
            total_lines, total_copies = int(m.group(1)), int(m.group(2))
        elif m := ROW_RE.match(line):
            rows.append({"lines": int(m.group(1)), "copies": int(m.group(3)), "fn": m.group(5).strip()})
    if not rows:
        if not allow_empty:
            raise CheckError("no llvm-lines rows")
        # built fine but emitted no functions (e.g. a crate that only re-exports)
        return {"llvm_lines": 0, "copies": 0, "functions": 0, "copies_per_fn": 0.0, "max_copies": 0,
                "own_lines": 0, "own_copies": 0, "own_max_copies": 0, "_by_copies": [], "_own_by_copies": []}
    prefix = crate.replace("-", "_") + "::"
    own = [r for r in rows if r["fn"].startswith(prefix) or f"<{prefix}" in r["fn"][:len(prefix) + 2]]
    return {
        "llvm_lines": total_lines,
        "copies": total_copies,
        "functions": len(rows),
        "copies_per_fn": round(total_copies / len(rows), 2),
        "max_copies": max(r["copies"] for r in rows),
        "own_lines": sum(r["lines"] for r in own),
        "own_copies": sum(r["copies"] for r in own),
        "own_max_copies": max((r["copies"] for r in own), default=0),
        "_by_copies": sorted(rows, key=lambda r: -r["copies"])[:10],
        "_own_by_copies": sorted(own, key=lambda r: -r["copies"])[:10],
    }


def run(ctx: Context) -> dict:
    crates = ctx.lib_crates()
    if not crates:
        raise CheckError("no library crates")
    totals: dict[str, float] = defaultdict(float)
    top = {"by_copies": [], "own_by_copies": []}
    failures = []
    env = {"CARGO_TARGET_DIR": str(ctx.target_dir(NAME)), "CARGO_TERM_COLOR": "never"}
    try:
        for c in crates:
            p = sh(["cargo", "llvm-lines", "--lib", "-p", c.spec], cwd=ctx.ws_root,
                   timeout=ctx.timeout(NAME), env=env)
            try:
                r = parse(p.out, c.name, allow_empty=p.ok)
            except CheckError:
                failures.append({"crate": c.name, "error": p.tail(400)})
                continue
            for k, v in r.items():
                if k.startswith("_"):
                    continue
                totals[k] = max(totals[k], v) if k.startswith(("max_", "own_max")) else totals[k] + v
            top["by_copies"] += [{"crate": c.name, **x} for x in r["_by_copies"][:5]]
            top["own_by_copies"] += [{"crate": c.name, **x} for x in r["_own_by_copies"][:10]]
    finally:
        ctx.cleanup(NAME)
    if not totals:
        raise CheckError(f"cargo llvm-lines failed: {failures[0]['error'][-300:] if failures else ''}")
    totals["copies_per_fn"] = round(totals["copies"] / max(totals["functions"], 1), 2)
    for k in top:
        top[k] = sorted(top[k], key=lambda r: -r["copies"])[:15]
    return {"status": "ok" if not failures else "partial",
            "metrics": {k: (int(v) if float(v).is_integer() else v) for k, v in totals.items()},
            "top": {**top, "failures": failures}}
