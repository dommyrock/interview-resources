# Rust interview questions

Every answer was checked against the std docs and the Rust Reference, and the code snippets were compiled. Common misconceptions are listed at the end, each linked to the question that covers it.

Each question starts with a short answer. That's what we want to hear from a candidate, in their own words. The text below it is for the interviewer: details, code, follow-ups and doc links. Questions go from basic to advanced. Pick one or two per section and dig into the follow-ups.

Levels: `basic` = any Rust developer, `intermediate` = has shipped Rust in production, `advanced` = writes libraries, unsafe code or async internals.

## 1 · Basics

### 1. Why Rust?

`basic`

> **Short answer:** Open question with no right answer. It's a warm-up, and it shows how the candidate weighs technical trade-offs.

Ask why they learned Rust, whether it was their first language, what they like and dislike, how it compares to languages they know, what they would change, and which projects Rust is a good or bad fit for.

Good signs are concrete trade-offs on both sides. The costs: compile times, a learning curve, async complexity, a thinner ecosystem in some domains. The gains: no GC, memory and thread safety checked at compile time, expressive types, Cargo, predictable performance. "Rust is better at everything" is a red flag.

### 2. Ownership, moves and borrowing: what are the rules?

`basic`

> **Short answer:** Every value has exactly one owner, and the value is dropped when its owner goes out of scope. Assigning or passing by value moves ownership. Instead of moving you can borrow: any number of shared `&T`, or exactly one `&mut T`, never both at once. A borrow can't outlive the owner.

```rust
let a = String::from("hi");
let b = a;               // move: `a` is no longer usable
// println!("{a}");      // error[E0382]: borrow of moved value: `a`

let mut s = String::from("hi");
let r1 = &s;             // shared borrows: as many as you like
let r2 = &s;
println!("{r1} {r2}");   // last use of r1 and r2 ends those borrows
let m = &mut s;          // exclusive borrow: fine now
m.push('!');
```

- Single ownership rules out double free: only the owner drops the value. The borrow checker enforces "aliasing XOR mutation" at compile time, which rules out use-after-free, iterator invalidation and data races in safe code.
- Borrows end at their last use, not at the closing brace. This is called non-lexical lifetimes, NLL.

