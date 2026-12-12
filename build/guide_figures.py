"""Hand-made figures for the build-times guide, referenced from the markdown as FIGURE:name."""
import html

# ---------------------------------------------------------------------------
# A stylised `cargo build --timings` report: unit bars, critical path, concurrency.

# (label, kind, start_s, frontend_end_s, end_s); kind: lib | bs (build script run) | bin
UNITS = [
    ("proc-macro2 v1.0", "lib", 0.0, 1.2, 1.6),
    ("syn v2.0", "lib", 1.6, 8.8, 9.4),
    ("serde_derive v1.0", "lib", 9.4, 12.6, 13.2),
    ("serde v1.0", "lib", 13.2, 15.4, 16.8),
    ("tokio v1.4", "lib", 0.4, 6.8, 11.5),
    ("libsqlite3-sys build.rs", "bs", 0.6, 14.4, 14.4),
    ("sqlx-core v0.8", "lib", 16.8, 21.8, 24.6),
    ("app-core (yours)", "lib", 21.8, 27.0, 30.2),
    ("app-api (yours)", "lib", 27.0, 31.4, 33.6),
    ("app (bin)", "bin", 31.4, 34.6, 34.6),
]
LINK = (34.6, 38.2)
SCALE, X0, ROW, GAP, TOP = 21.0, 178, 20, 7, 30


def _x(t):
    return X0 + t * SCALE


