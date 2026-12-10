"""Unused dependencies: cargo-machete (fast, source heuristic, every manifest in the repo)
and cargo-udeps (accurate, needs a nightly build of the workspace)."""
from __future__ import annotations

import json
import os
import re

from ..common import CheckError, Context, sh

NAME = "unused_deps"
HEADER_RE = re.compile(r"^(\S+) -- (.+Cargo\.toml):$")


def parse_machete(out: str) -> list[dict]:
    found, current = [], None
    for line in out.splitlines():
        if m := HEADER_RE.match(line.strip()):
            current = m.group(1)
        elif current and line.startswith("\t") and line.strip():
            found.append({"crate": current, "dep": line.strip()})
        elif not line.strip():
            current = None
    return found


def parse_udeps(out: str) -> list[dict] | None:
    start = out.find("{")
    if start < 0:
        return None
    try:
        d = json.loads(out[start:])
    except json.JSONDecodeError:
        return None
    found = []
    for pkg, info in (d.get("unused_deps") or {}).items():
        name = pkg.split()[0]
        for kind in ("normal", "development", "build"):
            for dep in info.get(kind) or []:
                found.append({"crate": name, "dep": dep, "kind": kind})
    return found


def run(ctx: Context) -> dict:
    names = {c.name for c in ctx.crates}
    m = sh(["cargo", "machete", str(ctx.repo_dir)], timeout=300)
    machete = parse_machete(m.out) if m.code in (0, 1) else None
    if machete is not None and names:
        machete = [d for d in machete if d["crate"] in names]

    udeps = None
    if not ctx.cfg.get("_skip_udeps"):
        env = {"CARGO_TARGET_DIR": str(ctx.target_dir(NAME)), "CARGO_TERM_COLOR": "never"}
        try:
            pkgs = [a for c in ctx.crates for a in ("-p", c.spec)] or ["--workspace"]
            nightly = os.environ.get("BENCH_NIGHTLY", "nightly")
            u = sh(["cargo", f"+{nightly}", "udeps", *pkgs, "--output", "json"],
                   cwd=ctx.ws_root, timeout=ctx.timeout(NAME), env=env)
            udeps = parse_udeps(u.out)
        finally:
            ctx.cleanup(NAME)

    if machete is None and udeps is None:
        raise CheckError("cargo-machete and cargo-udeps both failed", m)
    best = udeps if udeps is not None else machete
    metrics = {
        "unused": len(best),
        "machete_unused": len(machete) if machete is not None else None,
        "udeps_unused": len(udeps) if udeps is not None else None,
        "udeps_unused_normal": sum(d["kind"] == "normal" for d in udeps) if udeps is not None else None,
    }
    status = "ok" if machete is not None and udeps is not None else "partial"
    return {"status": status, "metrics": metrics,
            "top": {"machete": (machete or [])[:20], "udeps": (udeps or [])[:20]}}
