# Rust build times: measure, then speed up

The tools and settings that show where a Rust build spends its time, and the fixes that match each cause. Status checked against Rust and Cargo 1.100 (December 2026). Each entry is tagged:

- `stable`: ships with the stable toolchain.
- `nightly`: needs a nightly toolchain or a `-Z` flag. Fine for local experiments; pin the nightly before relying on it in CI.
- `crate`: a third-party tool you install, usually with `cargo install` or `cargo binstall`.

## 1 · Start here

Build time is still the most common complaint about Rust. In the project's [2025 compiler performance survey](https://blog.rust-lang.org/2025/09/10/rust-compiler-performance-survey-2025-results/) (3,700+ responses), satisfaction averaged 6 out of 10. 55% of respondents wait more than 10 seconds for an incremental rebuild, and 42% had never tried any technique to speed builds up. The techniques respondents found most effective were boring ones: fewer dependencies and features, splitting crates, and a faster linker.

Most fixes help only one kind of slow build, so measure before changing anything.

FIGURE:loop

### Four builds, four sets of causes

| Build | When you wait for it | Usually dominated by | First fixes to try |
|---|---|---|---|
| **Clean build** | CI, fresh clone, after `cargo clean`, after a toolchain update | Dependencies, build scripts, proc macros, the critical path through the crate graph | Caching, fewer and lighter dependencies, feature trimming |
| **Incremental rebuild** | After a small edit, in `cargo run` / `cargo test` | Your own crate's frontend, codegen of your crate, and linking | Faster linker, less debug info, smaller crates, Cranelift |
| **`cargo check`** | Editor diagnostics, rust-analyzer | Frontend only: macro expansion, type checking, borrow checking | Separate rust-analyzer target dir, parallel frontend, fewer macros |
| **Test build** | `cargo test` | Compiling and linking one binary per integration-test file | One `tests/` binary with modules, faster linker, nextest for running |

### Symptom → where to look → what usually fixes it

FIGURE:decide

## 2 · Measure

### 1. Time builds reliably with `hyperfine`
`measure` `crate`

> **Use it when:** you want a number you can trust before and after a change: a linker swap, a profile tweak, Cranelift, a crate split. One `time cargo build` run is noise.

Build times vary run to run with disk cache, thermal throttling and background work. `hyperfine` runs a command several times, reports mean and spread, and compares variants side by side. The `--prepare` step runs before each timing and lets you choose which build you measure.

```sh
cargo install hyperfine            # or: brew install hyperfine

# Clean build of the whole workspace
hyperfine --prepare 'cargo clean' 'cargo build'

# Incremental rebuild after touching one file: the build you wait for all day
hyperfine --warmup 1 --prepare 'touch crates/app-core/src/lib.rs' 'cargo build'

# Compare two configurations
hyperfine --prepare 'touch src/main.rs' \
  -n default 'cargo build' \
  -n mold    'RUSTFLAGS="-C link-arg=-fuse-ld=mold" cargo build'
```

Do not compare runs where `RUSTFLAGS` differ unless you mean to: changing `RUSTFLAGS` invalidates every cached artifact, so the first run after the change is a clean build.

**When to skip:** for the first look at a slow clean build, `cargo build --timings` tells you more in one run.

