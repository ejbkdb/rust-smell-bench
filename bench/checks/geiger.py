"""Unsafe usage via cargo-geiger: unsafe functions/exprs/impls/traits/methods actually
compiled into the crate, split into the crate itself and its dependency tree."""
from __future__ import annotations

import json

from ..common import CheckError, Context, sh

NAME = "geiger"
KINDS = ("functions", "exprs", "item_impls", "item_traits", "methods")


def unsafe_count(counters: dict) -> int:
    return sum(int((counters.get(k) or {}).get("unsafe_", 0)) for k in KINDS)


def parse(out: str, crate: str) -> dict:
    start = out.find("{")
    if start < 0:
        raise CheckError("no geiger JSON")
    d = json.loads(out[start:])
    own = deps = forbid = 0
    per_pkg = []
    pkgs = d.get("packages", [])
    for p in pkgs:
        name = p["package"]["id"]["name"]
        u = p.get("unsafety") or {}
        n = unsafe_count(u.get("used") or {})
        forbid += bool(u.get("forbids_unsafe"))
        if name == crate:
            own += n
        else:
            deps += n
            per_pkg.append({"package": name, "unsafe_used": n})
    return {"own_unsafe": own, "deps_unsafe": deps, "packages": len(pkgs), "forbid_unsafe": forbid,
            "_deps": sorted(per_pkg, key=lambda x: -x["unsafe_used"])[:10]}


def run(ctx: Context) -> dict:
    crates = ctx.lib_crates()
    if not crates:
        raise CheckError("no library crates")
    env = {"CARGO_TARGET_DIR": str(ctx.target_dir(NAME)), "CARGO_TERM_COLOR": "never"}
    results, failures = {}, []
    try:
        for c in crates:
            p = sh(["cargo", "geiger", "--output-format", "Json", "--manifest-path", str(c.manifest)],
                   cwd=ctx.ws_root, timeout=ctx.timeout(NAME), env=env)
            try:
                results[c.name] = parse(p.out, c.name)
            except (CheckError, json.JSONDecodeError, KeyError):
                failures.append({"crate": c.name, "error": p.tail(400)})
    finally:
        ctx.cleanup(NAME)
    if not results:
        raise CheckError(f"cargo geiger failed: {failures[0]['error'][-300:] if failures else ''}")
    metrics = {
        "own_unsafe": sum(r["own_unsafe"] for r in results.values()),
        # dependency trees overlap between crates of one repo: report the largest
        "deps_unsafe": max(r["deps_unsafe"] for r in results.values()),
        "packages": max(r["packages"] for r in results.values()),
        "forbid_unsafe": sum(1 for name, r in results.items() if r["own_unsafe"] == 0),
    }
    top = {"own": [{"crate": n, "unsafe_used": r["own_unsafe"]} for n, r in results.items()],
           "deps": max(results.values(), key=lambda r: r["deps_unsafe"])["_deps"],
           "failures": failures}
    return {"status": "ok" if not failures else "partial", "metrics": metrics, "top": top}
