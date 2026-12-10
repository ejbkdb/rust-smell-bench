#!/usr/bin/env python3
"""rust-smell-bench: code-smell benchmarks for the most-used Rust crates.

  bench.py discover [--top N] [--max-repos N] [--json]   list repos to benchmark (crates.io)
  bench.py run --repo owner/name [--crates a,b] ...      run every check on one repo
  bench.py run --path ./local/checkout                    ...or on a local checkout
  bench.py aggregate --results out/ --data data/          merge results into data/ + README
  bench.py all [--top N] [--jobs J]                       discover + run + aggregate locally

Run from the repo root as `python3 -m bench.bench ...` or `python3 bench/bench.py ...`.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import sys
import time
import tomllib
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):  # allow `python3 bench/bench.py`
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "bench"

from bench import checks  # noqa: E402
from bench.common import ROOT, CheckError, Context, Crate, load_config, sh, write_json  # noqa: E402
from bench.summary import definitions, summarize  # noqa: E402

SCHEMA = 1
USER_AGENT = "rust-smell-bench/0.1 (code-quality benchmark; github actions)"
GITHUB_RE = re.compile(r"github\.com[/:]([^/\s]+)/([^/\s#?]+)")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug_file(repo: str) -> str:
    return repo.replace("/", "__")


# ---------------------------------------------------------------- discover

def crates_io_top(n: int, sort: str) -> list[dict]:
    out, page = [], 1
    while len(out) < n:
        q = urllib.parse.urlencode({"sort": sort, "per_page": min(100, n), "page": page})
        req = urllib.request.Request(f"https://crates.io/api/v1/crates?{q}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            batch = json.load(r)["crates"]
        if not batch:
            break
        out += batch
        page += 1
        time.sleep(1)  # crates.io crawler policy: <= 1 req/s
    return out[:n]


def normalize_repo(url: str | None) -> str | None:
    if not url:
        return None
    m = GITHUB_RE.search(url)
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"


def canonical_repo(repo: str) -> str:
    """Follow GitHub's redirects for renamed/transferred repos (rust-lang-nursery/rand -> rust-random/rand)."""
    try:
        req = urllib.request.Request(f"https://github.com/{repo}", method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            return normalize_repo(r.geturl()) or repo
    except Exception:  # offline, rate limited, 404: keep what crates.io says
        return repo


def discover(cfg: dict, top: int | None = None, max_repos: int | None = None) -> list[dict]:
    d = cfg["discover"]
    top = top or d["top_crates"]
    max_repos = max_repos or d["max_repos"]
    exclude = {e.lower() for e in d.get("exclude", [])}
    repos: dict[str, dict] = {}
    for rank, c in enumerate(crates_io_top(top, d.get("sort", "recent-downloads")), 1):
        repo = normalize_repo(c.get("repository"))
        if not repo or repo.lower() in exclude:
            continue
        repo = canonical_repo(repo)
        if repo.lower() in exclude:
            continue
        key = repo.lower()
        if key not in repos:
            if len(repos) >= max_repos:
                continue
            repos[key] = {"repo": repo, "url": f"https://github.com/{repo}", "rank": rank,
                          "crates": [], "recent_downloads": 0}
        repos[key]["crates"].append(c["name"])
        repos[key]["recent_downloads"] += int(c.get("recent_downloads") or 0)
    for extra in d.get("extra", []):
        if extra.lower() not in repos:
            repos[extra.lower()] = {"repo": extra, "url": f"https://github.com/{extra}",
                                    "rank": None, "crates": [], "recent_downloads": 0}
    return list(repos.values())


# ---------------------------------------------------------------- run

def find_manifests(repo_dir: Path) -> dict[str, Path]:
    """package name -> Cargo.toml path, for every manifest tracked in the repo."""
    p = sh(["git", "ls-files", "*Cargo.toml", "Cargo.toml"], cwd=repo_dir, timeout=60)
    paths = [repo_dir / x for x in p.out.split()] if p.ok and p.out.strip() else list(repo_dir.rglob("Cargo.toml"))
    found = {}
    for m in paths:
        if "target" in m.parts:
            continue
        try:
            name = tomllib.loads(m.read_text()).get("package", {}).get("name")
        except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError):
            continue
        if isinstance(name, str):
            found.setdefault(name, m)
    return found


