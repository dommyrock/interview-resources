#!/usr/bin/env python3
"""Build a standalone guide page (build-times, memory) from its markdown source.

usage: build_guide.py GUIDE MARKDOWN OUT_HTML      GUIDE is a key of GUIDES below
       build_guide.py MARKDOWN OUT_HTML            same as GUIDE=build-times

Markdown format:
  ## 1 · Section name          a section; text before its first ### is the section intro
  ### 3. Card title            a card
  `measure` `stable`           first line of a card: its kind and its tag, from the guide's `kinds` and `avail`
  > **Use it when:** ...       the summary shown in the highlighted box; the label is the guide's `summary`
  **Docs:** [a](u) · [b](u)    links shown as chips at the end of the card
  FIGURE:name                  on its own line: replaced with a figure from the guide's figures module

Unlike the interview pages (artifact bodies), this writes a complete standalone HTML document.
It reuses the CSS of build/template.html and adds the guide-specific styles below.
"""
import html
import importlib
import re
import sys
from datetime import date
from pathlib import Path

from build import inline, md_to_html
HERE = Path(__file__).parent

# One entry per guide. `avail` maps a tag to (label, tooltip, color variable of the template).
GUIDES = {
    "build-times": {
        "figures": "guide_figures",
        "title": "Rust build times: measure, then speed up",
        "eyebrow": "Guide · Rust build performance",
        "lede": """The tools and settings that show where a Rust build spends its time, and the fixes that match each cause.
    Every entry says when to use it, whether it works on stable, and when to skip it. Measure first: most fixes help only one kind of slow build.""",
        "status": "Status checked against Rust 1.100 / Cargo 1.100 (December 2026)",
        "src": "build-times/rust_build_times.md",
        "noun": "tools and techniques",
        "kinds": {"measure": "Measure", "speed-up": "Speed up"},
        "kind_aria": "Filter by purpose",
        "avail": {
            "stable": ("Stable", "Ships with the stable toolchain", "ok"),
            "nightly": ("Nightly", "Needs a nightly toolchain or -Z flag", "adv"),
            "crate": ("Crate", "Third-party tool you install", "inter"),
        },
        "avail_aria": "Filter by availability",
        "summary": "Use it when",
        "search": "Search tools, flags, config  ( / )",
        "search_aria": "Search tools and techniques",
        "foot": "Nightly-only flags change often: check the linked docs before relying on one in CI.",
        "accent": {
            "ACCENT": "#a1561b", "ACCENT_SOFT": "#f8eee3", "ACCENT_INK": "#7d4010",
            "ACCENT_D": "#e8a066", "ACCENT_SOFT_D": "#2d2117", "ACCENT_INK_D": "#f3c49c",
        },
    },
    "memory": {
        "figures": "memory_figures",
        "title": "Memory in Rust and Linux: one Vec&lt;i32&gt;, end to end",
        "eyebrow": "Guide · Memory layout and allocation",
        "lede": """What happens between <code>v.push(x)</code> and a page of RAM: the <code>Vec</code>'s three words, Rust's allocator, glibc's malloc, the kernel's virtual memory and page faults.
    Then the tools that show each layer on Linux, the ones that catch leaks and use-after-free, how to use them on a service inside a container, and what changes when the service runs on jemalloc.""",
        "status": "Measured on Rust 1.100, glibc 2.40, Linux 6.17, x86-64 (December 2026)",
        "src": "memory/rust_memory.md",
        "noun": "topics",
        "kinds": {"concept": "How it works", "debug": "Look at it"},
        "kind_aria": "Filter by purpose",
        "avail": {
            "rust": ("Rust", "Rust language, std or rustc", "ok"),
            "linux": ("Linux", "The kernel or glibc", "adv"),
            "tool": ("Tool", "A program or crate you install", "inter"),
        },
        "avail_aria": "Filter by layer",
        "summary": "In short",
        "search": "Search: mmap, page fault, valgrind  ( / )",
        "search_aria": "Search topics",
        "foot": "Exact numbers (thresholds, growth steps, fault counts) depend on the allocator, the glibc version and the heap's state: rerun the commands on your machine.",
        "accent": {
            "ACCENT": "#2f6f8f", "ACCENT_SOFT": "#e3f0f6", "ACCENT_INK": "#1d5470",
            "ACCENT_D": "#7cc0e0", "ACCENT_SOFT_D": "#16252d", "ACCENT_INK_D": "#a9d8ee",
        },
    },
}

