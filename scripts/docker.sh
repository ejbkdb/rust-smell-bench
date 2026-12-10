#!/usr/bin/env bash
# Run a command inside the pinned tools image with this checkout mounted at /repo.
#
#   scripts/docker.sh python3 bench/bench.py all --top 40 --jobs 4
#   scripts/docker.sh python3 -m unittest discover -s tests -t . -v
#
# BENCH_IMAGE   image to use            (default: rust-smell-bench-tools:local)
# BENCH_BUILD   auto | always | never   (auto = build if the image is missing)
# BENCH_CACHE   host dir for clones, cargo registry and HOME (default: ./.cache)
set -euo pipefail
cd "$(dirname "$0")/.."
image=${BENCH_IMAGE:-rust-smell-bench-tools:local}
build=${BENCH_BUILD:-auto}
cache=${BENCH_CACHE:-$PWD/.cache}

if [[ $build == always ]] || { [[ $build == auto ]] && ! docker image inspect "$image" >/dev/null 2>&1; }; then
  docker build -t "$image" -f docker/Dockerfile .
fi
mkdir -p "$cache/home" "$cache/cargo" "$cache/work"

tty=(); [[ -t 1 ]] && tty=(-t)
exec docker run --rm "${tty[@]}" --init \
  --user "$(id -u):$(id -g)" \
  -e HOME=/cache/home -e CARGO_HOME=/cache/cargo -e BENCH_WORK=/cache/work \
  -e GITHUB_ACTIONS -e GITHUB_REPOSITORY -e BENCH_KEEP_RUNS \
  -v "$PWD":/repo -v "$cache":/cache -w /repo \
  "$image" "$@"