def workspace_root(manifest: Path) -> Path:
    p = sh(["cargo", "locate-project", "--workspace", "--message-format", "plain",
            "--manifest-path", str(manifest)], timeout=120)
    return Path(p.out.strip()).parent if p.ok and p.out.strip() else manifest.parent


def workspace_packages(ws_root: Path) -> dict[str, Crate]:
    p = sh(["cargo", "metadata", "--format-version", "1", "--no-deps"], cwd=ws_root, timeout=300)
    if not p.ok:
        return {}
    meta = json.loads(p.out)
    members = set(meta.get("workspace_members", []))
    out = {}
    for pkg in meta["packages"]:
        if members and pkg["id"] not in members:
            continue
        kinds = {k for t in pkg["targets"] for k in t["kind"]}
        out[pkg["name"]] = Crate(pkg["name"], Path(pkg["manifest_path"]),
                                 has_lib=bool(kinds & {"lib", "rlib", "proc-macro", "dylib", "cdylib"}),
                                 pkgid=pkg["id"])
    return out


def resolve_targets(repo_dir: Path, wanted: list[str]) -> tuple[Path, list[Crate]]:
    manifests = find_manifests(repo_dir)
    candidates = [manifests[c] for c in wanted if c in manifests]
    if not candidates:
        root = repo_dir / "Cargo.toml"
        candidates = [root] if root.exists() else list(manifests.values())[:1]
    if not candidates:
        raise CheckError("no Cargo.toml found")
    # pick the workspace that holds most of the wanted crates
    roots: dict[Path, int] = {}
    for m in candidates:
        r = workspace_root(m)
        roots[r] = roots.get(r, 0) + 1
    ws = max(roots, key=roots.get)
    pkgs = workspace_packages(ws)
    if wanted:
        crates = [pkgs[c] for c in wanted if c in pkgs]
    else:
        crates = []
    if not crates:  # ad hoc repo: every library in the workspace
        crates = sorted(pkgs.values(), key=lambda c: (not c.has_lib, c.name))
    return ws, crates


TOOL_CRATES = {"cargo-llvm-lines", "cargo-modules", "cargo-depgraph", "cargo-machete", "cargo-udeps",
               "cargo-geiger"}


def tool_versions() -> dict:
    out = {}
    for k, c in {"rustc": ["rustc", "--version"], "clippy": ["cargo", "clippy", "--version"],
                 "nightly": ["rustc", f"+{os.environ.get('BENCH_NIGHTLY', 'nightly')}", "--version"],
                 "rust-code-analysis": ["rust-code-analysis-cli", "--version"]}.items():
        p = sh(c, timeout=60)
        out[k] = p.out.strip().splitlines()[0] if p.ok and p.out.strip() else None
    p = sh(["cargo", "install", "--list"], timeout=60)
    for m in re.finditer(r"^(cargo-[\w-]+) v(\S+?):?$", p.out, re.M):
        if m.group(1) in TOOL_CRATES:
            out[m.group(1)] = m.group(2)
    return out


