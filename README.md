# Interview resources

Interview questions with short, practical answers, ordered from basic to advanced.

| File | What's in it |
|---|---|
| [`interview_questions_rust.md`](interview_questions_rust.md) | 32 Rust questions: ownership, traits, concurrency, async, unsafe, the build pipeline and macros |
| [`interview_questions_architecture.md`](interview_questions_architecture.md) | 20 architecture questions: engineering practice, service design, distributed systems |

Each question opens with the short answer we want to hear from a candidate, followed by details for the interviewer: code, mermaid diagrams, follow-ups and doc links. Every file ends with a list of common misconceptions, each pointing to the question that covers it.

## Rendered pages

`artifacts/` holds the two HTML pages published as Claude artifacts. They add search, a level filter, a quiz mode and a few hand-made infographics: one function traced through each rustc stage, a derive macro's input and output, why moving a pinned future breaks it.

These files are artifact bodies, not standalone pages. The artifact viewer supplies the `<!doctype>` and `<head>`, and it renders the `<pre class="mermaid">` blocks. Opened straight from disk, the diagrams show as source text.

## Rebuilding the pages

The markdown is the source. After editing it, regenerate the HTML:

```sh
pip install markdown pygments
python3 build/build.py rust interview_questions_rust.md artifacts/rust_interview_questions.html \
  --sibling https://claude.ai/artifact/SbpVra2Yw65eyiwUxkLnj5
python3 build/build.py arch interview_questions_architecture.md artifacts/architecture_interview_questions.html \
  --sibling https://claude.ai/artifact/T8utwrMAVDWVQU35nkfZFG
```

`--sibling` sets the cross-link between the two pages. `build/extras.py` holds the page config and the custom infographics, and `build/template.html` holds the page's CSS and JS.