def timings_chart() -> str:
    W = int(_x(40) + 10)
    rows_h = len(UNITS) * (ROW + GAP)
    conc_top = TOP + rows_h + 28
    conc_h = 70
    H = conc_top + conc_h + 34
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="tc-title tc-desc">',
           '<title id="tc-title">Stylised cargo --timings report</title>',
           '<desc id="tc-desc">Ten compilation units on a 40 second timeline. A chain from proc-macro2 through syn, serde_derive, serde and sqlx-core '
           'to the workspace crates forms the critical path. Concurrency is high for the first 14 seconds and drops to one unit after 17 seconds.</desc>']
    # time axis
    for t in range(0, 41, 5):
        x = _x(t)
        out.append(f'<line class="axis" x1="{x}" y1="{TOP - 8}" x2="{x}" y2="{conc_top + conc_h}"/>')
        out.append(f'<text class="lbl-muted" x="{x}" y="{TOP - 13}" text-anchor="middle">{t}s</text>')
    crit = {"proc-macro2 v1.0", "syn v2.0", "serde_derive v1.0", "serde v1.0", "sqlx-core v0.8", "app-core (yours)", "app-api (yours)", "app (bin)"}
    centers = {}
    for i, (label, kind, s, fe, e) in enumerate(UNITS):
        y = TOP + i * (ROW + GAP)
        out.append(f'<text class="lbl" x="{X0 - 10}" y="{y + ROW * 0.7}" text-anchor="end">{html.escape(label)}</text>')
        out.append(f'<rect class="lane" x="{X0}" y="{y}" width="{_x(40) - X0}" height="{ROW}" rx="3"/>')
        if kind == "bs":
            out.append(f'<rect class="bs" x="{_x(s)}" y="{y}" width="{(e - s) * SCALE}" height="{ROW}" rx="3"/>')
        else:
            out.append(f'<rect class="fe" x="{_x(s)}" y="{y}" width="{(fe - s) * SCALE}" height="{ROW}" rx="3"/>')
            if e > fe:
                out.append(f'<rect class="cg" x="{_x(fe)}" y="{y}" width="{(e - fe) * SCALE}" height="{ROW}" rx="3"/>')
        if kind == "bin":
            out.append(f'<rect class="lk" x="{_x(LINK[0])}" y="{y}" width="{(LINK[1] - LINK[0]) * SCALE}" height="{ROW}" rx="3"/>')
            e = LINK[1]
        out.append(f'<text class="lbl-muted" x="{_x(e) + 5}" y="{y + ROW * 0.7}">{e - s:.1f}s</text>')
        if label in crit:
            out.append(f'<rect class="crit" x="{_x(s) - 1}" y="{y - 1}" width="{(e - s) * SCALE + 2}" height="{ROW + 2}" rx="4"/>')
        centers[label] = (y, s, fe, e)

    # concurrency area: number of units running each 0.2s
    pts = []
    t = 0.0
    while t <= 38.2:
        n = sum(1 for (_, _, s, _, e) in UNITS if s <= t < e) + (1 if LINK[0] <= t < LINK[1] else 0)
        n = n + (3 if t < 6 else 2 if t < 11 else 0)  # other small crates in the early burst
        pts.append((t, min(n, 8)))
        t += 0.2
    base = conc_top + conc_h
    path = f"M{_x(0)},{base} " + " ".join(f"L{_x(t):.1f},{base - n / 8 * conc_h:.1f}" for t, n in pts) + f" L{_x(38.2)},{base} Z"
    out.append(f'<text class="lbl" x="{X0 - 10}" y="{conc_top + 14}" text-anchor="end">units running</text>')
    out.append(f'<text class="lbl-muted" x="{X0 - 10}" y="{conc_top + 30}" text-anchor="end">(8 cores)</text>')
    out.append(f'<line class="axis" x1="{X0}" y1="{base}" x2="{_x(40)}" y2="{base}"/>')
    out.append(f'<path class="conc" d="{path}"/>')

    def marker(n, x, y):
        return (f'<circle cx="{x}" cy="{y}" r="9" fill="var(--bad)"/>'
                f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--surface)">{n}</text>')

    y_syn = centers["syn v2.0"][0]
    out.append(marker(1, _x(5.2), y_syn + ROW / 2))
    y_bs = centers["libsqlite3-sys build.rs"][0]
    out.append(marker(2, _x(7.5), y_bs + ROW / 2))
    out.append(marker(3, _x(26), base - conc_h / 8 - 16))
    y_bin = centers["app (bin)"][0]
    out.append(marker(4, _x(36.4), y_bin + ROW / 2))
    out.append("</svg>")
    svg = "".join(out)

    legend = (
        '<ul class="legend-row">'
        '<li><span class="sw" style="background:color-mix(in srgb, var(--c-fn) 50%, var(--surface))"></span>frontend: parse, expand, type-check (until .rmeta is ready)</li>'
        '<li><span class="sw" style="background:color-mix(in srgb, var(--adv) 45%, var(--surface))"></span>codegen: LLVM</li>'
        '<li><span class="sw" style="background:color-mix(in srgb, var(--inter) 45%, var(--surface))"></span>build script run</li>'
        '<li><span class="sw" style="background:color-mix(in srgb, var(--bad) 45%, var(--surface))"></span>link</li>'
        '<li><span class="sw" style="border:2px solid var(--bad)"></span>critical path</li>'
        "</ul>"
    )
    cap = (
        "<figcaption>A made-up but typical clean build, drawn the way the report draws it. "
        "<b>1</b> <code>syn</code> sits at the head of a chain (<code>syn → serde_derive → serde → sqlx-core → your crates</code>): nothing below it can start until it finishes. "
        "<b>2</b> A build script compiling bundled C code takes 14 seconds, but it runs in parallel and is off the critical path, so making it faster gains nothing. "
        "<b>3</b> From 17 seconds on, only one unit runs at a time: the build is a serial chain of your own crates, and 7 of 8 cores sit idle. "
        "<b>4</b> Linking the binary takes 3.6 seconds, and you pay it again on every incremental rebuild. "
        "Codegen of a dependency overlaps with its dependents because of pipelining: they start once its <code>.rmeta</code> is ready, at the end of the light part.</figcaption>"
    )
    return f'<figure class="svgfig tchart">{svg}{legend}{cap}</figure>'


# ---------------------------------------------------------------------------
# The measure → classify → fix → re-measure loop.

