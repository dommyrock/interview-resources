"""Hand-made figures for the memory guide, referenced from the markdown as FIGURE:name.

Addresses and sizes come from runs of a small test program on Rust 1.100, glibc 2.40 and
Linux 6.17 (x86-64); the markdown shows the commands.
"""
import math

from extras import stages

ARROW = (
    '<defs><marker id="{id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M0,0 L10,5 L0,10 z" fill="currentColor"/></marker></defs>'
)


def _svg(view_w, view_h, title, desc, body, fig_id, extra_cls=""):
    return (
        f'<svg viewBox="0 0 {view_w} {view_h}" role="img" aria-labelledby="{fig_id}-t {fig_id}-d">'
        f'<title id="{fig_id}-t">{title}</title><desc id="{fig_id}-d">{desc}</desc>'
        + ARROW.format(id=f"{fig_id}-ah")
        + body
        + "</svg>"
    )


# ---------------------------------------------------------------------------
# A Vec<i32> with len 5 and cap 8: three words on the stack, a buffer in a malloc chunk.

def vec_layout() -> str:
    o = []
    # stack panel
    o.append('<text class="t-head" x="20" y="22">stack · frame of main()</text>')
    o.append('<rect class="box" x="20" y="34" width="250" height="296" rx="8"/>')
    o.append('<text class="t" x="36" y="60">v: Vec&lt;i32&gt;</text>')
    def row(y, k, val):
        o.append(f'<rect class="field" x="36" y="{y}" width="218" height="30" rx="4"/>')
        o.append(f'<text class="t-muted" x="46" y="{y + 20}">{k}</text>')
        o.append(f'<text class="t" x="86" y="{y + 20}">{val}</text>')
        o.append(f'<text class="t-muted" x="246" y="{y + 20}" text-anchor="end">8 B</text>')
    for i, (k, val) in enumerate([("ptr", "0x5555555bcae0"), ("cap", "8"), ("len", "5")]):
        row(70 + i * 34, k, val)
    o.append('<text class="t-muted" x="36" y="192">= 24 bytes, whatever len is</text>')
    o.append('<text class="t" x="36" y="226">s: &amp;[i32] = &amp;v[1..3]</text>')
    row(236, "ptr", "0x5555555bcae4")
    row(270, "len", "2")
    o.append('<text class="t-muted" x="36" y="318">fat pointer: 16 bytes, no cap</text>')

    # heap panel
    o.append('<text class="t-head" x="330" y="22">heap · one malloc chunk</text>')
    o.append('<rect class="box" x="330" y="34" width="420" height="296" rx="8"/>')
    hx, sw, y0 = 346, 44, 124
    bx = hx + 46
    len_end, cap_end = bx + 5 * sw - 4, bx + 8 * sw - 4
    o.append(f'<text class="t" x="{(bx + cap_end) / 2}" y="62" text-anchor="middle">cap = 8 · 8 × 4 B = 32 B asked from malloc</text>')
    o.append(f'<path class="wire" d="M{bx},78 v-6 H{cap_end} v6"/>')
    o.append(f'<text class="t" x="{(bx + len_end) / 2}" y="100" text-anchor="middle">len = 5 · initialised</text>')
    o.append(f'<path class="wire" d="M{bx},116 v-6 H{len_end} v6"/>')
    o.append(f'<rect x="{hx}" y="{y0}" width="40" height="44" rx="3" fill="var(--sunken)" stroke="var(--muted)" stroke-dasharray="3 3"/>')
    o.append(f'<text class="t-muted" x="{hx + 20}" y="{y0 + 27}" text-anchor="middle" font-size="11">hdr</text>')
    vals = ["10", "20", "30", "40", "50"]
    for i in range(8):
        x = bx + i * sw
        if i < 5:
            o.append(f'<rect x="{x}" y="{y0}" width="{sw - 4}" height="44" rx="3" fill="var(--accent-soft)" stroke="var(--accent)"/>')
            o.append(f'<text class="t" x="{x + (sw - 4) / 2}" y="{y0 + 30}" text-anchor="middle">{vals[i]}</text>')
        else:
            o.append(f'<rect x="{x}" y="{y0}" width="{sw - 4}" height="44" rx="3" fill="none" stroke="var(--muted)" stroke-dasharray="4 3"/>')
            o.append(f'<text class="t-muted" x="{x + (sw - 4) / 2}" y="{y0 + 30}" text-anchor="middle">?</text>')
        o.append(f'<text class="t-muted" x="{x + 4}" y="{y0 + 11}" font-size="9">{i}</text>')
    o.append(f'<text class="t-muted" x="{hx}" y="262">hdr: 8 B chunk size + flags, kept by glibc.</text>')
    o.append(f'<text class="t-muted" x="{hx}" y="280">The chunk is 48 B: 32 B asked for, plus the</text>')
    o.append(f'<text class="t-muted" x="{hx}" y="298">header, rounded up to 16 B.</text>')
    # pointers, entering the slots from below so they never cross
    o.append(f'<path class="wire" d="M254,85 H298 V206 H{bx + 18} V{y0 + 47}" marker-end="url(#vl-ah)"/>')
    o.append(f'<path class="wire" d="M254,251 H312 V222 H{bx + sw + 18} V{y0 + 47}" marker-end="url(#vl-ah)" stroke-dasharray="2 3"/>')
    svg = _svg(
        770, 340,
        "Memory layout of a Vec of i32 with length 5 and capacity 8",
        "On the stack, the Vec is three 8-byte words: a pointer, the capacity 8 and the length 5. The pointer leads to a heap "
        "buffer of eight 4-byte slots inside a malloc chunk with an 8-byte header. Five slots hold 10 to 50, three are uninitialised. "
        "A slice of elements 1 to 3 is a separate 16-byte fat pointer into the same buffer.",
        "".join(o), "vl",
    )
    cap = (
        "<figcaption>The <code>Vec</code> owns the buffer; the slice <code>s</code> only borrows two elements of it. "
        "Slots past <code>len</code> are allocated but not initialised, and reading them is undefined behaviour. "
        "Addresses are from a real run under gdb, where ASLR is off.</figcaption>"
    )
    return f'<figure class="svgfig">{svg}{cap}</figure>'


