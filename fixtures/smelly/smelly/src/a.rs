// a <-> b module cycle, and a reaches into b's crate-private internals.
use crate::b::{helper_b, BState};

pub struct AState(pub u8);

pub fn from_a(s: &BState) -> u8 {
    helper_b() + s.0
}

pub(crate) fn helper_a() -> u8 {
    1
}