def loop() -> str:
    steps = [
        ("Pick the build that hurts", "Clean CI build, incremental rebuild after a one-line edit, <code>cargo check</code> in the editor, or the test binary link. Each has different causes."),
        ("Time it, the same way each run", "<code>hyperfine</code> with a prepare step that touches one file, or <code>cargo build --timings</code> for a clean build. Write the number down."),
        ("Find which part is slow", "Frontend, codegen, linking, build scripts, or a serial chain of crates. The timings report and <code>-Zself-profile</code> tell them apart."),
        ("Apply the matching fix, one at a time", "A faster linker does nothing for a type-check-bound crate; splitting a crate does nothing if linking dominates."),
        ("Measure again and keep the win", "Keep the change only if the number moved. Put the config in the repo so CI and teammates get it."),
    ]
    lis = []
    for i, (name, note) in enumerate(steps, 1):
        lis.append(
            f'<li class="stage"><div class="stage-rail" aria-hidden="true"><span class="num">{i}</span><span class="line"></span></div>'
            f'<div class="stage-body"><div class="stage-top"><span class="stage-name">{name}</span></div>'
            f'<p class="stage-note">{note}</p></div></li>'
        )
    return f'<figure class="xg"><p class="xg-title">The loop</p><ol class="stages">{"".join(lis)}</ol></figure>'


# ---------------------------------------------------------------------------
# Symptom → where to look → what usually fixes it. Card ids (#tN) match the markdown numbering.

DECIDE = [
    ("Clean builds are slow everywhere (CI, fresh clones)",
     "<code>cargo build --timings</code>: look for a long critical path and for idle cores.",
     'Cache: <a href="#t17">sccache</a>, <a href="#t18">CI cache</a>, <a href="#t19">cargo-chef</a>. Then trim deps: <a href="#t9">unused deps</a>, <a href="#t8">duplicates and features</a>.'),
    ("A one-line edit takes many seconds to rebuild",
     "<code>hyperfine</code> with <code>touch</code> on one file; then <code>--timings</code> on that rebuild. Is it the link or your crate?",
     'Link-bound: <a href="#t12">faster linker</a>, <a href="#t11">less debug info</a>. Crate-bound: <a href="#t20">split the crate</a>, <a href="#t14">Cranelift</a>.'),
    ("Dependencies rebuild when you switch packages or run tests",
     "<code>cargo build -v</code> shows <code>Dirty</code> / <code>Fresh</code> reasons; <code>cargo tree -e features -i &lt;dep&gt;</code>.",
     '<a href="#t16">Unify features</a> (hakari, or the nightly workspace setting). Give rust-analyzer <a href="#t22">its own target dir</a>.'),
    ("One crate dominates and keeps all cores but one idle",
     "<code>--timings</code> bar for that crate; <code>-Zself-profile</code> or <code>cargo llvm-lines</code> on it.",
     '<a href="#t20">Split it</a> so its parts build in parallel. Cut generic bloat: <a href="#t21">outline generic code</a>.'),
    ("Proc macros or build scripts are on the critical path",
     "<code>--timings</code>: <code>syn</code>, <code>*_derive</code> and <code>build.rs</code> bars at the head of long chains.",
     'Drop or gate the derive behind a feature, <a href="#t11">optimise build deps</a>, check <a href="#t7">macro stats</a>.'),
    ("Release / optimised builds are slow",
     "<code>--timings</code> with <code>--release</code>: codegen (dark) part of the bars.",
     'Expected: codegen dominates. Tune <a href="#t11">codegen-units and LTO</a> per profile; build release only in CI.'),
]


def decide() -> str:
    cells = "".join(
        f'<div class="cell"><p class="sym">{s}</p><p class="look"><b>Look:</b> {l}</p><p class="fix"><b>Fix:</b> {f}</p></div>'
        for s, l, f in DECIDE
    )
    return f'<div class="decide">{cells}</div>'


FIGURES = {
    "timings": timings_chart(),
    "loop": loop(),
    "decide": decide(),
}
