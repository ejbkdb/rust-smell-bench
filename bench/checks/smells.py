"""Rust-specific smells via the syn-based `smell-scan` binary (scanner/):
.clone(), Rc<RefCell>/Arc<Mutex>, unwrap/expect outside tests, huge matches, deep if-let,
god structs, huge impls, pub-everything, lifetime soup, undocumented unsafe, deep nesting."""
from __future__ import annotations

import json
import os

from ..common import ROOT, CheckError, Context, sh

NAME = "smells"


def scanner_bin() -> str:
    env = os.environ.get("SMELL_SCAN")
    if env:
        return env
    local = ROOT / "scanner" / "target" / "release" / "smell-scan"
    return str(local) if local.exists() else "smell-scan"


def run(ctx: Context) -> dict:
    th = ctx.th
    cmd = [scanner_bin(), str(ctx.repo_dir), "--top", "15",
           "--match-arms", str(th["match_arms"]), "--if-let-depth", str(th["if_let_depth"]),
           "--god-fields", str(th["god_fields"]), "--impl-lines", str(th["impl_lines"]),
           "--lifetimes", str(th["lifetimes"]), "--nesting", str(th["nesting"])]
    p = sh(cmd, timeout=ctx.timeout(NAME))
    if not p.ok:
        raise CheckError(f"smell-scan failed (exit {p.code})", p)
    return parse(ctx, json.loads(p.out))


def parse(ctx: Context, d: dict) -> dict:
    t = d["totals"]
    ctx.shared["smells_per_file"] = d["per_file"]
    ctx.shared.setdefault("code_lines", t["code_lines"])
    ratio = lambda a, b: round(a / b, 3) if b else 0.0  # noqa: E731
    metrics = {
        **t,
        "shared_mut": t["rc_refcell"] + t["arc_mutex"] + t["arc_rwlock"],
        "pub_item_ratio": ratio(t["pub_items"], t["items"]),
        "pub_field_ratio": ratio(t["pub_fields"], t["fields"]),
        "parse_errors": len(d["parse_errors"]),
    }
    # unwraps: per-file hot list is more useful than per-call
    per_file = d["per_file"]
    unwrap_files = sorted(((f, c["unwrap_calls"] + c["expect_calls"]) for f, c in per_file.items()),
                          key=lambda x: -x[1])[:10]
    clone_files = sorted(((f, c["clone_calls"]) for f, c in per_file.items()), key=lambda x: -x[1])[:10]
    top = dict(d["top"])
    top["unwrap_files"] = [{"file": f, "count": n} for f, n in unwrap_files if n]
    top["clone_files"] = [{"file": f, "count": n} for f, n in clone_files if n]
    top.pop("unwrap", None)
    return {"status": "ok", "metrics": metrics, "top": top}

