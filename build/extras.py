"""Page config and the hand-made infographics injected into specific questions."""
import html

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name


def code(src: str, lang: str) -> str:
    body = highlight(src.strip("\n"), get_lexer_by_name(lang), HtmlFormatter(nowrap=True))
    return f'<div class="hl"><pre><code>{body}</code></pre></div>'


def stages(title: str, items: list[dict], caption: str = "") -> str:
    lis = []
    for i, st in enumerate(items, 1):
        tag = ""
        if st.get("tag"):
            cls = "stage-tag host" if st.get("host") else "stage-tag"
            tag = f'<span class="{cls}">{html.escape(st["tag"])}</span>'
        block = code(st["code"], st.get("lang", "text")) if st.get("code") else ""
        lis.append(
            f'<li class="stage"><div class="stage-rail" aria-hidden="true"><span class="num">{i}</span><span class="line"></span></div>'
            f'<div class="stage-body"><div class="stage-top"><span class="stage-name">{st["name"]}</span>{tag}</div>'
            f'<p class="stage-note">{st["note"]}</p>{block}</div></li>'
        )
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return f'<figure class="xg"><p class="xg-title">{title}</p><ol class="stages">{"".join(lis)}</ol>{cap}</figure>'


RUSTC_STAGES = stages(
    "One function through rustc",
    [
        {"name": "Source", "tag": ".rs", "note": "What you write.", "code": "fn add(a: i32, b: i32) -> i32 { a + b }", "lang": "rust"},
        {
            "name": "Lexer",
            "tag": "TokenStream",
            "note": "Flat tokens, with delimiters grouped into trees. A proc macro receives exactly this.",
            "code": "Ident(fn)  Ident(add)\nGroup(Paren) [ a  :  i32  ,  b  :  i32 ]\nPunct(-)  Punct(>)  Ident(i32)\nGroup(Brace) [ a  +  b ]",
        },
        {
            "name": "Parser and macro expansion",
            "tag": "ast::Item",
            "note": "A syntax tree. Macros are expanded here and names are resolved to their definitions.",
            "code": "Fn \"add\"\n├─ params: a: i32, b: i32\n├─ ret:    i32\n└─ body:   Binary(Add, Path(a), Path(b))",
        },
        {
            "name": "HIR and type checking",
            "tag": "hir::Expr",
            "note": "Sugar is gone: <code>for</code>, <code>?</code> and <code>async</code> become simpler forms. Every expression gets a type and trait impls are picked.",
            "code": "a: i32 (local)      b: i32 (local)\na + b : i32   via   <i32 as Add>::add",
        },
        {
            "name": "MIR and borrow checking",
            "tag": "mir::Body",
            "note": "Built from THIR, a typed tree where match exhaustiveness and unsafety are checked. MIR is a control-flow graph of basic blocks. The borrow checker, const evaluation and the debug-build overflow check work on it.",
            "code": (
                "fn add(_1: i32, _2: i32) -> i32 {\n"
                "    let mut _0: i32;\n"
                "    let mut _3: (i32, bool);\n"
                "    bb0: {\n"
                "        _3 = AddWithOverflow(copy _1, copy _2);\n"
                "        assert(!move (_3.1: bool), \"attempt to compute `{} + {}`, which would overflow\", copy _1, copy _2)\n"
                "            -> [success: bb1, unwind continue];\n"
                "    }\n"
                "    bb1: {\n"
                "        _0 = move (_3.0: i32);\n"
                "        return;\n"
                "    }\n"
                "}"
            ),
            "lang": "rust",
        },
        {
            "name": "LLVM IR",
            "tag": "codegen unit",
            "note": "Generic functions were monomorphized just before this step. LLVM optimizes each codegen unit. Release build shown.",
            "code": "define i32 @add(i32 %a, i32 %b) {\nstart:\n  %_0 = add i32 %b, %a\n  ret i32 %_0\n}",
            "lang": "llvm",
        },
        {
            "name": "Machine code, x86-64",
            "tag": ".o",
            "note": "The linker then joins every object file and <code>.rlib</code> into the binary.",
            "code": "add:\n    lea  eax, [rdi + rsi]\n    ret",
            "lang": "nasm",
        },
    ],
    "Output simplified from <code>rustc -Zunpretty</code>, <code>--emit=mir</code>, <code>--emit=llvm-ir</code> and <code>--emit=asm</code>. "
    "The MIR is a debug build, so it carries the overflow check. LLVM IR and assembly are a release build.",
)

