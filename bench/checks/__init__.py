"""Checks, in run order. Cheap source-only checks first; history needs complexity's per-file
results; build-heavy checks last so a timeout there still leaves the rest."""
from . import clippy, complexity, depgraph, geiger, history, llvm_lines, modules, smells, unused_deps

ALL = [smells, complexity, history, depgraph, unused_deps, clippy, modules, llvm_lines, geiger]
BY_NAME = {m.NAME: m for m in ALL}
