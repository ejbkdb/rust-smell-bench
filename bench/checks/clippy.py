"""Clippy lints: default lints plus pedantic, too_many_lines and cognitive_complexity,
with thresholds from config written into a generated clippy.toml (CLIPPY_CONF_DIR).

Source-level `#[allow(clippy::..)]`/`#[expect(clippy::..)]` attributes and `allow` entries in
`[lints.clippy]` tables would hide exactly what we measure, so clippy runs on a scratch copy
with those suppressions removed (config `clippy.strip_allows`). The number of suppressions is
reported as `source_allows`. `--cap-lints warn` keeps `#![deny(warnings)]` crates building."""
from __future__ import annotations

import json
import re
import shutil
from collections import Counter, defaultdict
from functools import lru_cache

from ..common import CheckError, Context, sh
from pathlib import Path

NAME = "clippy"
FOCUS = ["too_many_arguments", "type_complexity", "too_many_lines", "cognitive_complexity"]


@lru_cache(maxsize=1)
def lint_groups() -> dict[str, str]:
    """lint name (underscored) -> group, parsed from `clippy-driver -W help`."""
    p = sh(["clippy-driver", "-W", "help"], timeout=60)
    groups: dict[str, str] = {}
    for line in p.out.splitlines():
        m = re.match(r"\s*clippy::([a-z_-]+)\s{2,}(clippy::.*)$", line)
        if not m or m.group(1) == "all":
            continue
        for lint in m.group(2).split(","):
            lint = lint.strip().removeprefix("clippy::").replace("-", "_")
            if lint:
                groups[lint] = m.group(1)
    return groups


ATTR_RE = re.compile(r"\b(allow|expect)\s*\(")
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
SECTION_RE = re.compile(r"^\s*\[(workspace\.)?lints\.clippy\]\s*$")


def strip_attr_allows(text: str) -> tuple[str, Counter]:
    """Remove `clippy::*` entries from every allow(...)/expect(...) list in Rust source."""
    removed: Counter = Counter()
    out, i = [], 0
    for m in ATTR_RE.finditer(text):
        if m.start() < i:
            continue
        # only inside attributes: the nearest preceding non-space text must be `#[`, `#![` or `cfg_attr(..,`
        before = text[max(0, m.start() - 200):m.start()]
        if "#" not in before or not re.search(r"#!?\[[^\]]*$", before):
            continue
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
        inner = LINE_COMMENT_RE.sub("", text[m.end():j - 1])
        parts, buf, d = [], "", 0
        for ch in inner:
            if ch == "," and d == 0:
                parts.append(buf)
                buf = ""
                continue
            d += {"(": 1, ")": -1}.get(ch, 0)
            buf += ch
        parts.append(buf)
        parts = [x.strip() for x in parts if x.strip()]
        lints = [x for x in parts if x.startswith("clippy::")]
        if not lints:
            continue
        removed.update(x.removeprefix("clippy::") for x in lints)
        keep = [x for x in parts if not x.startswith("clippy::")]
        if all(x.replace(" ", "").startswith("reason=") for x in keep):
            keep = []
        out.append(text[i:m.end()] + ", ".join(keep) + ")")
        i = j
    out.append(text[i:])
    return "".join(out), removed


def strip_manifest_allows(text: str) -> tuple[str, Counter]:
    """Turn `allow` levels in [lints.clippy] / [workspace.lints.clippy] tables into `warn`."""
    removed: Counter = Counter()
    lines, in_section = text.splitlines(keepends=True), False
    for n, line in enumerate(lines):
        if line.lstrip().startswith("["):
            in_section = bool(SECTION_RE.match(line))
            continue
        if in_section and re.search(r"[\"']allow[\"']", line):
            removed[line.split("=")[0].strip().strip('"')] += 1
            lines[n] = re.sub(r"([\"'])allow([\"'])", r"\1warn\2", line)
    return "".join(lines), removed


def prepare_source(ctx: Context) -> tuple[Path, Counter]:
    """Copy the checkout (minus .git/target) and strip clippy suppressions from the copy."""
    dst = ctx.work_dir / "clippy-src"
    shutil.rmtree(dst, ignore_errors=True)
    root = ctx.repo_dir

    def ignore(d: str, names: list[str]) -> set[str]:
        in_src = "src" in Path(d).relative_to(root).parts
        return {n for n in names if n == ".git" or (n == "target" and not in_src)}

    shutil.copytree(root, dst, symlinks=True, ignore=ignore)
    removed: Counter = Counter()
    for f in dst.rglob("*"):
        if f.is_symlink() or not f.is_file():
            continue
        if f.suffix == ".rs":
            fn = strip_attr_allows
        elif f.name == "Cargo.toml":
            fn = strip_manifest_allows
        else:
            continue
        try:
            text = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        new, r = fn(text)
        if r:
            f.write_text(new)
            removed.update(r)
    return dst, removed


