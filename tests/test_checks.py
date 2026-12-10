"""Integration tests: every check must detect the smell planted for it in fixtures/smelly.

The fixture is copied to a temp dir and given a synthetic git history so the history
checks have known hotspots and co-change coupling. Checks whose tool is not installed
are skipped (CI installs all of them).

    python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench.bench import run_repo
from bench.common import ROOT, load_config

FIXTURE = ROOT / "fixtures" / "smelly"
TOOLS = {
    "clippy": ["cargo", "clippy", "--version"],
    "complexity": ["rust-code-analysis-cli", "--version"],
    "llvm_lines": ["cargo", "llvm-lines", "--version"],
    "modules": ["cargo", "modules", "--version"],
    "depgraph": ["cargo", "depgraph", "--help"],
    "unused_deps": ["cargo", "machete", "--version"],
    "geiger": ["cargo", "geiger", "--version"],
}


def have(cmd: list[str]) -> bool:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=60).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def git(cwd: Path, *args: str) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


def touch(p: Path, marker: str) -> None:
    with open(p, "a") as f:
        f.write(f"// {marker}\n")


def make_history(repo: Path) -> None:
    src = repo / "smelly" / "src"
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "initial")
    # a.rs and b.rs live in unrelated modules but always change together -> hidden coupling
    for i in range(6):
        touch(src / "a.rs", f"a{i}")
        touch(src / "b.rs", f"b{i}")
        git(repo, "commit", "-qam", f"couple {i}")
    # lib.rs is the most complex file and changes most -> churn x complexity hotspot
    for i in range(10):
        touch(src / "lib.rs", f"l{i}")
        git(repo, "commit", "-qam", f"churn {i}")


class FixtureChecks(unittest.TestCase):
    result: dict

    @classmethod
    def setUpClass(cls):
        scanner = ROOT / "scanner" / "target" / "release" / "smell-scan"
        if not scanner.exists() and not os.environ.get("SMELL_SCAN"):
            subprocess.run(["cargo", "build", "--release", "--manifest-path", str(ROOT / "scanner" / "Cargo.toml")],
                           check=True)
        cls.tmp = Path(tempfile.mkdtemp(prefix="smelly-"))
        repo = cls.tmp / "repo"
        # skip cargo's build dir and lockfile, but keep the src/target/ module
        shutil.copytree(FIXTURE, repo, ignore=lambda d, names: {
            n for n in names if n == "Cargo.lock" or (n == "target" and Path(d).name != "src")})
        make_history(repo)
        cfg = load_config()
        skip = {name for name, cmd in TOOLS.items() if not have(cmd)}
        if not have(["cargo", f"+{os.environ.get('BENCH_NIGHTLY', 'nightly')}", "udeps", "--version"]):
            cfg["_skip_udeps"] = True
        cls.skipped = skip
        cls.result = run_repo(cfg, "fixture/smelly", None, ["smelly"], None, cls.tmp / "work",
                              only=set(), skip=skip, keep=True, local_path=repo)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def metrics(self, check: str) -> dict:
        if check in self.skipped:
            self.skipTest(f"{check}: tool not installed")
        c = self.result["checks"][check]
        self.assertIn(c["status"], ("ok", "partial"), f"{check} failed: {c.get('error')}\n{c.get('detail', '')}")
        return c["metrics"]

    # ---- clippy
    def test_clippy_too_many_arguments(self):
        self.assertGreaterEqual(self.metrics("clippy")["too_many_arguments"], 1)

    def test_clippy_counts_lints_suppressed_in_source(self):
        m = self.metrics("clippy")
        self.assertEqual(m["too_many_arguments"], 2)  # one of them is behind #[allow(..)]
        self.assertGreaterEqual(m["source_allows"], 1)

    def test_clippy_type_complexity(self):
        self.assertGreaterEqual(self.metrics("clippy")["type_complexity"], 1)

    def test_clippy_too_many_lines_uses_config_threshold(self):
        # long_fn is 90 lines: only flagged because clippy.toml sets the threshold to 80
        self.assertGreaterEqual(self.metrics("clippy")["too_many_lines"], 1)

    def test_clippy_cognitive_complexity(self):
        self.assertGreaterEqual(self.metrics("clippy")["cognitive_complexity"], 1)

    def test_clippy_pedantic(self):
        self.assertGreaterEqual(self.metrics("clippy").get("group_pedantic", 0), 1)

    # ---- complexity metrics
    def test_rca_cognitive_hotspot(self):
        m = self.metrics("complexity")
        self.assertGreater(m["cognitive_max"], 15)
        self.assertGreaterEqual(m["fns_cognitive_over"], 1)
        top = self.result["checks"]["complexity"]["top"]["cognitive"][0]
        self.assertEqual(top["name"], "tangled")

    def test_rca_maintainability_and_halstead(self):
        m = self.metrics("complexity")
        self.assertGreater(m["mi_mean"], 0)
        self.assertGreater(m["halstead_bugs"], 0)
        self.assertGreater(m["halstead_volume_p90"], 0)
        self.assertGreater(m["halstead_effort_max"], 0)

    def test_rca_distribution_args_exits(self):
        m = self.metrics("complexity")
        for k in ("cyclomatic_mean", "cyclomatic_p99", "cognitive_mean", "cognitive_p99"):
            self.assertGreater(m[k], 0, k)
        self.assertGreaterEqual(m["nargs_max"], 9)        # too_many_hidden
        self.assertGreaterEqual(m["fns_many_exits"], 1)   # many_exits
        self.assertTrue(m["worst_fn"].startswith("tangled "))

    def test_summary_exposes_complexity(self):
        s = self.result["summary"]
        for k in ("cyclomatic_mean", "cyclomatic_p99", "cyclomatic_max", "cognitive_p99", "worst_fn",
                  "mi_min", "fns_low_mi", "halstead_bugs_per_kloc", "halstead_effort_p90",
                  "nargs_max", "nexits_max", "fns_many_exits", "top_hotspot"):
            self.assertIsNotNone(s.get(k), k)

    def test_llvm_lines_generic_copies(self):
        m = self.metrics("llvm_lines")
        self.assertGreater(m["llvm_lines"], 0)
        self.assertGreaterEqual(m["own_max_copies"], 8)  # generic_sum x 8 types

    # ---- structure and coupling
    def test_modules_cycle(self):
        m = self.metrics("modules")
        self.assertGreaterEqual(m["cycles"], 1)
        self.assertGreaterEqual(m["modules_in_cycles"], 2)

    def test_modules_reach_in(self):
        self.assertGreaterEqual(self.metrics("modules")["reach_in_edges"], 2)

    def test_depgraph_workspace(self):
        m = self.metrics("depgraph")
        self.assertEqual(m["workspace_crates"], 2)
        self.assertEqual(m["internal_edges"], 1)

    def test_unused_deps(self):
        m = self.metrics("unused_deps")
        self.assertGreaterEqual(m["unused"], 1)
        found = self.result["checks"]["unused_deps"]["top"]
        self.assertIn("itoa", [d["dep"] for d in found["machete"] + found["udeps"]])

    # ---- Rust-specific smells
    def test_smell_clone(self):
        self.assertEqual(self.metrics("smells")["clone_calls"], 3)  # test-module clone excluded

    def test_smell_shared_mutability(self):
        m = self.metrics("smells")
        self.assertGreaterEqual(m["rc_refcell"], 1)
        self.assertEqual(m["arc_mutex"], 1)
        self.assertEqual(m["arc_rwlock"], 1)

    def test_smell_unwrap_outside_tests(self):
        m = self.metrics("smells")
        self.assertEqual(m["unwrap_calls"], 1)  # 3 more unwraps live in #[cfg(test)]
        self.assertEqual(m["expect_calls"], 1)

    def test_smell_huge_match(self):
        self.assertEqual(self.metrics("smells")["huge_matches"], 1)

    def test_smell_deep_if_let(self):
        m = self.metrics("smells")
        self.assertEqual(m["deep_if_let"], 1)
        self.assertEqual(m["max_if_let_depth"], 4)

    def test_smell_deep_nesting(self):
        self.assertGreaterEqual(self.metrics("smells")["deep_nesting_fns"], 1)

    def test_smell_god_struct(self):
        self.assertEqual(self.metrics("smells")["god_structs"], 1)

    def test_smell_big_impl(self):
        self.assertEqual(self.metrics("smells")["big_impls"], 1)

    def test_smell_pub_everything(self):
        self.assertGreater(self.metrics("smells")["pub_item_ratio"], 0.9)

    def test_smell_lifetime_soup(self):
        self.assertEqual(self.metrics("smells")["lifetime_soup_types"], 1)

    def test_smell_undocumented_unsafe(self):
        m = self.metrics("smells")
        self.assertEqual(m["unsafe_blocks"], 2)
        self.assertEqual(m["unsafe_blocks_undocumented"], 1)  # the other has a SAFETY comment
        self.assertEqual(m["unsafe_fns_undocumented"], 1)

    def test_geiger_unsafe(self):
        self.assertGreaterEqual(self.metrics("geiger")["own_unsafe"], 1)

    # ---- history
    def test_history_hotspot(self):
        m = self.metrics("history")
        self.assertGreaterEqual(m["hotspot_files"], 1)
        top = self.result["checks"]["history"]["top"]["hotspots"][0]
        self.assertEqual(top["file"], "smelly/src/lib.rs")

    def test_history_hidden_coupling(self):
        self.assertGreaterEqual(self.metrics("history")["hidden_coupling_pairs"], 1)
        pair = self.result["checks"]["history"]["top"]["coupling"][0]
        self.assertEqual({pair["a"], pair["b"]}, {"smelly/src/a.rs", "smelly/src/b.rs"})

    def test_module_named_target_is_included(self):
        # src/target/ is a module (like cc-rs), not cargo's build dir: it must be scanned, and the
        # clippy scratch copy must keep it or the crate fails to compile
        self.assertEqual(self.metrics("smells")["files"], 7)
        self.assertEqual(self.metrics("complexity")["files"], 7)
        if "clippy" not in self.skipped:
            self.assertEqual(self.result["checks"]["clippy"]["status"], "ok")

    def test_summary_has_every_metric(self):
        s = self.result["summary"]
        self.assertGreater(s["kloc"], 0)
        self.assertIsNotNone(s["clone_per_kloc"])


if __name__ == "__main__":
    unittest.main()