# ---------------------------------------------------------------------------
# From v.push(x) down to a physical page.

def layers() -> str:
    return stages(
        "One push that needs more room, layer by layer",
        [
            {
                "name": "<code>v.push(50)</code>",
                "tag": "your code",
                "note": "<code>len == cap</code>, so the Vec has to grow before it can write. Most pushes skip every step below: they write one <code>i32</code> and bump <code>len</code>.",
            },
            {
                "name": "<code>RawVec::grow_amortized</code>",
                "tag": "alloc crate",
                "note": "New capacity is <code>max(2 × cap, len + 1, 4)</code>. It calls the global allocator's <code>realloc</code> with the old size and alignment.",
                "code": "let cap = cmp::max(self.cap * 2, required_cap);\nlet cap = cmp::max(min_non_zero_cap(elem_size), cap); // 4 for i32",
                "lang": "rust",
            },
            {
                "name": "<code>#[global_allocator]</code>",
                "tag": "std::alloc::System by default",
                "note": "Rust has no malloc of its own. On Linux, <code>System</code> calls libc's <code>malloc</code>, <code>realloc</code> and <code>free</code>. One line swaps in jemalloc or mimalloc instead.",
            },
            {
                "name": "glibc <code>realloc</code>",
                "tag": "user space",
                "note": "Usually no syscall. A small request is served from free chunks the process already has: a per-thread cache, then the arena's bins. Only when the arena runs dry does glibc ask the kernel for more. A big request, 128 KiB or more at first, gets its own mapping.",
            },
            {
                "name": "<code>brk</code> · <code>mmap</code> · <code>mremap</code>",
                "tag": "syscall",
                "host": True,
                "note": "The kernel reserves a range of virtual addresses: a VMA. No RAM is used yet. These are the calls <code>strace</code> shows.",
                "code": "brk(0x56083ec90000)                          # create [heap]: 132 KiB\nmmap(NULL, 266240, PROT_READ|PROT_WRITE, ...) # 256 KiB buffer, own mapping\nmremap(..., 266240, 528384, MREMAP_MAYMOVE)  # double it, no byte copy",
            },
            {
                "name": "First write to each 4 KiB page",
                "tag": "page fault",
                "host": True,
                "note": "The CPU finds no page-table entry and traps. The kernel takes a zeroed physical page, maps it, and the write runs again. Now RSS is 4 KiB larger. <code>perf</code> counts these faults.",
            },
        ],
        "Steps 1 to 3 are Rust and run on every growth. Step 4 is glibc and mostly stays in user space. Steps 5 and 6 are the kernel: they are rare, slow, and the only ones the OS can see.",
    )