def write_conf(ctx: Context) -> str:
    d = ctx.work_dir / "clippy-conf"
    d.mkdir(parents=True, exist_ok=True)
    th = ctx.th
    (d / "clippy.toml").write_text(
        f"cognitive-complexity-threshold = {th['cognitive_complexity']}\n"
        f"too-many-lines-threshold = {th['too_many_lines']}\n"
        f"too-many-arguments-threshold = {th['too_many_arguments']}\n"
        f"type-complexity-threshold = {th['type_complexity']}\n"
    )
    return str(d)


def run(ctx: Context) -> dict:
    env = {"CLIPPY_CONF_DIR": write_conf(ctx), "CARGO_TARGET_DIR": str(ctx.target_dir(NAME)),
           "CARGO_TERM_COLOR": "never"}
    # Only the target crates: workspaces often hold test-harness crates that need special features.
    def pkg_args(root: Path) -> list[str]:
        # package IDs embed the checkout path; point them at the scratch copy
        specs = [c.spec.replace(str(ctx.repo_dir.resolve()), str(root.resolve())) for c in ctx.crates]
        return [a for sp in specs for a in ("-p", sp)] or ["--workspace"]
    lint_args = ["--message-format=json", "--", "--cap-lints", "warn",
           "-W", "clippy::pedantic", "-W", "clippy::too_many_lines", "-W", "clippy::cognitive_complexity"]
    strip = ctx.cfg.get("clippy", {}).get("strip_allows", True)
    removed: Counter = Counter()
    ws_root = ctx.ws_root
    try:
        src = ctx.repo_dir
        if strip:
            src, removed = prepare_source(ctx)
            ws_root = src / ctx.ws_root.relative_to(ctx.repo_dir)
        cmd = ["cargo", "clippy", *pkg_args(src), *lint_args]
        p = sh(cmd, cwd=ws_root, timeout=ctx.timeout(NAME), env=env)
    finally:
        ctx.cleanup(NAME)
        shutil.rmtree(ctx.work_dir / "clippy-src", ignore_errors=True)
    r = parse(ctx, p)
    r["metrics"]["source_allows"] = sum(removed.values())
    r["metrics"]["strip_allows"] = bool(strip)
    r["top"]["source_allows"] = [{"lint": k, "count": v} for k, v in removed.most_common(15)]
    return r


def parse(ctx: Context, p) -> dict:
    groups = lint_groups()
    seen = set()
    by_lint: Counter = Counter()
    examples: dict[str, list] = defaultdict(list)
    errors = 0
    for line in p.out.splitlines():
        if not line.startswith("{"):
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if msg.get("reason") != "compiler-message":
            continue
        m = msg["message"]
        if m.get("level") == "error":
            errors += 1
        code = (m.get("code") or {}).get("code") or ""
        if not code.startswith("clippy::"):
            continue
        span = next((s for s in m.get("spans", []) if s.get("is_primary")), None)
        if not span or span["file_name"].startswith("/"):  # dependency / sysroot
            continue
        lint = code.removeprefix("clippy::")
        key = (lint, span["file_name"], span["line_start"], span["column_start"])
        if key in seen:
            continue
        seen.add(key)
        by_lint[lint] += 1
        if lint in FOCUS and len(examples[lint]) < 15:
            rel = ctx.rel(ctx.ws_root / span["file_name"])
            examples[lint].append({"file": rel, "line": span["line_start"], "message": m["message"][:160]})

    if p.timed_out and not by_lint:
        raise CheckError("clippy timed out", p)
    if not p.ok and not by_lint:
        raise CheckError(f"clippy failed (exit {p.code}, {errors} errors)", p)

    by_group: Counter = Counter()
    for lint, n in by_lint.items():
        by_group[groups.get(lint, "unknown")] += n
    metrics = {
        "warnings": sum(by_lint.values()),
        "distinct_lints": len(by_lint),
        **{lint: by_lint.get(lint, 0) for lint in FOCUS},
        **{f"group_{g}": n for g, n in sorted(by_group.items())},
        "build_errors": errors,
    }
    return {
        "status": "ok" if p.ok else "partial",
        "metrics": metrics,
        "top": {"lints": [{"lint": k, "count": v, "group": groups.get(k, "unknown")}
                          for k, v in by_lint.most_common(20)],
                **{lint: examples[lint] for lint in FOCUS if examples[lint]}},
    }