PROC_MACRO_STAGES = stages(
    "What a derive macro sees and returns",
    [
        {"name": "You write", "tag": "your crate", "note": "The input item, with the derive attribute on it.", "code": "#[derive(Describe)]\nstruct Point { x: i32 }", "lang": "rust"},
        {
            "name": "Tokens in",
            "tag": "proc_macro::TokenStream",
            "note": "rustc hands over the item's tokens, without the <code>#[derive]</code> line. Delimiters are groups.",
            "code": "Ident(struct)  Ident(Point)\nGroup(Brace) [\n    Ident(x)  Punct(:)  Ident(i32)\n]",
        },
        {
            "name": "syn::parse",
            "tag": "proc-macro crate, runs on the host",
            "host": True,
            "note": "Now it's a syntax tree you can query. There are still no types: <code>i32</code> is only a path.",
            "code": "DeriveInput {\n    ident: Point,\n    generics: (none),\n    data: Data::Struct {\n        fields: Fields::Named [ x: Type::Path(i32) ],\n    },\n}",
        },
        {
            "name": "quote!",
            "tag": "proc-macro crate, runs on the host",
            "host": True,
            "note": "<code>#name</code> interpolates the ident. <code>stringify!</code> is itself a macro and expands in the next round.",
            "code": "impl Point {\n    pub fn describe() -> &'static str { stringify!(Point) }\n}",
            "lang": "rust",
        },
        {
            "name": "Spliced into your crate",
            "tag": "rustc",
            "note": "A derive keeps the original item and adds its output after it. Expansion repeats until no macro calls are left.",
            "code": "struct Point { x: i32 }\n\nimpl Point {\n    pub fn describe() -> &'static str { \"Point\" }\n}",
            "lang": "rust",
        },
        {
            "name": "Lowered like hand-written code",
            "tag": "rustc",
            "note": "Name resolution, HIR and type checking, MIR and borrow checking, codegen. Errors in generated code point at the span the macro attached to it.",
        },
    ],
)

PIN_SVG = """
<figure class="svgfig">
<svg viewBox="0 0 760 250" role="img" aria-label="A self-referential future holds a pointer into its own buffer. After a move the bytes are at a new address but the pointer still targets the old one, which is freed or reused.">
  <defs>
    <marker id="pin-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="head-ok"/></marker>
    <marker id="pin-ah-bad" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="head-bad"/></marker>
  </defs>

  <text class="t-head" x="20" y="24">Pinned at 0x1000</text>
  <rect class="box" x="20" y="36" width="280" height="128" rx="8"/>
  <text class="t-muted" x="64" y="58">async fn state machine</text>
  <rect class="field" x="64" y="66" width="220" height="36" rx="5"/>
  <text class="t" x="76" y="89">buf: [u8; 4]</text>
  <text class="t-muted" x="274" y="89" text-anchor="end">0x1000</text>
  <rect class="field" x="64" y="112" width="220" height="36" rx="5"/>
  <text class="t" x="76" y="135">ptr = 0x1000</text>
  <path class="wire" d="M64 130 C 34 130, 34 84, 60 84" marker-end="url(#pin-ah)"/>
  <text class="t-muted" x="160" y="196" text-anchor="middle">ptr points into buf: valid</text>
  <text class="t-muted" x="160" y="216" text-anchor="middle">Pin keeps the value at this address</text>

  <line class="wire" x1="314" y1="100" x2="432" y2="100" marker-end="url(#pin-ah)"/>
  <text class="t-muted" x="373" y="88" text-anchor="middle">mem::swap</text>
  <text class="t-muted" x="373" y="122" text-anchor="middle">or a move</text>

  <text class="t-head" x="450" y="24">After a move to 0x2000</text>
  <rect class="box" x="450" y="36" width="280" height="128" rx="8"/>
  <text class="t-muted" x="494" y="58">same bytes, new address</text>
  <rect class="field" x="494" y="66" width="220" height="36" rx="5"/>
  <text class="t" x="506" y="89">buf: [u8; 4]</text>
  <text class="t-muted" x="704" y="89" text-anchor="end">0x2000</text>
  <rect class="field" x="494" y="112" width="220" height="36" rx="5"/>
  <text class="t" x="506" y="135">ptr = <tspan class="t-bad">0x1000</tspan></text>
  <path class="wire-bad" d="M604 148 L 604 188" marker-end="url(#pin-ah-bad)"/>
  <rect class="ghost" x="494" y="192" width="220" height="38" rx="5"/>
  <text class="t-bad" x="604" y="216" text-anchor="middle">0x1000: freed or reused</text>
</svg>
<figcaption>A move copies the bytes but not their meaning. The pointer inside still holds the old address, so the next poll reads freed memory. <code>Pin</code> rules out that move in safe code.</figcaption>
</figure>
"""

