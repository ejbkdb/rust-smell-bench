# Pinned benchmark toolchain: Rust stable + nightly (for cargo-udeps), every analysis tool from
# .github/tools.txt, and smell-scan. Local runs and CI both execute inside this image, so their
# numbers are comparable. The bench code itself is mounted at runtime (scripts/docker.sh).
#
#   docker build -t rust-smell-bench-tools -f docker/Dockerfile .
FROM debian:bookworm-slim AS base
ARG RUST_VERSION=1.100.1
ARG RUST_NIGHTLY=nightly-2026-12-08
ENV RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH=/usr/local/cargo/bin:$PATH \
    BENCH_NIGHTLY=${RUST_NIGHTLY} \
    SMELL_SCAN=/usr/local/bin/smell-scan \
    CARGO_TERM_COLOR=never
# Native libraries popular crates commonly need to build (openssl-sys, prost-build, bindgen, ...).
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git build-essential pkg-config \
      libssl-dev cmake protobuf-compiler libclang-dev python3 \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*'
RUN curl -sSf https://sh.rustup.rs | sh -s -- -y --no-modify-path --profile minimal \
      --default-toolchain ${RUST_VERSION} -c clippy \
 && rustup toolchain install ${RUST_NIGHTLY} --profile minimal \
 && chmod -R a+rX ${RUSTUP_HOME} ${CARGO_HOME}

FROM base AS tools
COPY .github/tools.txt /tmp/tools.txt
RUN grep -vE '^\s*(#|$)' /tmp/tools.txt | xargs -n1 cargo install --locked --root /opt/tools
COPY scanner /src/scanner
RUN cargo build --release --locked --manifest-path /src/scanner/Cargo.toml \
 && cp /src/scanner/target/release/smell-scan /opt/tools/bin/

FROM base
ARG RUST_VERSION=1.100.1
# Measure every repo on the pinned toolchain: overrides repos' rust-toolchain.toml files, which
# would otherwise make rustup try to install other toolchains/components (cargo +nightly still works).
ENV RUSTUP_TOOLCHAIN=${RUST_VERSION}
COPY --from=tools /opt/tools/bin/ /usr/local/bin/
LABEL org.opencontainers.image.description="rust-smell-bench analysis toolchain"
WORKDIR /repo