GUIDE_CSS = """
/* Guide additions */
.tags { display: inline-flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.tag { display: inline-block; font-family: var(--f-mono); font-size: 11px; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px; white-space: nowrap; line-height: 1.6; }
{TAG_CSS}
.tag-kind { color: var(--muted); background: var(--sunken); }
.toc a { grid-template-columns: 22px 1fr 8px; }
{DOT_CSS}
.sec-intro { margin: 18px 0 4px; }
.sec-intro > * { max-width: 72ch; }
.sec-intro > .hl, .sec-intro > figure, .sec-intro > .table-wrap, .sec-intro > .xg { max-width: none; }
.sec-intro p { margin: 0 0 12px; }
.sec-intro ul, .sec-intro ol { margin: 0 0 14px; padding-left: 22px; }
.sec-intro li { margin: 0 0 6px; }
.view-short .q .details { display: none; }
.view-short .sec-intro { display: none; }
@media (max-width: 560px) { .q-head { grid-template-columns: auto 1fr; } .q-head .tags { grid-column: 2; justify-content: flex-start; } }
.callout { border-left: 3px solid var(--accent); background: var(--surface); padding: 10px 14px; border-radius: 0 8px 8px 0; margin: 0 0 14px; }
.callout p:last-child { margin-bottom: 0; }

/* Annotated timings chart */
.tchart svg { min-width: 640px; max-width: 860px; }
.tchart .lane { fill: var(--sunken); }
.tchart .fe { fill: color-mix(in srgb, var(--c-fn) 50%, var(--surface)); }
.tchart .cg { fill: color-mix(in srgb, var(--adv) 45%, var(--surface)); }
.tchart .bs { fill: color-mix(in srgb, var(--inter) 45%, var(--surface)); }
.tchart .lk { fill: color-mix(in srgb, var(--bad) 45%, var(--surface)); }
.tchart .crit { fill: none; stroke: var(--bad); stroke-width: 2; }
.tchart .conc { fill: color-mix(in srgb, var(--ok) 22%, transparent); stroke: var(--ok); stroke-width: 1.5; }
.tchart .ann { fill: var(--bad); font-size: 12px; font-weight: 600; }
.tchart .ann-line { stroke: var(--bad); stroke-width: 1.2; fill: none; }
.tchart .axis { stroke: var(--line); stroke-width: 1; }
.tchart .lbl { fill: currentColor; font-size: 11.5px; }
.tchart .lbl-muted { fill: var(--muted); font-size: 11px; }
.legend-row { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 13.5px; color: var(--muted); margin: 10px 0 0; padding: 0; list-style: none; }
.legend-row li { display: flex; gap: 6px; align-items: center; }
.sw { width: 14px; height: 10px; border-radius: 2px; display: inline-block; }

/* Decision grid */
.decide { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); margin: 8px 0 20px; }
.decide .cell { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
.decide .sym { font-family: var(--f-display); font-weight: 700; font-size: 15.5px; margin: 0 0 6px; line-height: 1.3; }
.decide .look { font-size: 14px; color: var(--muted); margin: 0 0 8px; }
.decide .fix { font-size: 14.5px; margin: 0; }
.decide .fix a { font-weight: 600; }
"""

