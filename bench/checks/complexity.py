"""Per-function complexity from Mozilla's rust-code-analysis: cyclomatic, cognitive,
Halstead, maintainability index, args/exits. Nesting depth comes from smell-scan."""
from __future__ import annotations

import json
import shutil

from ..common import CheckError, Context, is_product_source, mean, pct, sh

NAME = "complexity"
# no "**/target/**": it would also drop src/target/ modules; is_product_source filters build dirs
EXCLUDES = ["**/tests/**", "**/benches/**", "**/examples/**", "**/fuzz/**",
            "**/.git/**", "**/build.rs"]


def walk_functions(space: dict, out: list) -> None:
    for s in space.get("spaces", []):
        if s.get("kind") == "function":
            out.append(s)
        walk_functions(s, out)


def run(ctx: Context) -> dict:
    out_dir = ctx.work_dir / "rca"
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cmd = ["rust-code-analysis-cli", "-m", "-O", "json", "-o", str(out_dir),
           "-p", str(ctx.repo_dir), "-I", "*.rs"]
    for x in EXCLUDES:
        cmd += ["-X", x]
    p = sh(cmd, timeout=ctx.timeout(NAME))
    files = list(out_dir.rglob("*.json"))
    if not files:
        raise CheckError(f"rust-code-analysis produced no output (exit {p.code})", p)
    try:
        return summarize(ctx, files)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def summarize(ctx: Context, files) -> dict:
    th = ctx.th
    fns = []
    per_file = {}
    file_mi = []
    totals = {"sloc": 0.0, "ploc": 0.0, "lloc": 0.0, "cloc": 0.0}
    for f in files:
        try:
            unit = json.loads(f.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        rel = ctx.rel(unit["name"])
        if not is_product_source(rel):
            continue
        m = unit["metrics"]
        for k in totals:
            totals[k] += m["loc"][k]
        file_mi.append(m["mi"]["mi_visual_studio"])
        per_file[rel] = {"sloc": m["loc"]["sloc"], "cyclomatic": m["cyclomatic"]["sum"],
                         "cognitive": m["cognitive"]["sum"], "mi": round(m["mi"]["mi_visual_studio"], 1)}
        local = []
        walk_functions(unit, local)
        for s in local:
            sm = s["metrics"]
            fns.append({
                "file": rel, "line": s["start_line"], "name": s["name"],
                "cyclomatic": sm["cyclomatic"]["sum"], "cognitive": sm["cognitive"]["sum"],
                "nargs": sm["nargs"]["total_functions"], "nexits": sm["nexits"]["sum"],
                "sloc": sm["loc"]["sloc"], "effort": sm["halstead"]["effort"] or 0.0,
                "volume": sm["halstead"]["volume"] or 0.0, "difficulty": sm["halstead"]["difficulty"] or 0.0,
                "bugs": sm["halstead"]["bugs"] or 0.0, "mi": sm["mi"]["mi_visual_studio"],
            })
    ctx.shared["complexity_per_file"] = per_file
    ctx.shared["sloc"] = totals["sloc"]
    cyc = [f["cyclomatic"] for f in fns]
    cog = [f["cognitive"] for f in fns]
    args = [f["nargs"] for f in fns]
    exits = [f["nexits"] for f in fns]
    fn_mi = [f["mi"] for f in fns]
    n = len(fns) or 1
    over = lambda xs, t: sum(x > t for x in xs)  # noqa: E731
    worst = max(fns, key=lambda f: (f["cognitive"], f["cyclomatic"]), default=None)
    metrics = {
        "files": len(per_file),
        **{k: int(v) for k, v in totals.items()},
        "functions": len(fns),
        "cyclomatic_mean": mean(cyc), "cyclomatic_p90": pct(cyc, .9), "cyclomatic_p99": pct(cyc, .99),
        "cyclomatic_max": max(cyc, default=0),
        "cognitive_mean": mean(cog), "cognitive_p90": pct(cog, .9), "cognitive_p99": pct(cog, .99),
        "cognitive_max": max(cog, default=0),
        "fns_cognitive_over": sum(c > th["fn_cognitive"] for c in cog),
        "fns_cyclomatic_over": sum(c > th["fn_cyclomatic"] for c in cyc),
        "fns_cognitive_over_pct": round(100 * over(cog, th["fn_cognitive"]) / n, 2),
        "fns_cyclomatic_over_pct": round(100 * over(cyc, th["fn_cyclomatic"]) / n, 2),
        "nargs_mean": mean(args), "nargs_max": max(args, default=0),
        "fns_many_args": over(args, th["too_many_arguments"]),
        "nexits_mean": mean(exits), "nexits_max": max(exits, default=0),
        "fns_many_exits": over(exits, th["fn_exits"]),
        "mi_mean": mean(file_mi), "mi_min": round(min(file_mi, default=0), 2), "mi_p10": pct(file_mi, .1),
        "files_low_mi": sum(m < th["low_mi"] for m in file_mi),
        "fns_low_mi": sum(m < th["low_mi"] for m in fn_mi),
        "halstead_bugs": round(sum(f["bugs"] for f in fns), 1),
        "halstead_volume_p90": pct([f["volume"] for f in fns], .9),
        "halstead_difficulty_p90": pct([f["difficulty"] for f in fns], .9),
        "halstead_effort_p90": pct([f["effort"] for f in fns], .9),
        "halstead_effort_max": round(max((f["effort"] for f in fns), default=0)),
        "worst_fn": f"{worst['name']} ({worst['file']}:{worst['line']})" if worst else None,
    }
    keep = ("file", "line", "name", "cognitive", "cyclomatic", "sloc", "nargs", "nexits")
    hot = sorted(fns, key=lambda f: (-f["cognitive"], -f["cyclomatic"]))[:15]
    by = lambda k: [{**{x: f[x] for x in keep}, k: round(f[k], 1)}  # noqa: E731
                    for f in sorted(fns, key=lambda f: -f[k])[:10]]
    low_mi = sorted(per_file.items(), key=lambda kv: kv[1]["mi"])[:10]
    return {
        "status": "ok",
        "metrics": metrics,
        "top": {"cognitive": [{k: f[k] for k in keep} for f in hot],
                "cyclomatic": by("cyclomatic"), "effort": by("effort"),
                "args": by("nargs"), "exits": by("nexits"),
                "low_mi_files": [{"file": k, **v} for k, v in low_mi]},
    }
