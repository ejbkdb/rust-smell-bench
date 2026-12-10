"""Crate-level structure from cargo-depgraph: workspace crate graph (fan-in/out, cycles via
dev-dependencies) and the total size of the dependency tree."""
from __future__ import annotations

import re
from collections import defaultdict

from ..common import CheckError, Context, sh, tarjan_scc

NAME = "depgraph"
NODE_RE = re.compile(r'^\s*(\d+)\s*\[\s*label\s*=\s*"([^"]+)"')
EDGE_RE = re.compile(r"^\s*(\d+)\s*->\s*(\d+)")


def parse_dot(dot: str):
    names: dict[str, str] = {}
    edges: dict[str, set[str]] = defaultdict(set)
    for line in dot.splitlines():
        if m := EDGE_RE.match(line):
            edges[m.group(1)].add(m.group(2))
        elif m := NODE_RE.match(line):
            names[m.group(1)] = m.group(2)
    return names, edges


def run(ctx: Context) -> dict:
    t = ctx.timeout(NAME)
    ws = sh(["cargo", "depgraph", "--workspace-only", "--dev-deps"], cwd=ctx.ws_root, timeout=t)
    if not ws.ok or "digraph" not in ws.out:
        raise CheckError("cargo depgraph failed", ws)
    full = sh(["cargo", "depgraph", "--all-deps"], cwd=ctx.ws_root, timeout=t)
    names, edges = parse_dot(ws.out)
    fan_in: dict[str, int] = defaultdict(int)
    for a, bs in edges.items():
        for b in bs:
            fan_in[b] += 1
    cycles = [c for c in tarjan_scc(set(names), edges) if len(c) > 1]
    full_names, full_edges = parse_dot(full.out) if full.ok else ({}, {})
    metrics = {
        "workspace_crates": len(names),
        "internal_edges": sum(len(v) for v in edges.values()),
        "max_fan_out": max((len(v) for v in edges.values()), default=0),
        "max_fan_in": max(fan_in.values(), default=0),
        "crate_cycles": len(cycles),
        "total_deps": max(len(full_names) - len(names), 0) if full.ok else None,
        "dep_edges": sum(len(v) for v in full_edges.values()) if full.ok else None,
    }
    top = {
        "fan_out": sorted(({"crate": names[a], "fan_out": len(b)} for a, b in edges.items()),
                          key=lambda x: -x["fan_out"])[:10],
        "fan_in": sorted(({"crate": names[a], "fan_in": n} for a, n in fan_in.items()),
                         key=lambda x: -x["fan_in"])[:10],
        "cycles": [[names[n] for n in c] for c in cycles[:5]],
    }
    return {"status": "ok" if full.ok else "partial", "metrics": metrics, "top": top}