GUIDE_JS = """
<script>
(() => {
  const body = document.body;
  const articles = [...document.querySelectorAll('article.q')];
  const sections = [...document.querySelectorAll('section.sec')];
  const tocLinks = new Map([...document.querySelectorAll('.toc a[data-q]')].map(a => [a.dataset.q, a]));
  const search = document.getElementById('q-search');
  const count = document.getElementById('match-count');
  const empty = document.getElementById('no-match');
  const text = new Map(articles.map(a => [a, a.textContent.toLowerCase()]));
  let kind = 'all', avail = 'all';
  const filtering = () => kind !== 'all' || avail !== 'all' || search.value.trim() !== '';

  function apply() {
    const q = search.value.trim().toLowerCase();
    let shown = 0;
    for (const a of articles) {
      const ok = (kind === 'all' || a.dataset.kind === kind) && (avail === 'all' || a.dataset.avail === avail) && (!q || text.get(a).includes(q));
      a.hidden = !ok;
      const link = tocLinks.get(a.id);
      if (link) link.parentElement.hidden = !ok;
      if (ok) shown++;
    }
    const f = filtering();
    for (const s of sections) {
      const hasCards = s.querySelector('article.q');
      s.hidden = f && (!hasCards || !s.querySelector('article.q:not([hidden])'));
    }
    document.querySelectorAll('.toc-sec').forEach(li => {
      li.hidden = f && !li.querySelector('li:not([hidden]) a[data-q]');
    });
    empty.hidden = shown !== 0;
    count.textContent = shown === articles.length ? `${shown} {NOUN}` : `${shown} of ${articles.length}`;
  }

  function seg(id, set) {
    const g = document.getElementById(id);
    g.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      g.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      set(b.dataset.v); apply();
    });
  }
  seg('kind-seg', v => { kind = v; });
  seg('avail-seg', v => { avail = v; });
  const viewSeg = document.getElementById('view-seg');
  viewSeg.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    viewSeg.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    body.classList.toggle('view-short', b.dataset.v === 'short');
  });

  search.addEventListener('input', apply);
  document.addEventListener('keydown', e => {
    if (e.key === '/' && document.activeElement !== search && !e.target.closest('input, textarea')) {
      e.preventDefault(); search.focus();
    } else if (e.key === 'Escape' && document.activeElement === search) {
      search.value = ''; apply(); search.blur();
    }
  });

  const toc = document.getElementById('toc');
  const wide = window.matchMedia('(min-width: 980px)');
  const syncToc = () => { if (wide.matches) toc.open = true; };
  syncToc();
  wide.addEventListener('change', syncToc);
  toc.addEventListener('click', e => { if (e.target.closest('a') && !wide.matches) toc.open = false; });

  if ('IntersectionObserver' in window) {
    let current = null;
    const io = new IntersectionObserver(entries => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        const link = tocLinks.get(en.target.id);
        if (!link || link === current) continue;
        current?.classList.remove('current');
        link.classList.add('current');
        current = link;
      }
    }, { rootMargin: '-20% 0px -70% 0px' });
    articles.forEach(a => io.observe(a));
  }

  document.querySelectorAll('.details > .hl, .sec-intro > .hl').forEach(block => {
    const pre = block.querySelector('pre'); if (!pre) return;
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'copy'; btn.textContent = 'Copy';
    btn.addEventListener('click', () => {
      const done = () => { btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = 'Copy'; }, 1400); };
      const fallback = () => {
        const range = document.createRange(); range.selectNodeContents(pre);
        const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
        btn.textContent = 'Selected'; setTimeout(() => { btn.textContent = 'Copy'; }, 1400);
      };
      try { navigator.clipboard.writeText(pre.innerText).then(done, fallback); } catch { fallback(); }
    });
    block.appendChild(btn);
  });

  apply();
})();
</script>
"""


def render(text: str, figures: dict) -> str:
    out = md_to_html(text)
    out = re.sub(r"(<table>.*?</table>)", r'<div class="table-wrap">\1</div>', out, flags=re.S)
    for name, fig in figures.items():
        out = out.replace(f"<p>FIGURE:{name}</p>", fig)
    missing = re.findall(r"<p>FIGURE:(\w+)</p>", out)
    assert not missing, f"unknown figures: {missing}"
    return out


