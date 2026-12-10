// A module named `target` (like cc-rs src/target/): must be scanned and must survive
// the clippy scratch copy, which skips only cargo's build directory.
pub fn triple() -> &'static str {
    "x86_64-unknown-linux-gnu"
}
