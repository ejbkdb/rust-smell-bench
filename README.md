# rust-smell-bench

Weekly code-smell benchmarks for the most-used Rust crates on crates.io. A GitHub Actions
matrix clones each repository, runs every check below, commits the numbers to `data/` and
publishes a dashboard to GitHub Pages.

<!-- bench:start -->
_Last run: 2026-12-10 · 32 repos · [dashboard](https://ejbkdb.github.io/rust-smell-bench/)_

| # | Repo | KLOC | Clippy warnings / KLOC | Cognitive p90 | % fns cognitive > 15 | unwrap+expect / KLOC | .clone() / KLOC | Module cycles | Unused deps | Unsafe blocks w/o SAFETY | Churn x complexity hotspots |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | [dtolnay/syn](https://github.com/dtolnay/syn) | 55 | 7.06 | 2 | 1.38 | 1.11 | 16.08 | – | 0 | 30 | 2 |
| 2 | [rust-lang/hashbrown](https://github.com/rust-lang/hashbrown) | 23.8 | 6.9 | 2 | 0.17 | 0.08 | 2.31 | 2 | 0 | 254 | 3 |
| 3 | [rust-random/getrandom](https://github.com/rust-random/getrandom) | 2.7 | 5.84 | 3 | 0 | 4.02 | 0 | 0 | 0 | 66 | 1 |
| 4 | [rust-random/rand](https://github.com/rust-random/rand) | 10.5 | 16.69 | 3 | 0.74 | 1.33 | 1.71 | 1 | 0 | 0 | 0 |
| 6 | [bitflags/bitflags](https://github.com/bitflags/bitflags) | 3.7 | 4.91 | 3 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| 7 | [marshallpierce/rust-base64](https://github.com/marshallpierce/rust-base64) | 8.9 | 8.09 | 4 | 0.73 | 8.09 | 0.56 | 1 | 0 | 0 | 1 |
| 8 | [dtolnay/thiserror](https://github.com/dtolnay/thiserror) | 3 | 9.44 | 15.1 | 10.45 | 4.72 | 2.7 | 2 | 0 | 0 | 0 |
| 11 | [rust-lang/libc](https://github.com/rust-lang/libc) | 141.2 | 5.98 | 3 | 2.18 | 0.6 | 0.21 | 3 | 0 | 66 | 6 |
| 12 | [dtolnay/quote](https://github.com/dtolnay/quote) | 2.7 | 3.33 | 1 | 0 | 0.74 | 2.22 | 1 | 0 | 0 | 0 |
| 13 | [indexmap-rs/indexmap](https://github.com/indexmap-rs/indexmap) | 13.9 | 8.4 | 1 | 0 | 0.86 | 1.87 | 3 | 0 | 7 | 1 |
| 14 | [dtolnay/proc-macro2](https://github.com/dtolnay/proc-macro2) | 6 | 28.52 | 4 | 0.83 | 1.82 | 1 | 1 | 0 | 3 | 0 |
| 15 | [RustCrypto/utils](https://github.com/RustCrypto/utils) | 15.9 | 1.95 | 2 | 0.51 | 3.4 | 1.45 | 0 | 0 | 49 | 0 |
| 16 | [dtolnay/unicode-ident](https://github.com/dtolnay/unicode-ident) | 1.5 | 2.63 | 9 | 5.71 | 6.57 | 0 | 0 | 0 | 2 | 1 |
| 17 | [BurntSushi/memchr](https://github.com/BurntSushi/memchr) | 68 | 7.73 | 2 | 0.69 | 0.07 | 0.03 | 1 | 0 | 2 | 2 |
| 18 | [rust-itertools/itertools](https://github.com/rust-itertools/itertools) | 15.6 | 8.24 | 3 | 0.35 | 0.7 | 2.11 | 0 | 0 | 4 | 3 |
| 19 | [rust-lang/cfg-if](https://github.com/rust-lang/cfg-if) | 0.2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 20 | [RustCrypto/traits](https://github.com/RustCrypto/traits) | 14 | 1.08 | 1 | 0 | 2.87 | 1.86 | 0 | 0 | 0 | 1 |
| 21 | [serde-rs/json](https://github.com/serde-rs/json) | 18.6 | 14.13 | 2 | 0.37 | 0.7 | 0.05 | 2 | 0 | 7 | 0 |
| 22 | [dtolnay/itoa](https://github.com/dtolnay/itoa) | 0.5 | 74.9 | 1.8 | 0 | 0 | 0 | 0 | 0 | 7 | 1 |
| 23 | [serde-rs/serde](https://github.com/serde-rs/serde) | 26.3 | 20.1 | 3 | 1.75 | 0.76 | 2.55 | 3 | 0 | 2 | 2 |
| 27 | [RustCrypto/hashes](https://github.com/RustCrypto/hashes) | 17.3 | 13.8 | 1 | 0.41 | 2.42 | 0.23 | 0 | 0 | 33 | 0 |
| 30 | [rust-lang/log](https://github.com/rust-lang/log) | 5.8 | 7.73 | 1 | 0 | 1.37 | 1.03 | 0 | 0 | 3 | 1 |
| 31 | [rust-lang/cc-rs](https://github.com/rust-lang/cc-rs) | 17 | 8.05 | 4 | 1.73 | 1.88 | 2.29 | 1 | 0 | 65 | 3 |
| 32 | [matklad/once_cell](https://github.com/matklad/once_cell) | 2.7 | 17.51 | 2 | 0 | 1.46 | 1.82 | 0 | 0 | 29 | 0 |
| 33 | [smallvec/smallvec](https://github.com/smallvec/smallvec) | 4.6 | 22.18 | 2 | 0 | 0.22 | 1.32 | 1 | 0 | 63 | 3 |
| 34 | [winnow-rs/winnow](https://github.com/winnow-rs/winnow) | 40.4 | 17.19 | 2 | 0.5 | 0.05 | 1.14 | 1 | 0 | 2 | 2 |
| 35 | [withoutboats/heck](https://github.com/withoutboats/heck) | 0.9 | 18.48 | 3 | 3.03 | 0 | 0 | 0 | 0 | 0 | 0 |
| 36 | [cuviper/autocfg](https://github.com/cuviper/autocfg) | 1 | 22.73 | 2 | 0 | 3.1 | 0 | 0 | 0 | 0 | 0 |
| 37 | [rust-lang/socket2](https://github.com/rust-lang/socket2) | 8.5 | 28.08 | 1 | 0 | 0.12 | 0 | 1 | 0 | 169 | 1 |
| 38 | [comex/rust-shlex](https://github.com/comex/rust-shlex) | 0.8 | 38.1 | 6.5 | 2.17 | 0 | 0 | 0 | 0 | 0 | 1 |
| 39 | [rust-lang/regex](https://github.com/rust-lang/regex) | 157.7 | 11.63 | 3 | 1.22 | 2.64 | 1.4 | 1 | 0 | 21 | 4 |
| 40 | [bytecodealliance/rustix](https://github.com/bytecodealliance/rustix) | 72.3 | 1.88 | 1 | 0.06 | 0.87 | 0.14 | 1 | 0 | 860 | 3 |
<!-- bench:end -->

## What gets measured

| Check | Tool | What it reports |
|---|---|---|
| `clippy` | clippy | All default lints + `-W clippy::pedantic`, `too_many_lines`, `cognitive_complexity`, with thresholds from `config/bench.toml` written to a generated `clippy.toml` (cognitive 15, lines 80). Counts by lint and group. Source-level `#[allow(clippy::…)]` and `[lints.clippy]` allows are stripped from a scratch copy first and counted as `source_allows`, so the numbers reflect the code rather than each project's lint policy. |
| `complexity` | [rust-code-analysis](https://github.com/mozilla/rust-code-analysis) | Per-function cyclomatic + cognitive complexity (mean/p90/p99/max, count over threshold), Halstead, maintainability index per file, args/exits. Top hotspots. |
| `llvm_lines` | cargo-llvm-lines | LLVM IR lines and monomorphization copies per library crate; `own_*` counts only the crate's own generic functions. |
| `modules` | cargo-modules | Module graph (items collapsed into their module): cycles, fan-in/out, and *reach-in* edges, which are uses of `pub(crate)`/`pub(super)` items from outside the owning module. |
| `depgraph` | cargo-depgraph | Workspace crate graph (fan-in/out, cycles via dev-deps) and transitive dependency count. |
| `unused_deps` | cargo-machete, cargo-udeps | Unused dependencies. udeps (nightly, accurate) when it works, machete (heuristic) otherwise. |
| `smells` | `smell-scan` (this repo, `syn`) | Outside tests/benches/examples: `.clone()`, `Rc<RefCell>` / `Arc<Mutex>` / `Arc<RwLock>`, `unwrap`/`expect`, matches with > 20 arms, `if let` nested > 3, structs with 15+ fields, `impl` blocks > 500 lines, ratio of `pub` items/fields, types with 3+ lifetimes, `unsafe` blocks without a `SAFETY` comment, `unsafe fn` without a `# Safety` doc, max control-flow nesting depth. |
| `geiger` | cargo-geiger | Unsafe functions/exprs/impls actually compiled in, for the crate itself and its dependency tree. |
| `history` | git log | Churn × complexity hotspots over the last 365 days, and *hidden coupling*: file pairs in unrelated modules that change together (≥ 5 commits, ≥ 50% of the time). |

Per-KLOC metrics divide by source lines (rust-code-analysis SLOC of non-test code), so big and
small repos can be compared. Headline metrics are defined in `bench/summary.py`. Thresholds,
timeouts and the repo list live in `config/bench.toml`.

## Repo layout

```
bench/bench.py        CLI: discover | run | aggregate | all
bench/checks/*.py     one module per check (run(ctx) -> {status, metrics, top})
bench/summary.py      headline metrics shared by dashboard, README and history
scanner/              smell-scan: syn-based Rust smell scanner
fixtures/smelly/      workspace with one planted example of every smell
tests/                fixture tests (one per smell) + parser unit tests
site/index.html       dashboard (reads data/latest.json, data/history.json, data/runs/)
data/                 results, committed by CI
docker/Dockerfile     pinned toolchain + tools image (local and CI)
scripts/docker.sh     run any command in that image
.github/              tools.txt (pinned tool versions), test, bench and pages workflows
```

## Running locally

Everything runs inside one pinned Docker image (`docker/Dockerfile`: Rust 1.100.1, a pinned
nightly for cargo-udeps, every tool in `.github/tools.txt`, and smell-scan). CI uses the same
image, so local and CI numbers are comparable, and third-party build scripts run in a container
instead of on your machine.

```sh
scripts/docker.sh python3 bench/bench.py discover --top 60          # builds the image on first use
scripts/docker.sh python3 bench/bench.py run --repo serde-rs/serde --crates serde,serde_derive,serde_core
scripts/docker.sh python3 bench/bench.py run --repo tokio-rs/tokio --only smells,complexity,history
scripts/docker.sh python3 bench/bench.py all --top 40 --jobs 4      # discover + run + aggregate
scripts/docker.sh python3 -m unittest discover -s tests -t . -v     # one test per smell
```

`scripts/docker.sh` runs as your user with the checkout mounted at `/repo`; clones, the cargo
registry and target dirs live in `.cache/` (gitignored). `BENCH_BUILD=always` rebuilds the image
after changing `docker/Dockerfile`, `.github/tools.txt` or the scanner.

Without Docker, install the tools from `.github/tools.txt` yourself, build the scanner
(`cargo build --release --manifest-path scanner/Cargo.toml`) and run `python3 bench/bench.py ...`
directly. Results then record your toolchain, which may differ from CI's.

### Publishing results from your machine

```sh
git pull                                    # aggregate merges into data/: start from the latest
scripts/docker.sh python3 bench/bench.py all --top 40 --jobs 4
git add data README.md && git commit -m "bench: local results" && git push
```

The push triggers the `pages` workflow, which redeploys the dashboard. Local results are tagged
`runner: local` and marked "(local)" on the dashboard. A partial run (a few repos) only replaces
those rows; the other repos keep their previous results. A second run on the same day replaces
that day's point in `history.json`.

`run` writes `out/<owner>__<repo>.json`; `aggregate` merges a directory of those into
`data/latest.json`, `data/history.json`, `data/runs/<date>/` and the README table above.
Clones and target dirs go to `work/` (or `$BENCH_WORK`) and are deleted after each check.

> **Note:** the build-based checks (clippy, llvm-lines, udeps, geiger, cargo-modules) compile
> the target repo, which runs its `build.rs` and proc macros. In CI that happens on a throwaway
> GitHub runner. Locally, only point it at code you're willing to build.

## CI setup

1. Push this repo to GitHub.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. **Settings → Actions → General → Workflow permissions: Read and write.**
4. Run **Actions → bench → Run workflow** (or wait for Monday 05:00 UTC).

The `image` job builds the tools image (layer-cached) and pushes it to GHCR, tagged by a hash
of the Dockerfile, tool list and scanner. Each repo then runs in its own matrix job (up to 20 in
parallel, 3 h timeout) through `scripts/docker.sh` with that image. `publish` aggregates whatever
finished, commits `data/` + README and deploys the dashboard. A repo whose job failed keeps its
previous row (marked with its date) for up to 30 days.

Caveats worth knowing when reading the numbers:
- New clippy releases add lints. The toolchain is pinned in `docker/Dockerfile`; when you bump
  it, expect a step in the trend lines.
- Build-based checks need the repo to compile on Linux with default features. When they don't,
  the check is `failed` and its metrics are blank; the source-only checks still report.
- Generated code counts like hand-written code (e.g. syn's `src/gen/` produces most of its
  `.clone()` calls). The detail panel's per-file lists make that visible.
- cargo-modules is built on rust-analyzer and occasionally panics on newer syntax (it does on
  syn today); that check is then `failed` for the repo and the rest still report.
- Per-crate tools (llvm-lines, cargo-modules, geiger) run on at most 3 library crates per repo,
  the ones that brought the repo into the top list.
