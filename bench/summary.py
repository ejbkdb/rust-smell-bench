"""Headline metrics: one flat row per repo, shared by the dashboard, README and history.

`per_kloc` metrics are divided by thousands of source lines so big and small repos compare.
Every metric is "lower is better" except where `better` says otherwise."""
from __future__ import annotations

METRICS = [
    # key, label, group, check, metric, per_kloc
    ("kloc", "KLOC", "size", None, None, False),
    ("clippy_per_kloc", "Clippy warnings / KLOC", "clippy", "clippy", "warnings", True),
    ("pedantic_per_kloc", "Pedantic / KLOC", "clippy", "clippy", "group_pedantic", True),
    ("allows_per_kloc", "#[allow(clippy)] / KLOC", "clippy", "clippy", "source_allows", True),
    ("too_many_arguments", "too_many_arguments", "clippy", "clippy", "too_many_arguments", False),
    ("type_complexity", "type_complexity", "clippy", "clippy", "type_complexity", False),
    ("too_many_lines", "too_many_lines", "clippy", "clippy", "too_many_lines", False),
    ("cognitive_complexity", "cognitive_complexity", "clippy", "clippy", "cognitive_complexity", False),
    ("cyclomatic_mean", "Cyclomatic mean", "complexity", "complexity", "cyclomatic_mean", False),
    ("cyclomatic_p90", "Cyclomatic p90", "complexity", "complexity", "cyclomatic_p90", False),
    ("cyclomatic_p99", "Cyclomatic p99", "complexity", "complexity", "cyclomatic_p99", False),
    ("cyclomatic_max", "Cyclomatic max", "complexity", "complexity", "cyclomatic_max", False),
    ("fns_cyclomatic_over_pct", "% fns cyclomatic > 10", "complexity", "complexity", "fns_cyclomatic_over_pct", False),
    ("cognitive_mean", "Cognitive mean", "complexity", "complexity", "cognitive_mean", False),
    ("cognitive_p90", "Cognitive p90", "complexity", "complexity", "cognitive_p90", False),
    ("cognitive_p99", "Cognitive p99", "complexity", "complexity", "cognitive_p99", False),
    ("cognitive_max", "Cognitive max", "complexity", "complexity", "cognitive_max", False),
    ("fns_cognitive_over_pct", "% fns cognitive > 15", "complexity", "complexity", "fns_cognitive_over_pct", False),
    ("max_nesting", "Max nesting", "complexity", "smells", "max_nesting", False),
    ("worst_fn", "Most complex function", "complexity", "complexity", "worst_fn", False),
    ("mi_mean", "MI mean (files)", "maintainability", "complexity", "mi_mean", False),
    ("mi_min", "MI worst file", "maintainability", "complexity", "mi_min", False),
    ("files_low_mi", "Files MI < 20", "maintainability", "complexity", "files_low_mi", False),
    ("fns_low_mi", "Fns MI < 20", "maintainability", "complexity", "fns_low_mi", False),
    ("halstead_bugs_per_kloc", "Halstead bugs / KLOC", "maintainability", "complexity", "halstead_bugs", True),
    ("halstead_volume_p90", "Halstead volume p90", "maintainability", "complexity", "halstead_volume_p90", False),
    ("halstead_difficulty_p90", "Halstead difficulty p90", "maintainability", "complexity", "halstead_difficulty_p90", False),
    ("halstead_effort_p90", "Halstead effort p90", "maintainability", "complexity", "halstead_effort_p90", False),
    ("nargs_mean", "Args mean", "maintainability", "complexity", "nargs_mean", False),
    ("nargs_max", "Args max", "maintainability", "complexity", "nargs_max", False),
    ("fns_many_args", "Fns > 7 args", "maintainability", "complexity", "fns_many_args", False),
    ("nexits_mean", "Exits mean", "maintainability", "complexity", "nexits_mean", False),
    ("nexits_max", "Exits max", "maintainability", "complexity", "nexits_max", False),
    ("fns_many_exits", "Fns > 5 exits", "maintainability", "complexity", "fns_many_exits", False),
    ("llvm_lines_per_kloc", "LLVM lines / KLOC", "generics", "llvm_lines", "llvm_lines", True),
    ("copies_per_fn", "Copies per fn", "generics", "llvm_lines", "copies_per_fn", False),
    ("own_max_copies", "Max copies (own fn)", "generics", "llvm_lines", "own_max_copies", False),
    ("module_cycles", "Module cycles", "structure", "modules", "cycles", False),
    ("modules_in_cycles", "Modules in cycles", "structure", "modules", "modules_in_cycles", False),
    ("reach_in_per_kloc", "Reach-in edges / KLOC", "structure", "modules", "reach_in_edges", True),
    ("workspace_crates", "Workspace crates", "structure", "depgraph", "workspace_crates", False),
    ("total_deps", "Dependencies (transitive)", "structure", "depgraph", "total_deps", False),
    ("unused_deps", "Unused deps", "structure", "unused_deps", "unused", False),
    ("clone_per_kloc", ".clone() / KLOC", "smells", "smells", "clone_calls", True),
    ("unwrap_per_kloc", "unwrap+expect / KLOC", "smells", "smells", "_unwrap_expect", True),
    ("shared_mut_per_kloc", "Rc<RefCell>/Arc<Mutex> / KLOC", "smells", "smells", "shared_mut", True),
    ("huge_matches", "Huge matches", "smells", "smells", "huge_matches", False),
    ("deep_if_let", "if-let > 3 deep", "smells", "smells", "deep_if_let", False),
    ("god_structs", "God structs (15+ fields)", "smells", "smells", "god_structs", False),
    ("big_impls", "Impls > 500 lines", "smells", "smells", "big_impls", False),
    ("pub_item_ratio", "pub item ratio", "smells", "smells", "pub_item_ratio", False),
    ("lifetime_soup", "Types with 3+ lifetimes", "smells", "smells", "lifetime_soup_types", False),
    ("undocumented_unsafe", "Unsafe blocks w/o SAFETY", "unsafe", "smells", "unsafe_blocks_undocumented", False),
    ("geiger_own_unsafe", "Unsafe used (own)", "unsafe", "geiger", "own_unsafe", False),
    ("geiger_deps_unsafe", "Unsafe used (deps)", "unsafe", "geiger", "deps_unsafe", False),
    ("hotspot_files", "Churn x complexity hotspots", "history", "history", "hotspot_files", False),
    ("top_hotspot", "Top hotspot file", "history", "history", "_top_hotspot", False),
    ("hidden_coupling", "Hidden coupling pairs", "history", "history", "hidden_coupling_pairs", False),
    ("commits_1y", "Commits (1y)", "history", "history", "commits", False),
]
HIGHER_IS_BETTER = {"mi_mean", "mi_min"}
TEXT = {"worst_fn", "top_hotspot"}
NEUTRAL = {"kloc", "commits_1y", "workspace_crates"}