def parse(md_text: str, g: dict):
    tag_re = r"^`(" + "|".join(map(re.escape, g["kinds"])) + r")` `(" + "|".join(map(re.escape, g["avail"])) + r")`\s*$"
    sum_re = r"^> \*\*" + re.escape(g["summary"]) + r":\*\* (.+?)\n(?!>)"
    sections = []
    parts = re.split(r"^## (.+)$", md_text, flags=re.M)
    for i in range(1, len(parts), 2):
        heading, body = parts[i].strip(), parts[i + 1]
        m = re.match(r"(\d+)\s*·\s*(.+)", heading)
        num, name = (m.group(1), m.group(2)) if m else ("+", heading)
        chunks = re.split(r"^### (\d+)\. (.+)$", body, flags=re.M)
        sec = {"num": num, "name": name, "intro": chunks[0].strip(), "cards": []}
        for j in range(1, len(chunks), 3):
            cnum, title, cbody = int(chunks[j]), chunks[j + 1].strip(), chunks[j + 2]
            tm = re.search(tag_re, cbody, flags=re.M)
            assert tm, f"card {cnum} has no tag line"
            cbody = cbody[: tm.start()] + cbody[tm.end():]
            sm = re.search(sum_re, cbody, flags=re.M | re.S)
            assert sm, f"card {cnum} has no '{g['summary']}' line"
            short = re.sub(r"\n> ?", " ", sm.group(1)).strip()
            cbody = cbody[: sm.start()] + cbody[sm.end():]
            dm = re.search(r"^\*\*Docs:\*\* (.+)$", cbody, flags=re.M)
            docs = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", dm.group(1)) if dm else []
            if dm:
                cbody = cbody[: dm.start()] + cbody[dm.end():]
            sec["cards"].append(
                {"num": cnum, "title": title, "kind": tm.group(1), "avail": tm.group(2), "short": short, "body": cbody.strip(), "docs": docs}
            )
        sections.append(sec)
    return sections


def base_css(g: dict) -> str:
    tpl = (HERE / "template.html").read_text()
    head = tpl[: tpl.index("</style>")]
    head = head.replace("{{TITLE}}", g["title"])
    for k, v in g["accent"].items():
        head = head.replace("{{" + k + "}}", v)
    assert "{{" not in head
    tags = "\n".join(f".tag-{a} {{ color: var(--{c}); background: var(--{c}-soft); }}" for a, (_, _, c) in g["avail"].items())
    dots = " ".join(f".dot-{a} {{ background: var(--{c}); }}" for a, (_, _, c) in g["avail"].items())
    return head + GUIDE_CSS.replace("{TAG_CSS}", tags).replace("{DOT_CSS}", dots) + "</style>"


def toc_label(title: str) -> str:
    plain = re.sub(r"<[^>]+>", "", inline(title))
    return html.unescape(plain)


def build(key: str, src: Path, out: Path):
    g = GUIDES[key]
    figures = importlib.import_module(g["figures"]).FIGURES
    KINDS = g["kinds"]
    AVAIL = {a: v[0] for a, v in g["avail"].items()}
    AVAIL_TITLE = {a: v[1] for a, v in g["avail"].items()}
    sections = parse(src.read_text(), g)
    cards = [c for s in sections for c in s["cards"]]
    by_avail = {a: sum(c["avail"] == a for c in cards) for a in AVAIL}

    toc, secs = [], []
    for s in sections:
        sid = f"sec{s['num']}" if s["num"] != "+" else re.sub(r"\W+", "-", s["name"].lower()).strip("-")
        items, arts = [], []
        for c in s["cards"]:
            cid = f"t{c['num']}"
            items.append(
                f'<li><a href="#{cid}" data-q="{cid}"><span class="n">{c["num"]}</span>'
                f'<span>{html.escape(toc_label(c["title"]))}</span><span class="dot dot-{c["avail"]}" aria-hidden="true"></span></a></li>'
            )
            docs = "".join(
                f'<li><a href="{html.escape(u)}" target="_blank" rel="noopener">{inline(t)}</a></li>' for t, u in c["docs"]
            )
            docs_html = f'<ul class="docs"><li class="docs-label">Docs</li>{docs}</ul>' if docs else ""
            arts.append(
                f'<article class="q" id="{cid}" data-kind="{c["kind"]}" data-avail="{c["avail"]}">'
                f'<header class="q-head"><span class="q-num"><a href="#{cid}" aria-label="Link to item {c["num"]}">{c["num"]:02d}</a></span>'
                f'<h3>{inline(c["title"])}</h3><span class="tags"><span class="tag tag-kind">{KINDS[c["kind"]]}</span>'
                f'<span class="tag tag-{c["avail"]}" title="{AVAIL_TITLE[c["avail"]]}">{AVAIL[c["avail"]]}</span></span></header>'
                f'<div class="short"><p class="short-label">{g["summary"]}</p><p>{inline(c["short"])}</p></div>'
                f'<div class="details">{render(c["body"], figures)}{docs_html}</div>'
                f"</article>"
            )
        sub = f'<ol>{"".join(items)}</ol>' if items else ""
        head = f'{s["num"]} · ' if s["num"] != "+" else ""
        toc.append(f'<li class="toc-sec"><a href="#{sid}" class="toc-head"><span>{head}{html.escape(s["name"])}</span></a>{sub}</li>')
        intro = f'<div class="sec-intro">{render(s["intro"], figures)}</div>' if s["intro"] else ""
        sn = s["num"].zfill(2) if s["num"] != "+" else "+"
        secs.append(
            f'<section class="sec" id="{sid}"><div class="sec-head"><span class="sn">{sn}</span>'
            f'<h2>{html.escape(s["name"])}</h2></div>{intro}{"".join(arts)}</section>'
        )

    legend = "".join(
        f'<li><span class="tag tag-{a}">{AVAIL[a]}</span><span>{by_avail[a]} · {AVAIL_TITLE[a].lower()}</span></li>' for a in AVAIL
    )
    src_url = f"https://github.com/dommyrock/interview-resources/blob/main/{g['src']}"
    kind_btns = "\n".join(f'      <button type="button" data-v="{k}" aria-pressed="false">{v}</button>' for k, v in KINDS.items())
    avail_btns = "\n".join(f'      <button type="button" data-v="{a}" aria-pressed="false">{v}</button>' for a, v in AVAIL.items())
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{base_css(g)}
<style>
.toc .toc-head {{ display: block; padding: 0; background: none; }}
.toc .toc-head:hover {{ background: none; color: var(--accent-ink); }}
.toc .toc-head span {{ display: block; font-family: var(--f-mono); font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); margin: 0 0 4px; }}
</style>
</head>
<body>
<div class="masthead gutter">
  <div class="wrap">
    <p class="eyebrow">{g["eyebrow"]}</p>
    <h1>{g["title"]}</h1>
    <p class="lede">{g["lede"]}</p>
    <div class="meta"><span>{len(cards)} {g["noun"]} · {len(sections)} sections</span>
    <span>{g["status"]}</span>
    <span>Source: <a href="{src_url}" target="_blank" rel="noopener"><code>{Path(g["src"]).name}</code></a></span></div>
    <ul class="legend">{legend}</ul>
  </div>
