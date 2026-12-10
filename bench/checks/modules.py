"""Module structure and coupling from cargo-modules' dependency graph.

Items are collapsed into their owning module; `uses` edges between different modules
form the module graph. Reports cycles (strongly connected components), fan-in/out and
"reach-in" edges: uses of non-`pub` (pub(crate)/pub(super)/pub(in ..)) items from outside
the module that owns them, i.e. modules reaching into each other's internals."""
from __future__ import annotations

import re
from collections import defaultdict

from ..common import CheckError, Context, sh, tarjan_scc

NAME = "modules"
NODE_RE = re.compile(r'^\s*"([^"]+)"\s*\[label="([^"|]*)\|')
EDGE_RE = re.compile(r'^\s*"([^"]+)"\s*->\s*"([^"]+)"\s*\[label="(owns|uses)"')


def parse_dot(dot: str):
    nodes: dict[str, tuple[str, str]] = {}  # path -> (visibility, kind)
    owns: dict[str, str] = {}               # child -> parent
    uses: list[tuple[str, str]] = []
    for line in dot.splitlines():
        if m := EDGE_RE.match(line):
            a, b, kind = m.groups()
            if kind == "owns":
                owns[b] = a
            else:
                uses.append((a, b))
        elif m := NODE_RE.match(line):
            words = m.group(2).split()
            kind = words[-1] if words else "?"
            vis = " ".join(words[:-1]) or "private"
            nodes[m.group(1)] = (vis, kind)
    return nodes, owns, uses


def analyze_graph(nodes, owns, uses) -> dict:
    def module_of(n: str) -> str:
        seen = 0
        while nodes.get(n, ("", "?"))[1] not in ("mod", "crate") and n in owns and seen < 64:
            n = owns[n]
            seen += 1
        return n

    def is_ancestor(a: str, b: str) -> bool:  # a is b or an ancestor of b
        return b == a or b.startswith(a + "::")

    modules = {n for n, (_, k) in nodes.items() if k in ("mod", "crate")}
    edges: dict[str, set[str]] = defaultdict(set)
    reach_in = []
    for a, b in uses:
        if b not in nodes:
            continue  # extern item
        ma, mb = module_of(a), module_of(b)
        if ma != mb and not is_ancestor(ma, mb) and not is_ancestor(mb, ma):
            edges[ma].add(mb)
        vis = nodes[b][0]
        # private items are only reachable from descendants, so this catches pub(crate)/pub(super)/pub(in)
        if vis != "pub" and not is_ancestor(mb, ma):
            reach_in.append((a, b, vis))
    cycles = [c for c in tarjan_scc(modules, edges) if len(c) > 1]
    fan_in: dict[str, int] = defaultdict(int)
    for a, bs in edges.items():
        for b in bs:
            fan_in[b] += 1
    return {
        "modules": len(modules),
        "items": len(nodes) - len(modules),
        "module_edges": sum(len(v) for v in edges.values()),
        "cycles": len(cycles),
        "modules_in_cycles": sum(len(c) for c in cycles),
        "largest_cycle": max((len(c) for c in cycles), default=0),
        "max_fan_out": max((len(v) for v in edges.values()), default=0),
        "max_fan_in": max(fan_in.values(), default=0),
        "reach_in_edges": len(reach_in),
        "_cycles": cycles,
        "_fan_out": sorted(((m, len(v)) for m, v in edges.items()), key=lambda x: -x[1])[:10],
        "_reach_in": reach_in[:15],
    }


def run(ctx: Context) -> dict:
    crates = ctx.lib_crates()
    if not crates:
        raise CheckError("no library crates")
    totals: dict[str, int] = defaultdict(int)
    top = {"cycles": [], "fan_out": [], "reach_in": []}
    failures = []
    env = {"CARGO_TARGET_DIR": str(ctx.target_dir(NAME))}
    try:
        for c in crates:
            p = sh(["cargo", "modules", "dependencies", "--lib", "-p", c.name, "--no-externs",
                    "--no-sysroot"], cwd=ctx.ws_root, timeout=ctx.timeout(NAME), env=env)
            if not p.ok or "digraph" not in p.out:
                failures.append({"crate": c.name, "error": p.tail(400)})
                continue
            g = analyze_graph(*parse_dot(p.out))
            for k, v in g.items():
                if k.startswith("_"):
                    continue
                totals[k] = max(totals[k], v) if k.startswith(("max_", "largest_")) else totals[k] + v
            top["cycles"] += [{"crate": c.name, "modules": cyc[:12], "size": len(cyc)} for cyc in g["_cycles"][:5]]
            top["fan_out"] += [{"crate": c.name, "module": m, "fan_out": n} for m, n in g["_fan_out"][:5]]
            top["reach_in"] += [{"crate": c.name, "from": a, "to": b, "vis": v} for a, b, v in g["_reach_in"][:5]]
    finally:
        ctx.cleanup(NAME)
    if failures and not totals:
        raise CheckError(f"cargo-modules failed on all crates: {failures[0]['error'][-300:]}")
    return {"status": "ok" if not failures else "partial",
            "metrics": {**totals, "crates_analyzed": len(crates) - len(failures)},
            "top": {**top, "failures": failures}}
