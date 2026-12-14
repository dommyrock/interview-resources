//! The test program behind the memory guide (../rust_memory.md).
//!
//!   cargo build --release && ./target/release/memlab <mode> [n]
//!
//! Modes:
//!   layout       a Vec<i32> with cap 8, len 5, and a slice of it: sizes and addresses
//!   grow  N      N pushes, logging every alloc, realloc and dealloc
//!   push  N      N pushes, no logging: run it under strace, perf, valgrind, heaptrack
//!   small N      with_capacity(N), and the /proc/self/maps line holding the buffer
//!   big   N      with_capacity(N), then write it, then drop it: VmSize and VmRSS each time
//!   twice N      with_capacity(N) twice in a row: watch the mmap threshold move
//!   huge  N      with_capacity(N), never written: overcommit
//!   hold  N      with_capacity(N), write half, sleep 3 s: read /proc/<pid> meanwhile
//!   leak  N      vec![1; N] passed to mem::forget: a leak for valgrind
//!
//! `cargo run --bin uaf` is the use-after-free from item 3, for valgrind, ASan and Miri.

use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

// Logs every heap call the program makes while LOG is on.
struct Logging;
static LOG: AtomicBool = AtomicBool::new(false);

unsafe impl GlobalAlloc for Logging {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        let p = unsafe { System.alloc(l) };
        log(|| format!("alloc   {:>7} B align {} -> {p:p}", l.size(), l.align()));
        p
    }
    unsafe fn realloc(&self, old: *mut u8, l: Layout, new: usize) -> *mut u8 {
        let p = unsafe { System.realloc(old, l, new) };
        log(|| {
            format!(
                "realloc {:>7} B -> {:>7} B  {old:p} -> {p:p}{}",
                l.size(),
                new,
                if old == p {
                    "  (grew in place)"
                } else {
                    "  (moved)"
                }
            )
        });
        p
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        log(|| format!("dealloc {:>7} B  {p:p}", l.size()));
        unsafe { System.dealloc(p, l) }
    }
}
fn log(f: impl FnOnce() -> String) {
    // format! allocates: switch logging off while we build and print the line
    if LOG.swap(false, Relaxed) {
        let s = f();
        eprintln!("{s}");
        drop(s);
        LOG.store(true, Relaxed);
    }
}
#[global_allocator]
static A: Logging = Logging;

fn main() {
    let mode = std::env::args().nth(1).unwrap_or_default();
    let n: usize = std::env::args()
        .nth(2)
        .and_then(|s| s.parse().ok())
        .unwrap_or(20);
    match mode.as_str() {
        "layout" => {
            let mut v: Vec<i32> = Vec::with_capacity(8);
            v.extend([10, 20, 30, 40, 50]);
            let s: &[i32] = &v[1..3];
            let local = 0u8;
            println!(
                "s.as_ptr() = {:p}  size_of::<&[i32]>() = {}",
                s.as_ptr(),
                size_of::<&[i32]>()
            );
            println!("size_of::<Vec<i32>>() = {}", size_of::<Vec<i32>>());
            println!(
                "size_of::<Option<Vec<i32>>>() = {}",
                size_of::<Option<Vec<i32>>>()
            );
            println!("&v (the Vec, on the stack) = {:p}", &v);
            println!("v.as_ptr() (the buffer)    = {:p}", v.as_ptr());
            println!("&local (stack)             = {:p}", &local);
            println!("len {} cap {}", v.len(), v.capacity());
            let e: Vec<i32> = Vec::new();
            println!("Vec::new(): ptr {:p} cap {}", e.as_ptr(), e.capacity());
        }
        "grow" => {
            LOG.store(true, Relaxed);
            let mut v: Vec<i32> = Vec::new();
            let mut cap = v.capacity();
            for i in 0..n as i32 {
                v.push(i);
                if v.capacity() != cap {
                    cap = v.capacity();
                    log(|| format!("  push #{:<6} len {:<6} cap {:<6}", i + 1, v.len(), cap));
                }
            }
            drop(v);
            LOG.store(false, Relaxed);
        }
        "big" => {
            // one 1 MiB-ish buffer: above glibc's mmap threshold
            LOG.store(true, Relaxed);
            let v: Vec<i32> = Vec::with_capacity(n);
            LOG.store(false, Relaxed);
            println!("with_capacity({n}) -> {:p}", v.as_ptr());
            maps_containing(v.as_ptr() as usize);
            let mut v = v;
            rss("after with_capacity");
            v.resize(n, 7);
            rss("after writing every element");
            drop(v);
            rss("after drop");
        }
        "small" => {
            let v: Vec<i32> = Vec::with_capacity(n);
            println!("with_capacity({n}) -> {:p}", v.as_ptr());
            maps_containing(v.as_ptr() as usize);
        }
        "push" => {
            let mut v: Vec<i32> = Vec::new();
            for i in 0..n as i32 {
                v.push(i);
            }
            println!("len {} cap {}", v.len(), v.capacity());
        }
        "twice" => {
            for round in 1..=2 {
                let v: Vec<i32> = Vec::with_capacity(n);
                println!("round {round}: {:p}", v.as_ptr());
                maps_containing(v.as_ptr() as usize);
            }
        }
        "huge" => {
            let v: Vec<i32> = Vec::with_capacity(n);
            println!(
                "with_capacity({n}) = {} GiB at {:p}",
                (n * 4) >> 30,
                v.as_ptr()
            );
            rss("after with_capacity");
        }
        "hold" => {
            let mut v: Vec<i32> = Vec::with_capacity(n);
            v.resize(n / 2, 1); // write only the first half
            println!("pid {} buffer {:p}", std::process::id(), v.as_ptr());
            std::thread::sleep(std::time::Duration::from_secs(3));
            drop(v);
        }
        "leak" => {
            let v: Vec<i32> = vec![1; n];
            std::mem::forget(v);
        }
        _ => eprintln!("modes: layout grow big small leak"),
    }
}

fn maps_containing(addr: usize) {
    let maps = std::fs::read_to_string("/proc/self/maps").unwrap();
    for line in maps.lines() {
        let range = line.split_whitespace().next().unwrap();
        let (a, b) = range.split_once('-').unwrap();
        let (a, b) = (
            usize::from_str_radix(a, 16).unwrap(),
            usize::from_str_radix(b, 16).unwrap(),
        );
        if (a..b).contains(&addr) {
            println!("  in mapping: {line}");
        }
    }
}
fn rss(label: &str) {
    let s = std::fs::read_to_string("/proc/self/status").unwrap();
    let rss = s.lines().find(|l| l.starts_with("VmRSS")).unwrap();
    let vm = s.lines().find(|l| l.starts_with("VmSize")).unwrap();
    println!("{label:<30} {rss}   {vm}");
}