</div>

<div class="toolbar gutter" role="search">
  <div class="wrap">
    <label class="search" for="q-search">
      <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5.2" fill="none" stroke="currentColor" stroke-width="1.6"/><line x1="11" y1="11" x2="15" y2="15" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
      <input id="q-search" type="search" placeholder="{g["search"]}" autocomplete="off" aria-label="{g["search_aria"]}">
    </label>
    <div class="seg" role="group" aria-label="{g["kind_aria"]}" id="kind-seg">
      <button type="button" data-v="all" aria-pressed="true">All</button>
{kind_btns}
    </div>
    <div class="seg" role="group" aria-label="{g["avail_aria"]}" id="avail-seg">
      <button type="button" data-v="all" aria-pressed="true">Any</button>
{avail_btns}
    </div>
    <div class="seg" role="group" aria-label="What to show" id="view-seg">
      <button type="button" data-v="full" aria-pressed="true">Full</button>
      <button type="button" data-v="short" aria-pressed="false" title="Only the '{g["summary"].lower()}' summaries">Summaries</button>
    </div>
    <span class="count" id="match-count" aria-live="polite"></span>
  </div>
</div>

<div class="gutter">
  <div class="wrap layout">
    <details class="toc" id="toc">
      <summary>Contents</summary>
      <nav aria-label="Sections">{f'<ol>{"".join(toc)}</ol>'}</nav>
    </details>
    <main id="main">
      {"".join(secs)}
      <p class="empty" id="no-match" hidden>Nothing matches. Clear the search or change the filters.</p>
      <div class="foot">Built {date.today().isoformat()} from <a href="{src_url}" target="_blank" rel="noopener"><code>{g["src"]}</code></a>.
      {g["foot"]}</div>
    </main>
  </div>
</div>
{GUIDE_JS.replace("{NOUN}", g["noun"])}
</body>
</html>
"""
    out.write_text(page)
    print(f"wrote {out} ({len(page) // 1024} KiB, {len(cards)} cards)")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2:
        args = ["build-times", *args]
    key, src, out = args
    build(key, Path(src), Path(out))
