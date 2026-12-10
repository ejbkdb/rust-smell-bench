"""Fast unit tests for output parsers (no tools needed)."""
from __future__ import annotations

import unittest

from bench.bench import normalize_repo
from bench.checks import depgraph, history, llvm_lines, modules, unused_deps
from bench.common import is_product_source, pct, tarjan_scc


class Parsers(unittest.TestCase):
    def test_normalize_repo(self):
        self.assertEqual(normalize_repo("https://github.com/serde-rs/serde"), "serde-rs/serde")
        self.assertEqual(normalize_repo("https://github.com/rust-lang/libc.git"), "rust-lang/libc")
        self.assertEqual(normalize_repo("https://github.com/tokio-rs/tokio/tree/master/tokio"), "tokio-rs/tokio")
        self.assertIsNone(normalize_repo("https://gitlab.com/x/y"))
        self.assertIsNone(normalize_repo(None))

    def test_product_source(self):
        self.assertTrue(is_product_source("src/lib.rs"))
        self.assertTrue(is_product_source("crates/a/src/x/y.rs"))
        self.assertFalse(is_product_source("tests/it.rs"))
        self.assertFalse(is_product_source("crates/a/benches/b.rs"))
        self.assertFalse(is_product_source("build.rs"))
        self.assertFalse(is_product_source("target/debug/build/x/out/gen.rs"))
        self.assertTrue(is_product_source("src/target/apple.rs"))  # module named target
        self.assertFalse(is_product_source("README.md"))

    def test_module_key(self):
        mk = history.module_key
        self.assertIsNone(mk("src/lib.rs"))
        self.assertEqual(mk("src/de.rs"), "src/de")
        self.assertEqual(mk("src/de/value.rs"), "src/de")
        self.assertEqual(mk("serde/src/de/mod.rs"), "serde/src/de")
        self.assertNotEqual(mk("a/src/x.rs"), mk("b/src/x.rs"))

    def test_tarjan(self):
        edges = {"a": {"b"}, "b": {"a", "c"}, "c": set(), "d": {"d"}}
        sccs = {tuple(c) for c in tarjan_scc({"a", "b", "c", "d"}, edges)}
        self.assertIn(("a", "b"), sccs)
        self.assertIn(("c",), sccs)

    def test_pct(self):
        self.assertEqual(pct([1, 2, 3, 4, 5], .5), 3)
        self.assertEqual(pct([], .9), 0.0)

    def test_machete(self):
        out = ("cargo-machete found the following unused dependencies in this directory:\n"
               "smelly -- ./smelly/Cargo.toml:\n\titoa\n\tlog\n\nother -- ./o/Cargo.toml:\n\tregex\n\nDone!\n")
        self.assertEqual(unused_deps.parse_machete(out),
                         [{"crate": "smelly", "dep": "itoa"}, {"crate": "smelly", "dep": "log"},
                          {"crate": "other", "dep": "regex"}])

    def test_udeps(self):
        out = ('noise\n{"success":false,"unused_deps":{"smelly 0.1.0 (path+file:///x)":'
               '{"manifest_path":"/x/Cargo.toml","normal":["itoa"],"development":[],"build":[]}},"note":null}')
        self.assertEqual(unused_deps.parse_udeps(out), [{"crate": "smelly", "dep": "itoa", "kind": "normal"}])

    def test_llvm_lines(self):
        out = """  Lines               Copies             Function name
  -----               ------             -------------
  8261                322                (TOTAL)
   904 (10.9%, 10.9%)   8 (2.5%,  2.5%)  <core::slice::iter::Iter<T> as core::iter::traits::iterator::Iterator>::fold
   120 (1.4%, 12.3%)    8 (2.5%,  5.0%)  smelly::generic_sum
    40 (0.5%, 12.8%)    1 (0.3%,  5.3%)  smelly::long::long_fn
"""
        r = llvm_lines.parse(out, "smelly")
        self.assertEqual((r["llvm_lines"], r["copies"], r["functions"]), (8261, 322, 3))
        self.assertEqual((r["own_lines"], r["own_copies"], r["own_max_copies"]), (160, 9, 8))

    def test_llvm_lines_v0_mangling(self):
        out = """  Lines               Copies             Function name
  -----               ------             -------------
  7820                321                (TOTAL)
    12 (0.2%, 88.9%)    1 (0.3%, 61.1%)  smelly[8f49dfd0a9fcd9f8]::generic_sum::<f32>
    12 (0.2%, 89.0%)    1 (0.3%, 61.4%)  smelly[8f49dfd0a9fcd9f8]::generic_sum::<f64>
     7 (0.1%, 96.1%)    1 (0.3%, 80.1%)  smelly[8f49dfd0a9fcd9f8]::generic_sum::<f32>::{closure#0}
    97 (1.2%, 30.4%)    1 (0.3%,  3.4%)  <core[dae7ea8d17805511]::slice::iter::Iter<f32> as core[dae7ea8d17805511]::iter::traits::iterator::Iterator>::fold::<f64, F>
    97 (1.2%, 31.6%)    1 (0.3%,  3.7%)  <core[dae7ea8d17805511]::slice::iter::Iter<f64> as core[dae7ea8d17805511]::iter::traits::iterator::Iterator>::fold::<f64, G>
"""
        r = llvm_lines.parse(out, "smelly")
        names = {x["fn"]: x["copies"] for x in r["_by_copies"]}
        self.assertEqual(names["smelly::generic_sum"], 2)
        self.assertEqual(names["smelly::generic_sum::{closure#0}"], 1)
        self.assertEqual(names["<core::slice::iter::Iter as core::iter::traits::iterator::Iterator>::fold"], 2)
        self.assertEqual(r["own_max_copies"], 2)

    def test_depgraph(self):
        dot = 'digraph {\n    0 [ label = "a" shape = box]\n    1 [ label = "b" shape = box]\n    0 -> 1 [ ]\n}\n'
        names, edges = depgraph.parse_dot(dot)
        self.assertEqual(names, {"0": "a", "1": "b"})
        self.assertEqual(dict(edges), {"0": {"1"}})

    def test_modules_graph(self):
        dot = '''
    "p" [label="crate|p", fillcolor="#5397c8"]; // "crate" node
    "p::a" [label="pub mod|a", fillcolor="#81c169"]; // "mod" node
    "p::a::A" [label="pub struct|a::A", fillcolor="#81c169"]; // "struct" node
    "p::a::h" [label="pub(crate) fn|a::h", fillcolor="#81c169"]; // "fn" node
    "p::b" [label="pub mod|b", fillcolor="#81c169"]; // "mod" node
    "p::b::B" [label="pub struct|b::B", fillcolor="#81c169"]; // "struct" node
    "p" -> "p::a" [label="owns", color="#000000", style="solid"] [constraint=true]; // "owns" edge
    "p" -> "p::b" [label="owns", color="#000000", style="solid"] [constraint=true]; // "owns" edge
    "p::a" -> "p::a::A" [label="owns", color="#000000", style="solid"] [constraint=true]; // "owns" edge
    "p::a" -> "p::a::h" [label="owns", color="#000000", style="solid"] [constraint=true]; // "owns" edge
    "p::b" -> "p::b::B" [label="owns", color="#000000", style="solid"] [constraint=true]; // "owns" edge
    "p::a" -> "p::b::B" [label="uses", color="#7f7f7f", style="dashed"] [constraint=false]; // "uses" edge
    "p::b" -> "p::a::A" [label="uses", color="#7f7f7f", style="dashed"] [constraint=false]; // "uses" edge
    "p::b" -> "p::a::h" [label="uses", color="#7f7f7f", style="dashed"] [constraint=false]; // "uses" edge
'''
        g = modules.analyze_graph(*modules.parse_dot(dot))
        self.assertEqual(g["modules"], 3)
        self.assertEqual(g["cycles"], 1)
        self.assertEqual(g["reach_in_edges"], 1)  # b -> a::h (pub(crate))


if __name__ == "__main__":
    unittest.main()