EXPAND_CONTRACT = """
<figure class="xg">
<p class="xg-title">Renaming <code>name</code> to <code>full_name</code> without downtime</p>
<div class="table-wrap"><table class="tl">
<thead><tr><th></th><th>1 · Expand</th><th>2 · Dual write</th><th>3 · Backfill</th><th>4 · Switch reads</th><th>5 · Contract</th></tr></thead>
<tbody>
<tr><td>Migration</td><td><code>ADD COLUMN full_name</code>, nullable</td><td>none</td><td><code>UPDATE ... SET full_name = name</code> in batches</td><td>none</td><td><code>DROP COLUMN name</code> after v4 is out</td></tr>
<tr><td>Code deployed</td><td>v1 uses <code>name</code></td><td>v2 writes both, reads <code>name</code></td><td>v2</td><td>v3 writes both, reads <code>full_name</code></td><td>v4 uses only <code>full_name</code></td></tr>
<tr><td>Mid-rollout</td><td>v1 ignores the new column</td><td>v1 and v2 both work</td><td>short batches, no long locks</td><td>v2 and v3 both work</td><td>v3 and v4 both work</td></tr>
<tr><td>Roll back code</td><td class="cell-ok">safe</td><td class="cell-ok">safe</td><td class="cell-ok">safe</td><td class="cell-ok">safe, v2 still sees every write</td><td class="cell-bad">safe until the drop, then forward only</td></tr>
</tbody></table></div>
<figcaption>Each column is one deploy. At every step the two code versions that can run side by side both work with the schema.</figcaption>
</figure>
"""

def _chain(items):
    out = []
    for i, (name, note, cls) in enumerate(items):
        if i:
            out.append('<span class="cmp-arrow" aria-hidden="true">&darr;</span>')
        note_html = f'<span class="cmp-note">{note}</span>' if note else ""
        out.append(f'<span class="cmp-box {cls}"><span class="cmp-name">{name}</span>{note_html}</span>')
    return f'<div class="cmp-chain">{"".join(out)}</div>'


DISPATCH = (
    '<figure class="xg"><p class="xg-title">What the compiler emits for each call</p><div class="cmp">'
    '<div class="cmp-col"><p class="cmp-head">Static: <code>alert::&lt;N&gt;</code></p>'
    '<p class="cmp-sub">One copy per type you call it with</p><div class="cmp-pair">'
    + _chain([("<code>alert::&lt;Email&gt;</code>", "own machine code", ""), ("<code>Email::send</code>", "direct call, can be inlined", "ok")])
    + _chain([("<code>alert::&lt;Slack&gt;</code>", "own machine code", ""), ("<code>Slack::send</code>", "direct call, can be inlined", "ok")])
    + "</div></div>"
    '<div class="cmp-col"><p class="cmp-head">Dynamic: <code>alert_dyn</code></p>'
    '<p class="cmp-sub">One copy for every type</p>'
    + _chain([
        ("<code>alert_dyn</code>", "one machine-code copy", ""),
        ("<code>&amp;dyn Notifier</code>", "fat pointer: data ptr + vtable ptr", ""),
        ("vtable for the real type", "drop, size, align, <code>send</code>", ""),
        ("<code>Email::send</code> or <code>Slack::send</code>", "indirect call, picked at runtime", "cond"),
    ])
    + "</div></div></figure>"
)


EXTRAS = {
    ("rust", 8): {"replace_mermaid": {0: DISPATCH}},
    ("rust", 21): {"replace_mermaid": {0: PIN_SVG}},
    ("rust", 31): {"replace_mermaid": {1: RUSTC_STAGES}},
    ("rust", 33): {"after_mermaid": {0: PROC_MACRO_STAGES}},
    ("arch", 15): {"after_mermaid": {0: EXPAND_CONTRACT}},
}