# ---------------------------------------------------------------------------
# Capacity steps for 1,000,000 pushes, and where each buffer came from.

GROWTH_BYTES = [4 * 4 * 2**i for i in range(19)]  # cap 4 .. 1,048,576 → 16 B .. 4 MiB


def _short(n):
    for unit, d in (("M", 2**20), ("K", 2**10)):
        if n >= d:
            return f"{n // d}{unit}"
    return str(n)


def growth() -> str:
    W, H = 770, 300
    x0, y_base, top = 66, 236, 30
    bw, gap = 30, 7
    lo, hi = math.log2(16), math.log2(4 * 2**20)
    o = []
    # y grid
    for b, lab in ((16, "16 B"), (1024, "1 KiB"), (64 * 1024, "64 KiB"), (4 * 2**20, "4 MiB")):
        y = y_base - (math.log2(b) - lo) / (hi - lo) * (y_base - top - 14) - 14
        o.append(f'<line x1="{x0 - 4}" y1="{y:.1f}" x2="{x0 + 19 * (bw + gap)}" y2="{y:.1f}" stroke="var(--line)"/>')
        o.append(f'<text class="t-muted" x="{x0 - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11">{lab}</text>')
    colors = {"heap": "var(--accent)", "mmap": "var(--adv)", "mremap": "var(--inter)"}
    for i, b in enumerate(GROWTH_BYTES):
        cap = b // 4
        src = "heap" if b <= 128 * 1024 else "mmap" if b == 256 * 1024 else "mremap"
        h = (math.log2(b) - lo) / (hi - lo) * (y_base - top - 14) + 14
        x = x0 + i * (bw + gap)
        o.append(f'<rect x="{x}" y="{y_base - h:.1f}" width="{bw}" height="{h:.1f}" rx="3" fill="{colors[src]}" opacity="0.85"/>')
        o.append(f'<text class="t-muted" x="{x + bw / 2}" y="{y_base + 15}" text-anchor="middle" font-size="10.5">{_short(cap)}</text>')
    o.append(f'<text class="t-muted" x="{x0 + 19 * (bw + gap) / 2}" y="{y_base + 34}" text-anchor="middle">capacity after each growth step (elements)</text>')
    # annotations
    xm = x0 + 14 * (bw + gap) - gap / 2
    o.append(f'<line x1="{xm}" y1="{top - 6}" x2="{xm}" y2="{y_base}" stroke="var(--adv)" stroke-dasharray="4 3"/>')
    o.append(f'<text class="t" x="{xm - 8}" y="{top + 4}" text-anchor="end" font-size="12">256 KiB: past the mmap threshold,</text>')
    o.append(f'<text class="t" x="{xm - 8}" y="{top + 20}" text-anchor="end" font-size="12">the buffer moves to its own mapping</text>')
    lx, ly = x0 + 6, top + 6
    for j, (k, lab) in enumerate((("heap", "[heap], grown with brk"), ("mmap", "new mmap"), ("mremap", "mremap of that mapping"))):
        yy = ly + j * 18
        o.append(f'<rect x="{lx}" y="{yy}" width="12" height="10" rx="2" fill="{colors[k]}"/>')
        o.append(f'<text class="t-muted" x="{lx + 18}" y="{yy + 9}" font-size="11.5">{lab}</text>')
    svg = _svg(
        W, H,
        "Capacity growth of a Vec of i32 over one million pushes",
        "Nineteen growth steps from capacity 4 to 1,048,576, each doubling the buffer from 16 bytes to 4 MiB. The steps up to 128 KiB "
        "come from the brk heap. The 256 KiB step gets a new mmap, and the later steps grow that mapping with mremap.",
        "".join(o), "gr",
    )
    cap = (
        "<figcaption>Measured with <code>strace</code> on 1,000,000 pushes. 19 growth steps; the bytes asked for add up to 8,388,592, "
        "about twice the final 4 MiB buffer. The final capacity is 1,048,576, so 48,576 slots (190 KiB) stay unused until "
        "<code>shrink_to_fit</code>. With <code>Vec::with_capacity(1_000_000)</code> the same loop does one allocation of 4,000,000 bytes.</figcaption>"
    )
    return f'<figure class="svgfig">{svg}{cap}</figure>'


