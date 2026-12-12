#!/usr/bin/env python3
"""Build the interview-question artifact pages from the markdown sources.

usage: build.py rust|arch MARKDOWN OUT_HTML [--sibling URL]
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from extras import EXTRAS, PILL_TABLES, TOC_LABELS, PAGES

HERE = Path(__file__).parent


def md_to_html(text: str) -> str:
    md = markdown.Markdown(
        extensions=["fenced_code", "tables", "codehilite"],
        extension_configs={"codehilite": {"css_class": "hl", "guess_lang": False}},
    )
    return md.convert(text)


def inline(text: str) -> str:
    out = md_to_html(text).strip()
    return re.sub(r"^<p>(.*)</p>$", r"\1", out, flags=re.S)


def code_block(src: str, lang: str) -> str:
    lexer = get_lexer_by_name(lang)
    body = highlight(src.strip("\n"), lexer, HtmlFormatter(nowrap=True))
    return f'<div class="hl"><pre><code>{body}</code></pre></div>'


def mermaid_figure(src: str) -> str:
    return f'<figure class="diagram"><pre class="mermaid">{html.escape(src.strip(), quote=False)}</pre></figure>'


def pillify(table_html: str, mode: str) -> str:
    """Turn yes/no/conditional cells into colored pills."""

    def cell(m):
        attrs, content = m.group(1), m.group(2).strip()
        plain = re.sub(r"<[^>]+>", "", content).strip()
        kind = None
        if mode == "yesno":
            if plain == "yes":
                kind = "ok"
            elif plain == "no":
                kind = "bad"
            elif plain.startswith("if "):
                kind = "cond"
        elif mode == "anomaly":
            if plain.startswith("no"):
                kind = "ok"
            elif plain == "possible":
                kind = "bad"
        if kind is None:
            return m.group(0)
        return f'<td{attrs}><span class="pill pill-{kind}">{content}</span></td>'

    return re.sub(r"<td([^>]*)>(.*?)</td>", cell, table_html, flags=re.S)


def render_body(body: str, doc: str, num: int) -> str:
    extra = EXTRAS.get((doc, num), {})
    figures = []

    def stash(m):
        figures.append(m.group(1))
        return f"\n\nMERMAIDSLOT{len(figures) - 1}\n\n"

    body = re.sub(r"```mermaid\n(.*?)```", stash, body, flags=re.S)
    out = md_to_html(body)

    for i, src in enumerate(figures):
        if i in extra.get("replace_mermaid", {}):
            fig = extra["replace_mermaid"][i]
        else:
            fig = mermaid_figure(src)
            fig = extra.get("before_mermaid", {}).get(i, "") + fig + extra.get("after_mermaid", {}).get(i, "")
        out = out.replace(f"<p>MERMAIDSLOT{i}</p>", fig)

    tables = re.findall(r"<table>.*?</table>", out, flags=re.S)
    for t_idx, table in enumerate(tables):
        mode = PILL_TABLES.get((doc, num, t_idx))
        new = pillify(table, mode) if mode else table
        out = out.replace(table, f'<div class="table-wrap">{new}</div>', 1)

    if "append" in extra:
        out += extra["append"]
    return out


def parse(md_text: str):
    sections, changes = [], None
    parts = re.split(r"^## (.+)$", md_text, flags=re.M)
    for i in range(1, len(parts), 2):
        heading, body = parts[i].strip(), parts[i + 1]
        if not re.match(r"\d+\s*·", heading):
            changes = (heading, body)
            continue
        m = re.match(r"(\d+)\s*·\s*(.+)", heading)
        sec = {"num": m.group(1), "name": m.group(2), "questions": []}
        qs = re.split(r"^### (\d+)\. (.+)$", body, flags=re.M)
        for j in range(1, len(qs), 3):
            num, title, qbody = int(qs[j]), qs[j + 1].strip(), qs[j + 2]
            level = re.search(r"^`(basic|intermediate|advanced)`\s*$", qbody, flags=re.M).group(1)
            qbody = re.sub(r"^`(basic|intermediate|advanced)`\s*$", "", qbody, count=1, flags=re.M)
            sm = re.search(r"^> \*\*Short answer:\*\* (.+?)\n(?!>)", qbody, flags=re.M | re.S)
            short = re.sub(r"\n> ?", " ", sm.group(1)).strip()
            qbody = qbody[: sm.start()] + qbody[sm.end():]
            dm = re.search(r"^\*\*Docs:\*\* (.+)$", qbody, flags=re.M)
            docs = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", dm.group(1)) if dm else []
            if dm:
                qbody = qbody[: dm.start()] + qbody[dm.end():]
            sec["questions"].append(
                {"num": num, "title": title, "level": level, "short": short, "body": qbody.strip(), "docs": docs}
            )
        sections.append(sec)
    return sections, changes


def build(doc: str, src: Path, out: Path, sibling: str | None):
    page = PAGES[doc]
    sections, changes = parse(src.read_text())
    labels = TOC_LABELS[doc]
    total = sum(len(s["questions"]) for s in sections)
    by_level = {lv: sum(q["level"] == lv for s in sections for q in s["questions"]) for lv in ("basic", "intermediate", "advanced")}

    toc, secs = [], []
    for s in sections:
        items, arts = [], []
        for q in s["questions"]:
            qid = f"q{q['num']}"
            items.append(
                f'<li><a href="#{qid}" data-q="{qid}"><span class="n">{q["num"]}</span>'
                f'<span>{html.escape(labels[q["num"]])}</span><span class="dot dot-{q["level"]}" aria-hidden="true"></span></a></li>'
            )
            docs = "".join(
                f'<li><a href="{html.escape(u)}" target="_blank" rel="noopener">{inline(t)}</a></li>' for t, u in q["docs"]
            )
            docs_html = f'<ul class="docs"><li class="docs-label">Docs</li>{docs}</ul>' if docs else ""
            arts.append(
                f'<article class="q" id="{qid}" data-level="{q["level"]}">'
                f'<header class="q-head"><span class="q-num"><a href="#{qid}" aria-label="Link to question {q["num"]}">{q["num"]:02d}</a></span>'
                f'<h3>{inline(q["title"])}</h3><span class="lv lv-{q["level"]}">{q["level"]}</span></header>'
                f'<button type="button" class="reveal">Show the answer</button>'
                f'<div class="short"><p class="short-label">Short answer</p><p>{inline(q["short"])}</p></div>'
                f'<div class="details">{render_body(q["body"], doc, q["num"])}{docs_html}</div>'
                f"</article>"
            )
        toc.append(f'<li class="toc-sec"><span>{s["num"]} · {html.escape(s["name"])}</span><ol>{"".join(items)}</ol></li>')
        secs.append(
            f'<section class="sec" data-kind="questions" aria-labelledby="sec{s["num"]}">'
            f'<div class="sec-head"><span class="sn">{s["num"].zfill(2)}</span><h2 id="sec{s["num"]}">{html.escape(s["name"])}</h2></div>'
            f'{"".join(arts)}</section>'
        )

    changes_html = ""
    if changes:
        body = md_to_html(changes[1])
        body = re.sub(r"(<table>.*?</table>)", r'<div class="table-wrap">\1</div>', body, flags=re.S)
        changes_html = (
            f'<section class="sec changes" id="misconceptions"><div class="sec-head"><span class="sn">+</span>'
            f'<h2>{html.escape(changes[0])}</h2></div><div class="details">{body}</div></section>'
        )

    meta = [f"<span>{total} questions · {len(sections)} sections</span>"]
    meta.append(f'<span>Source: <a href="{page["source_url"]}" target="_blank" rel="noopener"><code>{page["md_name"]}</code></a></span>')
    if sibling:
        meta.append(f'<a href="{sibling}" target="_blank" rel="noopener">{page["sibling_label"]}</a>')
    legend = "".join(
        f'<li><span class="lv lv-{lv}">{lv}</span><span>{by_level[lv]} · {desc}</span></li>' for lv, desc in page["levels"]
    )
    foot = (
        f'Common wrong answers are collected under <a href="#misconceptions">Common misconceptions</a>. '
        f'The markdown source is <a href="{page["source_url"]}" target="_blank" rel="noopener"><code>{page["md_name"]}</code></a>.'
    )

    tpl = (HERE / "template.html").read_text()
    repl = {
        "TITLE": page["title"],
        "EYEBROW": page["eyebrow"],
        "H1": page["h1"],
        "LEDE": page["lede"],
        "META": "".join(meta),
        "LEGEND": legend,
        "TOC": f'<ol>{"".join(toc)}</ol>',
        "SECTIONS": "".join(secs),
        "CHANGES": changes_html,
        "FOOT": foot,
        **page["accent"],
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    assert "{{" not in tpl, re.findall(r"\{\{\w+\}\}", tpl)
    out.write_text(tpl)
    print(f"wrote {out} ({len(tpl) // 1024} KiB, {total} questions)")


if __name__ == "__main__":
    args = sys.argv[1:]
    sib = None
    if "--sibling" in args:
        k = args.index("--sibling")
        sib = args[k + 1]
        del args[k : k + 2]
    doc, src, out = args
    build(doc, Path(src), Path(out), sib)