def run_repo(cfg: dict, repo: str, url: str | None, wanted: list[str], rank: int | None,
             work_root: Path, only: set[str], skip: set[str], keep: bool,
             local_path: Path | None = None) -> dict:
    work_dir = work_root / slug_file(repo)
    t0 = time.monotonic()
    result = {"schema": SCHEMA, "repo": repo, "url": url, "rank": rank, "crates": wanted,
              "ran_at": now(), "runner": "ci" if os.environ.get("GITHUB_ACTIONS") else "local",
              "checks": {}}
    if local_path:
        repo_dir = local_path.resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
    else:
        shutil.rmtree(work_dir, ignore_errors=True)
        work_dir.mkdir(parents=True)
        repo_dir = work_dir / "repo"
        log(f"[{repo}] cloning {url}")
        p = sh(["git", "clone", "--filter=blob:none", "--no-tags", "--quiet", url, str(repo_dir)],
               timeout=float(cfg["timeouts"]["clone"]))
        if not p.ok:
            result["error"] = f"clone failed: {p.tail(500)}"
            return result
    p = sh(["git", "log", "-1", "--format=%H %cI"], cwd=repo_dir, timeout=30)
    if p.ok and p.out.strip():
        result["commit"], result["commit_date"] = p.out.split()
    try:
        ws_root, crates = resolve_targets(repo_dir, wanted)
    except CheckError as e:
        result["error"] = str(e)
        return result
    result["workspace"] = str(ws_root.relative_to(repo_dir)) if ws_root != repo_dir else "."
    result["analyzed_crates"] = [c.name for c in crates]
    ctx = Context(repo=repo, repo_dir=repo_dir, ws_root=ws_root, crates=crates, work_dir=work_dir, cfg=cfg)
    for mod in checks.ALL:
        if (only and mod.NAME not in only) or mod.NAME in skip:
            continue
        log(f"[{repo}] {mod.NAME} ...")
        t = time.monotonic()
        try:
            r = mod.run(ctx)
        except CheckError as e:
            r = {"status": "failed", "error": str(e), "detail": e.detail[-1500:]}
        except Exception as e:  # a broken check must not lose the other results
            r = {"status": "error", "error": f"{type(e).__name__}: {e}", "detail": traceback.format_exc()[-1500:]}
        r["seconds"] = round(time.monotonic() - t, 1)
        log(f"[{repo}] {mod.NAME}: {r['status']} in {r['seconds']}s" + (f" ({r.get('error')})" if r.get("error") else ""))
        result["checks"][mod.NAME] = r
    result["duration_s"] = round(time.monotonic() - t0, 1)
    result["summary"] = summarize(result)
    if not keep and not local_path:
        shutil.rmtree(work_dir, ignore_errors=True)
    return result


# ---------------------------------------------------------------- aggregate

README_START, README_END = "<!-- bench:start -->", "<!-- bench:end -->"
README_TABLES = [
    ("Overview", ["kloc", "clippy_per_kloc", "cognitive_p90", "fns_cognitive_over_pct", "unwrap_per_kloc",
                  "clone_per_kloc", "module_cycles", "unused_deps", "undocumented_unsafe", "hotspot_files"]),
    ("Complexity (per function, rust-code-analysis)",
     ["cyclomatic_mean", "cyclomatic_p90", "cyclomatic_p99", "cyclomatic_max", "fns_cyclomatic_over_pct",
      "cognitive_mean", "cognitive_p90", "cognitive_p99", "cognitive_max", "fns_cognitive_over_pct", "worst_fn"]),
    ("Halstead, maintainability, args/exits",
     ["mi_mean", "mi_min", "files_low_mi", "fns_low_mi", "halstead_bugs_per_kloc", "halstead_effort_p90",
      "nargs_max", "fns_many_args", "nexits_max", "fns_many_exits", "top_hotspot"]),
]


