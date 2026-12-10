"""History-based signals from git log:
- churn x complexity hotspots (files that change often AND are complex)
- hidden coupling: files in unrelated modules that keep changing together."""
from __future__ import annotations

import itertools
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from ..common import CheckError, Context, is_product_source, pct, sh

NAME = "history"
CRATE_ROOTS = {"lib.rs", "main.rs", "mod.rs"}


def module_key(path: str) -> str | None:
    """Group a file into its top-level module: <crate dir>/src/<first module>.
    Crate-root files (lib.rs/main.rs) touch everything, so they are excluded (None)."""
    parts = PurePosixPath(path).parts
    if "src" not in parts:
        return "/".join(parts[:-1]) or "."
    i = len(parts) - 1 - parts[::-1].index("src")  # last `src`
    rest = parts[i + 1:]
    if len(rest) == 1:
        if rest[0] in CRATE_ROOTS:
            return None
        return "/".join(parts[: i + 1] + (rest[0].removesuffix(".rs"),))
    return "/".join(parts[: i + 2])


def git_commits(ctx: Context) -> list[list[str]]:
    since = (datetime.now(timezone.utc) - timedelta(days=int(ctx.th["history_days"]))).strftime("%Y-%m-%d")
    p = sh(["git", "log", f"--since={since}", "--no-merges", "--no-renames", "--format=@@%H",
            "--name-only", "--", "*.rs"], cwd=ctx.repo_dir, timeout=ctx.timeout(NAME))
    if not p.ok:
        raise CheckError("git log failed", p)
    commits: list[list[str]] = []
    for line in p.out.splitlines():
        if line.startswith("@@"):
            commits.append([])
        elif line.strip() and commits and is_product_source(line.strip()):
            commits[-1].append(line.strip())
    return [c for c in commits if c]


def run(ctx: Context) -> dict:
    return analyze(ctx, git_commits(ctx))


def analyze(ctx: Context, commits: list[list[str]]) -> dict:
    th = ctx.th
    churn: Counter = Counter()
    for files in commits:
        churn.update(set(files))

    # Complexity per file: cognitive sum from rust-code-analysis, else code lines from smell-scan.
    cx = {f: v["cognitive"] for f, v in ctx.shared.get("complexity_per_file", {}).items()}
    if not cx:
        cx = {f: v["code_lines"] for f, v in ctx.shared.get("smells_per_file", {}).items()}
    present = {f for f in churn if f in cx}  # still exists at HEAD

    scores = sorted(((f, churn[f], cx[f], churn[f] * cx[f]) for f in present), key=lambda x: -x[3])
    churn_p90 = pct([churn[f] for f in present], .9)
    cx_p90 = pct([v for v in cx.values()], .9)
    hotspots = [s for s in scores if s[1] >= churn_p90 and s[2] >= cx_p90 and s[2] > 0]
    total_score = sum(s[3] for s in scores) or 1

    # Co-change coupling across unrelated modules.
    pair_count: Counter = Counter()
    max_files = int(th["cochange_max_files_per_commit"])
    for files in commits:
        files = sorted(set(files))
        if 2 <= len(files) <= max_files:
            pair_count.update(itertools.combinations(files, 2))
    coupled = []
    for (a, b), n in pair_count.items():
        if n < th["cochange_min_support"]:
            continue
        ka, kb = module_key(a), module_key(b)
        if ka is None or kb is None or ka == kb:
            continue
        conf = n / min(churn[a], churn[b])
        if conf >= th["cochange_min_confidence"]:
            coupled.append({"a": a, "b": b, "together": n, "confidence": round(conf, 2)})
    coupled.sort(key=lambda x: (-x["together"], -x["confidence"]))

    metrics = {
        "days": int(th["history_days"]),
        "commits": len(commits),
        "files_changed": len(churn),
        "churn_p90": churn_p90,
        "hotspot_files": len(hotspots),
        "top10_score_share": round(sum(s[3] for s in scores[:10]) / total_score, 3),
        "hidden_coupling_pairs": len(coupled),
    }
    return {
        "status": "ok",
        "metrics": metrics,
        "top": {
            "hotspots": [{"file": f, "churn": c, "complexity": x, "score": s} for f, c, x, s in scores[:15]],
            "coupling": coupled[:15],
        },
    }