**Docs:** [Book: what is ownership](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html) · [Book: references and borrowing](https://doc.rust-lang.org/book/ch04-02-references-and-borrowing.html)

### 3. Move vs `Copy` vs `Clone`?

`basic`

> **Short answer:** A move is a bitwise copy after which the source can't be used. A `Copy` type does the same bitwise copy but the source stays usable: integers, `bool`, `char`, `&T`, and tuples or arrays of `Copy` types. `Clone` is an explicit `.clone()` call that can run any code and can be expensive, for example allocating a new buffer for a `String`.

```rust
#[derive(Clone, Copy)]
struct Point { x: i32, y: i32 }   // plain data: Copy is fine

#[derive(Clone)]
struct User { name: String }      // owns heap memory: Clone only
```

- `Copy` requires `Clone`. A type can only be `Copy` if all its fields are `Copy` and it has no `Drop` impl.
- `&mut T` is never `Copy`, because a copy would give you two exclusive references.
- Moves and copies are both memcpy in principle. The optimizer removes most of them.

**Docs:** [`Copy`](https://doc.rust-lang.org/std/marker/trait.Copy.html) · [`Clone`](https://doc.rust-lang.org/std/clone/trait.Clone.html)

### 4. `String` vs `&str`, and `Vec<T>` vs `&[T]`?

`basic`

> **Short answer:** `String` is an owned, growable UTF-8 buffer on the heap. `&str` is a borrowed view into UTF-8 bytes that someone else owns: a `String`, a literal baked into the binary, a slice of a file buffer. Take `&str` as a function argument and return `String` when you create new text. `Vec<T>` and `&[T]` follow the same split.

```rust
fn greet(name: &str) -> String {   // accepts literals and &String
    format!("hello {name}")
}

greet("ana");
greet(&String::from("bob"));       // &String coerces to &str via Deref
```

- `&str` and `&[T]` are fat pointers, two words wide: pointer and length.
- `s[i]` doesn't compile on strings because UTF-8 characters have variable width. `&s[0..3]` compiles but panics if the range doesn't fall on character boundaries.
- Use `Cow<'_, str>` when a function sometimes borrows its input and sometimes has to allocate.

**Docs:** [`String`](https://doc.rust-lang.org/std/string/struct.String.html) · [`str`](https://doc.rust-lang.org/std/primitive.str.html) · [`Cow`](https://doc.rust-lang.org/std/borrow/enum.Cow.html)

### 5. How do you handle errors? `Option`, `Result`, `?`, `panic!`, `thiserror` vs `anyhow`?

`basic`

> **Short answer:** `Option<T>` means a value may be missing. `Result<T, E>` means an operation may fail. `?` returns the error early and converts it with `From`. `panic!` is for bugs and broken invariants, not for failures you expect. Libraries define typed errors, usually with `thiserror`. Applications often use `anyhow` to pass errors up with added context.

```rust
#[derive(Debug, thiserror::Error)]
enum ConfigError {
    #[error("config file missing")]
    Missing,
    #[error("invalid port")]
    Port(#[from] std::num::ParseIntError),
}

fn port(raw: &str) -> Result<u16, ConfigError> {
    Ok(raw.trim().parse()?)   // ParseIntError -> ConfigError through the generated From impl
}
```

- `unwrap` and `expect` are fine in tests and where failure means a bug. `expect("why this can't fail")` documents the reasoning.
- `anyhow::Context` adds a message to the chain: `.context("loading config")?`.
- Panics unwind by default and can be caught at thread boundaries. `panic = "abort"` in the profile turns them into an immediate abort.

**Note: `From` / `Into` and `TryFrom` / `TryInto`.** These are the standard conversion traits. The `From` pair is for conversions that always succeed, and the `TryFrom` pair is for conversions that can fail.

- **`From<T>`:** an infallible conversion from `T`, such as `String::from("hi")` or `u64::from(7u32)`. Implement `From`, never `Into`, because a blanket impl gives you `Into` for free. It's also what `?` calls to turn one error type into another, which is what `#[from]` above generates.
- **`Into<T>`:** the same conversion from the caller's side, `let s: String = "hi".into();`. Use it as a bound so callers can pass several types: `fn new(name: impl Into<String>)` accepts both `&str` and `String`.
- **`TryFrom<T>`:** a fallible conversion that returns `Result<Self, Self::Error>`, such as narrowing `u16::try_from(70_000u32)` or validating input into a newtype. It's the standard way to say "this type can only be built from valid input".
- **`TryInto<T>`:** the caller's side of `TryFrom`, `let port: u16 = n.try_into()?;`. As with `Into`, implement `TryFrom` and get `TryInto` for free. Both are in the prelude since the 2021 edition.
- **Rule of thumb:** if the conversion can lose data or reject input, use `TryFrom`, not `From`. Don't hide a panic or a silent truncation in a `From` impl, and prefer `try_from` over `as` for numeric casts, since `as` truncates silently.

```rust
struct Port(u16);

impl TryFrom<u32> for Port {
    type Error = String;
    fn try_from(n: u32) -> Result<Self, Self::Error> {
        match u16::try_from(n) {
            Ok(p) if p != 0 => Ok(Port(p)),
            _ => Err(format!("{n} is not a valid port")),
        }
    }
}

struct User { name: String }

impl User {
    fn new(name: impl Into<String>) -> Self {   // takes &str or String
        User { name: name.into() }
    }
}

fn main() {
    let big: u64 = u64::from(7u32);             // From: widening never fails
    let port: Port = 8080u32.try_into().unwrap(); // TryInto, via our TryFrom impl
    assert!(Port::try_from(70_000).is_err());
    let user = User::new("ana");
    println!("{big} {} {}", port.0, user.name);
}
```

**Docs:** [Book: error handling](https://doc.rust-lang.org/book/ch09-00-error-handling.html) · [Reference: the `?` operator](https://doc.rust-lang.org/reference/expressions/operator-expr.html#the-try-propagation-expression) · [thiserror](https://docs.rs/thiserror) · [anyhow](https://docs.rs/anyhow) · [`From`](https://doc.rust-lang.org/std/convert/trait.From.html) · [`Into`](https://doc.rust-lang.org/std/convert/trait.Into.html) · [`TryFrom`](https://doc.rust-lang.org/std/convert/trait.TryFrom.html) · [`TryInto`](https://doc.rust-lang.org/std/convert/trait.TryInto.html)

### 6. `Vec` vs `LinkedList`: which one, and when?

`basic`

> **Short answer:** Use `Vec`, or `VecDeque` if you need a queue. One contiguous buffer means fast iteration, O(1) indexing, good cache use and amortized O(1) push. In Rust's std, `LinkedList` is almost never the right pick. The textbook advantage, O(1) insert or remove at a known position, needs a cursor API that is still unstable. On stable Rust you only get O(1) at the two ends, and `VecDeque` gives you that too, faster.

| | `Vec<T>` | `VecDeque<T>` | `LinkedList<T>` |
|---|---|---|---|
| Memory layout | one contiguous buffer | ring buffer | one heap node per element |
| Index `[i]` | O(1) | O(1) | O(n), no `Index` impl |
| Push / pop at the back | amortized O(1) | amortized O(1) | O(1) |
| Push / pop at the front | O(n) | amortized O(1) | O(1) |
| Insert / remove in the middle | O(n) memmove, fast in practice | O(n) | O(1) only with the unstable cursor API |
| Cache locality | excellent | good | poor |

- If order doesn't matter, `Vec::swap_remove` removes from the middle in O(1).
- `LinkedList::append` is O(1). That's about the only niche left for it.

**Docs:** [std: which collection to use](https://doc.rust-lang.org/std/collections/index.html#when-should-you-use-which-collection) · [`LinkedList`](https://doc.rust-lang.org/std/collections/struct.LinkedList.html) · [`VecDeque`](https://doc.rust-lang.org/std/collections/struct.VecDeque.html)

### 7. What's the difference between unit and integration tests?

`basic`

> **Short answer:** Unit tests live next to the code in a `#[cfg(test)] mod tests` block and can call private items. Integration tests live in the `tests/` directory. Cargo compiles each file there as a separate crate, so those tests can only use the public API, like any other user of the library.

```rust
// src/lib.rs
fn add(a: i32, b: i32) -> i32 { a + b }      // private

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn adds() { assert_eq!(add(2, 2), 4); }   // private fn is reachable
}
```

```rust
// tests/api.rs: a separate crate that only sees `pub` items
#[test]
fn validates() { assert!(my_crate::is_valid("x")); }
```

- Integration tests need a library target. A binary-only crate has to move its logic into `lib.rs` to be tested this way.
- Every file in `tests/` becomes its own test binary, and each one costs link time. Large suites often use a single `tests/it/main.rs` with modules. Shared helpers go in `tests/common/mod.rs`.
- Doc tests are a third kind. Code blocks in `///` comments compile and run as external code too.

**Docs:** [Book: test organization](https://doc.rust-lang.org/book/ch11-03-test-organization.html) · [Cargo: integration tests](https://doc.rust-lang.org/cargo/reference/cargo-targets.html#integration-tests)

## 2 · Types and traits

### 8. Generics vs trait objects: `<T: Trait>`, `impl Trait` and `dyn Trait`?

`intermediate`

> **Short answer:** Generics (`<T: Trait>`, or `impl Trait` in argument position) are resolved at compile time. The compiler emits a separate copy of the code for each concrete type, so calls are direct and can be inlined, but compile time and binary size grow and the type parameter spreads to every struct and function that holds the value. `dyn Trait` is resolved at runtime through a vtable. One compiled copy handles every type, so you can pick the implementation from config or mix types in one `Vec`, at the cost of an indirect call, usually a `Box`, and a trait that must be dyn compatible. Default to generics in libraries and hot paths; use `dyn` for plugins, heterogeneous collections and runtime choice.

One trait, two implementations, used both ways:

```rust
trait Notifier {
    fn send(&self, msg: &str);
}

struct Email { to: String }
struct Slack { channel: String }

impl Notifier for Email { fn send(&self, msg: &str) { println!("mail {}: {msg}", self.to) } }
impl Notifier for Slack { fn send(&self, msg: &str) { println!("#{}: {msg}", self.channel) } }
```

**Static dispatch.** The concrete type is part of the signature:

```rust
// Two spellings of the same thing; `impl Notifier` is sugar for <N: Notifier>.
fn alert<N: Notifier>(n: &N, msg: &str) { n.send(msg) }
fn alert2(n: &impl Notifier, msg: &str) { n.send(msg) }

alert(&Email { to: "ops@x.io".into() }, "disk full");   // compiles alert::<Email>
alert(&Slack { channel: "ops".into() }, "disk full");    // compiles alert::<Slack>, a second copy

// Storing one: the type parameter leaks into the struct and everything that touches it.
struct Service<N: Notifier> { notifier: N }

impl<N: Notifier> Service<N> {
    fn run(&self) { self.notifier.send("started") }
}

fn start<N: Notifier>(svc: Service<N>) { svc.run() }      // callers must be generic too

// Choosing at runtime does not compile: the two branches have different types.
// let svc = if cfg.slack { Service { notifier: Slack { .. } } } else { Service { notifier: Email { .. } } };
// error[E0308]: `if` and `else` have incompatible types
```

**Dynamic dispatch.** The concrete type is erased behind a pointer:

```rust
fn alert_dyn(n: &dyn Notifier, msg: &str) { n.send(msg) }  // one compiled copy for every type

struct Service { notifier: Box<dyn Notifier> }              // no type parameter

fn start(svc: Service) { svc.notifier.send("started") }    // plain function

// Pick the implementation at runtime:
let notifier: Box<dyn Notifier> = if cfg.slack {
    Box::new(Slack { channel: "ops".into() })
} else {
    Box::new(Email { to: "ops@x.io".into() })
};
let svc = Service { notifier };

// Mix types in one collection:
let all: Vec<Box<dyn Notifier>> = vec![
    Box::new(Email { to: "ops@x.io".into() }),
    Box::new(Slack { channel: "ops".into() }),
];
for n in &all { n.send("deploy done") }
```

**`impl Trait` in return position** hides the type from the caller, but it is still one static type chosen by the function:

```rust
fn default_notifier() -> impl Notifier { Email { to: "ops@x.io".into() } }   // fine

fn from_cfg(slack: bool) -> impl Notifier {
    if slack { Slack { channel: "ops".into() } } else { Email { to: "ops@x.io".into() } }
    // error[E0308]: `if` and `else` have incompatible types
}
// Fix: return Box<dyn Notifier>, or an enum with one variant per implementation.
```

How the two compile:

```mermaid
flowchart TB
  subgraph STATIC["Static: alert::#lt;N#gt;"]
    S1["alert::#lt;Email#gt;"] --> E1["Email::send<br/>direct call, can inline"]
    S2["alert::#lt;Slack#gt;"] --> E2["Slack::send<br/>direct call, can inline"]
  end
  subgraph DYN["Dynamic: alert_dyn"]
    D["one compiled alert_dyn"] --> P["&dyn Notifier<br/>data ptr + vtable ptr"]
    P --> V["vtable: drop, size, align, send"]
    V --> X["Email::send or Slack::send<br/>indirect call"]
  end
```

How they compare in use:

| | Generics: `<N: Notifier>` / `impl Notifier` | Trait object: `dyn Notifier` |
|---|---|---|
| Calling a function | `alert(&email, ..)`: nothing extra | `alert_dyn(&email, ..)`: nothing extra for `&dyn`; `Box::new(..)` to own it |
| Storing in a struct | `Service<N>`: the parameter spreads to every user | `Box<dyn Notifier>`: no parameter |
| Choosing the type at runtime | no: both branches must be one type | yes |
| Mixing types in one `Vec` | no | yes |
| Returning one of several types | no (`-> impl Trait` is one type) | yes (`-> Box<dyn Trait>`) |
| Trait may have generic methods, `-> Self`, `async fn` | yes | no: the trait must be dyn compatible |
| Call cost | direct, inlinable | indirect call through the vtable, rarely inlined |
| Compile time and binary size | one copy per type used | one copy |
| Error messages | long types like `Service<Retry<Email>>` | short |

- `&dyn Trait` and `Box<dyn Trait>` are fat pointers: a data pointer plus a vtable pointer.
- A trait works as `dyn Trait` only if it is dyn compatible, the new name for "object safe". `Self` may appear only as the receiver, so no `-> Self` and no `Self` parameters. Also no generic methods, no functions without a receiver, no associated consts, no `async fn` or `-> impl Trait`. A method that breaks a rule can opt out with `where Self: Sized`, and the rest of the trait stays usable as `dyn`.
- A middle ground: a generic public API with a non-generic `dyn` core (`pub fn alert(n: &impl Notifier, msg: &str) { alert_dyn(n, msg) }`) gives callers the ergonomic signature and compiles the body once.
- When the set of types is closed and known, an `enum` with one variant per type is often better than both: no allocation, exhaustive `match`, and it can be stored and mixed freely.

**Docs:** [Book: trait objects](https://doc.rust-lang.org/book/ch18-02-trait-objects.html) · [Reference: dyn compatibility](https://doc.rust-lang.org/reference/items/traits.html#dyn-compatibility) · [Reference: `impl Trait`](https://doc.rust-lang.org/reference/types/impl-trait.html)

### 9. Associated types vs generic type parameters on a trait?

`intermediate`

> **Short answer:** Use an associated type when each implementing type has exactly one natural choice. A given iterator yields one item type, so `Iterator` has `type Item`. Use a generic parameter when one type should implement the trait several times. `String` implements both `From<&str>` and `From<char>`.

```rust
trait Iterator {
    type Item;                              // one impl per type
    fn next(&mut self) -> Option<Self::Item>;
}

trait From<T> {                             // many impls per type, one per T
    fn from(value: T) -> Self;
}
```

- Associated types keep bounds short. You write `I: Iterator<Item = u8>` instead of carrying an extra generic through every function.
- Generic associated types, GATs, are stable since Rust 1.65. They let an associated type take its own lifetime or type parameters, like `type Item<'a> where Self: 'a;`. Question 16 explains what they're for.

**Docs:** [Book: advanced traits, associated types](https://doc.rust-lang.org/book/ch20-02-advanced-traits.html) · [Reference: associated items](https://doc.rust-lang.org/reference/items/associated-items.html)

### 10. Closures: `Fn`, `FnMut` and `FnOnce`?

`intermediate`

> **Short answer:** The trait says what the closure does with the variables it captured. `FnOnce` consumes them, so you can call it once. `FnMut` mutates them and needs `&mut` to be called. `Fn` only reads them, so you can call it through `&`, even from several threads at once. Every `Fn` is also `FnMut`, and every `FnMut` is also `FnOnce`. The `move` keyword controls how variables are captured, by value. It doesn't decide which trait the closure implements.

```rust
let name = String::from("ana");
let print = || println!("{name}");   // Fn: only reads `name`
print();
print();

let mut hits = 0;
let mut bump = || hits += 1;         // FnMut: mutates `hits`
bump();
bump();

let consume = move || drop(name);    // FnOnce: moves `name` out of itself
consume();
// consume();                        // error[E0382]: use of moved value: `consume`
```

- Ask for the loosest bound that works. If you call the closure once, take `impl FnOnce` and callers can pass anything. Take `F: Fn + Send + Sync` if several threads call it.
- You need `move` when the closure outlives the current stack frame, as with `thread::spawn` and `tokio::spawn`. A `move` closure that only reads its captures is still `Fn`.
- Function pointers like `fn(i32) -> i32` are a separate type. Closures that capture nothing coerce to them.

**Docs:** [Book: closures](https://doc.rust-lang.org/book/ch13-01-closures.html) · [`Fn`](https://doc.rust-lang.org/std/ops/trait.Fn.html) · [`FnMut`](https://doc.rust-lang.org/std/ops/trait.FnMut.html) · [`FnOnce`](https://doc.rust-lang.org/std/ops/trait.FnOnce.html)

### 11. What are lifetimes? What does `'static` mean?

`intermediate`

> **Short answer:** A lifetime is the compiler's name for the region of code where a borrow is valid. Annotations don't make anything live longer. They describe how borrows relate to each other so the compiler can check them. Most of the time the elision rules infer them. A `T: 'static` bound means `T` holds no borrows shorter than the whole program, so it *could* live forever. It doesn't mean it *will*.

```rust
// Elided: one input reference, so the output borrows from it.
fn first_word(s: &str) -> &str {
    s.split(' ').next().unwrap_or("")
}

// Two input references: we have to say what the output borrows from.
fn longest<'a>(a: &'a str, b: &'a str) -> &'a str {
    if a.len() >= b.len() { a } else { b }
}

// A struct that holds a borrow carries the lifetime in its type.
struct Parser<'a> {
    input: &'a str,
}
```

- The elision rules are short. Each input reference gets its own lifetime. If there's exactly one input lifetime, all outputs use it. If one of the inputs is `&self` or `&mut self`, outputs use that one.
- `&'static str` is a borrow that is valid for the whole program, like a string literal. Owned types like `String` satisfy `T: 'static`. That's why `thread::spawn` and `tokio::spawn` require `'static`: the new thread or task can outlive the caller.
- A lifetime on a struct spreads to every type that contains it. An owned value or an index is often simpler than `Parser<'a>`.

**Docs:** [Book: lifetimes](https://doc.rust-lang.org/book/ch10-03-lifetime-syntax.html) · [Reference: lifetime elision](https://doc.rust-lang.org/reference/lifetime-elision.html) · [Common Rust lifetime misconceptions](https://github.com/pretzelhammer/rust-blog/blob/master/posts/common-rust-lifetime-misconceptions.md)

### 12. What is `Drop`, and what is RAII?

`intermediate`

> **Short answer:** RAII ties a resource to a value's lifetime: memory, a file, a lock, a socket. When the value goes out of scope, the resource is released. `Drop::drop` is the hook that runs at that moment. Locks are the classic example. A `MutexGuard` unlocks when it's dropped, so you can't forget to unlock.

```rust
{
    let mut count = counter.lock().unwrap();  // lock acquired
    *count += 1;
}                                             // guard dropped here, lock released
```

- Locals drop in reverse order of declaration. Struct fields drop in declaration order.
- You can't call `x.drop()` yourself. Call `drop(x)`, which just moves `x` into a function that ends.
- Destructors aren't guaranteed to run. `mem::forget`, `Rc` cycles, `process::exit` and aborts all skip them. Leaking is safe in Rust, so unsafe code must never depend on `Drop` running for soundness.
- `let _ = lock();` drops the guard immediately. `let _guard = lock();` keeps it until the end of the scope. This trips people up with locks and tracing spans.

**Docs:** [`Drop`](https://doc.rust-lang.org/std/ops/trait.Drop.html) · [Reference: destructors](https://doc.rust-lang.org/reference/destructors.html) · [`mem::forget`](https://doc.rust-lang.org/std/mem/fn.forget.html)

### 13. `Box`, `Rc`, `Arc`, `Weak`, `Cell`, `RefCell`, `Mutex`: what is each, and when do you use it?

`intermediate`

> **Short answer:** `Box` puts one value on the heap with a single owner. `Rc` and `Arc` give shared ownership through reference counting; `Arc` uses atomic counters, so it works across threads. `Weak` is a pointer that doesn't keep the value alive, used to break cycles. `Cell` and `RefCell` give interior mutability, which means mutating through `&T`, in single-threaded code: `Cell` by moving values in and out, `RefCell` by handing out borrows it checks at runtime. `Mutex` and `RwLock` are the thread-safe version: a lock you must take before touching the value. The usual pairs are `Rc<RefCell<T>>` on one thread and `Arc<Mutex<T>>` across threads.

| Type | Solves | Thread-safe counterpart | Cost and failure mode |
|---|---|---|---|
| `Box<T>` | one owner, value on the heap | `Box<T>` is `Send`/`Sync` if `T` is | one allocation; no runtime checks |
| `Rc<T>` | many owners on one thread | `Arc<T>` | non-atomic count, `!Send` and `!Sync` |
| `Arc<T>` | many owners across threads | | atomic count, `Send + Sync` only if `T: Send + Sync` |
| `Weak<T>` | parent links, caches, breaking cycles | `sync::Weak<T>` | `upgrade()` returns `None` once the value is gone |
| `Cell<T>` | mutate a small value through `&self` | atomics such as `AtomicUsize` | no references into the value. `get` needs `Copy`, `take` needs `Default`; `set`, `replace` and `swap` work for any `T` |
| `RefCell<T>` | mutate any value through `&self` | `Mutex<T>`, `RwLock<T>` | runtime borrow flag. `borrow_mut` panics if already borrowed, `try_borrow_mut` returns an error |
| `Mutex<T>` | mutate shared data across threads | (is the thread-safe one) | blocks while another thread holds the lock; `lock()` returns `Err` if a holder panicked (poisoning); locking twice on one thread deadlocks |
| `RwLock<T>` | many readers or one writer, across threads | (is the thread-safe one) | more bookkeeping than `Mutex`; writers can wait behind a stream of readers |

**Each type in plain words**

**`Box<T>`: one value on the heap, one owner.** It behaves like the value itself, just stored on the heap. When the `Box` goes out of scope, the value is freed.

- *Use it when:* the size isn't known at compile time, or a type would otherwise contain itself.
- *Typical uses:* recursive types (`enum Expr { Num(i64), Add(Box<Expr>, Box<Expr>) }`), trait objects (`Box<dyn Error>`, `Vec<Box<dyn Plugin>>`), moving a very large value cheaply.

**`Rc<T>`: several owners, one thread.** A reference-counted pointer. `Rc::clone` doesn't copy the value; it adds one to a counter. The value is freed when the last `Rc` is dropped. Through an `Rc` you can only read.

- *Use it when:* several parts of a single-threaded program need to own the same data, and no single one of them lives longest.
- *Typical uses:* nodes of a graph or tree shared by several parents, shared settings in a GUI or game, immutable data structures that share their tails.

```rust
let shared = Rc::new(vec![1, 2, 3]);
let a = Rc::clone(&shared);       // count = 2, no copy of the Vec
println!("{}", Rc::strong_count(&a));
```

**`Arc<T>`: several owners, across threads.** The same as `Rc`, but the counter is atomic, so clones can be sent to other threads. Still read-only on its own.

- *Use it when:* threads or async tasks need to share data that outlives any one of them.
- *Typical uses:* configuration, a database pool or an HTTP client shared by every request handler (axum's `State`), large read-only lookup tables, `Arc<str>` for strings shared many times.

**`Weak<T>`: a pointer that does not own.** It points at an `Rc`/`Arc` value without keeping it alive. To use it, call `upgrade()`, which returns `Some(Rc<T>)` if the value still exists and `None` if it is gone.

- *Use it when:* two values point at each other. Make one direction `Weak`, or the counts never reach zero and the memory leaks.
- *Typical uses:* child-to-parent links in a tree, observers and event listeners, caches that should not keep entries alive.

**`Cell<T>`: change a small value through `&self`, one thread.** You never get a reference into a `Cell`; you copy the value out (`get`) or replace it (`set`, `replace`, `take`). That makes it free at runtime and impossible to misuse.

- *Use it when:* a method takes `&self` but needs to update a counter or a flag.
- *Typical uses:* hit counters, "dirty" flags, a lazily computed `Copy` value.

```rust
struct Parser { calls: Cell<u32> }
impl Parser {
    fn parse(&self, s: &str) { self.calls.set(self.calls.get() + 1); /* ... */ }
}
```

**`RefCell<T>`: borrow mutably through `&self`, checked at runtime, one thread.** It applies the normal borrow rules (many `&` or one `&mut`), but when the program runs instead of when it compiles. Breaking them panics.

- *Use it when:* you need `&mut` access to something reached through a shared reference, and you can show that borrows never overlap.
- *Typical uses:* `Rc<RefCell<T>>` for shared, mutable state on one thread; test doubles that record calls from a `&self` method; memo caches inside `&self` methods.

```rust
let log = Rc::new(RefCell::new(Vec::new()));
log.borrow_mut().push("started");   // fine
let r = log.borrow();
// log.borrow_mut();                // panics: already borrowed by `r`
```

**`Mutex<T>`: a lock around a value, across threads.** To touch the value, call `lock()`. It waits until no other thread holds the lock, then returns a guard that acts like `&mut T`. The lock is released when the guard is dropped. Only one thread at a time gets in, so it is safe for many threads to change the same data. It is `RefCell` for threads.

- *Use it when:* several threads or tasks must change the same data, and each change is short.
- *Typical uses:* an in-memory store or cache shared by request handlers (`Arc<Mutex<HashMap<K, V>>>`), collecting results from worker threads, state of a connection pool or rate limiter.
- *Watch out:* keep the guard's scope short. Don't hold a `std::sync::Mutex` guard across `.await`: use `tokio::sync::Mutex` if you must, or restructure. For a single number, an atomic (`AtomicU64`) is cheaper. To hand work from one thread to another, a channel is clearer. If a thread panics while holding the lock, `lock()` returns `Err` from then on (poisoning).

```rust
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::thread;

let hits = Arc::new(Mutex::new(HashMap::<&str, u32>::new()));
let workers: Vec<_> = ["/", "/about", "/"].into_iter().map(|page| {
    let hits = Arc::clone(&hits);
    thread::spawn(move || {
        *hits.lock().unwrap().entry(page).or_default() += 1;   // guard dropped at the `;`
    })
}).collect();
for w in workers { w.join().unwrap(); }
assert_eq!(hits.lock().unwrap()["/"], 2);
```

**`RwLock<T>`: many readers or one writer, across threads.** Like `Mutex`, but `read()` lets any number of threads read at once, and `write()` waits until it is alone.

- *Use it when:* the data is read far more often than it is written, and reads take a while.
- *Typical uses:* configuration that is reloaded now and then, a routing table, a feature-flag set.
- *Watch out:* for short critical sections a `Mutex` is often as fast or faster. For read-mostly data that is replaced whole, `Arc` swapping (`arc-swap` crate) avoids readers waiting at all.

**Which one to pick:** decide two things. Does the value need several owners (`Rc`/`Arc`) or one (`Box` or a plain value)? Does it need to change through a shared reference (`Cell`/`RefCell` on one thread, `Mutex`/`RwLock`/atomics across threads)? Then combine the answers, as in the chart below. Questions 18 and 19 go deeper on sharing across threads.

```rust
use std::cell::RefCell;
use std::rc::{Rc, Weak};

struct Node {
    parent: RefCell<Weak<Node>>,        // child -> parent: Weak, so no cycle
    children: RefCell<Vec<Rc<Node>>>,   // parent -> children: owning
}
```

```mermaid
flowchart TD
  A{"several owners?"} -->|no| B{"mutate through a shared ref?"}
  A -->|"yes, one thread"| RC["Rc#lt;T#gt;"]
  A -->|"yes, many threads"| ARC["Arc#lt;T#gt;"]
  B -->|no| PLAIN["plain T, &T or &mut T"]
  B -->|"yes, small Copy value or swap in/out"| CELL["Cell#lt;T#gt;"]
  B -->|"yes, need a reference into it"| REFCELL["RefCell#lt;T#gt;"]
  RC -->|"and mutate"| RCREF["Rc#lt;RefCell#lt;T#gt;#gt;"]
  ARC -->|"and mutate"| ARCM["Arc#lt;Mutex#lt;T#gt;#gt;, Arc#lt;RwLock#lt;T#gt;#gt; or atomics"]
  RC -.->|"back-pointer"| W["Weak#lt;T#gt;"]
  ARC -.->|"back-pointer"| W
```

- `Rc<RefCell<T>>` on one thread and `Arc<Mutex<T>>` across threads are the usual "shared and mutable" pairs.
- Every type in `std::cell` is built on `UnsafeCell`, the only legal way to mutate through a shared reference.
- `Rc::make_mut` and `Arc::make_mut` give clone-on-write.

**Docs:** [`Box`](https://doc.rust-lang.org/std/boxed/struct.Box.html) · [`std::rc`](https://doc.rust-lang.org/std/rc/index.html) · [`Arc`](https://doc.rust-lang.org/std/sync/struct.Arc.html) · [`Mutex`](https://doc.rust-lang.org/std/sync/struct.Mutex.html) · [`RwLock`](https://doc.rust-lang.org/std/sync/struct.RwLock.html) · [`std::cell`](https://doc.rust-lang.org/std/cell/index.html) · [Book: `RefCell` and interior mutability](https://doc.rust-lang.org/book/ch15-05-interior-mutability.html) · [Book: reference cycles](https://doc.rust-lang.org/book/ch15-06-reference-cycles.html)

### 14. What are iterators? Adaptors, `IntoIterator`, `FromIterator`, `for` loops, and lending iterators?

`intermediate`

> **Short answer:** `Iterator` is a trait with one required method, `next(&mut self) -> Option<Self::Item>`. Iterators are lazy. Building `v.iter().map(f).filter(g)` does no work until something pulls items with `for`, `collect`, `sum` and so on. Adaptors like `map`, `filter`, `enumerate` and `zip` wrap one iterator in another. `IntoIterator` means "can turn into an iterator" and is what `for` uses. `FromIterator` means "can be built from an iterator" and is what `collect` uses.

```rust
let v = vec![1, 2, 3, 4];
let tens: Vec<i32> = v.iter()   // yields &i32
    .filter(|x| *x % 2 == 0)    // adaptor, still lazy
    .map(|x| x * 10)            // adaptor, still lazy
    .collect();                 // consumer: calls next() until None
assert_eq!(tens, [20, 40]);

// A `for` loop is sugar over IntoIterator, roughly:
// let mut it = IntoIterator::into_iter(&v);
// while let Some(x) = it.next() { /* body */ }
```

```mermaid
flowchart RL
  C["collect()"] -- "next()" --> M["map(x * 10)"]
  M -- "next()" --> F["filter(even)"]
  F -- "next()" --> I["v.iter()"]
  I -. "Some(&2)" .-> F
  F -. "Some(&2)" .-> M
  M -. "Some(20)" .-> C
```

- `iter()` yields `&T`, `iter_mut()` yields `&mut T`, `into_iter()` on a `Vec` by value yields `T`. `for x in &v`, `for x in &mut v` and `for x in v` pick these three through `IntoIterator` impls.
- Iterator chains usually compile to the same machine code as a hand-written loop, and they often skip bounds checks.

**Lending iterator.** With `Iterator`, an `Item` can't borrow from the iterator itself, because the signature of `next(&mut self)` gives `Item` no lifetime to mention. So you can't write an iterator over overlapping mutable windows of a slice: two windows alive at once would alias. A lending iterator ties each item to the `&mut self` borrow of that `next` call, so the caller has to drop one item before asking for the next. GATs (question 16) make this possible:

```rust
trait LendingIterator {
    type Item<'a> where Self: 'a;
    fn next(&mut self) -> Option<Self::Item<'_>>;
}

struct WindowsMut<'s, T> { slice: &'s mut [T], start: usize, size: usize }

impl<'s, T> LendingIterator for WindowsMut<'s, T> {
    type Item<'a> = &'a mut [T] where Self: 'a;

    fn next(&mut self) -> Option<Self::Item<'_>> {
        let window = self.slice.get_mut(self.start..self.start + self.size)?;
        self.start += 1;
        Some(window)
    }
}

// while let Some(w) = windows.next() { w[0] += w[1]; }
```

The price is that std has no `LendingIterator` trait, so these don't work with `for` loops, `collect` or the adaptor methods. You drive them with `while let`.

**Docs:** [`std::iter`](https://doc.rust-lang.org/std/iter/index.html) · [`Iterator`](https://doc.rust-lang.org/std/iter/trait.Iterator.html) · [`IntoIterator`](https://doc.rust-lang.org/std/iter/trait.IntoIterator.html) · [`FromIterator`](https://doc.rust-lang.org/std/iter/trait.FromIterator.html) · [Reference: `for` loop desugaring](https://doc.rust-lang.org/reference/expressions/loop-expr.html#iterator-loops) · [GATs stabilization post](https://blog.rust-lang.org/2022/10/28/gats-stabilization.html)

### 15. What are coherence and the orphan rule?

`intermediate`

> **Short answer:** You can implement a trait for a type only if your crate defines the trait or the type. Put simply, at least one side has to be local. That guarantees at most one impl of a trait for a type in the whole dependency graph, so adding a dependency can never create two conflicting impls. When both the trait and the type are foreign, wrap the type in a local newtype.

```rust
// error[E0117]: only traits defined in the current crate can be implemented
// for types defined outside of the crate
// impl std::fmt::Display for Vec<u8> { ... }

struct Hex(Vec<u8>);   // local newtype

impl std::fmt::Display for Hex {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        for b in &self.0 {
            write!(f, "{b:02x}")?;
        }
        Ok(())
    }
}
```

- The precise rule is a bit looser. `impl From<MyType> for String` is allowed, because the local type `MyType` appears as a type parameter of the trait.
- This is why crates ship `serde` features and why serde has "remote derive". Only the crate that owns the type, or the one that owns the trait, can write the impl.

**Docs:** [Reference: orphan rules](https://doc.rust-lang.org/reference/items/implementations.html#orphan-rules) · [Book: the newtype pattern](https://doc.rust-lang.org/book/ch20-02-advanced-traits.html)

### 16. GATs and HRTBs: what is each one for?

`advanced`

> **Short answer:** Both deal with lifetimes that a plain trait can't express. A **GAT** (generic associated type, stable since 1.65) is an associated type with its own parameters, like `type Iter<'a>`. Its main purpose: let a trait method return a type that **borrows from `self`**, with a lifetime chosen fresh at each call. An **HRTB** (higher-ranked trait bound) is a bound written `for<'a> ...`. Its main purpose: require that a bound holds **for every lifetime**, so a function can pass in references to its own local data, whose lifetime the caller can't name. Short version: a GAT goes in a trait definition, an HRTB goes in a `where` clause.

| | GAT | HRTB |
|---|---|---|
| Syntax | `type Item<'a> where Self: 'a;` | `where F: for<'a> Fn(&'a T)` |
| Lives in | a trait definition | a bound on a generic |
| Problem it solves | the output type must borrow from `self`, per call | the bound must hold for lifetimes that only exist inside the function |
| Typical use | lending iterators, collection traits, "pointer family" traits | callbacks that take references, `for<'de> Deserialize<'de>`, bounds on `&'a T` |
| How often you write it | when designing library traits | rarely: `Fn(&T)` already means `for<'a> Fn(&'a T)` |

**GAT example:** a trait for "anything that can lend out an iterator over its items".

```rust
trait Container {
    type Iter<'a>: Iterator<Item = &'a i32> where Self: 'a;
    fn iter(&self) -> Self::Iter<'_>;     // the iterator borrows from self
}

impl Container for Vec<i32> {
    type Iter<'a> = std::slice::Iter<'a, i32>;
    fn iter(&self) -> Self::Iter<'_> { self.as_slice().iter() }
}

fn total<C: Container>(c: &C) -> i32 { c.iter().sum() }
```

- Without GATs, `type Iter` can't mention the `'a` of `&'a self`. The workaround was a lifetime on the whole trait, `trait Container<'a>`, which then leaked into every bound as `for<'a> Container<'a>`.
- `where Self: 'a` says the borrow can't outlive the container. The compiler asks for it when the methods imply it.
- GATs can also take type parameters: `type Pointer<T>: Deref<Target = T>` lets one generic struct choose `Rc` or `Arc` through a `RcFamily` or `ArcFamily` type.
- A lending iterator (question 14) is the classic GAT use. Traits with GATs can't be used as `dyn Trait` yet.

**HRTB example:** the callback gets a reference to a value that only lives inside the function.

```rust
fn apply_to_local<F>(f: F) -> usize
where
    F: for<'a> Fn(&'a str) -> usize,   // same as F: Fn(&str) -> usize
{
    let s = String::from("local");     // the caller can't name this lifetime
    f(&s)
}

// With one caller-chosen lifetime instead, it fails:
// fn broken<'a, F: Fn(&'a str) -> usize>(f: F) -> usize {
//     let s = String::from("local");
//     f(&s)   // error[E0597]: `s` does not live long enough
// }
```

- `for<'a>` reads as "for all lifetimes `'a`". The bound has to work with whatever borrow the function makes later, not one lifetime fixed by the caller.
- For `Fn`, `FnMut` and `FnOnce` with references, elision already adds the `for<'a>`, so you rarely write it. You write it for other traits with lifetime parameters.
- Serde: `T: for<'de> Deserialize<'de>` means `T` can be built from input of any lifetime, so it borrows nothing from the input. `serde::de::DeserializeOwned` is exactly that bound.
- Bounds on references to a generic: `where for<'a> &'a C: IntoIterator<Item = &'a i32>` accepts any `C` that can be iterated by reference, such as `Vec<i32>` and `[i32; N]`.

**Docs:** [GATs stabilization post](https://blog.rust-lang.org/2022/10/28/gats-stabilization.html) · [Reference: associated types](https://doc.rust-lang.org/reference/items/associated-items.html#associated-types) · [Nomicon: higher-rank trait bounds](https://doc.rust-lang.org/nomicon/hrtb.html) · [Reference: higher-ranked trait bounds](https://doc.rust-lang.org/reference/trait-bounds.html#higher-ranked-trait-bounds) · [Serde: deserializer lifetimes](https://serde.rs/lifetimes.html)

## 3 · Concurrency

### 17. What do `Send` and `Sync` mean, and why do they matter?

`intermediate`

> **Short answer:** `T: Send` means a `T` can be moved to another thread. `T: Sync` means a `&T` can be shared between threads; formally `T: Sync` exactly when `&T: Send`. Both are auto traits, so the compiler implements them for a struct when all its fields have them. `thread::spawn` and `tokio::spawn` require `Send`, so a type that isn't thread-safe is rejected at compile time instead of causing a data race at runtime.

| Type | `Send` | `Sync` | Why |
|---|---|---|---|
| `i32`, `String`, `Vec<i32>` | yes | yes | plain owned data |
| `Rc<T>` | no | no | non-atomic count: two threads cloning at once would race |
| `Arc<T>` | if `T: Send + Sync` | if `T: Send + Sync` | atomic count, but every thread gets a `&T` to the same value |
| `Cell<T>`, `RefCell<T>` | if `T: Send` | no | unsynchronized mutation through `&T` |
| `Mutex<T>` | if `T: Send` | if `T: Send` | the lock makes access exclusive, so `T` doesn't need `Sync` |
| `RwLock<T>` | if `T: Send` | if `T: Send + Sync` | several readers hold `&T` at the same time |
| `MutexGuard<'_, T>` | no | if `T: Sync` | some platforms require unlocking on the thread that locked |
| `*const T`, `*mut T` | no | no | no guarantees. Wrappers opt in with `unsafe impl` |
| `&T` | if `T: Sync` | if `T: Sync` | sharing a reference is sharing the value |
| `&mut T` | if `T: Send` | if `T: Sync` | an exclusive reference acts like ownership |

```rust
use std::rc::Rc;
use std::sync::Arc;
use std::thread;

let rc = Rc::new(5);
// thread::spawn(move || println!("{rc}"));
// error[E0277]: `Rc<i32>` cannot be sent between threads safely

let arc = Arc::new(5);
let handle = thread::spawn({
    let arc = Arc::clone(&arc);
    move || println!("{arc}")        // fine: Arc<i32> is Send
});
handle.join().unwrap();
```

```rust
// Opting in for a type built on raw pointers.
struct RawBuf { ptr: *mut u8, len: usize }

// SAFETY: RawBuf owns its allocation exclusively and has no thread-affine state.
unsafe impl Send for RawBuf {}
```

- Implementing `Send` or `Sync` by hand is `unsafe`. You're promising something the compiler can't check.
- A future is `Send` only if everything it keeps alive across an `.await` is `Send`. See question 25.

**Docs:** [`Send`](https://doc.rust-lang.org/std/marker/trait.Send.html) · [`Sync`](https://doc.rust-lang.org/std/marker/trait.Sync.html) · [Nomicon: Send and Sync](https://doc.rust-lang.org/nomicon/send-and-sync.html) · [Book: `Send` and `Sync`](https://doc.rust-lang.org/book/ch16-04-extensible-concurrency-sync-and-send.html)

### 18. When do you use `Arc<T>` vs `Arc<Mutex<T>>`?

`intermediate`

> **Short answer:** `Arc<T>` shares ownership across threads but only hands out `&T`, so the data is read-only. Add a `Mutex`, an `RwLock` or atomics when threads need to change the value. The bounds differ too. `Arc<T>` is `Send` and `Sync` only if `T: Send + Sync`. `Mutex<T>` is `Sync` as long as `T: Send`, so `Arc<Mutex<T>>` only needs `T: Send`. That's how you share a value that is `Send` but not `Sync`, such as anything with a `Cell` inside.

```rust
use std::sync::{Arc, Mutex};
use std::thread;

let config = Arc::new(String::from("prod"));   // read-only sharing: Arc alone
let hits = Arc::new(Mutex::new(0u64));         // shared mutation: Arc + Mutex

let workers: Vec<_> = (0..4)
    .map(|_| {
        let config = Arc::clone(&config);
        let hits = Arc::clone(&hits);
        thread::spawn(move || {
            assert_eq!(config.as_str(), "prod");
            *hits.lock().unwrap() += 1;        // guard dropped at the end of the statement
        })
    })
    .collect();

for w in workers {
    w.join().unwrap();
}
assert_eq!(*hits.lock().unwrap(), 4);
```

- A single counter or flag is better as an `AtomicU64` or `AtomicBool` than a `Mutex<u64>`.
- `RwLock` pays off when reads dominate and take a while. For short critical sections a `Mutex` is often faster.
- Keep critical sections short. Never hold a `std::sync::MutexGuard` across an `.await`. Question 25 explains why.
- `lock()` returns a `Result` because of poisoning: another thread panicked while it held the lock.
- For config that is read constantly and replaced as a whole, look at `arc-swap` or `RwLock<Arc<T>>`.

**Docs:** [`Arc`](https://doc.rust-lang.org/std/sync/struct.Arc.html) · [`Mutex`](https://doc.rust-lang.org/std/sync/struct.Mutex.html) · [`RwLock`](https://doc.rust-lang.org/std/sync/struct.RwLock.html) · [Book: shared-state concurrency](https://doc.rust-lang.org/book/ch16-03-shared-state.html)

### 19. Which patterns do you know for sharing state between threads or tasks?

`intermediate`

> **Short answer:** Shared memory behind a lock (`Arc<Mutex<T>>`, `Arc<RwLock<T>>`). Atomics for counters and flags. Message passing over channels. Actors, where one task owns the state and everyone else sends it messages. Scoped threads that borrow straight from the parent's stack. And `OnceLock` or `LazyLock` for globals that are initialized once.

| Pattern | Use it when | Tools |
|---|---|---|
| Lock + shared ownership | several threads read and write one structure | `Arc<Mutex<T>>`, `Arc<RwLock<T>>`, `parking_lot` |
| Atomics | single counters, flags, sequence numbers | `AtomicBool`, `AtomicUsize`, `AtomicU64` |
| Channels | producers hand work or results to consumers | `std::sync::mpsc`, `crossbeam-channel`, `tokio::sync::{mpsc, oneshot, broadcast, watch}` |
| Actor | state with complex invariants, all access through one owner | a task with an `mpsc` inbox and `oneshot` replies |
| Scoped threads | parallel work on data borrowed from the caller | `std::thread::scope` (Rust 1.63+), `rayon` |
| Lazy global | config, compiled regexes, clients created once | `OnceLock` (Rust 1.70+), `LazyLock` (Rust 1.80+) |
| Snapshot swap | read-mostly data replaced as a whole | `arc-swap`, `RwLock<Arc<T>>` |

```rust
// Scoped threads borrow `data` without Arc: the scope joins every thread before it returns.
let mut data = vec![1, 2, 3, 4];
let (left, right) = data.split_at_mut(2);
std::thread::scope(|s| {
    s.spawn(|| left.iter_mut().for_each(|x| *x *= 2));
    s.spawn(|| right.iter_mut().for_each(|x| *x *= 10));
});
assert_eq!(data, [2, 4, 30, 40]);
```

```rust
// Actor: the state lives in one task, so it needs no lock.
use tokio::sync::{mpsc, oneshot};

enum Cmd {
    Incr,
    Get(oneshot::Sender<u64>),
}

async fn counter_actor(mut inbox: mpsc::Receiver<Cmd>) {
    let mut count = 0;
    while let Some(cmd) = inbox.recv().await {
        match cmd {
            Cmd::Incr => count += 1,
            Cmd::Get(reply) => { let _ = reply.send(count); }
        }
    }
}
```

```mermaid
flowchart LR
  H1["handler task"] -- "Cmd::Incr" --> Q[("mpsc inbox")]
  H2["handler task"] -- "Cmd::Get(reply_tx)" --> Q
  Q --> A["actor task<br/>owns count"]
  A -- "reply over oneshot" --> H2
```

**Note: `OnceLock` vs `LazyLock`.** Both are thread-safe and both initialize a value exactly once. If several threads race on the first access, one runs the initializer and the others block until it's done. The difference is who supplies the initializer, and when.

- **`OnceLock<T>`** (Rust 1.70+) starts empty and carries no initializer. You supply the value at the access site: `get_or_init(|| ...)` fills it on first call, `set(v)` fills it once and returns `Err(v)` if it was already set, and `get()` returns `Option<&T>` so you can check whether it's filled. Use it when the value is only known at runtime, such as config parsed in `main`, or when different call sites might initialize it.
- **`LazyLock<T, F = fn() -> T>`** (Rust 1.80+) stores its initializer from the start, `LazyLock::new(|| ...)`, and runs it automatically on the first deref. You use it like a plain `static` value, with no `get_or_init` at each use. Use it when the value can always be computed the same way, such as a compiled regex, a lookup table or a default client. Its closure takes no arguments, so it can't receive runtime input.
- **Panics in the initializer:** with `OnceLock` the cell stays empty and a later call can try again. With `LazyLock` the lock is poisoned and every later access panics.
- **Relationship:** `LazyLock` is essentially a `OnceLock` plus the stored closure. The single-threaded versions are `OnceCell` and `LazyCell` in `std::cell`. Together they replace the `lazy_static` and `once_cell` crates.

```rust
use std::collections::HashMap;
use std::sync::{LazyLock, OnceLock};

// LazyLock: the initializer is fixed at the definition and runs on first use.
static COUNTRY_CODES: LazyLock<HashMap<&str, &str>> =
    LazyLock::new(|| HashMap::from([("HR", "Croatia"), ("AT", "Austria")]));

// OnceLock: starts empty, and main fills it with a value known only at runtime.
struct Config { db_url: String }
static CONFIG: OnceLock<Config> = OnceLock::new();

fn config() -> &'static Config {
    CONFIG.get().expect("config not initialized")
}

fn main() {
    let db_url = std::env::args().nth(1).unwrap_or_else(|| "postgres://localhost".into());
    assert!(CONFIG.set(Config { db_url }).is_ok(), "config set twice");

    println!("{}", COUNTRY_CODES["HR"]);   // first access runs the closure
    println!("{}", config().db_url);
}
```

**Short version:** `LazyLock` is `OnceLock` with the closure fixed at creation. Use `LazyLock` when the value always comes from the same closure, and `OnceLock` when the value is only known at runtime.

**Docs:** [`thread::scope`](https://doc.rust-lang.org/std/thread/fn.scope.html) · [`std::sync::atomic`](https://doc.rust-lang.org/std/sync/atomic/index.html) · [`std::sync::mpsc`](https://doc.rust-lang.org/std/sync/mpsc/index.html) · [`OnceLock`](https://doc.rust-lang.org/std/sync/struct.OnceLock.html) · [`LazyLock`](https://doc.rust-lang.org/std/sync/struct.LazyLock.html) · [Actors with Tokio](https://ryhl.io/blog/actors-with-tokio/)

## 4 · Async

### 20. What is a `Future`, and how does `async`/`await` work underneath?

`intermediate`

> **Short answer:** A `Future` is a value that produces its result later. The trait has one method, `poll`, which returns either `Poll::Ready(value)` or `Poll::Pending`. Before returning `Pending`, the future registers the task's `Waker` so the executor knows when to poll again. Futures are lazy and do nothing until an executor polls them. The compiler turns an `async fn` into a state machine: an enum with one variant per `.await` point, holding the locals that live across it. No thread and no heap allocation per future.

```rust
pub trait Future {
    type Output;
    fn poll(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output>;
}
```

```rust
async fn fetch_len(url: &str) -> usize {
    let body = http_get(url).await;    // await point 1
    let parsed = parse(body).await;    // await point 2
    parsed.len()
}

// The compiler generates roughly this enum, plus a poll() that steps through it:
enum FetchLen<'a> {
    Start { url: &'a str },
    WaitingGet { fut: HttpGet<'a> },
    WaitingParse { fut: Parse },
    Done,
}
```

```mermaid
stateDiagram-v2
  [*] --> Start
  Start --> WaitingGet: first poll
  WaitingGet --> WaitingGet: poll returns Pending
  WaitingGet --> WaitingParse: http_get ready
  WaitingParse --> WaitingParse: poll returns Pending
  WaitingParse --> Done: parse ready, return Ready(len)
  Done --> [*]
```

```mermaid
sequenceDiagram
  participant E as Executor
  participant F as Task (future)
  participant R as Reactor (epoll / kqueue / IOCP)
  E->>F: poll(cx)
  F->>R: register interest + cx.waker()
  F-->>E: Poll::Pending
  Note over E: runs other tasks
  R->>E: socket readable, waker.wake()
  E->>F: poll(cx) again
  F-->>E: Poll::Ready(value)
```

- `.await` means "poll the inner future, and if it's `Pending`, return `Pending` from my own `poll` too". That's how control climbs back up to the executor.
- The waker contract: only return `Pending` after arranging for `wake()` to be called. Otherwise the task hangs forever.
- The state machine can hold a reference to one of its own locals across an `.await`, which makes it self-referential. That's why `poll` takes `Pin<&mut Self>`, see question 21.
- `async` blocks and closures produce anonymous future types. To name or store one, box it: `Box::pin(fut)` coerces to `Pin<Box<dyn Future<Output = T> + Send>>` when the annotation asks for it and the future is `Send`.

**Docs:** [`Future`](https://doc.rust-lang.org/std/future/trait.Future.html) · [`std::task`](https://doc.rust-lang.org/std/task/index.html) · [Async book](https://rust-lang.github.io/async-book/) · [Tokio tutorial: async in depth](https://tokio.rs/tokio/tutorial/async)

### 21. How does `Pin` work, and why do we need it?

`advanced`

> **Short answer:** Some values must stay at the same address once they're in use, because they hold pointers into themselves. An `async fn` state machine that keeps a reference to its own local across an `.await` is the common case. `Pin<P>` wraps a pointer such as `Pin<&mut T>` or `Pin<Box<T>>`. For a `T` that is `!Unpin`, it stops safe code from getting a `&mut T`, so nobody can move the value out with `mem::swap` or `mem::replace`. The guarantee: once pinned, the value stays at that address until it's dropped.

```mermaid
flowchart LR
  subgraph BEFORE["future at address 0x1000"]
    B1["buf: [u8; 1024]"]
    B2["slice ptr = 0x1000"] -->|"points into"| B1
  end
  subgraph AFTER["same future moved to 0x2000"]
    A1["buf: [u8; 1024]"]
    A2["slice ptr = 0x1000"] -->|"dangling"| X["old memory at 0x1000"]
  end
  BEFORE -- "mem::swap or return by value" --> AFTER
```

```rust
use std::pin::pin;

async fn work() { /* ... */ }

let fut = pin!(work());          // stack pinning: Pin<&mut impl Future>, stuck in this frame
let boxed = Box::pin(work());    // heap pinning: Pin<Box<impl Future>>; the Box can move, the future can't
```

- You rarely use `Pin` directly because `.await` pins for you. It shows up when you poll a future by reference (`select!` in a loop, question 26), keep futures in a struct, or implement `Future` or `Stream` by hand.
- Getting a `&mut T` back out of a `Pin<&mut T>` needs `T: Unpin` (`Pin::get_mut`) or `unsafe` (`get_unchecked_mut`).
- Pin projection, going from a pinned struct to a pinned field, is easy to get wrong by hand. Use `pin-project-lite`.

**Docs:** [`std::pin`](https://doc.rust-lang.org/std/pin/index.html) · [`pin!`](https://doc.rust-lang.org/std/pin/macro.pin.html) · [`Pin`](https://doc.rust-lang.org/std/pin/struct.Pin.html) · [without.boats: Pin](https://without.boats/blog/pin/)

### 22. What do `Unpin` and `!Unpin` mean?

`advanced`

> **Short answer:** `Unpin` means moving the value is fine even after it's been pinned, so `Pin<&mut T>` behaves exactly like `&mut T`. Almost every type is `Unpin` automatically. The `!Unpin` types rely on the pinning guarantee: futures from `async fn` and `async {}` blocks, and anything with a `PhantomPinned` field. You have to pin them with `Box::pin` or `pin!` before using an API that polls them by reference, such as `&mut fut` in `select!`.

```rust
use std::future::Future;

fn poll_by_ref<F: Future + Unpin>(_fut: &mut F) {}

let mut fut = async { 42 };      // !Unpin
// poll_by_ref(&mut fut);        // error[E0277]: `{async block}` cannot be unpinned
let mut fut = Box::pin(fut);     // Pin<Box<_>> is Unpin and is still a Future
poll_by_ref(&mut fut);           // fine
```

- `Unpin` says nothing about whether a value is pinned right now. It says pinning has no effect on it.
- Being `!Unpin` costs nothing until you pin. You can move a `!Unpin` future around freely before its first poll.

**Docs:** [`Unpin`](https://doc.rust-lang.org/std/marker/trait.Unpin.html) · [`PhantomPinned`](https://doc.rust-lang.org/std/marker/struct.PhantomPinned.html) · [`std::pin`](https://doc.rust-lang.org/std/pin/index.html)

### 23. Tokio vs std async: what does Tokio add, and why is it so popular?

`basic`

> **Short answer:** The standard library gives you the language side of async: `async`/`await` syntax, the `Future` trait and `Waker`. It ships no executor, so nothing polls your futures, and no async I/O or timers. Its concurrency tool is `std::thread`, one OS thread per task, each with its own stack (2 MiB by default for spawned threads), scheduled by the OS. Tokio is the engine: a work-stealing scheduler, an I/O reactor on epoll, kqueue or IOCP, timers, async I/O and async sync primitives. The main benefit is that huge numbers of concurrent I/O-bound tasks run on a few OS threads, because a task waiting on the network holds no thread. It's popular because the networking ecosystem standardized on it.

| | std only | Tokio |
|---|---|---|
| Runs futures | no executor; you'd hand-write a `block_on` | multi-threaded work-stealing scheduler, or `current_thread` |
| Unit of concurrency | OS thread, own stack, OS-scheduled | task: a heap-allocated state machine, scheduled in user space |
| Practical scale | thousands of threads | millions of tasks |
| I/O | blocking `std::net`, `std::fs` | async TCP, UDP, Unix sockets, processes, signals; `fs` runs on a blocking pool |
| Waiting on I/O | the thread is blocked | the task is parked, and the reactor wakes it when the socket is ready |
| Timers | `thread::sleep` blocks the thread | `sleep`, `timeout`, `interval` |
| Sync primitives | `Mutex`, `RwLock`, `mpsc`, `Condvar` (they block) | async `Mutex`, `RwLock`, `Semaphore`, `mpsc`, `oneshot`, `broadcast`, `watch` (they `.await`) |
| Blocking or CPU-heavy work | just run it | send it to `spawn_blocking` or `rayon` |

A task is your `async` state machine in one heap allocation, together with its scheduling state, a reference count and a slot for the output. These methods drive it:

- **`Future::poll(self: Pin<&mut Self>, cx)`** advances the state machine to its next `.await` and returns `Ready(output)` or `Pending`. It's the only way a future makes progress.
- **`Context::waker()`** hands the future a `Waker` for its task, so a leaf future (a socket read, a timer) can tell the runtime when it's worth polling again.
- **`Waker::clone()`** gives the reactor or timer its own copy of that waker to keep while the task waits.
- **`Waker::wake()` / `wake_by_ref()`** puts the task back on a run queue so a worker polls it again. The reactor or timer calls it when the event arrives.
- **`Drop` on the future** cancels the task. It runs the destructors of whatever locals are alive at the current `.await`, see question 26.
- **`JoinHandle`** is itself a future that resolves to the task's output, and `JoinHandle::abort()` cancels the task from outside.
- **`RawWakerVTable`** (`clone`, `wake`, `wake_by_ref`, `drop`) is how a runtime implements `Waker`. In Tokio those functions update the task's reference count and schedule it.

```mermaid
stateDiagram-v2
  [*] --> Scheduled: tokio spawn allocates the task
  Scheduled --> Running: a worker takes it off the run queue
  Running --> Idle: poll returns Pending, waker handed to reactor or timer
  Idle --> Scheduled: event arrives, reactor calls wake
  Running --> Complete: poll returns Ready, output stored in the task
  Running --> Scheduled: budget used up, task yields
  Idle --> Cancelled: abort or runtime shutdown
  Scheduled --> Cancelled: abort or runtime shutdown
  Complete --> [*]: JoinHandle reads the output, memory freed
  Cancelled --> [*]: future dropped, locals destroyed
```

- **Scheduled:** the task waits on a run queue. Polling it now would make progress.
- **Running:** a worker thread is inside `poll`, so no other thread can touch this task.
- **Idle:** the task holds no thread and costs only its heap memory. A waker held by the reactor or a timer is its only way back.
- **Complete / Cancelled:** the future has been dropped. The allocation lives until the last reference (the `JoinHandle` or a leftover waker) goes away.

```rust
// std: one OS thread per connection
for stream in std::net::TcpListener::bind("0.0.0.0:8080")?.incoming() {
    let stream = stream?;
    std::thread::spawn(move || handle_blocking(stream));   // blocks this thread on every read
}

// Tokio: one cheap task per connection, a few worker threads in total
#[tokio::main]
async fn main() -> std::io::Result<()> {
    let listener = tokio::net::TcpListener::bind("0.0.0.0:8080").await?;
    loop {
        let (stream, _) = listener.accept().await?;
        tokio::spawn(async move { handle(stream).await });   // parked, not blocking, while it waits
    }
}
```

Why it's so popular:

- **First mature runtime.** It became the de facto standard early and runs in production at large scale.
- **Ecosystem.** hyper, axum, tonic, reqwest, tower and sqlx are built on it.
- **Network effect.** Many libraries depend on Tokio's I/O types directly, so picking it keeps them compatible. The main alternative, async-std, has been discontinued.
- **All in one place.** Runtime, I/O, timers and sync primitives, plus tooling such as `tracing` and `tokio-console`.

Follow-ups and caveats:

- Tokio doesn't make CPU-bound work faster. Async helps when tasks spend most of their time waiting.
- Scheduling is cooperative. Blocking inside a task stalls its worker thread. That includes `std::thread::sleep`, blocking I/O, and long compute (question 24).
- `tokio::spawn` on the multi-threaded runtime needs `Send + 'static` futures (question 25).
- For a few dozen connections, plain threads are simpler and fine. Async also brings function colouring and harder debugging.

**Docs:** [`std::future`](https://doc.rust-lang.org/std/future/index.html) · [`std::thread`](https://doc.rust-lang.org/std/thread/index.html) · [Tokio tutorial](https://tokio.rs/tokio/tutorial) · [When not to use Tokio](https://tokio.rs/tokio/tutorial#when-not-to-use-tokio) · [Async book](https://rust-lang.github.io/async-book/)

### 24. How does the Tokio runtime work? What about the multi-threaded flavor?

`intermediate`

> **Short answer:** Tokio is a scheduler plus drivers. The scheduler polls tasks, which are the top-level futures you hand to `spawn`. The drivers are an I/O reactor on epoll, kqueue or IOCP (through `mio`) and a timer wheel. When a task returns `Pending`, the reactor calls its waker once the socket or timer is ready, and the task goes back on a run queue. The `current_thread` flavor runs everything on one thread. The `multi_thread` flavor, the default for `#[tokio::main]`, runs one worker per CPU core, each with its own run queue. An idle worker steals half of a busy worker's queue, so load balances itself.

```mermaid
flowchart LR
  SP["tokio::spawn inside a worker"] --> LQ1
  EXT["spawn from outside the runtime"] --> INJ[("global inject queue")]
  subgraph W1["worker thread 1"]
    LQ1[("LIFO slot + local queue")] --> P1["poll task"]
  end
  subgraph W2["worker thread 2, idle"]
    LQ2[("LIFO slot + local queue")] --> P2["poll task"]
  end
  INJ --> LQ1
  INJ --> LQ2
  LQ1 -. "work stealing: take half" .-> LQ2
  P1 -- "Pending: waker registered" --> DRV["I/O driver + timers"]
  DRV -- "ready: wake(), re-queue" --> LQ1
  P1 -- "spawn_blocking" --> BP["blocking thread pool"]
```

- Scheduling is cooperative: a task only gives up the thread at an `.await`. A long CPU loop or a blocking call stalls every other task on that worker. That covers `std::thread::sleep`, sync file or DB I/O, and heavy compute. Move that work to `spawn_blocking` or `rayon`.
- Tokio gives each task a budget of about 128 resource operations per poll. Once it's used up, resources return `Pending` anyway to force a yield, so one busy task can't starve the rest.
- A task spawned or woken from a worker thread goes into that worker's LIFO slot, so it runs next while its data is still in cache. The task it displaces moves to the local queue, which holds 256 tasks and spills into the global inject queue.

**Docs:** [`tokio::runtime`](https://docs.rs/tokio/latest/tokio/runtime/index.html) · [Making the Tokio scheduler 10x faster](https://tokio.rs/blog/2019-10-scheduler) · [Tokio tutorial](https://tokio.rs/tokio/tutorial) · [Async: what is blocking?](https://ryhl.io/blog/async-what-is-blocking/)

### 25. Why must a future be `Send` and `'static` to be spawned on Tokio?

`intermediate`

> **Short answer:** On the multi-threaded runtime a task can pause on one worker and resume on another, because of work stealing. So the whole future has to be `Send`, including everything it holds across `.await` points. It has to be `'static` because the task can outlive the function that spawned it. Futures that aren't `Send` go on a `LocalSet` with `spawn_local`, which keeps them on one thread.

**Worker vs task:**

- **Worker:** an OS thread owned by the runtime, about one per CPU core. It loops: take a task off a run queue, poll it, repeat. Workers are few and live as long as the runtime.
- **Task:** a unit of work you create with `tokio::spawn`. It's a future on the heap with no thread or stack of its own. Tasks are many (thousands to millions) and live until the future finishes or is cancelled.
- **How they relate:** workers run tasks, like CPU cores run OS threads. A task only occupies a worker while it's inside `poll`. At an `.await` that returns `Pending` it frees the worker, and when it's woken, any worker can poll it next. That move between threads is why the future has to be `Send`.

```rust
use std::rc::Rc;

async fn not_send() {
    let rc = Rc::new(1);
    tokio::task::yield_now().await;   // `rc` is alive across this await
    println!("{rc}");
}
// tokio::spawn(not_send());  // error: future cannot be sent between threads safely

async fn is_send() {
    {
        let rc = Rc::new(1);
        println!("{rc}");
    }                                  // dropped before the await
    tokio::task::yield_now().await;
}
// tokio::spawn(is_send());   // fine
```

```rust
// Same trap with a std Mutex: its guard is !Send.
async fn record(stats: Arc<std::sync::Mutex<Stats>>) {
    {
        let mut s = stats.lock().unwrap();
        s.requests += 1;
    }                  // guard dropped before the await
    flush().await;
}
```

- If the lock really has to be held across an `.await`, use `tokio::sync::Mutex`, whose guard is `Send`. Otherwise prefer `std::sync::Mutex` with short critical sections. It's faster.
- In practice `'static` means you `move` owned data or `Arc` clones into the task, not references.
- The compiler error names the exact variable: "has type `Rc<i32>` which is not `Send` ... await occurs here, with `rc` maybe used later".

**Docs:** [`tokio::spawn`](https://docs.rs/tokio/latest/tokio/task/fn.spawn.html) · [`LocalSet`](https://docs.rs/tokio/latest/tokio/task/struct.LocalSet.html) · [Tokio tutorial: spawning and the Send bound](https://tokio.rs/tokio/tutorial/spawning) · [Tokio tutorial: shared state](https://tokio.rs/tokio/tutorial/shared-state)

### 26. What is async cancellation? What is cancellation safety, and when does it matter?

`advanced`

> **Short answer:** Dropping a future cancels it. Nobody polls it again, its locals are dropped, and the work stops at whichever `.await` it last reached. A future is cancellation safe if dropping it before completion loses no data, so you can drop it, create it again, and continue. It matters wherever futures race: `tokio::select!` drops the losing branches, `timeout` drops the inner future, and inside a loop this happens on every iteration.

```mermaid
sequenceDiagram
  participant L as loop + select!
  participant R as read_exact(&mut buf)
  participant T as tick.tick()
  L->>R: poll
  R-->>L: Pending (8 of 16 bytes read)
  L->>T: poll
  T-->>L: Ready
  L-xR: drop the read future
  Note over R: the 8 bytes are gone from the socket
  L->>R: next iteration: a new read_exact starts from zero
```

```rust
// Bug: a new `sleep` every iteration. While messages keep arriving,
// the 30 s deadline never fires, because each drop throws away the elapsed time.
loop {
    tokio::select! {
        _ = tokio::time::sleep(Duration::from_secs(30)) => break,
        Some(msg) = rx.recv() => handle(msg),   // recv() is cancel safe
    }
}

// Fix: create the future once, pin it, poll it by reference.
let deadline = tokio::time::sleep(Duration::from_secs(30));
tokio::pin!(deadline);
loop {
    tokio::select! {
        _ = &mut deadline => break,
        Some(msg) = rx.recv() => handle(msg),
    }
}
```

| Cancel safe, nothing lost | Not cancel safe |
|---|---|
| `mpsc::Receiver::recv`, `broadcast::Receiver::recv`, `watch::Receiver::changed` | `AsyncReadExt::read_exact`, `read_to_end`, `read_to_string`: partial reads are lost |
| `AsyncReadExt::read`, `read_buf`, `AsyncWriteExt::write` | `AsyncWriteExt::write_all`: you don't know how much was written |
| `TcpListener::accept` | `mpsc::Sender::send`: the message moved into the future is dropped. Call `reserve()` first |
| `StreamExt::next` | `Mutex::lock`, `Semaphore::acquire`: no data lost, but you lose your place in the fair queue |

- Cancellation only happens at `.await` points, but any `.await` can turn out to be the last one. Code that must finish, like "debit, then credit", shouldn't rely on not being dropped. Spawn it as its own task, or make it transactional or idempotent.
- Dropping a `JoinHandle` does not cancel the spawned task. Call `abort()` for that. Dropping a plain future does cancel it.
- For graceful shutdown, pass a `CancellationToken` from `tokio-util` and check it at safe points.

**Docs:** [`tokio::select!`: cancellation safety](https://docs.rs/tokio/latest/tokio/macro.select.html#cancellation-safety) · [Tokio tutorial: select](https://tokio.rs/tokio/tutorial/select) · [`CancellationToken`](https://docs.rs/tokio-util/latest/tokio_util/sync/struct.CancellationToken.html) · [Oxide RFD 400: dealing with cancel safety](https://rfd.shared.oxide.computer/rfd/400)

## 5 · Unsafe and soundness

### 27. What is "safety" in Rust? How does it relate to the `unsafe` keyword?

`intermediate`

> **Short answer:** Safe Rust guarantees no undefined behaviour. That means no use-after-free, no dangling or null references, no out-of-bounds access, no data races and no invalid values. `unsafe` doesn't switch the checks off. It unlocks a few extra operations whose rules the compiler can't verify, and makes you responsible for those rules. The goal is small `unsafe` blocks wrapped in a safe API that upholds the rules for every caller.

The five classic operations that need `unsafe`:

1. Dereference a raw pointer, `*const T` or `*mut T`.
2. Call an `unsafe fn`. FFI functions declared in `extern` blocks count here.
3. Implement an `unsafe trait` such as `Send`, `Sync` or `GlobalAlloc`.
4. Read or write a `static mut`.
5. Read a field of a `union`.

```rust
/// Returns the first element without a bounds check.
///
/// # Safety
/// `v` must not be empty.
unsafe fn first_unchecked(v: &[u32]) -> u32 {
    // SAFETY: the caller guarantees that `v` is not empty.
    unsafe { *v.get_unchecked(0) }
}

pub fn first(v: &[u32]) -> Option<u32> {
    if v.is_empty() {
        return None;
    }
    // SAFETY: we just checked that `v` is not empty.
    Some(unsafe { first_unchecked(v) })
}
```

- Safety covers memory safety and thread safety, since data races are UB. It does not cover deadlocks, memory leaks, integer overflow or logic bugs. Overflow is defined behaviour: a panic in debug builds, wrapping in release.
- Type checking, borrow checking and bounds checks on safe operations still apply inside an `unsafe` block.
- Conventions: a `# Safety` doc section on every `unsafe fn`, a `// SAFETY:` comment on every `unsafe` block.
- Edition 2024 tightened this. The body of an `unsafe fn` is no longer an implicit unsafe block (`unsafe_op_in_unsafe_fn` warns), `extern` blocks are written `unsafe extern`, and some attributes are written `#[unsafe(no_mangle)]`.
- Run unsafe code under Miri, `cargo +nightly miri test`, to catch UB that tests miss.

**Docs:** [Book: unsafe Rust](https://doc.rust-lang.org/book/ch20-01-unsafe-rust.html) · [`unsafe` keyword](https://doc.rust-lang.org/std/keyword.unsafe.html) · [Reference: unsafety](https://doc.rust-lang.org/reference/unsafety.html) · [Rustonomicon](https://doc.rust-lang.org/nomicon/) · [Miri](https://github.com/rust-lang/miri)

### 28. What is soundness? What makes an API unsound?

`advanced`

> **Short answer:** A safe API is sound if no safe code can cause UB through it, with any inputs and in any call order. If some sequence of safe calls triggers UB, the API is unsound, even if no caller does that today. Unsoundness is always a bug in the API and the unsafe code behind it, never in the safe code that called it.

```rust
pub struct Buf { data: Vec<u8> }

impl Buf {
    // UNSOUND: a safe fn, but `i >= len` reads out of bounds. Safe code can trigger UB.
    pub fn get(&self, i: usize) -> u8 {
        unsafe { *self.data.get_unchecked(i) }
    }

    // Sound alternatives: check the index, e.g. `self.data.get(i).copied()`,
    // or mark the fn `unsafe` and document the precondition under `# Safety`.
}
```

- Soundness is about possible misuse, not observed crashes. A function that every current caller uses correctly is still unsound if misuse is possible.
- Typical causes: unchecked indices or lengths that come from safe input, a wrong `unsafe impl Send/Sync`, handing out two `&mut` to the same data, relying on `Drop` running, trusting a safe trait impl like `Ord`, `Hash` or `Iterator::size_hint` to be correct.
- Crates that don't need unsafe can set `#![forbid(unsafe_code)]`. `cargo audit` checks dependencies against the RustSec advisory database, which tracks soundness bugs.

**Docs:** [Nomicon: how safe and unsafe interact](https://doc.rust-lang.org/nomicon/safe-unsafe-meaning.html) · [Unsafe Code Guidelines glossary](https://rust-lang.github.io/unsafe-code-guidelines/glossary.html) · [Ralf Jung: two kinds of invariants](https://www.ralfj.de/blog/2018/08/22/two-kinds-of-invariants.html)

### 29. What is undefined behaviour? When can it happen in Rust?

`advanced`

> **Short answer:** UB means breaking a rule that the compiler assumes always holds. The optimizer builds on those assumptions, so once UB happens the program can do anything: crash, seem to work, or quietly corrupt data. The result can change with the compiler version or the optimization level. Safe Rust can't cause UB. Unsafe code that breaks the rules can.

Examples from the Reference list:

- Dereferencing a dangling or misaligned pointer: use-after-free, out-of-bounds access.
- A data race: unsynchronized access from two threads where at least one writes.
- Breaking the aliasing rules. Mutating through a `&T` outside an `UnsafeCell`, or two live `&mut` to the same data. Casting `&T` to `*const T` to `*mut T` and writing through it does exactly that.
- Producing an invalid value, even one that is never read: a `bool` that isn't 0 or 1, a `char` outside the Unicode scalar range, an enum with an unknown discriminant, a null or dangling `&T` or `Box<T>`.
- Reading uninitialized memory as an integer, float or pointer. Use `MaybeUninit` for memory you fill in later.

On top of the language rules, std documents preconditions for its `unsafe fn`s. `get_unchecked` out of bounds is UB by std's docs. `String::from_utf8_unchecked` with bytes that aren't UTF-8 is "library UB": the language doesn't break on the spot, but every safe `str` function after it may.

```rust
let b: bool = unsafe { std::mem::transmute(2u8) };   // UB: invalid bool, even if never read

// rustc rejects this obvious form (deny-by-default lint).
// The UB is the same when the cast is hidden behind a few function calls.
#[allow(invalid_reference_casting)]
fn write_through_shared(x: &u8) {
    let p = x as *const u8 as *mut u8;
    unsafe { *p = 6 };                                // UB: writing through a pointer derived from &T
}
```

Often mistaken for UB, but defined in Rust: integer overflow, memory leaks (`Box::leak`, `mem::forget`), deadlocks, panics, and race conditions that are logic bugs rather than data races.

**Docs:** [Reference: behavior considered undefined](https://doc.rust-lang.org/reference/behavior-considered-undefined.html) · [Nomicon: what unsafe can do](https://doc.rust-lang.org/nomicon/what-unsafe-does.html) · [`MaybeUninit`](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html) · [Miri](https://github.com/rust-lang/miri)

### 30. What is variance, and what is `PhantomData` for?

`advanced`

> **Short answer:** Variance decides when a type with a longer lifetime can stand in for one with a shorter lifetime. `&'a T` is covariant, so a `&'static str` works where a `&'a str` is expected. `&'a mut T` is invariant in `T`, otherwise you could write a short-lived reference into a long-lived slot. `fn(T)` is contravariant in `T`. `PhantomData<X>` tells the compiler "treat this type as if it contains an `X`". You need it when a generic parameter or lifetime doesn't appear in any field, typically in types built on raw pointers. It fixes the variance, the drop check, and the auto traits `Send` and `Sync`.

```rust
use std::marker::PhantomData;

struct Slice<'a, T> {
    ptr: *const T,
    len: usize,
    _borrow: PhantomData<&'a T>,   // acts like it borrows T for 'a: covariant, can't outlive 'a
}
```

Why `&mut T` has to be invariant:

```rust
fn overwrite<'a>(slot: &mut &'a str, short: &'a str) {
    *slot = short;
}

let mut long: &'static str = "static";
{
    let s = String::from("short-lived");
    overwrite(&mut long, &s);   // error[E0597]: `s` does not live long enough
}
println!("{long}");             // if this compiled, `long` would point to freed memory
```

- This mostly matters when writing unsafe containers or APIs with lifetimes.
- `PhantomData<*const ()>` is a quick way to make a type `!Send` and `!Sync`.

**Docs:** [Nomicon: subtyping and variance](https://doc.rust-lang.org/nomicon/subtyping.html) · [`PhantomData`](https://doc.rust-lang.org/std/marker/struct.PhantomData.html) · [Nomicon: PhantomData](https://doc.rust-lang.org/nomicon/phantom-data.html)

## 6 · Build pipeline and macros

### 31. What happens when you run `cargo build`?

`intermediate`

> **Short answer:** Cargo resolves the dependency graph from `Cargo.lock`, then runs `rustc` once per crate, leaves first and in parallel where the graph allows. Build scripts and proc macros are compiled for the host machine and run first. Inside `rustc` each crate goes from tokens to an AST (macros expanded, names resolved), then to HIR (type checking, trait solving), then to MIR (borrow checking, optimizations), then through monomorphization and LLVM to machine code, one object file per codegen unit. Finally the linker combines the object files and `.rlib`s into a binary.

What Cargo does:

```mermaid
flowchart LR
  M["Cargo.toml<br/>Cargo.lock"] --> RES["resolve versions<br/>unify features"]
  RES --> HOST["host builds first<br/>build.rs, proc-macro crates"]
  RES --> RC["rustc once per crate<br/>in parallel, leaves first"]
  HOST -- "generated code,<br/>macros to load" --> RC
  RC -- ".rlib + .rmeta<br/>per crate" --> LINK["linker: cc / lld<br/>optional LTO"]
  LINK --> BIN["binary"]
```

What each `rustc` invocation does with one crate:

```mermaid
flowchart LR
  SRC[".rs"] --> TOK["TokenStream"] --> AST["AST<br/>macros expanded,<br/>names resolved"] --> HIR["HIR<br/>type check,<br/>trait solving"] --> THIR["THIR<br/>match and<br/>unsafety checks"] --> MIR["MIR<br/>borrow check,<br/>const eval"] --> MONO["monomorphize"] --> LLVM["LLVM IR<br/>per codegen unit"] --> OBJ[".o"]
```

- Pipelining: a crate can start compiling as soon as its dependencies' metadata (`.rmeta`) is ready, before their codegen is done.
- Incremental compilation, on by default in the dev profile, caches query results in `target/`. Unchanged functions aren't checked or generated again.
- Time usually goes into LLVM codegen and linking, driven by monomorphization. `cargo build --timings` shows the crate graph over time, and `cargo llvm-lines` shows which generic functions expand the most.
- Feature unification: Cargo builds each dependency once with the union of all features requested anywhere in the build. Adding one crate can change how another is compiled, and `cargo build -p a` vs `-p b` can trigger rebuilds when the feature sets differ. Resolver 2 keeps host-only and dev-only features separate.
- Profiles set `opt-level`, `debug`, `lto`, `codegen-units` and `panic`.

**Docs:** [rustc dev guide: overview of the compiler](https://rustc-dev-guide.rust-lang.org/overview.html) · [Cargo: build cache](https://doc.rust-lang.org/cargo/reference/build-cache.html) · [Cargo: feature unification](https://doc.rust-lang.org/cargo/reference/features.html#feature-unification) · [Cargo: profiles](https://doc.rust-lang.org/cargo/reference/profiles.html) · [Cargo: `--timings`](https://doc.rust-lang.org/cargo/reference/timings.html)

### 32. What is `build.rs`? Have you used it?

`intermediate`

> **Short answer:** A build script. It's a small Rust program that Cargo compiles and runs on the host before compiling the package. Typical jobs are generating code (protobuf with `prost-build` or `tonic-build`, FFI bindings with `bindgen`), compiling and linking C code with `cc`, finding system libraries with `pkg-config`, and setting `cfg` flags or environment variables. It talks to Cargo by printing `cargo::` lines on stdout, and writes generated files into `OUT_DIR`.

```rust
// build.rs
fn main() {
    // Without this, the script reruns whenever any file in the package changes.
    println!("cargo::rerun-if-changed=proto/api.proto");
    prost_build::compile_protos(&["proto/api.proto"], &["proto/"]).unwrap();   // writes to OUT_DIR
}
```

```rust
// src/lib.rs
pub mod api {
    include!(concat!(env!("OUT_DIR"), "/api.rs"));
}
```

| Directive | Effect |
|---|---|
| `cargo::rerun-if-changed=PATH` | rerun only when this file or directory changes |
| `cargo::rerun-if-env-changed=VAR` | rerun when this env var changes |
| `cargo::rustc-link-lib=ssl`, `cargo::rustc-link-search=PATH` | link a native library |
| `cargo::rustc-cfg=has_x` | enables `#[cfg(has_x)]`. Declare it with `cargo::rustc-check-cfg` |
| `cargo::rustc-env=GIT_SHA=...` | sets an env var that code reads with `env!()` |
| `cargo::warning=...` | prints a warning during the build |

- The `cargo::` prefix needs Cargo 1.77 or newer. Older scripts use `cargo:`.
- Pitfalls: without `rerun-if-changed` the script reruns on every source change. The script runs on the host, so cross-compiling has to read the `TARGET` and `CARGO_CFG_TARGET_*` env vars instead of using `cfg!`. A slow script, like a vendored C library build, sits on the critical path of every clean build.
- A build script runs arbitrary code at build time, so it's part of the supply-chain attack surface.

**Docs:** [Cargo: build scripts](https://doc.rust-lang.org/cargo/reference/build-scripts.html) · [Cargo: build script examples](https://doc.rust-lang.org/cargo/reference/build-script-examples.html) · [Cargo: env vars for build scripts](https://doc.rust-lang.org/cargo/reference/environment-variables.html#environment-variables-cargo-sets-for-build-scripts)

### 33. Declarative vs procedural macros: how does a proc macro get from a `TokenStream` to compiled code?

`advanced`

> **Short answer:** A `macro_rules!` macro matches token patterns and fills in a template. A procedural macro is a Rust function in a separate `proc-macro` crate. Cargo compiles that crate for the host, and `rustc` loads it and calls it during macro expansion. The function receives a `TokenStream` and returns a new one. Usually you parse the input into a syntax tree with `syn` and generate the output with `quote!`. The compiler splices the output into the AST, and from there it goes through name resolution, type checking, borrow checking and codegen like hand-written code.

```mermaid
flowchart LR
  subgraph USER["your crate"]
    S["#[derive(Serialize)]<br/>struct User { .. }"] --> L["lexer<br/>TokenStream"]
  end
  subgraph PM["serde_derive: proc-macro crate, built for the host, loaded by rustc"]
    direction TB
    IN["proc_macro::TokenStream"] --> P["syn::parse<br/>DeriveInput: ident, generics, fields, attrs"]
    P --> G["quote! { impl Serialize for User { .. } }"]
    G --> OUT["TokenStream with new items"]
  end
  L -- "input tokens" --> IN
  OUT -- "expanded tokens" --> SPLICE["spliced into the AST<br/>derive output goes after the item"]
  SPLICE --> REST["name resolution, HIR, type check,<br/>MIR borrow check, codegen"]
```

| Kind | Declared with | Example | Effect on the input |
|---|---|---|---|
| Derive | `#[proc_macro_derive(Name)]` | `#[derive(Serialize)]` | can't change it, only adds new items |
| Attribute | `#[proc_macro_attribute]` | `#[tokio::main]`, `#[tracing::instrument]` | replaces the item |
| Function-like | `#[proc_macro]` | `sqlx::query!(...)` | replaces the invocation |

```rust
// my_derive/src/lib.rs, with `[lib] proc-macro = true` in Cargo.toml
use proc_macro::TokenStream;
use quote::quote;
use syn::{parse_macro_input, DeriveInput};

#[proc_macro_derive(Describe)]
pub fn describe(input: TokenStream) -> TokenStream {
    let ast = parse_macro_input!(input as DeriveInput);   // tokens -> syntax tree
    let name = &ast.ident;
    let (impl_generics, ty_generics, where_clause) = ast.generics.split_for_impl();
    quote! {                                              // syntax tree -> tokens
        impl #impl_generics #name #ty_generics #where_clause {
            pub fn describe() -> &'static str { stringify!(#name) }
        }
    }
    .into()
}
```

- A proc macro only sees tokens, never types. `syn` knows a field is written `Vec<String>`, not what `Vec` resolves to. Anything type-aware has to be emitted as code the compiler checks later, such as trait bounds or `const _: () = assert!(...)`.
- Hygiene: locals in `macro_rules!` can't clash with the caller's variables. Proc macro output uses `Span::call_site()` by default, which is unhygienic, so generated code should use absolute paths like `::core::result::Result` and `::serde::Serialize`.
- Errors: return `syn::Error::new_spanned(node, "message").to_compile_error()` so the error points at the user's code, not at the macro.
- `syn` and `quote` work on `proc_macro2` types. Those also work outside the compiler, which makes macro logic unit-testable.
- Cost: the proc-macro crate and `syn` must compile before your crate does, and expansion runs on every build. `cargo expand` prints the generated code.
- `macro_rules!` fragment specifiers to know: `$x:expr`, `$t:ty`, `$i:ident`, `$($rest:tt)*`.

**Docs:** [Reference: procedural macros](https://doc.rust-lang.org/reference/procedural-macros.html) · [Reference: macros by example](https://doc.rust-lang.org/reference/macros-by-example.html) · [Book: macros](https://doc.rust-lang.org/book/ch20-05-macros.html) · [`syn`](https://docs.rs/syn) · [`quote`](https://docs.rs/quote) · [proc-macro workshop](https://github.com/dtolnay/proc-macro-workshop) · [rustc dev guide: macro expansion](https://rustc-dev-guide.rust-lang.org/macro-expansion.html) · [cargo-expand](https://github.com/dtolnay/cargo-expand)

### 34. How do Serde's derive macros work? When would you write a custom `Deserialize`?

`intermediate`

> **Short answer:** `#[derive(Serialize, Deserialize)]` is a derive proc macro (question 33) that generates trait impls at compile time. There's no runtime reflection. Serde separates data structures from formats through a small data model of 29 types: bool, integers, string, seq, map, struct, enum variants and so on. Your type's `Serialize` impl calls methods on a `Serializer`, and each format crate (`serde_json`, `bincode`, `toml`) implements `Serializer` and `Deserializer`. N types and M formats need N + M impls instead of N × M.

```rust
// #[derive(Serialize)] on this struct ...
struct User { id: u64, name: String }

// ... expands to roughly this impl:
use serde::ser::{Serialize, SerializeStruct, Serializer};

impl Serialize for User {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let mut st = s.serialize_struct("User", 2)?;
        st.serialize_field("id", &self.id)?;
        st.serialize_field("name", &self.name)?;
        st.end()
    }
}
```

```mermaid
flowchart LR
  T["your type<br/>derived Serialize impl"] -- "serialize_struct, serialize_field" --> DM["Serde data model<br/>29 types"]
  DM -- "Serializer impl" --> F1["serde_json: JSON text"]
  DM -- "Serializer impl" --> F2["bincode: bytes"]
  DM -- "Serializer impl" --> F3["toml: TOML text"]
```

Deserialize runs the other way through the visitor pattern. The format calls `visit_map` or `visit_seq` on a generated `Visitor`, and the generated code matches field names.

**Follow-up: when would you use `#[serde(with)]`, `deserialize_with`, `try_from` or a manual `impl Deserialize` instead of the plain derive?**

When the wire format doesn't match the Rust type, or the value needs validation on the way in:

- A different representation. Timestamps as Unix seconds use `#[serde(with = "chrono::serde::ts_seconds")]`. A `time::OffsetDateTime` read from RFC 3339 needs `#[serde(with = "time::serde::rfc3339")]`, because `time` uses its own format by default. A `chrono::DateTime<Utc>` already reads RFC 3339 without any attribute.
- Numbers sent as strings (`"8080"`), a field that is either a string or a list, legacy shapes.
- Validation. With `#[serde(try_from = "RawType")]`, invalid input fails during parsing, so an invalid value can never be constructed ("parse, don't validate").
- Performance. Zero-copy fields that borrow from the input: `&'a str` and `&'a [u8]` borrow on their own, `Cow<'a, str>` needs `#[serde(borrow)]`. Or streaming a huge sequence without building a `Vec`.

```rust
#[derive(Deserialize)]
struct Event {
    #[serde(with = "time::serde::rfc3339")]
    created_at: time::OffsetDateTime,    // "2025-12-10T09:00:00Z"
    #[serde(deserialize_with = "u16_from_str")]
    port: u16,                           // the API sends "8080"
}

fn u16_from_str<'de, D: Deserializer<'de>>(d: D) -> Result<u16, D::Error> {
    let s = String::deserialize(d)?;
    s.parse().map_err(serde::de::Error::custom)
}

#[derive(Deserialize)]
#[serde(try_from = "String")]
struct Email(String);

impl TryFrom<String> for Email {
    type Error = String;
    fn try_from(s: String) -> Result<Self, Self::Error> {
        if s.contains('@') { Ok(Email(s)) } else { Err(format!("invalid email: {s}")) }
    }
}
```

**Docs:** [Serde data model](https://serde.rs/data-model.html) · [Serde field attributes](https://serde.rs/field-attrs.html) · [Serde container attributes](https://serde.rs/container-attrs.html) · [Implementing `Deserialize`](https://serde.rs/impl-deserialize.html) · [`time::serde`](https://docs.rs/time/latest/time/serde/index.html) · [`chrono::serde`](https://docs.rs/chrono/latest/chrono/serde/index.html)

## Common misconceptions

Wrong answers that come up often enough to list. Each row points to the question that covers it.

| Question | Misconception | What's actually true |
|---|---|---|
| 18. `Arc<T>` vs `Arc<Mutex<T>>` | `Arc` makes any `T` sendable, and `Arc<T>: Sync` only needs `T: Sync` | `Arc<T>` is `Send` and `Sync` only when `T: Send + Sync`, for both traits |
| 19. sharing patterns | `Arc` on its own gives you shared mutable state | `Arc` alone is read-only. Mutation needs a `Mutex`, an `RwLock` or atomics inside it |
| 13. `Rc`, `Arc`, ... | `Cell` only works with `Copy` types | only `Cell::get` needs `Copy`, and `take` needs `Default`. `set`, `replace` and `swap` work for any `T` |
| 17. `Send` and `Sync` | `Cell` and `RefCell` can't cross threads at all | they are `Send` when `T: Send`, just not `Sync`. `MutexGuard` is the one that is `!Send` |
| 27. safety | safety only means memory safety, and FFI is a separate unsafe superpower | safety also rules out data races. Calling FFI falls under "call an `unsafe fn`" |
| 29. UB | anything odd with pointers or OS APIs counts as UB | UB is the specific list in the Reference: misaligned or dangling derefs, aliasing violations, invalid values, data races, uninit reads. Overflow, leaks and deadlocks are not UB |
| 7. tests | integration tests can reach private items | they live in `tests/`, each file is its own crate, and only the public API is visible |
| 34. Serde | `chrono::DateTime<Utc>` needs `#[serde(with = ...)]` to read RFC 3339 | chrono reads RFC 3339 by default. `time::OffsetDateTime` is the one that needs `time::serde::rfc3339` |
| 23. Tokio vs std async | Tokio makes code faster, CPU-bound work included | it helps when tasks mostly wait on I/O. CPU-heavy work blocks a worker thread and belongs in `spawn_blocking` or `rayon` |
| 16. GATs and HRTBs | every closure that takes a reference needs an explicit `for<'a>` bound | `F: Fn(&T)` already means `for<'a> Fn(&'a T)` through elision. You write `for<'a>` for other traits, such as `for<'de> Deserialize<'de>` |
| 6. `Vec` vs `LinkedList` | `LinkedList` gives O(1) insert and remove in the middle | in std that needs the unstable cursor API. On stable, use `Vec` or `VecDeque` |
