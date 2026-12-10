use crate::a::{helper_a, AState};

pub struct BState(pub u8);

pub fn from_b(s: &AState) -> u8 {
    helper_a() + s.0
}

pub(crate) fn helper_b() -> u8 {
    2
}
