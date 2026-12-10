"""Shared plumbing: subprocess runner, run context, small stats helpers."""
from __future__ import annotations

import json
import os
import shutil
import signal
import statistics
import subprocess
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "bench.toml"


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


@dataclass
class Proc:
    code: int
    out: str
    err: str
    seconds: float
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.timed_out

    def tail(self, n: int = 2000) -> str:
        return (self.err or self.out)[-n:]


def sh(cmd: list[str], cwd: Path | str | None = None, timeout: float = 600,
       env: dict | None = None, stdout_path: Path | None = None) -> Proc:
    """Run a command; kill the whole process group on timeout."""
    full_env = {**os.environ, **(env or {})}
    t0 = time.monotonic()
    out_f = open(stdout_path, "w") if stdout_path else subprocess.PIPE
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=full_env, stdout=out_f,
                             stderr=subprocess.PIPE, text=True, start_new_session=True)
    except FileNotFoundError as e:
        if stdout_path:
            out_f.close()
        return Proc(127, "", str(e), 0.0)
    try:
        out, err = p.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        timed_out = True
    finally:
        if stdout_path:
            out_f.close()
    return Proc(p.returncode if not timed_out else -9, out or "", err or "",
                time.monotonic() - t0, timed_out)


class CheckError(Exception):
    """Raised by a check when its tool failed and there is nothing to report."""

    def __init__(self, msg: str, proc: Proc | None = None):
        super().__init__(msg)
        self.detail = proc.tail() if proc else ""


@dataclass
class Crate:
    name: str
    manifest: Path
    has_lib: bool
    pkgid: str = ""   # full cargo package ID spec; bare names can be ambiguous

    @property
    def spec(self) -> str:
        return self.pkgid or self.name


@dataclass
class Context:
    repo: str                 # owner/name
    repo_dir: Path            # checkout
    ws_root: Path             # cargo workspace root holding the target crates
    crates: list[Crate]       # target crates (libs first), within ws_root's workspace
    work_dir: Path            # scratch space for target dirs, tool output
    cfg: dict
    shared: dict = field(default_factory=dict)  # results shared between checks

    @property
    def th(self) -> dict:
        return self.cfg["thresholds"]

    def timeout(self, check: str) -> float:
        return float(self.cfg["timeouts"].get(check, 1200))

    def target_dir(self, check: str) -> Path:
        d = self.work_dir / f"target-{check}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def cleanup(self, check: str) -> None:
        shutil.rmtree(self.work_dir / f"target-{check}", ignore_errors=True)

    def lib_crates(self) -> list[Crate]:
        libs = [c for c in self.crates if c.has_lib]
        return libs[: int(self.cfg["limits"]["per_crate_tools_max"])]

    def rel(self, p: str | Path) -> str:
        """Path relative to the repo checkout (as git reports it)."""
        p = Path(p)
        try:
            return str(p.resolve().relative_to(self.repo_dir.resolve()))
        except ValueError:
            return str(p)


SKIP_PARTS = {"target", ".git", "tests", "benches", "examples", "fuzz", "testdata", "test-data"}


def is_product_source(rel_path: str) -> bool:
    """True for .rs files that are product code (not tests/benches/examples/build scripts)."""
    parts = Path(rel_path).parts
    if not rel_path.endswith(".rs") or parts[-1] == "build.rs":
        return False
    for i, p in enumerate(parts[:-1]):
        if p.startswith("."):
            return False
        # `target` is cargo's build dir unless it's a module inside src/ (e.g. cc-rs src/target/)
        if p in SKIP_PARTS and not (p == "target" and "src" in parts[:i]):
            return False
    return True


def pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 2) if values else 0.0


def tarjan_scc(nodes: set[str], edges: dict[str, set[str]]) -> list[list[str]]:
    """Strongly connected components (iterative Tarjan)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    out: list[list[str]] = []
    counter = 0
    for root in sorted(nodes):
        if root in index:
            continue
        work = [(root, iter(sorted(edges.get(root, ()))))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, iter(sorted(edges.get(w, ())))))
                    advanced = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(sorted(comp))
    return out


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=False) + "\n")
    tmp.replace(path)
