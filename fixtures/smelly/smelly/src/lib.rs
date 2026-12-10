//! One example of every smell the benchmark looks for.
#![allow(dead_code)]

pub mod a;
pub mod b;
pub mod big;
pub mod long;
pub mod target;

use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;
use std::sync::{Arc, Mutex, RwLock};

// clippy::too_many_arguments (default lint, threshold 7)
pub fn too_many(a: i32, b: i32, c: i32, d: i32, e: i32, f: i32, g: i32, h: i32) -> i32 {
    smelly_util::double(i64::from(a + b + c + d + e + f + g + h)) as i32
}

// Suppressed in source: still counted, because clippy runs with allows stripped.
#[allow(clippy::too_many_arguments)]
pub fn too_many_hidden(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8, h: u8, i: u8) -> u8 {
    a ^ b ^ c ^ d ^ e ^ f ^ g ^ h ^ i
}

// clippy::type_complexity (default lint)
pub struct Callbacks {
    pub handlers: Vec<Box<dyn Fn(HashMap<String, Vec<Option<(u8, Rc<RefCell<Vec<String>>>)>>>) -> Result<Vec<u8>, String>>>,
}

// Shared mutable state everywhere.
pub struct Shared {
    pub a: Rc<RefCell<Vec<u8>>>,
    pub b: Arc<Mutex<Vec<u8>>>,
    pub c: Arc<RwLock<Vec<u8>>>,
}

// clippy::cognitive_complexity (threshold 15 via config/clippy.toml)
pub fn tangled(v: &[i32]) -> i32 {
    let mut acc = 0;
    for x in v {
        if *x > 0 {
            for y in v {
                if *y > *x {
                    while acc < 100 {
                        if acc % 2 == 0 && *y % 3 == 0 || *x == 7 {
                            acc += 1;
                        } else if acc % 5 == 0 {
                            acc += 2;
                        } else {
                            match *y {
                                1 => acc += 3,
                                2 => acc -= 1,
                                _ => break,
                            }
                        }
                    }
                } else if *y < 0 {
                    acc -= *y;
                    if acc > 50 && *x > 2 || *y == -1 {
                        acc -= 3;
                    }
                }
            }
        } else if *x < -10 {
            for z in v {
                if *z == *x || *z == -*x && acc > 3 {
                    acc += 1;
                } else if *z > 100 {
                    loop {
                        if acc > 10 || *z % 7 == 0 {
                            break;
                        }
                        acc += 1;
                    }
                }
            }
        }
    }
    acc
}

// clippy::pedantic: cast_possible_truncation
pub fn truncate(x: u64) -> u32 {
    x as u32
}

// .clone() to dodge the borrow checker, .unwrap()/.expect() in library code
pub fn clones_and_unwraps(v: &Vec<String>, m: &HashMap<String, String>) -> String {
    let a = v.clone();
    let b = a[0].clone();
    let c = m.get(&b).unwrap().clone();
    let d: i32 = c.parse().expect("number");
    format!("{b}{c}{d}")
}

// Many exit points (> 5 returns)
pub fn many_exits(x: i32) -> i32 {
    if x == 1 { return 10; }
    if x == 2 { return 20; }
    if x == 3 { return 30; }
    if x == 4 { return 40; }
    if x == 5 { return 50; }
    if x == 6 { return 60; }
    x
}

// Huge match (> 20 arms)
pub fn huge_match(x: u8) -> &'static str {
    match x {
        0 => "a", 1 => "b", 2 => "c", 3 => "d", 4 => "e", 5 => "f", 6 => "g",
        7 => "h", 8 => "i", 9 => "j", 10 => "k", 11 => "l", 12 => "m", 13 => "n",
        14 => "o", 15 => "p", 16 => "q", 17 => "r", 18 => "s", 19 => "t", 20 => "u",
        21 => "v", 22 => "w",
        _ => "z",
    }
}

// if let nested 4 deep
pub fn pyramid(a: Option<Option<Option<Option<i32>>>>) -> i32 {
    if let Some(b) = a {
        if let Some(c) = b {
            if let Some(d) = c {
                if let Some(e) = d {
                    return e;
                }
            }
        }
    }
    0
}

// God struct: 16 fields, every one pub
pub struct God {
    pub f01: u8, pub f02: u8, pub f03: u8, pub f04: u8,
    pub f05: u8, pub f06: u8, pub f07: u8, pub f08: u8,
    pub f09: u8, pub f10: u8, pub f11: u8, pub f12: u8,
    pub f13: u8, pub f14: u8, pub f15: u8, pub f16: u8,
}

// Lifetime soup
pub struct Soup<'a, 'b, 'c> {
    pub x: &'a str,
    pub y: &'b str,
    pub z: &'c str,
}

// Unsafe without a justification comment / without a `# Safety` doc section
pub unsafe fn raw_read(p: *const u8) -> u8 {
    *p
}

pub fn unexplained(v: &[u8]) -> u8 {
    unsafe { *v.as_ptr() }
}

pub fn explained(v: &[u8]) -> u8 {
    assert!(!v.is_empty());
    // SAFETY: v is non-empty, so the pointer is valid for one read.
    unsafe { *v.as_ptr() }
}

// Generic function instantiated many times (monomorphization bloat for cargo-llvm-lines)
pub fn generic_sum<T: Copy + Into<f64>>(v: &[T]) -> f64 {
    v.iter().map(|x| (*x).into()).sum()
}
pub fn many_instances() -> f64 {
    generic_sum(&[1u8]) + generic_sum(&[1u16]) + generic_sum(&[1u32]) + generic_sum(&[1i8])
        + generic_sum(&[1i16]) + generic_sum(&[1i32]) + generic_sum(&[1f32]) + generic_sum(&[1f64])
}

#[cfg(test)]
mod tests {
    // Test code must NOT count toward the unwrap/clone smells.
    #[test]
    fn t() {
        let v: Option<u8> = Some(1);
        v.unwrap();
        v.unwrap();
        v.clone().unwrap();
    }
}
