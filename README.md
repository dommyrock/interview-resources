# Interview resources

Interview questions with short, practical answers, ordered from basic to advanced.

| File | What's in it |
|---|---|
| [`interview_questions_rust.md`](interview_questions_rust.md) | 34 Rust questions: ownership, traits, concurrency, async, unsafe, the build pipeline and macros |
| [`interview_questions_architecture.md`](interview_questions_architecture.md) | 20 architecture questions: engineering practice, service design, distributed systems |

Two standalone guides go deeper on one topic each:

| Guide | What's in it |
|---|---|
| [`build-times/`](build-times/rust_build_times.md) | Measuring and cutting Rust build times: `--timings`, self-profile, linkers, profiles, caching, crate layout |
| [`memory/`](memory/rust_memory.md) | One `Vec<i32>` from the stack to a page of RAM: growth, glibc malloc, `brk`/`mmap`, page faults, and the tools that show each layer (`/proc`, strace, perf, valgrind, heaptrack, dhat, ASan, Miri), on a service in a container, and with jemalloc |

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

The standalone guides in `build-times/` and `memory/` share one generator, which reuses the template's CSS. Each guide's title, tags and figures module are in `GUIDES` at the top of `build/build_guide.py`:

```sh
python3 build/build_guide.py build-times build-times/rust_build_times.md build-times/index.html
python3 build/build_guide.py memory memory/rust_memory.md memory/index.html
python3 -m http.server 8000   # then open http://localhost:8000/build-times/ or /memory/
```

The memory guide's numbers come from a small test program; rerun its commands before quoting them for another Rust, glibc or kernel version. Its figures are in `build/memory_figures.py`.

`--sibling` sets the cross-link between the two pages. `build/extras.py` holds the page config and the custom infographics, and `build/template.html` holds the page's CSS and JS.

## Good Rust resources

### Error handling

#### Stop Forwarding Errors, Start Designing Them (FastLabs)

https://fast.github.io/blog/stop-forwarding-errors-start-designing-them/

#### Modular Errors in Rust (Sabrina Jewson)

https://sabrinajewson.org/blog/errors

#### Error and Panic Discipline (Canonical Rust best practices)

https://canonical.github.io/rust-best-practices/error-and-panic-discipline.html

### API and type design

#### Rust API Guidelines

https://rust-lang.github.io/api-guidelines/about.html

#### The Ultimate Guide to Rust Newtypes (How To Code It)

https://www.howtocodeit.com/guides/ultimate-guide-rust-newtypes

### Architecture

#### Master Hexagonal Architecture in Rust (How To Code It)

https://www.howtocodeit.com/guides/master-hexagonal-architecture-in-rust

#### Dependency Injection in Axum Handlers (TulipeMoutarde)

https://tulipemoutarde.be/posts/2023-08-20-depencency-injection-rust-axum/

### Async, pinning and cancellation

#### Put a Pin on That (Ohad Ravid)

https://ohadravid.github.io/posts/2023-07-put-a-pin-on-that/

#### Cancelling Async Rust (sunshowers)

https://sunshowers.io/posts/cancelling-async-rust/

#### Rust Cancellation Safety Overview (gist)

https://gist.github.com/dommyrock/5dec54f5295b90c2050e873a74914dcf

### Observability

#### Decrusting the `tracing` Crate (Jon Gjengset, video)

https://www.youtube.com/watch?v=21rtHinFA40