# (doc, question, table index) -> pill mode
PILL_TABLES = {
    ("rust", 17, 0): "yesno",
    ("arch", 20, 0): "anomaly",
}

TOC_LABELS = {
    "rust": {
        1: "Why Rust?", 2: "Ownership and borrowing", 3: "Move, Copy, Clone", 4: "String vs &str",
        5: "Error handling", 6: "Vec vs LinkedList", 7: "Unit vs integration tests", 8: "Generics vs dyn Trait",
        9: "Associated types vs generics", 10: "Fn, FnMut, FnOnce", 11: "Lifetimes and 'static", 12: "Drop and RAII",
        13: "Box, Rc, Arc, Cell, RefCell, Mutex", 14: "Iterators", 15: "Orphan rule", 16: "GATs and HRTBs", 17: "Send and Sync",
        18: "Arc<T> vs Arc<Mutex<T>>", 19: "Sharing state", 20: "Futures and async/await", 21: "Pin",
        22: "Unpin", 23: "Tokio vs std async", 24: "Tokio runtime", 25: "Send + 'static to spawn", 26: "Cancellation safety",
        27: "Safety and unsafe", 28: "Soundness", 29: "Undefined behaviour", 30: "Variance and PhantomData",
        31: "What cargo build does", 32: "build.rs", 33: "Proc macros", 34: "Serde derives",
    },
    "arch": {
        1: "TDD", 2: "CI/CD on GitHub", 3: "Databases and migrations", 4: "REST, gRPC, protobuf",
        5: "TLS and certificates", 6: "Idempotency", 7: "Caching", 8: "Microservices", 9: "Domain-Driven Design",
        10: "Hexagonal architecture", 11: "Message brokers", 12: "CQRS", 13: "Observability",
        14: "Testing in production", 15: "Zero-downtime migrations", 16: "Transactional outbox",
        17: "2PC vs sagas", 18: "CAP and PACELC", 19: "Resilient calls", 20: "Isolation levels",
    },
}

PAGES = {
    "rust": {
        "title": "Rust Interview Questions",
        "eyebrow": "Interview guide · Rust",
        "h1": "Rust interview questions",
        "lede": "From ownership to proc macros. Each question opens with the short answer we want to hear from a candidate, in their own words. "
        "Below it the interviewer gets the details: code, diagrams, follow-ups and links to the docs.",
        "md_name": "interview_questions_rust.md",
        "source_url": "https://github.com/dommyrock/interview-resources/blob/main/interview_questions_rust.md",
        "sibling_label": "Architecture interview questions",
        "levels": [
            ("basic", "any Rust developer"),
            ("intermediate", "has shipped Rust in production"),
            ("advanced", "writes libraries, unsafe code or async internals"),
        ],
        "accent": {
            "ACCENT": "#b4441c", "ACCENT_SOFT": "#fbede7", "ACCENT_INK": "#8f3414",
            "ACCENT_D": "#f0875f", "ACCENT_SOFT_D": "#2f1d17", "ACCENT_INK_D": "#f6b298",
        },
    },
    "arch": {
        "title": "Architecture Interview Questions",
        "eyebrow": "Interview guide · Architecture",
        "h1": "Architecture interview questions",
        "lede": "From TDD to transaction isolation. Each question opens with the short answer we want to hear from a candidate, in their own words. "
        "Below it the interviewer gets the details: diagrams, trade-off tables, follow-ups and links.",
        "md_name": "interview_questions_architecture.md",
        "source_url": "https://github.com/dommyrock/interview-resources/blob/main/interview_questions_architecture.md",
        "sibling_label": "Rust interview questions",
        "levels": [
            ("basic", "any backend engineer"),
            ("intermediate", "has designed and run services in production"),
            ("advanced", "has designed distributed systems and owned their failure modes"),
        ],
        "accent": {
            "ACCENT": "#1f5fbf", "ACCENT_SOFT": "#e9f0fb", "ACCENT_INK": "#184b97",
            "ACCENT_D": "#84aaf5", "ACCENT_SOFT_D": "#172338", "ACCENT_INK_D": "#b7cdf9",
        },
    },
}