def definitions() -> list[dict]:
    return [{"key": k, "label": label, "group": g, "check": c, "per_kloc": pk,
             "kind": "text" if k in TEXT else "number",
             "better": "higher" if k in HIGHER_IS_BETTER else ("none" if k in NEUTRAL | TEXT else "lower")}
            for k, label, g, c, _, pk in METRICS]


def summarize(result: dict) -> dict:
    checks = result.get("checks", {})

    def metric(check: str, name: str):
        c = checks.get(check) or {}
        m = c.get("metrics") or {}
        if name == "_unwrap_expect" and "unwrap_calls" in m:
            return m["unwrap_calls"] + m["expect_calls"]
        if name.startswith("group_") and c.get("status") in ("ok", "partial"):
            return m.get(name, 0)  # clippy omits empty groups
        if name == "_top_hotspot":
            hs = (c.get("top") or {}).get("hotspots") or []
            return f"{hs[0]['file']} ({hs[0]['churn']}× churn)" if hs else None
        return m.get(name)

    sloc = metric("complexity", "sloc") or metric("smells", "code_lines") or 0
    kloc = sloc / 1000 if sloc else None
    out = {}
    for key, _, _, check, name, per_kloc in METRICS:
        if key == "kloc":
            out[key] = round(kloc, 1) if kloc else None
            continue
        v = metric(check, name)
        if v is not None and per_kloc:
            v = round(v / kloc, 2) if kloc else None
        out[key] = v
    return out