def aggregate(results_dir: Path, data_dir: Path, readme: Path | None, date: str | None = None) -> None:
    """Merge result files into data/. Each result is filed under the day it ran (or --date),
    so re-aggregating an old out/ directory is idempotent."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    results = []
    for f in sorted(results_dir.rglob("*.json")):
        try:
            r = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict) and r.get("schema") == SCHEMA and "repo" in r:
            r["summary"] = summarize(r)  # recompute: summary definitions may have changed
            r["_date"] = date or (r.get("ran_at") or today)[:10]
            results.append(r)
    if not results:
        log("no results found")
        return
    for r in results:
        write_json(data_dir / "runs" / r["_date"] / f"{slug_file(r['repo'])}.json",
                   {k: v for k, v in r.items() if k != "_date"})
    # full per-run results are big; keep the last N run dates (history.json keeps every summary)
    keep = int(os.environ.get("BENCH_KEEP_RUNS", "12"))
    run_dirs = sorted(d for d in (data_dir / "runs").iterdir() if d.is_dir())
    for old_dir in run_dirs[:-keep]:
        shutil.rmtree(old_dir, ignore_errors=True)

    # latest.json: this run, plus recent entries for repos whose job produced nothing
    latest_path = data_dir / "latest.json"
    prev = json.loads(latest_path.read_text()) if latest_path.exists() else {"repos": []}
    rows = {}
    prev_rows = {x["repo"]: x for x in prev.get("repos", [])}
    for r in results:
        if (prev_rows.get(r["repo"], {}).get("ran_at") or "") > (r.get("ran_at") or ""):
            continue  # an older result file must not replace a newer row
        rows[r["repo"]] = {
            "repo": r["repo"], "url": r.get("url"), "rank": r.get("rank"), "crates": r.get("crates", []),
            "commit": r.get("commit"), "ran_at": r.get("ran_at"), "error": r.get("error"),
            "runner": r.get("runner", "ci"),
            "status": {k: v.get("status") for k, v in r.get("checks", {}).items()},
            "seconds": {k: v.get("seconds") for k, v in r.get("checks", {}).items()},
            "summary": r["summary"], "run": f"runs/{r['_date']}/{slug_file(r['repo'])}.json",
        }
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for old in prev.get("repos", []):
        if old["repo"] not in rows and (old.get("ran_at") or "") >= cutoff:
            fresh = any(r["repo"] == old["repo"] for r in results)  # kept because it's newer
            rows[old["repo"]] = old if fresh else {**old, "stale": True}
    latest = {"generated_at": now(), "date": max(r["_date"] for r in results), "metrics": definitions(),
              "tools": next((r.get("tools") for r in results if r.get("tools")), prev.get("tools")),
              "repos": sorted(rows.values(), key=lambda x: (x.get("rank") is None, x.get("rank") or 0, x["repo"]))}
    write_json(latest_path, latest)

    hist_path = data_dir / "history.json"
    hist = json.loads(hist_path.read_text()) if hist_path.exists() else {}
    for r in results:
        if r.get("error"):
            continue
        series = [e for e in hist.get(r["repo"], []) if e["date"] != r["_date"]]
        series.append({"date": r["_date"], "commit": r.get("commit"), "runner": r.get("runner", "ci"),
                       "summary": r["summary"]})
        hist[r["repo"]] = sorted(series, key=lambda e: e["date"])
    write_json(hist_path, hist)

    if readme and readme.exists():
        update_readme(readme, latest)
    log(f"aggregated {len(results)} results into {data_dir}")


def update_readme(readme: Path, latest: dict) -> None:
    labels = {m["key"]: m["label"] for m in latest["metrics"]}

    def cell(v):
        if v is None:
            return "–"
        if isinstance(v, (int, float)):
            return f"{v:g}"
        return f"`{v}`".replace("|", "\\|")

    lines = [f"_Last run: {latest['date']} · {len(latest['repos'])} repos · "
             f"[dashboard](https://{{owner}}.github.io/{{repo}}/) (sortable, per-repo hotspots)_"]
    for title, cols in README_TABLES:
        lines += ["", f"**{title}**", "",
                  "| # | Repo | " + " | ".join(labels[c] for c in cols) + " |",
                  "|---|---|" + "".join("---|" if labels[c] and c in ("worst_fn", "top_hotspot") else "---:|" for c in cols)]
        for r in latest["repos"]:
            s = r.get("summary") or {}
            lines.append(f"| {r.get('rank') or ''} | [{r['repo']}]({r.get('url')}) | "
                         + " | ".join(cell(s.get(c)) for c in cols) + " |")
    slug = os.environ.get("GITHUB_REPOSITORY")
    if not slug:  # local run: use the origin remote
        p = sh(["git", "remote", "get-url", "origin"], cwd=ROOT, timeout=30)
        slug = normalize_repo(p.out.strip()) if p.ok else None
    owner_repo = (slug or "OWNER/rust-smell-bench").split("/")
    table = "\n".join(lines).replace("{owner}", owner_repo[0]).replace("{repo}", owner_repo[-1])
    text = readme.read_text()
    if README_START in text and README_END in text:
        head, rest = text.split(README_START, 1)
        _, tail = rest.split(README_END, 1)
        readme.write_text(f"{head}{README_START}\n{table}\n{README_END}{tail}")


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=ROOT / "config" / "bench.toml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("discover")
    d.add_argument("--top", type=int)
    d.add_argument("--max-repos", type=int)
    d.add_argument("--json", action="store_true", help="print a GitHub Actions matrix")
    d.add_argument("--repos", default="", help="comma list of owner/name to use instead of crates.io")

    def run_args(p):
        p.add_argument("--only", default="", help=f"comma list of: {','.join(checks.BY_NAME)}")
        p.add_argument("--skip", default="", help="comma list of checks to skip")
        p.add_argument("--work", type=Path, default=Path(os.environ.get("BENCH_WORK", ROOT / "work")))
        p.add_argument("--out", type=Path, default=ROOT / "out")
        p.add_argument("--keep", action="store_true", help="keep clones and tool output")

    r = sub.add_parser("run")
    r.add_argument("--repo", help="owner/name on GitHub")
    r.add_argument("--url")
    r.add_argument("--path", type=Path, help="benchmark a local checkout instead of cloning")
    r.add_argument("--crates", default="", help="comma list of crate names to focus on")
    r.add_argument("--rank", type=int)
    run_args(r)

    a = sub.add_parser("aggregate")
    a.add_argument("--results", type=Path, default=ROOT / "out")
    a.add_argument("--data", type=Path, default=ROOT / "data")
    a.add_argument("--readme", type=Path, default=ROOT / "README.md")
    a.add_argument("--date")

    al = sub.add_parser("all")
    al.add_argument("--top", type=int)
    al.add_argument("--max-repos", type=int)
    al.add_argument("--jobs", type=int, default=2)
    al.add_argument("--data", type=Path, default=ROOT / "data")
    al.add_argument("--readme", type=Path, default=ROOT / "README.md")
    run_args(al)

    args = ap.parse_args(argv)
    cfg = load_config(args.config)

    if args.cmd == "discover":
        if args.repos:
            repos = [{"repo": r.strip(), "url": f"https://github.com/{r.strip()}", "rank": None, "crates": []}
                     for r in args.repos.split(",") if r.strip()]
        else:
            repos = discover(cfg, args.top, args.max_repos)
        if args.json:
            print(json.dumps({"include": [{"repo": x["repo"], "url": x["url"], "rank": x["rank"] or 0,
                                           "crates": ",".join(x["crates"])} for x in repos]}))
        else:
            for x in repos:
                print(f"{x['rank'] or '-':>4}  {x['repo']:<40} {','.join(x['crates'])}")
        return 0

    if args.cmd == "aggregate":
        aggregate(args.results, args.data, args.readme, args.date)
        return 0

    only = {x for x in args.only.split(",") if x}
    skip = {x for x in args.skip.split(",") if x}
    if "udeps" in skip:
        cfg["_skip_udeps"] = True
        skip.discard("udeps")
    unknown = (only | skip) - set(checks.BY_NAME)
    if unknown:
        ap.error(f"unknown checks: {', '.join(sorted(unknown))}")
    tools = tool_versions()

    def one(repo, url, crates, rank, path=None):
        res = run_repo(cfg, repo, url, crates, rank, args.work, only, skip, args.keep, path)
        res["tools"] = tools
        write_json(args.out / f"{slug_file(repo)}.json", res)
        return res

    if args.cmd == "run":
        if args.path:
            repo = args.repo or args.path.resolve().name
            res = one(repo, args.url, [c for c in args.crates.split(",") if c], args.rank, args.path)
        else:
            if not args.repo:
                ap.error("--repo or --path is required")
            url = args.url or f"https://github.com/{args.repo}"
            res = one(args.repo, url, [c for c in args.crates.split(",") if c], args.rank or None)
        print(json.dumps(res.get("summary", {}), indent=1))
        return 1 if res.get("error") else 0

    if args.cmd == "all":
        repos = discover(cfg, args.top, args.max_repos)
        log(f"benchmarking {len(repos)} repos with {args.jobs} jobs")
        with cf.ThreadPoolExecutor(args.jobs) as ex:
            futs = [ex.submit(one, x["repo"], x["url"], x["crates"], x["rank"]) for x in repos]
            for f in cf.as_completed(futs):
                try:
                    f.result()
                except Exception:
                    log(traceback.format_exc())
        aggregate(args.out, args.data, args.readme)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
