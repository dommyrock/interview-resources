# Memory in Rust and Linux: one Vec<i32>, end to end

How a `Vec<i32>` gets its memory, from the three words on the stack down to a page of RAM, and the tools that let you watch each step on Linux. It stays high level: enough to explain it in an interview and to pick the right tool when memory misbehaves.

Every number here comes from the small test program in [`memlab/`](memlab/src/main.rs), run on Rust 1.100, glibc 2.40 and Linux 6.17 on x86-64 (December 2026). Another allocator, glibc version or heap state gives other numbers, so rerun the commands before you quote them. Each entry is tagged:

- `rust`: the language, the standard library or a rustc flag.
- `linux`: the kernel or glibc.
- `tool`: a program or crate you install.

## 1 · Start here

A `Vec<i32>` is two things in two places. The `Vec` itself is 24 bytes, usually on the stack: a pointer, a capacity and a length. The elements live in one heap buffer, which the pointer leads to.

```rust
let mut v: Vec<i32> = Vec::with_capacity(8);
v.extend([10, 20, 30, 40, 50]);
let s: &[i32] = &v[1..3];
```

FIGURE:vec_layout

When the buffer is full, the next `push` has to get a bigger one. That request passes through four layers, and only the last two involve the kernel:

FIGURE:layers

### Eight things to remember

1. **`Vec` = pointer + capacity + length, 24 bytes.** The elements are in a separate heap buffer. `Vec::new()` allocates nothing.
2. **Growth doubles the capacity.** A push is O(1) on average, but a growing push copies or moves the whole buffer. That move is why the borrow checker forbids a reference into a `Vec` across a `push`.
3. **Rust calls malloc.** The default global allocator on Linux is glibc's `malloc`, `realloc` and `free`. Most calls never reach the kernel.
4. **The kernel hands out address ranges, not RAM.** `brk` and `mmap` only reserve virtual addresses. A physical page arrives on the first write to it, through a page fault.
5. **Dropping frees, but RSS may stay.** Big buffers go back to the kernel at once with `munmap`. Small ones go back to glibc's free lists for reuse.
6. **Each question has its tool.** `/proc` and `strace` show the mappings, `perf` the page faults, heaptrack and massif the heap over time, memcheck, ASan and Miri the bugs.
7. **A container is just a process.** Bring the tools in a container that joins its PID namespace, and run perf from the host.
8. **jemalloc hides the heap from malloc-based tools.** heaptrack, valgrind and ASan need a build on the system allocator; jemalloc has its own counters and heap profiles.

### Question → tool

FIGURE:decide

## 2 · How a Vec gets its memory

### 1. Three words on the stack: pointer, capacity, length
`concept` `rust`

> **In short:** `Vec<T>` is a struct of three `usize`-sized fields: a pointer to the heap buffer, the capacity in elements, and the length. It is 24 bytes on a 64-bit target, whatever its length. Slots past `len` are allocated but not initialised.

```rust
println!("{}", size_of::<Vec<i32>>());          // 24
println!("{}", size_of::<Option<Vec<i32>>>());  // 24: the pointer is never null, so None uses that bit pattern
let e: Vec<i32> = Vec::new();
println!("{:p} {}", e.as_ptr(), e.capacity());  // 0x4 0: a dangling, aligned pointer, no allocation
```

- The `Vec` lives wherever you put it: on the stack as a local, inside another struct, in a `Box`. Only the elements are always on the heap.
- `&[i32]` and `&str` are fat pointers: pointer and length, 16 bytes, no capacity. They borrow a buffer and cannot grow it.
- `Box<[i32]>` is pointer and length too. `into_boxed_slice()` drops the spare capacity, which makes sense for data that stops growing.
- `vec![1, 2, 3]` allocates exactly 3 slots. `Vec::new()` and `vec![]` allocate nothing until the first push.