# ---------------------------------------------------------------------------
# Virtual address space of the test process, high addresses at the top.

def address_space() -> str:
    W, H = 770, 470
    cx, cw = 160, 260
    segs = [
        # (label, sublabel, y, h, style)
        ("kernel", "not mapped for user code", 16, 34, "hatch"),
        ("stack", "grows down", 66, 56, "seg"),
        ("", "unmapped", 122, 40, "gap"),
        ("mmap area", "libraries, big buffers; grows down", 162, 96, "seg"),
        ("", "unmapped: most of the 128 TiB", 258, 56, "gap"),
        ("[heap]", "grows up with brk", 314, 52, "seg"),
        ("binary", ".text  .rodata  .data  .bss", 366, 60, "seg"),
        ("", "null page, never mapped", 426, 24, "gap"),
    ]
    o = []
    o.append(f'<defs><pattern id="as-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="var(--line)" stroke-width="3"/></pattern></defs>')
    for label, sub, y, h, style in segs:
        if style == "hatch":
            o.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{h}" fill="url(#as-hatch)" stroke="var(--line)"/>')
        elif style == "gap":
            o.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{h}" fill="none" stroke="var(--line)" stroke-dasharray="3 4"/>')
        else:
            o.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{h}" fill="var(--sunken)" stroke="currentColor" stroke-width="1.2"/>')
        if label:
            o.append(f'<text class="t-head" x="{cx + 12}" y="{y + 20}">{label}</text>')
        o.append(f'<text class="t-muted" x="{cx + 12}" y="{y + (38 if label else h / 2 + 4)}" font-size="11">{sub}</text>')
    # addresses on the left
    for y, a, what in ((94, "0x7ffffffdd000", "[stack] starts"), (210, "0x7ffff7d84000", "libc.so starts"), (340, "0x5555555bc000", "[heap] starts"), (396, "0x555555554000", "binary starts")):
        o.append(f'<text class="t-muted" x="{cx - 10}" y="{y - 2}" text-anchor="end" font-size="11">{a}</text>')
        o.append(f'<text class="t-muted" x="{cx - 10}" y="{y + 12}" text-anchor="end" font-size="10.5">{what}</text>')
    o.append(f'<text class="t-muted" x="{cx - 10}" y="458" text-anchor="end" font-size="11">0x0</text>')
    o.append(f'<text class="t-muted" x="{cx - 10}" y="30" text-anchor="end" font-size="11">high addresses</text>')
    # growth arrows
    o.append(f'<path class="wire" d="M{cx + cw - 36},80 v24" marker-end="url(#as-ah)"/>')
    o.append(f'<path class="wire" d="M{cx + cw - 36},214 v24" marker-end="url(#as-ah)"/>')
    o.append(f'<path class="wire" d="M{cx + cw - 36},360 v-24" marker-end="url(#as-ah)"/>')
    # where the Vec pieces live
    notes = [
        (100, "v: Vec<i32>, the 24-byte struct", "&v = 0x7fffffffc908"),
        (238, "a 1 MiB buffer, with_capacity(262_144)", "its own anonymous mapping"),
        (340, "the 32-byte buffer of v, cap 8", "v.as_ptr() = 0x5555555bcae0"),
    ]
    for y, a, b in notes:
        o.append(f'<line x1="{cx + cw + 4}" y1="{y}" x2="{cx + cw + 26}" y2="{y}" stroke="var(--accent)" stroke-width="1.5"/>')
        o.append(f'<circle cx="{cx + cw - 2}" cy="{y}" r="4" fill="var(--accent)"/>')
        o.append(f'<text class="t" x="{cx + cw + 32}" y="{y - 2}" font-size="12">{a.replace("<", "&lt;").replace(">", "&gt;")}</text>')
        o.append(f'<text class="t-muted" x="{cx + cw + 32}" y="{y + 14}" font-size="11">{b}</text>')
    svg = _svg(
        W, H,
        "Virtual address space of a Linux process",
        "From top to bottom: kernel space, the stack growing down, unmapped space, the mmap area with shared libraries and large "
        "buffers growing down, more unmapped space, the brk heap growing up, the program binary, and the null page. The Vec struct "
        "sits on the stack, a small buffer in the heap and a 1 MiB buffer in its own mapping.",
        "".join(o), "as",
    )
    cap = (
        "<figcaption>Not to scale: the gaps are terabytes, the segments megabytes. Addresses are from <code>info proc mappings</code> "
        "in gdb, where ASLR is off; in a normal run every region starts at a random offset. Each region is a VMA, one line of "
        "<code>/proc/&lt;pid&gt;/maps</code>.</figcaption>"
    )
    return f'<figure class="svgfig">{svg}{cap}</figure>'


# ---------------------------------------------------------------------------
# A tools container sharing the service container's PID namespace.

def sidecar() -> str:
    W, H = 800, 330
    o = []
    o.append('<rect x="20" y="278" width="766" height="40" rx="8" fill="var(--sunken)" stroke="currentColor" stroke-width="1.2"/>')
    o.append('<text class="t-head" x="36" y="303">host kernel: one kernel, every container is a process on it</text>')
    o.append('<rect x="20" y="36" width="574" height="222" rx="10" fill="none" stroke="var(--accent)" stroke-width="1.6" stroke-dasharray="6 4"/>')
    o.append('<text class="t" x="34" y="28" fill="var(--accent-ink)">one PID namespace: --pid=container:&lt;service&gt;</text>')
    # service container
    o.append('<rect class="box" x="36" y="56" width="252" height="184" rx="8"/>')
    o.append('<text class="t-head" x="50" y="80">service container</text>')
    o.append('<text class="t-muted" x="50" y="100">distroless: no shell, no tools</text>')
    o.append('<rect class="field" x="50" y="114" width="224" height="44" rx="5"/>')
    o.append('<text class="t" x="60" y="134">PID 1  /usr/bin/service</text>')
    o.append('<text class="t-muted" x="60" y="150">its own files and libraries</text>')
    o.append('<text class="t-muted" x="50" y="186">root inside = your uid,</text>')
    o.append('<text class="t-muted" x="50" y="202">or a non-root sub-uid</text>')
    o.append('<text class="t-muted" x="50" y="226">unchanged: no rebuild</text>')
    # tools container
    o.append('<rect class="box" x="338" y="56" width="240" height="184" rx="8"/>')
    o.append('<text class="t-head" x="352" y="80">tools container</text>')
    o.append('<text class="t-muted" x="352" y="100">--cap-add SYS_PTRACE</text>')
    for i, t in enumerate(["strace -p 1", "gdb -p 1", "cat /proc/1/smaps_rollup"]):
        y = 114 + i * 34
        o.append(f'<rect class="field" x="352" y="{y}" width="212" height="28" rx="5"/>')
        o.append(f'<text class="t" x="362" y="{y + 19}">{t}</text>')
    o.append('<text class="t-muted" x="352" y="230">--rm: gone when you exit</text>')
    o.append('<path class="wire" d="M350,136 H278" marker-end="url(#sc-ah)"/>')
    o.append('<text class="t-muted" x="313" y="128" text-anchor="middle" font-size="11">ptrace</text>')
    # host
    o.append('<rect class="box" x="610" y="56" width="176" height="184" rx="8"/>')
    o.append('<text class="t-head" x="624" y="80">host</text>')
    o.append('<text class="t-muted" x="624" y="100" font-size="11">outside the namespace</text>')
    o.append('<rect class="field" x="624" y="114" width="150" height="44" rx="5"/>')
    o.append('<text class="t" x="632" y="134">perf -p &lt;host pid&gt;</text>')
    o.append('<text class="t-muted" x="632" y="150" font-size="11">counts, samples</text>')
    o.append('<text class="t-muted" x="624" y="186" font-size="11">perf failed inside a</text>')
    o.append('<text class="t-muted" x="624" y="202" font-size="11">rootless container</text>')
    o.append('<path class="wire" d="M698,240 V268 H162 V244" marker-end="url(#sc-ah)" stroke-dasharray="4 3"/>')
    svg = _svg(
        W, H,
        "Tracing a service from a tools container that shares its PID namespace",
        "The service container and a tools container share one PID namespace, so the tools see the service as PID 1 and attach "
        "with strace and gdb through ptrace. perf runs on the host and reaches the service by its host PID. Everything runs on one kernel.",
        "".join(o), "sc",
    )
    cap = (
        "<figcaption>The service container stays as it is. The tools container joins its PID namespace for as long as you trace, "
        "and goes away with <code>--rm</code>. perf stays on the host, because performance events failed inside a rootless container.</figcaption>"
    )
    return f'<figure class="svgfig">{svg}{cap}</figure>'


# ---------------------------------------------------------------------------
# Question → tool. Card ids (#tN) match the markdown numbering.

DECIDE = [
    ("How big is my type, and where is its buffer?",
     "In code: <code>size_of</code>, <code>as_ptr</code>, <code>capacity</code>. Paused: <code>p v</code> in rust-gdb.",
     '<a href="#t9">From Rust</a> · <a href="#t11">rust-gdb</a>'),
    ("How many allocations does this code make?",
     "Count them in a test, or profile a whole run.",
     '<a href="#t10">dhat-rs</a> · <a href="#t16">heaptrack</a>'),
    ("When does the process ask the kernel for memory?",
     "Every <code>brk</code>, <code>mmap</code>, <code>mremap</code>, <code>munmap</code>.",
     '<a href="#t13">strace</a>'),
    ("Why is RSS this high? What is mapped?",
     "Mappings and their resident size, then faults per code path.",
     '<a href="#t12">/proc</a> · <a href="#t14">perf, time -v</a>'),
    ("Who holds memory at the peak? Is there a leak?",
     "Heap snapshots over time, with the call stack of each allocation.",
     '<a href="#t16">massif, heaptrack</a> · <a href="#t15">memcheck</a>'),
    ("How do I trace a service inside a container?",
     "A tools container in its PID namespace; perf from the host.",
     '<a href="#t20">Sidecar</a> · <a href="#t21">toolbox, host perf</a>'),
    ("The service uses jemalloc: why is heaptrack empty?",
     "The Rust heap never calls <code>malloc</code>. Build without jemalloc, or ask jemalloc.",
     '<a href="#t22">Why</a> · <a href="#t23">jemalloc tools</a>'),
    ("Use-after-free or out-of-bounds in unsafe code?",
     "Miri in tests, ASan on the real binary, memcheck without a rebuild.",
     '<a href="#t18">Miri</a> · <a href="#t17">ASan</a> · <a href="#t15">memcheck</a>'),
]


def decide() -> str:
    cells = "".join(
        f'<div class="cell"><p class="sym">{s}</p><p class="look">{l}</p><p class="fix"><b>Use:</b> {f}</p></div>'
        for s, l, f in DECIDE
    )
    return f'<div class="decide">{cells}</div>'


FIGURES = {
    "vec_layout": vec_layout(),
    "layers": layers(),
    "growth": growth(),
    "address_space": address_space(),
    "decide": decide(),
    "sidecar": sidecar(),
}