**Docs:** [hyperfine](https://github.com/sharkdp/hyperfine)

### 2. `cargo build --timings`: the timeline of one build
`measure` `stable`

> **Use it when:** always, first. It shows which crates take longest, which ones block everything after them, and whether your cores sit idle. It works with `build`, `check`, `test`, `run` and `--release`.

```sh
cargo clean && cargo build --timings          # clean build
touch src/lib.rs && cargo build --timings     # incremental rebuild
cargo build --release --timings               # optimised build
# Report: target/cargo-timings/cargo-timing.html (plus a timestamped copy)
```

Open the HTML report in a browser. It has four parts:

1. **Summary table:** total time, number of units, maximum concurrency, `rustc` version and host. "Units" are rustc invocations: one crate built for one profile and target, or one build-script compile or run.
2. **Unit graph:** one bar per unit on a time axis. The lavender part of a bar is codegen; the part before it is the frontend (parsing, macro expansion, type and borrow checking). Build-script runs are orange. Hover a bar to highlight the units it unblocks. That is how you trace the critical path.
3. **Concurrency graph:** how many units were waiting (dependencies not ready), inactive (ready but no free job slot) and active, over time. Long stretches with one active unit mean the crate graph is serial and extra cores do not help.
4. **Unit table:** every unit with total time, codegen time and the features it was built with. Sort by total time to find the expensive crates. The features column shows when a heavy crate was built with features you did not need.

FIGURE:timings

**How to read it, in order:**

- **Find the long poles.** The few longest bars are usually `syn`, a `*_derive` crate, a `-sys` crate's build script, a large framework crate, or your own biggest crate.
- **Follow the critical path.** A slow crate matters only if something waits for it. A 14-second build script running next to other work costs nothing; a 7-second `syn` at the head of a chain delays everything below it.
- **Look at the concurrency graph's tail.** If the last third of the build runs one unit at a time, the cost is your own crate chain. Splitting crates or cutting edges between them helps; more cores do not.
- **Compare frontend and codegen.** A mostly-frontend bar points to macros, generics and trait solving. Use `-Zself-profile` (item 5) and `-Zmacro-stats` (item 7). A mostly-codegen bar points to monomorphization (`cargo llvm-lines`, item 6) or to optimisation level.
- **Look at the end.** For binaries, the final unit includes linking. If that bar dominates an incremental rebuild, fix the linker (item 12) and debug info (item 11), not your code.

**Pipelining.** A dependent crate starts as soon as its dependencies' metadata (`.rmeta`) is ready, at the end of their frontend, so codegen of a dependency overlaps with the frontend of the crates above it. That is why a crate's lavender part runs in parallel with others. `cargo check` stops after metadata and never runs codegen.

Recent changes: the report scales to the window (1.90), renders with SVG for large builds (1.94, the only renderer since 1.95), and lists only units that actually ran rather than fresh ones (1.99).

**Docs:** [Cargo Book: Reporting build timings](https://doc.rust-lang.org/cargo/reference/timings.html) · [Cargo Book: Optimizing build performance](https://doc.rust-lang.org/cargo/guide/build-performance.html)

### 3. Section timings and build analysis: `-Zsection-timings`, `cargo report`
`measure` `nightly`

> **Use it when:** the stable report's frontend/codegen split is not enough, or you want to know after the fact why Cargo rebuilt something. Nightly Cargo only.

`-Zsection-timings` splits each unit's bar into more sections than frontend and codegen, including linking:

```sh
cargo +nightly build -Zsection-timings --timings
```

`-Zbuild-analysis` makes Cargo write a JSONL log of every build session to `$CARGO_HOME/log/`. The `cargo report` subcommands read it:

```toml
# ~/.cargo/config.toml (nightly Cargo)
[unstable]
build-analysis = true

[build.analysis]
enabled = true
```

```sh
cargo +nightly report sessions     # list recorded builds
cargo +nightly report timings      # rebuild the --timings HTML report for a past session
cargo +nightly report rebuilds     # why each unit was rebuilt in a session
```

`cargo report rebuilds` answers the question of item 4 without a rerun. Nightly 1.101 also adds `-Zmem-stats` for peak memory per unit, useful when parallel builds run out of RAM in CI.

**Docs:** [Cargo Book: unstable features](https://doc.rust-lang.org/cargo/reference/unstable.html) · [Cargo changelog](https://doc.rust-lang.org/nightly/cargo/CHANGELOG.html)

### 4. Why did that rebuild? `cargo build -v` and fingerprint logs
`measure` `stable`

> **Use it when:** dependencies rebuild when you did not expect it: after switching between `-p` packages, after running tests, after rust-analyzer ran, or on every CI run.

Cargo decides whether a unit is fresh from a fingerprint: source mtimes, the profile, enabled features, `RUSTFLAGS`, environment variables read with `env!`, and `build.rs` `rerun-if` rules. With `-v`, Cargo prints `Dirty` with the reason, or `Fresh`:

```sh
cargo build -v 2>&1 | grep -E 'Dirty|Fresh' | head
#   Dirty serde v1.0.219: the list of features changed
#   Dirty app-core v0.1.0: the file `crates/app-core/src/lib.rs` has changed (...)

# More detail on each fingerprint comparison
CARGO_LOG=cargo::core::compiler::fingerprint=info cargo build 2>&1 | less
```

Common causes and fixes:

| Reason in the log | Cause | Fix |
|---|---|---|
| `the list of features changed` | Different workspace members turn on different features of a shared dependency | Unify features (item 16) |
| `the rustflags changed` | rust-analyzer, an IDE or a script builds with different `RUSTFLAGS` into the same target dir | Give rust-analyzer its own target dir (item 22); set flags in `.cargo/config.toml` instead of the shell |
| `the env variable ... changed` | A build script declares `rerun-if-env-changed` on something that varies per run | Fix the build script or stabilise the variable |
| `the file ... has changed` for files you did not edit | A build script without `rerun-if-changed` watches the whole package; a code generator rewrites files | Add precise `cargo::rerun-if-changed=` lines; make generators write only when content changes |

**Docs:** [Cargo Book: build scripts and rerun-if-changed](https://doc.rust-lang.org/cargo/reference/build-scripts.html#rerun-if-changed) · [Cargo Book: environment variables](https://doc.rust-lang.org/cargo/reference/environment-variables.html)

### 5. Inside one crate: `-Zself-profile` and `-Ztime-passes`
`measure` `nightly`

> **Use it when:** `--timings` points to one crate that is slow in the frontend and you need to know which part of the compiler is slow: macro expansion, type checking, trait solving, borrow checking or LLVM.

`-Ztime-passes` prints wall time per compiler pass. It is quick and coarse:

```sh
cargo +nightly rustc -p app-core -- -Ztime-passes 2>&1 | less
```

`-Zself-profile` records every compiler query to a `.mm_profdata` file, and the tools from the `measureme` repository analyse it. They are not published to crates.io under these names; install them from Git:

```sh
cargo install --git https://github.com/rust-lang/measureme summarize crox flamegraph

cargo +nightly rustc -p app-core -- -Zself-profile=./profiles
summarize summarize profiles/app_core-*.mm_profdata | head -30   # table of slowest queries
crox profiles/app_core-*.mm_profdata        # Chrome trace: open in Perfetto or chrome://tracing
flamegraph profiles/app_core-*.mm_profdata  # SVG flamegraph
```

In the `summarize` table, `typeck`, `mir_borrowck` and `evaluate_obligation` dominate in crates with heavy generics or trait bounds. `expand_crate` dominates when macros are heavy. `LLVM_*` and `codegen_module_*` dominate in codegen-bound crates. `summarize diff a b` compares two profiles before and after a change.

**When to skip:** if the crate's bar is mostly codegen, `cargo llvm-lines` (item 6) gives a more direct answer.

**Docs:** [rustc dev guide: profiling](https://rustc-dev-guide.rust-lang.org/profiling.html) · [measureme](https://github.com/rust-lang/measureme)

### 6. Generic bloat: `cargo llvm-lines`
`measure` `crate`

> **Use it when:** codegen dominates a crate's bar, or a crate feels slow for its size. It shows which generic functions get copied (monomorphized) most and how much LLVM IR they produce.

```sh
cargo install cargo-llvm-lines
cargo llvm-lines | head -20                 # root crate
cargo llvm-lines -p app-core | head -20     # one workspace member
```

```text
  Lines                 Copies              Function name
  -----                 ------              -------------
  48210                 1385                (TOTAL)
   6120 (12.7%, 12.7%)    98 (7.1%,  7.1%)  core::result::Result<T,E>::map_err
   4874 (10.1%, 22.8%)    31 (2.2%,  9.3%)  app_core::store::Store<B>::query
   ...
```

Each generic function appears once per concrete type it is used with. A function of yours near the top with many copies is a candidate for the outlining trick in item 21. The tool measures IR volume, not time, but IR volume tracks codegen time closely.

**Docs:** [cargo-llvm-lines](https://github.com/dtolnay/cargo-llvm-lines)

### 7. What do macros cost? `-Zmacro-stats` and `cargo expand`
`measure` `nightly`

> **Use it when:** a crate is frontend-heavy and uses many derives or attribute macros (`serde`, `clap`, `sqlx`, `utoipa`, Bevy's `Reflect`). It shows how much code each macro expands to.

```sh
cargo +nightly rustc -p app-core -- -Zmacro-stats
# macro-stats  MACRO EXPANSION STATS: app_core
# macro-stats  Macro Name                 Uses     Lines  Avg Lines    Bytes  Avg Bytes
# macro-stats  ::serde::Serialize          120    14,880      124.0  612,330    5,102.8
# ...
```

The flag is permanently unstable. It was added in 2025, and the first run on Bevy showed `#[derive(Reflect)]` roughly quadrupling one crate's code. Once a macro stands out, `cargo expand` shows its output:

```sh
cargo install cargo-expand
cargo expand -p app-core model::User
```

Fixes: derive only where needed, gate optional derives behind a feature (`#[cfg_attr(feature = "serde", derive(Serialize))]`), and prefer lighter macro crates when one exists.

**Docs:** [Unstable book: macro-stats](https://doc.rust-lang.org/nightly/unstable-book/compiler-flags/macro-stats.html) · [How much code does that proc macro generate?](https://nnethercote.github.io/2025/06/26/how-much-code-does-that-proc-macro-generate.html) · [cargo-expand](https://github.com/dtolnay/cargo-expand)

### 8. Duplicates and features: `cargo tree` (and `cargo deny`)
`measure` `stable`

> **Use it when:** the timings table shows the same crate twice, or a heavy crate is built with features you did not ask for. Every duplicate version is a second full compile.

```sh
cargo tree -d                       # crates present in more than one version, and who pulls each in
cargo tree -i syn@1.0.109           # why is this exact version in the graph?
cargo tree -e features -i tokio     # which dependency turns on which tokio feature
cargo tree -e no-dev --edges normal # what ships, without dev and build deps
```

Fixes: update the dependency that holds the old version, choose dependencies that share versions, and set `default-features = false` on heavy crates and list only what you use. To keep it from regressing, make it a CI check with `cargo-deny`:

```toml
# deny.toml
[bans]
multiple-versions = "warn"   # or "deny", with skip = [...] for duplicates you can't avoid yet
```

```sh
cargo install cargo-deny && cargo deny check bans
```

**Docs:** [Cargo Book: cargo tree](https://doc.rust-lang.org/cargo/commands/cargo-tree.html) · [cargo-deny bans](https://embarkstudios.github.io/cargo-deny/checks/bans/index.html)

### 9. Unused dependencies: `cargo shear`, `cargo machete`, `cargo udeps`
`measure` `crate`

> **Use it when:** cleaning up a workspace that has grown, and as a cheap CI check. A dependency you no longer use is still compiled.

Since Cargo 1.100 the `cargo::unused_dependencies` lint is stable and on by default, so plain `cargo build` already warns about many of them. The tools below catch more cases and can fix them:

| Tool | How it decides | Speed | Notes |
|---|---|---|---|
| `cargo shear` | Parses your source with rust-analyzer's parser | Fast, no build | Most active; checks `[workspace.dependencies]` too; `--fix`; `--expand` (nightly) catches uses inside macros |
| `cargo machete` | Regex search of your source | Fastest | Some false positives; `--fix`; ignore list under `[package.metadata.cargo-machete]` |
| `cargo +nightly udeps` | Compiles and asks the compiler what was used | Slow, nightly | Most precise; misses deps used only in doctests |

```sh
cargo install cargo-shear && cargo shear          # CI: cargo shear --deny-warnings
cargo install cargo-machete && cargo machete
cargo +nightly udeps --all-targets                # occasional deep check
```

**When to skip:** these find unused crates, not unused features. For features, read `cargo tree -e features` (item 8).

**Docs:** [cargo-shear](https://github.com/Boshen/cargo-shear) · [cargo-machete](https://github.com/bnjbvr/cargo-machete) · [cargo-udeps](https://github.com/est31/cargo-udeps)

## 3 · Speed up: toolchain and profiles

### 10. `cargo wizard`: apply a fast-compile profile interactively
`speed-up` `crate`

> **Use it when:** you want to try the usual profile and linker settings without writing the TOML by hand, or to learn which knobs exist. It edits `Cargo.toml` and `.cargo/config.toml` and shows you the diff.

```sh
cargo install cargo-wizard
cargo wizard                              # interactive
cargo wizard apply fast-compile dev       # apply the fast-compile template to the dev profile
cargo +nightly wizard                     # also offers Cranelift and the parallel frontend
```

The fast-compile template turns debug info off and switches to a faster linker. Commit the result only after you have measured it with item 1: the templates are opinionated, and turning debug info off breaks stepping in a debugger.

**Docs:** [cargo-wizard](https://github.com/Kobzol/cargo-wizard)

### 11. Profile settings: debug info, dependency optimisation, build scripts, LTO
`speed-up` `stable`

> **Use it when:** always worth reviewing once per project. These are plain `Cargo.toml` settings that work on stable and apply to everyone who builds the repo.

```toml
# Cargo.toml (workspace root)

[profile.dev]
# Full debug info is the default and is expensive to generate and link.
# Line tables keep file:line in backtraces and panics; 0 removes debug info entirely.
debug = "line-tables-only"

[profile.dev.package."*"]
# Optimise dependencies once; they are cached and rarely rebuilt.
# Your own crates stay at opt-level 0 and rebuild fast, but the program runs much faster.
opt-level = 2

[profile.dev.build-override]
# Build scripts and proc macros. Optimising them makes heavy macros run faster
# on every rebuild of the crates that use them, at the cost of compiling them slower once.
opt-level = 3

[profile.release]
# Keep release reasonable for local use ...
codegen-units = 16
lto = false

[profile.dist]
# ... and put the slow, maximum-performance settings in a separate profile for shipping.
inherits = "release"
codegen-units = 1
lto = "fat"
```

What each setting costs and buys:

| Setting | Effect on build time | Trade-off |
|---|---|---|
| `debug = "line-tables-only"` or `0` in dev | Less to generate and much less to link | The 2025 survey measured 2–30% fewer cycles; with `0` you lose variables in a debugger |
| `[profile.dev.package."*"] opt-level` | Slower first build of deps, then free | Program runs faster in dev; your crates are unaffected |
| `[profile.dev.build-override] opt-level` | Slower first build of macros and build scripts | Faster macro expansion on every rebuild |
| `codegen-units = 1`, `lto = "fat"` | Much slower release builds | A few percent faster binary; keep them in a `dist` profile |
| `incremental = true` | Faster rebuilds of your crates | Default in dev. Cargo now turns it off when it detects CI, where it only costs time and disk |
| `split-debuginfo = "unpacked"` | Faster linking with debug info | Default on macOS already; try it on Linux |

Cargo 1.99 added a built-in `debug` profile, the same as `dev` for now. It prepares a later change that slims `dev`'s debug info default, with `--profile debug` for when you need a debugger.

**Docs:** [Cargo Book: profiles](https://doc.rust-lang.org/cargo/reference/profiles.html) · [Cargo Book: Optimizing build performance](https://doc.rust-lang.org/cargo/guide/build-performance.html)

### 12. A faster linker: lld (default on x86_64 Linux), mold, wild
`speed-up` `stable`

> **Use it when:** linking dominates the incremental rebuild (the final bar in `--timings`), or you build many test binaries. Large binaries with full debug info gain the most.

On `x86_64-unknown-linux-gnu`, Rust has linked with its bundled `rust-lld` by default since **1.90** (September 2025). If that is your platform, you already have a fast linker. Opt out with `-C linker-features=-lld` only if something breaks.

Faster options, per platform:

```toml
# .cargo/config.toml

# Linux: mold (install it with your package manager). Usually faster than lld on big binaries.
[target.x86_64-unknown-linux-gnu]
linker = "clang"
rustflags = ["-C", "link-arg=-fuse-ld=mold"]

# Linux: wild, a newer linker written in Rust (cargo install wild-linker). Linux-first; the
# Rust 2026 roadmap plans incremental linking with it.
# rustflags = ["-C", "link-arg=-fuse-ld=wild"]

# Windows (MSVC): the lld that ships with Rust
[target.x86_64-pc-windows-msvc]
linker = "rust-lld.exe"
```

On macOS, Apple's current linker (ld-prime, Xcode 15 and later) is already fast; lld rarely gains much. Measure with item 1 and keep the change only if the link step got shorter.

**Docs:** [Rust blog: lld default on 1.90](https://blog.rust-lang.org/2025/09/01/rust-lld-on-1.90.0-stable/) · [mold](https://github.com/rui314/mold) · [wild](https://github.com/davidlattimore/wild)

### 13. Huge, mostly unused dependencies: `hint-mostly-unused`
`speed-up` `nightly`

> **Use it when:** a big API crate where you call a small part dominates your clean build: `windows`, AWS SDK service crates, Google Cloud client crates, generated API bindings.

The hint tells rustc to defer code generation for that crate's items until something uses them, so the unused bulk is never compiled to machine code. It can slow builds of crates that do use most of their API, so apply it per dependency, not globally (Cargo lints a global setting).

```toml
# Cargo.toml   (build with: cargo +nightly -Zprofile-hint-mostly-unused build)
[profile.dev.package.aws-sdk-ec2]
hint-mostly-unused = true
```

A crate can also declare `[hints] mostly-unused = true` in its own manifest, so its users get it automatically.

**Docs:** [Unstable book: hint-mostly-unused](https://doc.rust-lang.org/nightly/unstable-book/compiler-flags/hint-mostly-unused.html)

### 14. Cranelift codegen backend for dev builds
`speed-up` `nightly`

> **Use it when:** codegen of your own crates dominates the incremental rebuild in debug builds. Cranelift generates code faster than LLVM; the code it produces runs slower.

```sh
rustup component add rustc-codegen-cranelift-preview --toolchain nightly
```

```toml
# .cargo/config.toml
[unstable]
codegen-backend = true

[profile.dev]
codegen-backend = "cranelift"
```

Or for one run: `CARGO_PROFILE_DEV_CODEGEN_BACKEND=cranelift cargo +nightly build -Zcodegen-backend`.

The rustup component exists for Linux and macOS on x86_64 and aarch64, and for Windows on x86_64. SIMD through `std::arch` is only partly supported, and unwinding is experimental (panic=abort is the default on macOS and Windows), so some test suites fail under it. You can set the backend per package with `[profile.dev.package.<name>]` to keep a crate that needs SIMD on LLVM.

**When to skip:** release builds, frontend-bound crates (Cranelift replaces only codegen), and CI that must match production behaviour.

**Docs:** [rustc_codegen_cranelift](https://github.com/rust-lang/rustc_codegen_cranelift) · [Cargo Book: unstable codegen-backend](https://doc.rust-lang.org/cargo/reference/unstable.html#codegen-backend)

### 15. Parallel frontend: type-check one crate on several threads
`speed-up` `nightly`

> **Use it when:** one big crate's frontend sits on the critical path, and `cargo check` or the editor feels slow. It helps most for large single crates, where Cargo cannot parallelise.

Since `nightly-2026-11-14` the parallel frontend is **on by default on nightly**, with 2 threads. Stable still uses one thread. Set the thread count explicitly:

```toml
# .cargo/config.toml (nightly)
[build]
rustflags = ["-Zunstable-options", "--jobs-frontend=8"]
```

The older spelling `-Zthreads=8` appears in many blog posts; `--jobs-frontend` replaces it. The Rust blog reports about 2x faster end-to-end `cargo check` at 8 threads on its benchmarks. It scales poorly beyond about 8 threads and uses more memory. Diagnostic order can vary between runs.

**Docs:** [Rust blog: enabling the parallel frontend on nightly](https://blog.rust-lang.org/2026/11/16/enabling-parallel-frontend-on-nightly/) · [Unstable book: threads](https://doc.rust-lang.org/nightly/unstable-book/compiler-flags/threads.html)

## 4 · Speed up: dependencies and caching

### 16. Unify features across the workspace: `cargo hakari` or `feature-unification`
`speed-up` `crate`

> **Use it when:** in a workspace with many members, `cargo build -p a`, `cargo build -p b` and `cargo test` each rebuild the same dependencies, because each one turns on a different set of their features. Item 4 shows `the list of features changed`.

Cargo resolves features per build command, not per workspace. If `a` uses `tokio` with `["rt"]` and `b` with `["rt", "net"]`, building `a` alone and the workspace together produce two different `tokio` builds, plus everything above them.

**On stable: `cargo-hakari`.** It generates a `workspace-hack` crate that depends on every shared dependency with the union of features, and makes every member depend on it. Every build then sees the same feature set.

```sh
cargo binstall cargo-hakari            # or cargo install cargo-hakari
cargo hakari init my-workspace-hack    # create the crate
cargo hakari generate                  # fill in the unified dependencies
cargo hakari manage-deps               # add it to every member
# CI: fail if someone forgot to regenerate
cargo hakari generate --diff && cargo hakari manage-deps --dry-run
```

**On nightly: Cargo does it natively.** RFC 3692 adds `feature-unification = "workspace"`, still unstable in Cargo 1.100. Without `-Zfeature-unification`, stable Cargo ignores the key and only warns.

```toml
# .cargo/config.toml (cargo +nightly -Zfeature-unification build)
[resolver]
feature-unification = "workspace"   # "selected" is the default; "package" also exists
```

**When to skip:** small workspaces, or teams that always build the whole workspace: features are already unified then. Once the setting stabilises, prefer it over hakari.

**Docs:** [cargo-hakari](https://docs.rs/cargo-hakari) · [Cargo Book: feature-unification](https://doc.rust-lang.org/cargo/reference/unstable.html#feature-unification)

### 17. Shared compiler cache: `sccache`
`speed-up` `crate`

> **Use it when:** clean builds repeat the same dependency compiles: CI runners, several checkouts or worktrees, a team that could share a remote cache. It does little for the edit-rebuild loop.

`sccache` wraps `rustc` and caches each crate's output by a hash of its inputs, on local disk or a remote backend: S3 or R2, GCS, Azure, Redis, memcached, WebDAV, or the GitHub Actions cache.

```sh
cargo install sccache --locked
export RUSTC_WRAPPER=sccache       # or in .cargo/config.toml: [build] rustc-wrapper = "sccache"
sccache --show-stats               # check the hit rate after a build
```

What it cannot cache: crates that call the linker (`bin`, `dylib`, `cdylib`, `proc-macro`), and incremental builds (set `CARGO_INCREMENTAL=0` in CI). Hits depend on absolute paths, so builds in different directories miss unless you set `SCCACHE_BASEDIRS`. Proc macros that read files or environment variables can produce stale hits.

**Alternatives:** `kache` (newer; also caches binaries, stores identical outputs once across worktrees, has a GitHub Action). Bazel `rules_rust` or Buck2 give hermetic remote caching and remote execution, worth it only in a polyglot monorepo.

**Docs:** [sccache](https://github.com/mozilla/sccache)

### 18. CI caching: `Swatinem/rust-cache`
`speed-up` `crate`

> **Use it when:** you build on GitHub Actions. In the 2025 survey, about a quarter of CI users called CI speed a big blocker, and a third of those used no caching at all.

```yaml
# .github/workflows/ci.yml
- uses: dtolnay/rust-toolchain@stable
- uses: Swatinem/rust-cache@v2
  with:
    save-if: ${{ github.ref == 'refs/heads/main' }}   # PRs read the cache, only main writes it
- run: cargo test --locked
```

It caches `~/.cargo` and the dependency artifacts in `target/`, and leaves out your workspace crates, which change every run anyway. It sets `CARGO_INCREMENTAL=0`. The GitHub cache limit is 10 GB per repository, so share one key across jobs that build the same thing (`shared-key`) and avoid one cache per matrix entry if they overlap.

Also in CI: install tools as prebuilt binaries (`taiki-e/install-action` or `cargo binstall`) instead of `cargo install`, and build test binaries once and run them in parallel jobs with `cargo nextest archive`.

**Docs:** [Swatinem/rust-cache](https://github.com/Swatinem/rust-cache) · [nextest: archiving](https://nexte.st/docs/ci-features/archiving/)

### 19. Docker layer caching: `cargo-chef`
`speed-up` `crate`

> **Use it when:** you build Rust inside a Dockerfile. Without it, any change to your source invalidates the layer that compiled your dependencies.

```dockerfile
FROM rust:1.100 AS chef
RUN cargo install cargo-chef --locked
WORKDIR /app

FROM chef AS planner
COPY . .
RUN cargo chef prepare --recipe-path recipe.json

FROM chef AS builder
COPY --from=planner /app/recipe.json recipe.json
RUN cargo chef cook --release --recipe-path recipe.json   # cached until dependencies change
COPY . .
RUN cargo build --release --locked
```

The `cook` step depends only on `recipe.json`, a skeleton of your manifests, so Docker reuses the dependency layer until `Cargo.toml` or `Cargo.lock` change. With BuildKit, `RUN --mount=type=cache,target=/app/target` is the alternative. It is simpler, but the cache lives on the build host instead of in the image layers.

**Docs:** [cargo-chef](https://github.com/LukeMathWalker/cargo-chef)

## 5 · Speed up: code and workspace shape

### 20. Split big crates, and shorten the chain between them
`speed-up` `stable`

> **Use it when:** `--timings` shows one of your crates with a long bar and idle cores around it, or an incremental rebuild recompiles a large crate for a one-line change.

The crate is the unit of parallelism and of incremental reuse at the Cargo level. A 100,000-line crate type-checks on one thread (two on nightly) and is recompiled as a whole when any file changes. Splitting it gives Cargo several units to run at once, and a change rebuilds only the crate it touches plus its dependents.

How to split so that it actually helps:

- **Split along the dependency graph, not by file count.** Put rarely changing code (types, protocol definitions, generated code) at the bottom; put frequently edited code (handlers, business logic) at the top, where fewer crates depend on it.
- **Make the graph wide, not deep.** Five crates that each depend only on `core-types` build in parallel. A chain `a → b → c → d → e` builds one after the other, as in the timings chart above.
- **Keep heavy dependencies out of the base crates.** If `core-types` pulls in `sqlx` and `serde`, everything waits for them.
- **Integration tests:** each file in `tests/` is its own binary and its own link. Put them in one `tests/it/main.rs` with modules for one link instead of dozens.

**When to skip:** small crates. Each extra crate adds a little fixed cost, and splits that cut through tightly coupled code add more `pub` API than they save.

**Docs:** [matklad: Fast Rust builds](https://matklad.github.io/2021/09/04/fast-rust-builds.html) · [matklad: Delete cargo integration tests](https://matklad.github.io/2021/02/27/delete-cargo-integration-tests.html)

### 21. Limit monomorphization: outline generic code
`speed-up` `stable`

> **Use it when:** `cargo llvm-lines` (item 6) shows one of your generic functions with many copies, or a library is slow to build for all its users.

A generic function is compiled again for every concrete type it is called with. Move the type-independent part into a non-generic inner function so only a thin wrapper is copied:

```rust
// Before: the whole body is compiled once per P (String, &str, PathBuf, &Path, ...)
pub fn load<P: AsRef<Path>>(path: P) -> io::Result<Config> {
    let text = fs::read_to_string(path.as_ref())?;
    // ... 80 lines of parsing ...
}

// After: only the one-line wrapper is duplicated
pub fn load<P: AsRef<Path>>(path: P) -> io::Result<Config> {
    fn inner(path: &Path) -> io::Result<Config> {
        let text = fs::read_to_string(path)?;
        // ... 80 lines of parsing ...
    }
    inner(path.as_ref())
}
```

Related habits: use `&dyn Trait` or `Box<dyn Trait>` at boundaries that are not hot; don't put `#[inline]` on large generic functions (it copies them into every caller crate); prefer `impl Trait` arguments only where the caller benefits.

**Docs:** [Rust Performance Book: compile times](https://nnethercote.github.io/perf-book/compile-times.html)

### 22. A fast edit loop: `cargo check`, bacon, rust-analyzer's own target dir
`speed-up` `stable`

> **Use it when:** you wait on the editor or on `cargo build` just to see errors. Over a third of survey respondents said the IDE and Cargo block each other.

- **Check, don't build.** `cargo check` stops after the frontend and skips codegen and linking. Build only when you need to run something.
- **Run checks in the background.** `bacon` re-runs check, clippy or tests on save and shows only the first errors. `cargo-watch` was archived in January 2025 and points to bacon.

  ```sh
  cargo install --locked bacon
  bacon          # check
  bacon clippy
  bacon test
  ```

- **Stop rust-analyzer and your terminal fighting.** By default both use `target/`. They block each other on the build lock, and when they use different flags each one invalidates the other's artifacts. Give rust-analyzer its own directory:

  ```json
  // VS Code settings.json
  { "rust-analyzer.cargo.targetDir": true }
  ```

  `true` uses a subdirectory of `target/`; a string sets a path. It costs disk space, not time.

**Docs:** [bacon](https://dystroy.org/bacon/) · [rust-analyzer configuration](https://rust-analyzer.github.io/book/configuration.html)

### 23. Link a big dependency dynamically in dev
`speed-up` `stable`

> **Use it when:** your binary statically links a very large framework (a game engine, a GUI toolkit) and the link step dominates every rebuild even with a fast linker.

Build the framework as a Rust `dylib` once; each rebuild then links your code against it instead of re-linking all of its code into the binary. Bevy ships this as a feature and calls it its most effective compile-time setting:

```sh
cargo run --features bevy/dynamic_linking
```

The same pattern works for your own heavy, rarely changing crate: a facade crate with `crate-type = ["dylib"]` behind a dev-only feature. Never ship with it: the binary then needs the library and the matching `std` shared library at runtime.

**Docs:** [Bevy: setup and fast compiles](https://bevy.org/learn/quick-start/getting-started/setup/)

## Recipes

Starting points to copy. Measure each change with item 1 and drop what does not help.

**Every project (stable):**

```toml
# Cargo.toml
[profile.dev]
debug = "line-tables-only"

[profile.dev.package."*"]
opt-level = 2

[profile.dist]
inherits = "release"
codegen-units = 1
lto = "fat"
```

**Local dev loop on Linux (stable plus mold):**

```toml
# .cargo/config.toml
[target.x86_64-unknown-linux-gnu]
linker = "clang"
rustflags = ["-C", "link-arg=-fuse-ld=mold"]
```

**Local dev loop on nightly** (put this in your user config, `~/.cargo/config.toml`, not in the repo):

```toml
[unstable]
codegen-backend = true

[profile.dev]
codegen-backend = "cranelift"

[build]
rustflags = ["-Zunstable-options", "--jobs-frontend=8"]
```

**CI:** cache dependencies (`Swatinem/rust-cache` or sccache with a remote backend), keep incremental off, install tools as binaries, and print a timings report on main so regressions show:

```yaml
- run: cargo build --locked --timings
- uses: actions/upload-artifact@v4
  with: { name: cargo-timings, path: target/cargo-timings/cargo-timing.html }
```

**Workspace hygiene, as CI checks:** `cargo shear --deny-warnings`, `cargo deny check bans` for duplicate versions, and `cargo hakari generate --diff` if you use hakari.

## Ecosystem map

| Tool | Answers | Availability | Reach for it when | Skip it when |
|---|---|---|---|---|
| `hyperfine` | Is it faster? | crate | Comparing any two configurations | You need a breakdown, not a total |
| `cargo build --timings` | Which crates, which order, idle cores? | stable | Always first | — |
| `-Zsection-timings`, `cargo report` | Finer split; why it rebuilt, after the fact | nightly | Stable report not detailed enough | You only need a one-off answer |
| `cargo build -v`, `CARGO_LOG` | Why did this rebuild? | stable | Unexpected rebuilds | — |
| `-Zself-profile` + measureme, `-Ztime-passes` | Which compiler pass is slow in one crate? | nightly | Frontend-heavy crate | Codegen-heavy crate: use llvm-lines |
| `cargo llvm-lines` | Which generics are copied most? | crate | Codegen-heavy crate | Frontend-heavy crate |
| `-Zmacro-stats`, `cargo expand` | How much code do macros generate? | nightly / crate | Many derives, slow frontend | Few macros |
| `cargo tree -d / -e features`, `cargo deny` | Duplicate versions, unwanted features | stable / crate | Clean build too big | — |
| `cargo shear`, `machete`, `udeps` | Unused dependencies | crate | Cleanup, CI gate | — |
| `cargo wizard` | Which profile knobs exist? | crate | First tuning pass | You already know the settings |
| Profile settings | Less debug info, optimised deps | stable | Every project | — |
| lld / mold / wild | Faster linking | stable / external | Link-bound rebuilds, many test binaries | Already on lld (x86_64 Linux) and link is small |
| `hint-mostly-unused` | Skip codegen for unused API | nightly | Huge SDK crates | Crates you use most of |
| Cranelift | Faster debug codegen | nightly | Codegen-bound dev rebuilds | Release, SIMD-heavy code, CI |
| Parallel frontend | Multi-threaded type checking | nightly (default there) | One big crate on the critical path | Many small crates; low RAM |
| `cargo hakari` / `feature-unification` | Same deps, same features everywhere | crate / nightly | Rebuilds when switching `-p` | Small workspaces |
| `sccache`, `kache` | Reuse compiles across builds and machines | crate | CI, many checkouts | Edit-rebuild loop |
| `Swatinem/rust-cache` | CI dependency cache | crate | GitHub Actions | Other CI: use sccache |
| `cargo-chef` | Docker dependency layer | crate | Dockerfile builds | Not using Docker |
| Crate splitting | Parallelism, smaller rebuilds | stable | Long serial tail, giant crate | Small crates |
| Outlining generics | Less monomorphization | stable | llvm-lines shows many copies | — |
| `bacon`, RA target dir | Faster feedback, no lock fights | crate / stable | Editor and terminal block each other | — |
| Dynamic linking in dev | Cheap relinks of huge deps | stable | Engine or GUI framework | Shipping builds |

## What's coming

- **Parallel frontend**: on by default on nightly since November 2026, being watched there before stable.
- **Workspace feature unification** (`feature-unification = "workspace"`): implemented, unstable. Once stable, hakari is no longer needed.
- **Build directory**: `build-dir` (stable since 1.91) separates intermediate artifacts from `target/`. Cargo 1.100 changed its internal layout, and nightly shrinks it further (no embedded metadata, finer-grained locks).
- **Slimmer `dev` profile**: the new `debug` profile (1.99) prepares for less debug info in `dev` by default. Build scripts and proc macros drop std debug info in 1.102.
- **Rust 2026 "Fast Builds" roadmap**: relink-don't-rebuild (skip recompiling dependents when only private code changed), incremental linking with wild, a redesign of incremental compilation, Cranelift performance work, and an experimental TPDE backend for very fast debug codegen.

## Further reading

- [Cargo Book: Optimizing build performance](https://doc.rust-lang.org/cargo/guide/build-performance.html): the official guide, added in Cargo 1.92.
- [corrode: Tips for faster Rust compile times](https://corrode.dev/blog/tips-for-faster-rust-compile-times/): the longest practical checklist, kept up to date.
- [matklad: Fast Rust builds](https://matklad.github.io/2021/09/04/fast-rust-builds.html): from 2021, still the clearest explanation of CI, crate graphs and generics.
- [The Rust Performance Book: compile times](https://nnethercote.github.io/perf-book/compile-times.html): short, accurate, maintained by a compiler contributor.
- [How to speed up the Rust compiler in December 2025](https://nnethercote.github.io/2025/12/05/how-to-speed-up-the-rust-compiler-in-december-2025.html): recent compiler-side wins, including macro-stats findings.
- [Rust compiler performance survey 2025 results](https://blog.rust-lang.org/2025/09/10/rust-compiler-performance-survey-2025-results/): where build time hurts users, with numbers.
- [Rust 2026 roadmap: Fast builds](https://rust-lang.github.io/goals/2026/roadmap-fast-builds.html): what the project is working on next.