**Docs:** [`Vec` guarantees](https://doc.rust-lang.org/std/vec/struct.Vec.html#guarantees) · [Nomicon: implementing Vec](https://doc.rust-lang.org/nomicon/vec/vec.html)

### 2. Growth: doubling, `realloc` and amortised push
`concept` `rust`

> **In short:** When `len == cap`, `push` asks for a new capacity of `max(2 × cap, len + 1, 4)` for an `i32`, then calls `realloc`. Doubling makes a push O(1) on average. The cost is a copy at each growth step and up to half the buffer unused. If you know the size, use `with_capacity`.

The first push allocates room for 4 elements. The minimum is 8 for 1-byte elements, 4 for elements up to 1 KiB and 1 for bigger ones. After that the capacity doubles. A logging global allocator on a `Vec<i32>` shows each step, output condensed:

```text
alloc        16 B                                     push #1   cap 4
realloc      16 B ->      32 B  (moved)               push #5   cap 8
realloc      32 B ->      64 B  (moved)               push #9   cap 16
...
realloc  131072 B ->  262144 B                        push #32769  cap 65536
```

FIGURE:growth

- `realloc` sometimes grows the block in place, when the memory after it is free. Otherwise it allocates a new block, copies the bytes and frees the old one. In this run, from 256 KiB on the buffer is its own mapping, and glibc grows it with `mremap`: the kernel moves page-table entries and copies no bytes.
- `reserve(n)` grows with the same doubling rule. `reserve_exact(n)` asks for exactly `len + n`. `shrink_to_fit()` gives the spare capacity back.
- `clear()` and `truncate()` set `len` and keep the buffer. Reusing one `Vec` in a loop avoids an allocation each time round.

**Docs:** [`Vec::with_capacity`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.with_capacity) · [`Vec::reserve`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.reserve) · [`RawVec` source](https://github.com/rust-lang/rust/blob/master/library/alloc/src/raw_vec/mod.rs)

### 3. Why you can't keep `&v[0]` across a `push`
`concept` `rust`

> **In short:** A push can move the buffer, so any reference into the old buffer would dangle. The borrow checker rejects a shared borrow that is alive during a `&mut` call like `push`. With a raw pointer the code compiles, and reading through it is a use-after-free.

```rust
let mut v = vec![1, 2, 3, 4];   // len 4, cap 4: full
let first = &v[0];              // shared borrow of the buffer...
v.push(5);                      // ...while push needs &mut v and may move the buffer
println!("{first}");            // ...and the borrow is still used here
```

```text
error[E0502]: cannot borrow `v` as mutable because it is also borrowed as immutable
```

The same code with `let first: *const i32 = &v[0];` and `unsafe { *first }` compiles, runs, and printed `1` in a normal run: the freed bytes were still there. Valgrind, ASan and Miri all report it as reading freed memory (items 15, 17, 18). This bug class is called iterator invalidation in C++, and safe Rust rules it out at compile time.

**Docs:** [Book: references and borrowing](https://doc.rust-lang.org/book/ch04-02-references-and-borrowing.html) · [E0502](https://doc.rust-lang.org/error_codes/E0502.html)

### 4. The allocator chain: `Global`, `System`, malloc
`concept` `rust`

> **In short:** `Vec` allocates through `Global`, which forwards to the `#[global_allocator]` of the binary. Unless you set one, that is `std::alloc::System`, and on Linux `System` calls the C library's `malloc`, `realloc` and `free`. Rust has no allocator of its own.

```rust
// Swap the allocator for the whole binary: one static, no other change.
#[global_allocator]
static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;   // or tikv_jemallocator::Jemalloc
```

- An allocation is a `Layout`: size and alignment. `Vec<i32>` with capacity 8 asks for 32 bytes, alignment 4.
- `GlobalAlloc` is a small `unsafe` trait: `alloc`, `dealloc`, optional `realloc`. Wrapping `System` in your own type is the easiest way to count or log allocations (item 9).
- On out-of-memory, `Vec` calls `handle_alloc_error`, which aborts with `memory allocation of N bytes failed`. `try_reserve` returns an error instead.
- jemalloc and mimalloc often help multi-threaded services with heavy allocation, mostly through less fragmentation and better per-thread caches. Measure before switching (items 14, 16). A different allocator also hides the heap from some tools: see the jemalloc notes (items 22, 23).

**Docs:** [`GlobalAlloc`](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html) · [`System`](https://doc.rust-lang.org/std/alloc/struct.System.html) · [`Layout`](https://doc.rust-lang.org/std/alloc/struct.Layout.html)

### 5. Inside glibc malloc: chunks, arenas, `brk` and `mmap`
`concept` `linux`

> **In short:** glibc keeps a pool of memory it already got from the kernel and carves it into chunks. Each chunk has an 8-byte header and is rounded up to 16 bytes. Small requests come from per-thread caches and free lists, with no syscall. The pool grows with `brk`. A request of 128 KiB or more gets its own `mmap`.

What glibc does with a request, simplified:

| Request | Where it comes from | Syscall |
|---|---|---|
| Small, a free chunk of that size exists | The thread's cache (tcache), then the arena's bins | none |
| Small, nothing free | The top of the arena; if that is too small, grow it | `brk` on the main arena |
| 128 KiB or more | A new anonymous mapping, just for this chunk | `mmap` |
| `realloc` of an mmapped chunk | The same mapping, resized | `mremap` |

- `malloc(32)` returns 40 usable bytes in a 48-byte chunk. With many tiny allocations the header and the rounding add up.
- Each thread gets an arena from a shared set, at most 8 × CPU cores on 64-bit, so threads rarely fight over one lock. `MALLOC_ARENA_MAX=2` trades speed for less memory in services with many threads.
- The 128 KiB threshold moves. When glibc frees an mmapped chunk, it raises the threshold to that chunk's size, up to 32 MiB. Measured: a 1 MiB `Vec` came from `mmap`, was dropped, and the next 1 MiB `Vec` came from the `brk` heap.
- Tune with environment variables such as `GLIBC_TUNABLES=glibc.malloc.mmap_threshold=65536`, or with `mallopt` from code.

**Docs:** [glibc malloc internals](https://sourceware.org/glibc/wiki/MallocInternals) · [`mallopt(3)`](https://man7.org/linux/man-pages/man3/mallopt.3.html) · [glibc tunables](https://www.gnu.org/software/libc/manual/html_node/Memory-Allocation-Tunables.html)

### 6. The process address space
`concept` `linux`

> **In short:** Every process sees its own virtual address space: the binary at the bottom, the `brk` heap above it growing up, shared libraries and big mappings near the top growing down, the stack at the very top. Each region is a VMA, one line in `/proc/<pid>/maps`. Addresses are virtual; the kernel maps them to physical pages.

FIGURE:address_space

- The `Vec` struct is on the stack of `main`. Its 32-byte buffer is in `[heap]`. A 1 MiB buffer has its own unnamed `rw-p` mapping in the mmap area.
- The main thread's stack size limit comes from `ulimit -s`, 8 MiB by default on most distributions. Threads from `std::thread::spawn` get 2 MiB unless you set `Builder::stack_size` or `RUST_MIN_STACK`. A guard page below each stack turns an overflow into `SIGSEGV`, which Rust reports as `thread 'main' has overflowed its stack`.
- ASLR puts each region at a random offset on every run. gdb turns ASLR off, which is why its addresses look tidy.

**Docs:** [`proc_pid_maps(5)`](https://man7.org/linux/man-pages/man5/proc_pid_maps.5.html) · [`std::thread` stack size](https://doc.rust-lang.org/std/thread/index.html#stack-size)

### 7. Pages: memory is real only after you write to it
`concept` `linux`

> **In short:** `mmap` and `brk` reserve virtual addresses and nothing else. The first write to each 4 KiB page causes a minor page fault, and the kernel maps a zeroed physical page there. RSS counts resident pages, so it grows with what you touch, not with what you allocate.

A `Vec<i32>` with capacity 262,144 (1 MiB), measured in `/proc/self/status`:

| Moment | VmSize | VmRSS |
|---|---|---|
| after `with_capacity` | 4,136 kB | 2,184 kB |
| after writing every element | 4,136 kB | 3,208 kB (+1,024) |
| after `drop` | 3,108 kB | 2,180 kB |

- `Vec::<i32>::with_capacity(4 << 30)`, 16 GiB, succeeded on a 30 GiB machine with RSS at 2 MB. Linux overcommits by default (`vm.overcommit_memory = 0`): it refuses only requests that obviously cannot fit, like 149 GiB here, which aborted with `memory allocation of 160000000000 bytes failed`.
- Overcommit moves the failure. The allocation succeeds, and if RAM really runs out later, the OOM killer ends a process with `SIGKILL`. Rust gets no error to handle.
- VSZ or VmSize is everything mapped. RSS is what is in RAM now. For "how much memory does my service use", look at RSS, or better at the anonymous part of it (item 12).
- Transparent huge pages can back a large, aligned anonymous region with 2 MiB pages: fewer faults and TLB misses, sometimes more RSS. On this machine THP was set to `madvise`, so the Vec buffers used 4 KiB pages.

**Docs:** [`mmap(2)`](https://man7.org/linux/man-pages/man2/mmap.2.html) · [Overcommit accounting](https://www.kernel.org/doc/html/latest/mm/overcommit-accounting.html) · [Transparent huge pages](https://www.kernel.org/doc/html/latest/admin-guide/mm/transhuge.html)

### 8. Freeing: drop, `free`, and giving memory back
`concept` `linux`

> **In short:** When the `Vec` goes out of scope, `Drop` drops the elements, then frees the buffer. glibc returns an mmapped chunk to the kernel at once with `munmap`. A small chunk goes back to glibc's free lists for the next `malloc`, so RSS often stays flat after a big drop of many small objects.

- `strace` shows the end of the 1,000,000-push run: `munmap(0x7f37d8b7f000, 4198400) = 0` right after the last use. The 4 MiB buffer was its own mapping.
- The `brk` heap shrinks only from the top, when more than 128 KiB is free there (`M_TRIM_THRESHOLD`). One live chunk near the top pins everything below it. That is heap fragmentation, and it is the usual reason a long-running service never drops back to its starting RSS.
- `malloc_trim(0)` asks glibc to give back free pages anywhere in the heap. jemalloc and mimalloc return memory on their own schedule, which is one reason services switch to them.
- A leak in Rust is safe but real: `mem::forget`, `Box::leak`, or an `Rc` cycle. The tools in section 5 find them.

**Docs:** [`Drop`](https://doc.rust-lang.org/std/ops/trait.Drop.html) · [`malloc_trim(3)`](https://man7.org/linux/man-pages/man3/malloc_trim.3.html) · [`Box::leak`](https://doc.rust-lang.org/std/boxed/struct.Box.html#method.leak)

## 3 · Look at it from Rust

### 9. `size_of`, `as_ptr` and a logging allocator
`debug` `rust`

> **In short:** For a quick look, print `size_of`, `as_ptr()`, `len()` and `capacity()`. To see every allocation of a run, wrap `System` in your own `GlobalAlloc` that logs or counts, and make it the `#[global_allocator]`.

```rust
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, new: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.realloc(p, l, new) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;
```

- Don't allocate inside the allocator. `println!` and `format!` can allocate and recurse until the stack overflows: the first version of this guide's logger did exactly that. Switch logging off while you format.
- `std::mem::size_of_val(&x)` gives the size of a value, `align_of::<T>()` its alignment. To see a type's field layout, use `-Zprint-type-sizes` on nightly.

**Docs:** [`GlobalAlloc`](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html) · [`size_of`](https://doc.rust-lang.org/std/mem/fn.size_of.html) · [Type layout](https://doc.rust-lang.org/reference/type-layout.html)

### 10. dhat-rs: count allocations, and assert on them in tests
`debug` `tool`

> **In short:** The `dhat` crate is a global allocator that records every allocation with its backtrace. It writes a profile you open in DHAT's viewer, and `HeapStats` lets a test assert how many allocations a function makes. No valgrind needed, and it works on any OS.

```rust
#[global_allocator]
static ALLOC: dhat::Alloc = dhat::Alloc;

fn main() {
    let _profiler = dhat::Profiler::new_heap();     // writes dhat-heap.json when dropped
    let mut v: Vec<i32> = Vec::new();
    for i in 0..1_000_000 { v.push(i); }
    let s = dhat::HeapStats::get();
    println!("{} blocks, {} bytes", s.total_blocks, s.total_bytes);
}
```

Measured for 1,000,000 pushes: 19 blocks, 8,388,592 bytes in total, 4,194,304 at the peak. With `Vec::with_capacity(1_000_000)` first: 1 block, 4,000,000 bytes. dhat counts each `realloc` as a new block, so the block count equals the number of growth steps.

- `Profiler::builder().testing().build()` plus `dhat::assert_eq!` turns this into a regression test: "parsing this input makes at most 3 allocations".
- Open `dhat-heap.json` in the DHAT viewer (`dh_view.html`, shipped with valgrind and online) to sort call sites by bytes, blocks or lifetime.

**Docs:** [dhat crate](https://docs.rs/dhat) · [DHAT viewer](https://nnethercote.github.io/dh_view/dh_view.html)

### 11. rust-gdb: print a Vec in the debugger
`debug` `tool`

> **In short:** `rust-gdb` is gdb with Rust's pretty printers loaded. `p v` shows a `Vec`'s length and elements, `p s` a slice, and `info proc mappings` the address space of the paused process. Build with debug info: the dev profile has it.

```text
$ rust-gdb -q target/debug/memlab
(gdb) break main.rs:89
(gdb) run layout
(gdb) p v
$1 = Vec(size=5) = {10, 20, 30, 40, 50}
(gdb) p s
$2 = &[i32](size=2) = {20, 30}
(gdb) p sizeof(v)
$3 = 24
(gdb) info proc mappings
0x00005555555bc000 0x00005555555dd000 0x21000  0x0  rw-p  [heap]
0x00007ffffffdd000 0x00007ffffffff000 0x22000  0x0  rw-p  [stack]
```

- The printers hide the internal fields. They are `v.buf.inner.ptr` and similar, and they change between Rust versions, so script against `p v`, not against the field path.
- `rust-lldb` does the same for lldb. On a core dump, `gdb -c core binary` gives you the same view after a crash.
- `watch -l v.len` stops each time the length changes. That finds who writes to a value when you don't know the code path.

**Docs:** [rustc book: debugging](https://rustc-dev-guide.rust-lang.org/debugging-support-in-rustc.html) · [gdb: Rust](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Rust.html)

## 4 · Look at it from Linux

### 12. `/proc/<pid>`: maps, status, smaps_rollup
`debug` `linux`

> **In short:** The kernel describes every process under `/proc/<pid>`. `maps` lists the mappings, `status` has VmSize, VmRSS and the peak VmHWM, and `smaps_rollup` splits RSS into anonymous memory and file-backed pages. `pmap -x <pid>` prints the same per mapping. A program can read `/proc/self/...` about itself.

A process that reserved 100 MB for a `Vec<i32>` and wrote half of it:

```text
$ grep -E '^(VmSize|VmRSS|VmHWM|RssAnon)' /proc/$PID/status
VmSize:   100768 kB
VmHWM:     50944 kB
VmRSS:     50944 kB
RssAnon:   48956 kB

$ pmap -x $PID | sort -k3 -n -r | head -3
total kB          100772   50944   49272
00007fb066f73000   97672   48840   48840 rw---   [ anon ]
00007fb06ced6000    1468    1052       0 r-x-- libc.so.6
```

- The largest `[ anon ]` mapping is the `Vec` buffer: 97 MB mapped, 48 MB resident. Exactly the half that was written.
- `RssAnon` is the memory your process owns. `RssFile` is mostly shared library code, which other processes share and the kernel can drop and reload.
- In containers, the cgroup counts too: `/sys/fs/cgroup/memory.current` and `memory.stat`. The OOM killer acts on the cgroup's limit, not on the host's free RAM.

**Docs:** [`proc_pid_status(5)`](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html) · [`proc_pid_smaps(5)`](https://man7.org/linux/man-pages/man5/proc_pid_smaps.5.html) · [`pmap(1)`](https://man7.org/linux/man-pages/man1/pmap.1.html)

### 13. strace: every `brk`, `mmap`, `mremap` and `munmap`
`debug` `tool`

> **In short:** `strace -e trace=memory` (or a list such as `brk,mmap,mremap,munmap`) prints each memory syscall with its size and result. It shows when the process goes to the kernel for memory, and nothing about the many mallocs that don't.

1,000,000 pushes onto an empty `Vec<i32>`, startup lines cut:

```text
$ strace -e trace=brk,mmap,mremap,munmap ./memlab push 1000000
brk(NULL)                               = 0x557fe15e8000
brk(0x557fe1609000)                     = 0x557fe1609000   # heap: 132 KiB, holds the first 14 growth steps
mmap(NULL, 266240, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0) = 0x7f37d9303000   # 256 KiB step
mremap(0x7f37d9303000, 266240, 528384, MREMAP_MAYMOVE) = 0x7f37d9282000
mremap(0x7f37d9282000, 528384, 1052672, MREMAP_MAYMOVE) = 0x7f37d9181000
mremap(0x7f37d9181000, 1052672, 2101248, MREMAP_MAYMOVE) = 0x7f37d8f80000
mremap(0x7f37d8f80000, 2101248, 4198400, MREMAP_MAYMOVE) = 0x7f37d8b7f000
len 1000000 cap 1048576
munmap(0x7f37d8b7f000, 4198400)         = 0                # drop(v)
```

- 19 growth steps, 6 syscalls to grow. Each mapping is 4 KiB bigger than the buffer: glibc's chunk header, rounded up to a page.
- `strace -f` follows threads, `-k` prints a stack trace per call, and `-c` gives a summary table. strace slows syscalls down a lot; use it to understand, not to time.
- `ltrace -e malloc+realloc+free` traces the library calls themselves, but it misses calls inside libc and is fragile on modern binaries. dhat or heaptrack are more reliable.

**Docs:** [`strace(1)`](https://man7.org/linux/man-pages/man1/strace.1.html) · [`mremap(2)`](https://man7.org/linux/man-pages/man2/mremap.2.html)

### 14. perf and `time -v`: page faults and peak RSS
`debug` `tool`

> **In short:** `perf stat -e page-faults` counts how many pages the run touched for the first time; `/usr/bin/time -v` prints the same count and the peak RSS. `perf record -e page-faults -g` shows which code took the faults. Expect about one minor fault per 4 KiB written.

```text
$ perf stat -e page-faults,minor-faults,major-faults ./memlab push 1000000
     1,083      page-faults:u
     1,083      minor-faults:u
         0      major-faults:u

$ /usr/bin/time -v ./memlab push 10000000 2>&1 | grep -E 'Maximum resident|Minor'
     Maximum resident set size (kbytes): 40812
     Minor (reclaiming a frame) page faults: 9887
```

The numbers add up. 1,000,000 × 4 bytes is 977 pages, and a run with 10 pushes takes 71 faults, so about 1,048 is expected; glibc and the growth steps take the rest. 10,000,000 elements is 40 MB, which shows up as about 9,900 faults and 41 MB peak RSS. The capacity is 64 MiB, but untouched pages cost nothing. `mremap` moved the written pages without faulting them again.

```text
$ perf record -e page-faults -g ./memlab push 10000000 && perf report --stdio --no-children
    98.51%  memlab  memlab                [.] memlab::main             # the push loop, writing new pages
     1.26%  memlab  ld-linux-x86-64.so.2  [.] _dl_map_object_from_fd   # the loader mapping libraries at startup
```

- `perf stat -e cache-misses,cycles,instructions` measures what memory access costs: 10,000,000 pushes ran at 2.6 instructions per cycle with 8,785 cache misses for 40 MB written. Sequential writes are what the hardware prefetcher handles best.
- With `kernel.perf_event_paranoid = 2`, the default on many distributions, an unprivileged user can count events in their own processes (the `:u` suffix) but cannot profile the kernel.
- Major faults need disk I/O: swap or a file mapping. On an anonymous `Vec` buffer they mean the machine is swapping.

**Docs:** [`perf-stat(1)`](https://man7.org/linux/man-pages/man1/perf-stat.1.html) · [perf wiki](https://perfwiki.github.io/main/) · [`time(1)`](https://man7.org/linux/man-pages/man1/time.1.html)

## 5 · Catch leaks and memory bugs

### 15. Valgrind memcheck: leaks and invalid reads, no rebuild
`debug` `tool`

> **In short:** `valgrind ./binary` runs the program on a simulated CPU and checks every memory access. It reports reads of freed or uninitialised memory and, at exit, every block nobody freed, each with the stack that allocated it. It needs no rebuild, but the program runs 10 to 50 times slower. Use a build with debug info so the stacks have line numbers.

```text
$ valgrind --leak-check=full ./memlab leak 1000     # vec![1; 1000] passed to mem::forget
==10== 4,000 bytes in 1 blocks are definitely lost in loss record 3 of 3
==10==    by 0x4017A1F: memlab::main (main.rs:157)
==10== LEAK SUMMARY:
==10==    definitely lost: 4,000 bytes in 1 blocks
==10==    still reachable: 548 bytes in 2 blocks
```

On the use-after-free from item 3 (`cargo run --bin uaf`), memcheck reports `Invalid read of size 4 at uaf::main (uaf.rs:6)`. It adds that the address is inside a 16-byte block freed by `realloc`, called from the `push` on line 5.

- "Still reachable" at exit is normal for Rust: statics and the stdout buffer are never freed. Look at "definitely lost".
- The heap summary also counts calls: `total heap usage: 37 allocs, 35 frees, 8,392,416 bytes allocated` for the 1,000,000 pushes. Valgrind counts each `realloc` as an alloc and a free.
- Memcheck watches `malloc` and `free`. A binary with jemalloc or mimalloc as its global allocator hides most of its heap from it (item 22), and an ASan build can't run under valgrind at all. Valgrind is mostly a Linux tool; macOS support lags and Windows has none.

**Docs:** [Memcheck manual](https://valgrind.org/docs/manual/mc-manual.html)

### 16. massif and heaptrack: heap over time, and who holds the peak
`debug` `tool`

> **In short:** Both record the heap over a whole run. `valgrind --tool=massif` draws heap size over time and lists the call stacks holding memory at the peak. heaptrack does the same at much lower cost, by preloading a small library, and adds allocation counts, temporary allocations and leaks, with a GUI.

```text
$ valgrind --tool=massif ./memlab push 1000000 && ms_print massif.out.*     # graph trimmed
    MB
4.005^                                                                       #
     |                                       ::::::::::::::::::::::::::::::::#
     |                     :::::::::::::::::::                               #
     |            ::::::::::                 :                               #
     |     :::    :        :                 :                               #
   0 +----------------------------------------------------------------------->Mi

$ heaptrack ./memlab push 1000000 && heaptrack_print heaptrack.memlab.*.zst
calls to allocation functions: 37
temporary memory allocations: 21
peak heap memory consumption: 4.27M
total memory leaked: 548B
```

The staircase in massif is the doubling from item 2: each step is a new buffer, and the old one is freed straight after.

- heaptrack's "temporary allocations" are blocks freed right after they were allocated. In Rust these are often `format!` in a hot path, a `Vec` built and dropped in a loop, or growth steps that `with_capacity` would avoid.
- `heaptrack --pid <pid>` attaches to a running process, which helps when RSS climbs only in production-like runs.
- massif measures heap bytes, not RSS. Add `--pages-as-heap=yes` to measure mapped pages instead.
- Both wrap `malloc`, so with jemalloc as the global allocator they see almost nothing of the Rust heap. Build without it, or use jemalloc's own heap profiles (items 22, 23).

**Docs:** [Massif manual](https://valgrind.org/docs/manual/ms-manual.html) · [heaptrack](https://github.com/KDE/heaptrack)

### 17. AddressSanitizer: fast checks on a real build
`debug` `rust`

> **In short:** `RUSTFLAGS=-Zsanitizer=address` builds the binary with checks around every memory access and a guarded allocator. It catches use-after-free, out-of-bounds reads and double frees at about 2× the runtime, much faster than valgrind. It needs nightly and an explicit `--target`.

```text
$ RUSTFLAGS=-Zsanitizer=address cargo +nightly run --bin uaf --target x86_64-unknown-linux-gnu
==3692229==ERROR: AddressSanitizer: heap-use-after-free on address 0x7c1b969e0010
READ of size 4 at 0x7c1b969e0010 thread T0
    #0 in uaf::main src/bin/uaf.rs:6:29
0x7c1b969e0010 is located 0 bytes inside of 16-byte region [0x7c1b969e0010,0x7c1b969e0020)
freed by thread T0 here:
    #0 in realloc
    #1 in <alloc::raw_vec::RawVecInner>::finish_grow
    #2 in <alloc::raw_vec::RawVecInner>::grow_amortized
```

The 16-byte region is the 4-slot buffer, freed by `push`'s growth step.

- `--target` keeps the sanitizer flags off build scripts and proc macros, which run on the host.
- ASan includes LeakSanitizer on Linux: leaks are reported at exit. `-Zsanitizer=memory` (uninitialised reads) and `-Zsanitizer=thread` (data races) exist too, one at a time; MemorySanitizer also needs `-Zbuild-std`.
- Use ASan where unsafe code meets C: FFI, `-sys` crates, custom allocators. Pure safe Rust rarely needs it.
- Build the ASan binary with the system allocator: ASan replaces `malloc`, and a jemalloc heap bypasses it (item 22).

**Docs:** [Unstable book: sanitizers](https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html)

### 18. Miri: run tests in an interpreter that knows the rules
`debug` `rust`

> **In short:** `cargo +nightly miri test` runs your tests in an interpreter of Rust's MIR that tracks every allocation and every borrow. It reports undefined behaviour, including the cases ASan cannot see: aliasing violations, misaligned pointers, invalid values. It is very slow and cannot run most FFI, so point it at your unsafe code's unit tests.

```text
$ cargo +nightly miri run --bin uaf
error: Undefined Behavior: memory access failed: alloc325 has been freed, so this pointer is dangling
 --> src/bin/uaf.rs:6:29
  |
6 |     println!("{}", unsafe { *first });
  |                             ^^^^^^ Undefined Behavior occurred here
help: alloc325 was allocated here:
 --> src/bin/uaf.rs:2:27
help: alloc325 was deallocated here:
 --> src/bin/uaf.rs:5:5
  |
5 |     v.push(5);
```

Miri names the exact line that allocated the buffer and the `push` that freed it.

- Install with `rustup +nightly component add miri`. Run `cargo miri test` in CI for crates with `unsafe` blocks.
- Miri checks the Stacked Borrows or Tree Borrows aliasing model, so it can flag code that ASan and valgrind accept, for example writing through a `*mut` made from a `&` reference.
- It runs the program as written, so it only finds UB on paths your tests take.

**Docs:** [Miri](https://github.com/rust-lang/miri) · [Reference: undefined behavior](https://doc.rust-lang.org/reference/behavior-considered-undefined.html)

## 6 · Tracing a Rust service in a container

A container is not a VM. The service in it is an ordinary process on your kernel, with its own view of process IDs, files, users and network. Every tool above still works on it. Three things change: you have to reach the process, you need permission to trace it, and slim images bring no tools, so you bring your own.

FIGURE:sidecar

### 19. What a container changes for tracing
`concept` `linux`

> **In short:** The service is a process in its own PID namespace, so it is PID 1 inside and some other PID on the host. Rootless podman maps the container's root to your own user; any other user in the container becomes an unprivileged ID on the host. Distroless and scratch images have no shell, so the tools have to run outside the service's container.

Which tracer may attach, tested on rootless podman with SELinux enforcing. The target was a `sleep` in a Debian container:

| The service runs as | Sidecar, no extra caps | Sidecar with `SYS_PTRACE` | gdb on the host | `podman unshare gdb` |
|---|---|---|---|---|
| root in the container: your uid on the host | yes | yes | yes | yes |
| a non-root user, e.g. 65532: a sub-uid on the host | no | yes | attaches, but can't read memory | yes |

- Find the host PID of a container's main process with `podman inspect -f '{{.State.Pid}}' <container>`.
- The container's files are visible from the host at `/proc/<pid>/root/`, for example `/proc/<pid>/root/usr/bin/service`. perf and gdb read the binary's symbols from there.
- Readable stack traces need symbols in the binary. A debug build has them. A release profile with `strip = true` removes them; add a profile that keeps them for profiling (`inherits = "release"`, `debug = true`, `strip = false`).
- Tracing slows the process. strace makes every syscall several times slower, and gdb stops the process while it is attached. Health checks and timeouts may fire. Trace a stack you own, not a shared one.

**Docs:** [`pid_namespaces(7)`](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html) · [`user_namespaces(7)`](https://man7.org/linux/man-pages/man7/user_namespaces.7.html) · [podman run `--pid`](https://docs.podman.io/en/latest/markdown/podman-run.1.html#pid-mode)

### 20. Default: a tools container that joins the service's PID namespace
`debug` `tool`

> **In short:** Build one image with the tools, then start it with `--pid=container:<service>` and `--cap-add SYS_PTRACE`. It sees the service as PID 1 and can attach strace and gdb to it. Nothing is installed on the host, the service image stays as it is, and removing the tools is one `podman rmi`.

```dockerfile
# Containerfile.memtools: build once with `podman build -t memtools -f Containerfile.memtools .`
FROM registry.fedoraproject.org/fedora:41
RUN dnf -y install strace gdb heaptrack valgrind procps-ng && dnf clean all
```

```sh
SVC=myproject_api_1     # the service's container name, from `podman ps`

# Memory syscalls of the running service: brk, mmap, munmap, mremap, madvise
podman run --rm -it --pid=container:$SVC --cap-add SYS_PTRACE memtools \
  strace -f -e trace=memory -p 1

# Backtraces of every thread, then detach
podman run --rm -it --pid=container:$SVC --cap-add SYS_PTRACE memtools \
  gdb -p 1 -batch -ex 'thread apply all bt'

# Resident memory and peak, split into anonymous and file-backed
podman run --rm --pid=container:$SVC --cap-add SYS_PTRACE memtools \
  sh -c 'grep -E "VmRSS|VmHWM|RssAnon" /proc/1/status; cat /proc/1/smaps_rollup'
```

- gdb reads the service's binary and shared libraries through the process itself (its default `target:` sysroot), so the tools image doesn't need a copy of them.
- heaptrack and valgrind start the program themselves; `heaptrack -p` attach needs its library inside the target's filesystem, so it does not work across containers. Run the service binary under them inside the tools container instead, with the same environment. For a jemalloc service they see little anyway: read item 22 first.
- perf failed in a rootless container in our tests, even with `--security-opt seccomp=unconfined`. Use perf from the host (item 21).

**Docs:** [podman run](https://docs.podman.io/en/latest/markdown/podman-run.1.html) · [`strace(1)`](https://man7.org/linux/man-pages/man1/strace.1.html) · [gdb: attach](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Attach.html)

### 21. Alternatives: toolbox, and perf from the host
`debug` `tool`

> **In short:** On Fedora, `toolbox` gives you a container where `sudo dnf install` works without root on the host, and it shares the host's process list. perf works best straight from the host: it counts and records your own processes, including those in rootless containers that run as root inside.

```sh
# toolbox: tools in a container that sees every host process as you
toolbox create memtools && toolbox enter memtools
sudo dnf install -y strace gdb perf
strace -f -e trace=memory -p "$(podman inspect -f '{{.State.Pid}}' $SVC)"

# perf from the host: page faults and where they happen, for 30 seconds
PID=$(podman inspect -f '{{.State.Pid}}' $SVC)
perf stat -e page-faults,minor-faults,major-faults -p $PID -- sleep 30
perf record -e page-faults -g -p $PID -- sleep 30 && perf report --stdio --no-children
```

- toolbox and host tools reach a container that runs as root inside, because that process is your user. For a service that runs as a non-root user, use the sidecar from item 20, or `podman unshare <tool>` on the host.
- perf needs the `perf` package on the host. With `kernel.perf_event_paranoid = 2` it records user space only (`:u` events), which is enough for page faults per code path.
- Pick by question. The sidecar is for syscalls, backtraces and live state, toolbox is for interactive digging with many tools, and host perf is for counting and sampling.

**Docs:** [Fedora toolbox](https://docs.fedoraproject.org/en-US/fedora-silverblue/toolbox/) · [`perf-record(1)`](https://man7.org/linux/man-pages/man1/perf-record.1.html) · [`podman-unshare(1)`](https://docs.podman.io/en/latest/markdown/podman-unshare.1.html)

## 7 · jemalloc notes

Many Rust services swap the global allocator for jemalloc with the `tikv-jemallocator` crate, for less fragmentation in long-running, multi-threaded processes. That changes which tools in this guide can see the heap.

### 22. Why heaptrack, valgrind and ASan miss a jemalloc heap
`concept` `rust`

> **In short:** heaptrack, massif, memcheck and ASan see the heap by intercepting `malloc` and `free`. On Linux, `tikv-jemallocator` builds jemalloc with its symbols renamed to `_rjem_malloc` and so on, so the Rust heap never calls `malloc` and the tools see only the few allocations C code makes. Build a profiling binary with the system allocator, or use jemalloc's own tools (item 23).

| Tool | Sees a jemalloc heap? |
|---|---|
| strace, perf, gdb, `/proc` | yes: they watch syscalls, pages and memory, whatever the allocator |
| heaptrack, massif, memcheck | no: they wrap `malloc`, which the Rust heap never calls |
| ASan, Miri | no: ASan replaces `malloc`, and Miri stops at the first call into jemalloc's C code |
| dhat-rs | replaces the global allocator itself, so it can't run alongside jemalloc |

The usual fix is a cargo feature that is on by default, and off for profiling builds:

```toml
[features]
default = ["jemalloc"]
jemalloc = ["dep:tikv-jemallocator"]
```

```rust
#[cfg(feature = "jemalloc")]
#[global_allocator]
static GLOBAL: tikv_jemallocator::Jemalloc = tikv_jemallocator::Jemalloc;
```

`cargo build --no-default-features` then gives a binary on glibc's malloc that every tool can see.

- What carries over to the jemalloc build: which code allocates, how often and how much. That is the same Rust code making the same calls.
- What does not carry over: RSS, fragmentation and when freed memory goes back to the OS. Those belong to the allocator, so measure them on the jemalloc build with item 23.
- The `unprefixed_malloc_on_supported_platforms` feature makes jemalloc define `malloc` itself. That does not fix the tools: the binary's own `malloc` wins over heaptrack's preloaded one. Valgrind can follow it with `--soname-synonyms=somalloc=NONE`.

**Docs:** [tikv-jemallocator](https://docs.rs/tikv-jemallocator) · [tikv-jemalloc-sys features](https://github.com/tikv/jemallocator/tree/main/jemalloc-sys#features) · [Valgrind: `--soname-synonyms`](https://valgrind.org/docs/manual/manual-core.html#manual-core.rareopts)

### 23. jemalloc's own tools: counters, runtime options and heap profiles
`debug` `tool`

> **In short:** jemalloc reports on itself. `tikv-jemalloc-ctl` reads its counters from inside the process. The `_RJEM_MALLOC_CONF` variable turns on a full report at exit, or tunes how fast freed memory goes back to the OS. With the `profiling` feature it writes sampled heap profiles that `jeprof` turns into call graphs.

**Counters.** Turn on the `stats` feature, or jemalloc collects none:

```rust
use tikv_jemalloc_ctl::{epoch, stats};

epoch::advance().unwrap();                  // the counters are a cached snapshot: refresh first
let allocated = stats::allocated::read().unwrap();  // bytes the program holds
let resident = stats::resident::read().unwrap();    // bytes of jemalloc's pages in RAM
```

| Counter | What it means |
|---|---|
| `allocated` | Bytes in live allocations: what the program holds |
| `active` | Bytes in pages that hold live allocations |
| `resident` | Bytes of jemalloc's pages in RAM: live data, metadata, and freed pages not yet given back. Closest to RSS |
| `mapped` | Bytes in jemalloc's active mappings |
| `retained` | Address space kept for reuse after its pages went back to the OS: not RSS |

Log `allocated` and `resident` on a timer. Both climbing means the program keeps data. Only `resident` climbing means jemalloc holds freed pages; shorten `dirty_decay_ms` and `muzzy_decay_ms`, or turn on `background_thread:true` so pages go back sooner.

**Runtime options.** The prefixed build reads `_RJEM_MALLOC_CONF`, not `MALLOC_CONF`:

```sh
_RJEM_MALLOC_CONF=stats_print:true ./service                 # full statistics report at exit
_RJEM_MALLOC_CONF=dirty_decay_ms:1000,background_thread:true ./service
```

**Heap profiles.** Build with the `profiling` feature of `tikv-jemallocator`, then:

```sh
# Sample about one allocation per 512 KiB (2^19 bytes, the default), write a profile at exit
_RJEM_MALLOC_CONF=prof:true,lg_prof_sample:19,prof_final:true,prof_prefix:/tmp/jeprof ./service
jeprof --svg ./service /tmp/jeprof.*.heap > heap.svg            # call graph of live bytes
```

- `jeprof` is a script that ships with jemalloc, in most distributions' jemalloc package. It needs the binary with symbols.
- `lg_prof_interval:30` writes a profile every 1 GiB allocated, `prof_gdump:true` at each new peak. For a long-running service, the `jemalloc_pprof` crate dumps a profile on demand in pprof format, to serve from a debug HTTP endpoint.
- Sampling keeps the cost low enough for a staging service. Each profile shows live bytes per call stack, which is what massif shows for glibc.

**Docs:** [tikv-jemalloc-ctl](https://docs.rs/tikv-jemalloc-ctl) · [jemalloc options](https://jemalloc.net/jemalloc.3.html) · [jemalloc heap profiling](https://github.com/jemalloc/jemalloc/wiki/Use-Case%3A-Heap-Profiling) · [jemalloc_pprof](https://docs.rs/jemalloc_pprof)
