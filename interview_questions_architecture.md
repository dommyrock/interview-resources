# Architecture and engineering interview questions

Every answer was checked against primary sources: RFCs, the PostgreSQL docs, the broker and protobuf docs. The questions go from engineering basics to distributed-systems design. Common misconceptions are listed at the end.

Each question starts with a short answer. That's what we want to hear from a candidate, in their own words. The text below it is for the interviewer: details, diagrams, follow-ups and links. Questions go from basic to advanced.

Levels: `basic` = any backend engineer, `intermediate` = has designed and run services in production, `advanced` = has designed distributed systems and owned their failure modes.

## 1 · Engineering practice

### 1. What is TDD? What are the pros and cons?

`basic`

> **Short answer:** Test-Driven Development. Write a failing test for the next small piece of behaviour, write the least code that makes it pass, then refactor while the tests stay green. It pushes the design toward small, testable units and leaves a regression suite behind. It costs time up front, and it fits badly when you don't yet know what you're building: prototypes, spikes, exploratory work.

```mermaid
flowchart LR
  R["red<br/>write a failing test"] --> G["green<br/>least code to pass"] --> F["refactor<br/>clean up, tests stay green"] --> R
```

| Pros | Cons |
|---|---|
| Code has to be testable, which keeps it decoupled | slower start, and tests are code you maintain |
| Fewer regressions, safe refactoring | poor fit for prototypes, POCs and unclear requirements |
| Tests document the intended behaviour | heavy mocking couples tests to the implementation |

- Good answers mention the test pyramid: many fast unit tests, fewer integration tests, a handful of end-to-end tests. They also test behaviour through public interfaces, not implementation details.
- The Rust angle: unit tests in the same file, integration tests in `tests/`, property tests with `proptest`, snapshot tests with `insta`.

**Docs:** [Fowler: TDD](https://martinfowler.com/bliki/TestDrivenDevelopment.html) · [The practical test pyramid](https://martinfowler.com/articles/practical-test-pyramid.html)

### 2. What's your experience with CI/CD on GitHub?

`basic`

> **Short answer:** GitHub Actions workflows that run on pull requests and pushes: lint (`fmt`, `clippy`), test, build, release, deploy. A good pipeline is fast, through caching, parallel matrix jobs and only running what changed. It's safe, with least-privilege tokens, OIDC to the cloud instead of long-lived secrets, and approvals before production. And it's reproducible, with pinned tool and action versions.

```mermaid
flowchart LR
  PR["pull request"] --> LINT["fmt + clippy"] & TEST["tests, matrix"] --> BUILD["build image"]
  BUILD --> MERGE["merge to main"] --> STAGE["deploy stage"] --> APPROVE{"environment<br/>approval"} --> PROD["deploy prod"]
```

- Caching: `Swatinem/rust-cache` or `sccache` for Rust, layer caching for Docker images.
- Security: set `permissions:` to least privilege, pin third-party actions to a commit SHA, never run untrusted PR code with access to secrets (the classic `pull_request_target` mistake), and use OIDC (`id-token: write`) to assume cloud roles.
- Gates: required status checks and branch protection. A `concurrency:` group with `cancel-in-progress: true` cancels runs that a newer push superseded. Without that flag only pending runs are cancelled. Reusable workflows avoid copy-pasting YAML across repos.
- Follow-up: "how would you take a 30-minute pipeline down to 10?" Caching, splitting jobs, sharding tests with `cargo nextest`, building only the crates and images that changed, bigger runners.

**Docs:** [GitHub Actions: secure use reference](https://docs.github.com/en/actions/reference/security/secure-use) · [OIDC in GitHub Actions](https://docs.github.com/en/actions/concepts/security/openid-connect) · [Deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)

### 3. What databases have you used? How do you handle migrations?

`basic`

> **Short answer:** Relational databases (PostgreSQL, MySQL, SQLite) for transactional data with constraints and joins. Redis or another key-value store for caches and short-lived data. Document, column or search stores for specific access patterns. Migrations are versioned, ordered, forward-only scripts in the repo, applied automatically by a tool like `sqlx migrate`, Diesel, Flyway or Liquibase. They have to stay compatible with the code version that is still running during a deploy.

- SQL vs NoSQL is a question of access patterns and consistency needs. Start with Postgres unless there's a concrete reason not to.
- Indexes speed up reads but slow down writes and take disk space. Check them with `EXPLAIN ANALYZE`.
- Safe Postgres migrations: `CREATE INDEX CONCURRENTLY`, a `lock_timeout` so a migration stuck waiting for a lock doesn't block all traffic behind it, backfills in batches, and never rename or drop a column in the same release that stops using it (question 15).
- Follow-up: "a migration ran fine on staging and took production down. Why?" Table size, the `ALTER` queueing behind a long-running transaction, a full table rewrite, a missing `CONCURRENTLY`.
- Follow-up: `CREATE INDEX CONCURRENTLY` can't run inside a transaction block, and sqlx wraps each migration in one. The migration file has to start with `-- no-transaction`.

**Docs:** [PostgreSQL: explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html) · [PostgreSQL: `CREATE INDEX`](https://www.postgresql.org/docs/current/sql-createindex.html) · [sqlx `migrate!`](https://docs.rs/sqlx/latest/sqlx/macro.migrate.html)

### 4. REST vs gRPC? What's your experience with protobuf, and what alternatives would you suggest?

`basic`

> **Short answer:** REST with JSON is simple, readable and works everywhere, including browsers and curl. It's loosely typed unless you add an OpenAPI spec. gRPC uses protobuf contracts with generated clients, a compact binary format and HTTP/2 streaming, which suits service-to-service calls. It's harder to debug and browsers need a proxy. Protobuf itself is schema-first, compact and fast, and it evolves well as long as you follow the field-number rules.

Protobuf evolution rules:

- Field numbers are the identity on the wire. Never change or reuse one. Mark removed fields `reserved`, by number and by name, because JSON and text formats use the name.
- Adding a field is backward and forward compatible. Old readers skip unknown fields, new readers see the default value.
- proto3 has no required fields and every field has a default. To tell "unset" from "zero", use `optional`.
- Don't change a field's type, except between a few wire-compatible ones. Widening `int32` to `int64` is safe, but an old reader truncates 64-bit values to 32 bits.

| Format | Schema | Human-readable | Notes |
|---|---|---|---|
| JSON (`serde_json`) | optional, via JSON Schema or OpenAPI | yes | the default for public HTTP APIs |
| Protobuf (`prost`, `tonic`) | required `.proto` | no | gRPC, cross-language contracts |
| Avro | required, usually in a schema registry | no | common with Kafka, explicit evolution rules |
| MessagePack, CBOR | none | no | compact JSON-like encoding for any Serde type |
| FlatBuffers, Cap'n Proto | required | no | zero-copy reads |
| bincode, postcard | the Rust type is the schema | no | Rust to Rust only. Adding a field breaks old data |

In Rust any Serde format can encode the payload, but Serde gives you no transport, no RPC semantics and no cross-language contract. gRPC or OpenAPI add those.

**Docs:** [Protobuf: proto3 language guide](https://protobuf.dev/programming-guides/proto3/) · [Protobuf: dos and don'ts](https://protobuf.dev/best-practices/dos-donts/) · [gRPC core concepts](https://grpc.io/docs/what-is-grpc/core-concepts/) · [Serde data formats](https://serde.rs/#data-formats)

### 5. How do TLS certificates work? Certificate authorities? mTLS?

`basic`

> **Short answer:** A certificate binds a public key to a name like `api.example.com`, and a Certificate Authority signs it. The client trusts a small set of root CAs from its OS or browser trust store and verifies the chain from the leaf certificate through an intermediate to a root. It also checks the hostname, the validity dates and the key usage. In TLS 1.3 the session keys come from an ephemeral (EC)DHE key exchange. The certificate's key only signs the handshake to prove the server holds it. With mTLS the client presents a certificate too, so both sides are authenticated. That's common between internal services.

"SSL" is the old name. SSL 2 and 3 and TLS 1.0 and 1.1 are deprecated. Use TLS 1.2 or newer, and prefer 1.3.

```mermaid
flowchart LR
  ROOT["root CA<br/>self-signed, in the trust store"] -- signs --> INT["intermediate CA"] -- signs --> LEAF["leaf: api.example.com<br/>public key, SAN, validity"]
  LEAF -. "server sends leaf + intermediate" .-> CLIENT["client verifies the chain<br/>up to a trusted root"]
```

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: ClientHello: versions, ciphers, key share, SNI
  S->>C: ServerHello: key share
  Note over C,S: both sides derive keys from ECDHE, everything below is encrypted
  S->>C: mTLS only: CertificateRequest
  S->>C: Certificate chain
  S->>C: CertificateVerify: signature over the handshake with the cert's private key
  S->>C: Finished
  Note over C: check chain, hostname, dates, signature
  C->>S: mTLS only: client Certificate + CertificateVerify
  C->>S: Finished
  C->>S: application data, one round trip in total
```

- Forward secrecy: the keys are ephemeral, so a leaked server private key can't decrypt traffic someone recorded earlier. TLS 1.2 with RSA key exchange didn't have this property, and TLS 1.3 removed RSA key exchange. Two exceptions in 1.3: session resumption with a PSK alone and 0-RTT early data have no forward secrecy.
- Revocation through CRLs and OCSP works poorly in practice. Short-lived certificates with automated renewal over ACME (Let's Encrypt) are the real fix.
- The usual production failures: an expired certificate, a missing intermediate in the served chain, a wrong SAN, clock skew.
- mTLS between microservices usually comes from a service mesh or sidecar with a private CA and automatic rotation: SPIFFE/SPIRE, Istio, Linkerd.

**Docs:** [RFC 8446: TLS 1.3](https://datatracker.ietf.org/doc/html/rfc8446) · [The illustrated TLS 1.3 connection](https://tls13.xargs.org/) · [Cloudflare: what is mTLS](https://www.cloudflare.com/learning/access-management/what-is-mutual-tls/)

### 6. What is idempotency, and why does it matter for APIs and message consumers?

`basic`

> **Short answer:** An operation is idempotent if doing it twice has the same effect as doing it once. Networks fail in ambiguous ways: after a timeout you don't know whether the request landed. So clients retry and brokers redeliver, and idempotent handlers make that safe. Some operations are idempotent by nature, like a `PUT` that replaces a resource or an upsert by key. For the rest, have the client send an idempotency key and store it with the result, so a duplicate request gets the stored response back.

```mermaid
sequenceDiagram
  participant C as Client
  participant A as API
  participant DB as Database
  C->>A: POST /payments, Idempotency-Key: k1
  A->>DB: create payment + store k1 and result, one transaction
  A--xC: response lost, client times out
  C->>A: retry POST /payments, Idempotency-Key: k1
  A->>DB: k1 already exists
  A-->>C: stored result, no second payment
```

- HTTP `GET`, `PUT` and `DELETE` are idempotent by definition. `POST` is not, and `PATCH` isn't guaranteed to be.
- With at-least-once delivery, consumers dedupe on a message ID (a unique constraint works) or write with an upsert.
- Store the key in the same transaction as the side effect. Otherwise a crash between the two breaks the guarantee.

**Docs:** [Stripe: designing robust APIs with idempotency](https://stripe.com/blog/idempotency) · [RFC 9110: idempotent methods](https://www.rfc-editor.org/rfc/rfc9110#name-idempotent-methods)

### 7. Caching: where would you cache, and what's hard about it?

`basic`

> **Short answer:** Cache data that is read far more often than it changes, to cut latency and database load. The common pattern is cache-aside: read the cache, and on a miss load from the database and store the result with a TTL. The hard parts are invalidation (serving stale data), stampedes (many misses at once all hitting the database), and agreeing how stale is acceptable.

```mermaid
sequenceDiagram
  participant S as Service
  participant C as Cache
  participant DB as Database
  S->>C: GET user:42
  C-->>S: miss
  S->>DB: SELECT ... WHERE id = 42
  DB-->>S: row
  S->>C: SET user:42, TTL 60 s
  Note over S,DB: on update, write the DB first, then DELETE user:42
```

| Strategy | How it works | Trade-off |
|---|---|---|
| Cache-aside | the app reads the cache, falls back to the DB, fills the cache | simple, stale until TTL or invalidation |
| Read-through | the cache layer loads from the DB on a miss | same, with the logic in the cache layer |
| Write-through | every write goes to cache and DB together | fresh reads, slower writes |
| Write-behind | write the cache, flush to the DB later | fast writes, data loss on a crash |

- On update, delete the key instead of writing the new value. That shrinks the race where an older value overwrites a newer one, but doesn't close it. A reader that missed just before the update can still store the old row afterwards. The TTL bounds how long that lasts, and leases or versioned writes close it fully.
- Stampede protection: one loader per key (request coalescing), jitter on TTLs, serving stale data while one request refreshes it.
- Layers: HTTP and CDN caching with `Cache-Control` and `ETag`, in-process caches like `moka`, a shared cache like Redis, and the database's own buffer cache.

**Docs:** [AWS: caching best practices](https://aws.amazon.com/caching/best-practices/) · [MDN: HTTP caching](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching)

## 2 · Service design

### 8. Microservices: what are the benefits and challenges? When would you not use them?

`intermediate`

> **Short answer:** The benefits are independent deploys and scaling, team autonomy, and isolation of faults and tech choices. The cost is that everything becomes a distributed system: network failures, latency, consistency across services, observability, versioned APIs, more infrastructure. Split along business boundaries (bounded contexts), not technical layers. Start with a well-modularized monolith unless team size or scaling needs pay for the operational cost.

| | Monolith or modular monolith | Microservices |
|---|---|---|
| Deploy | one unit | per service |
| Scaling | the whole app | per service |
| Consistency | local ACID transactions | eventual, via sagas and outbox |
| Calls between parts | in-process function calls | network: timeouts, retries, partial failure |
| Debugging | one log, one stack trace | needs distributed tracing |
| Team fit | one or a few teams | many teams, each owning services |

- Red flag: a distributed monolith. That's services that must deploy together, share a database, or call each other synchronously in long chains.
- Each service owns its data. Other services go through its API or its events, never its tables.

**Docs:** [Fowler and Lewis: microservices](https://martinfowler.com/articles/microservices.html) · [Fowler: MonolithFirst](https://martinfowler.com/bliki/MonolithFirst.html) · [microservices.io patterns](https://microservices.io/patterns/)

### 9. What is Domain-Driven Design?

`intermediate`

> **Short answer:** Model the software around the business domain, together with domain experts. The key ideas are a ubiquitous language, where code uses the same terms as the business, and bounded contexts, where each part of the system has its own model and vocabulary with explicit translation between them. The tactical patterns are entities, value objects, aggregates as consistency boundaries, and domain events. It's worth it for complex domains and overkill for CRUD.

```mermaid
flowchart LR
  subgraph SALES["Sales context"]
    O["Order aggregate<br/>lines, prices, discounts"]
  end
  subgraph SHIP["Shipping context"]
    SH["Shipment aggregate<br/>address, parcels, weight"]
  end
  O -- "OrderPlaced event" --> ACL["translation layer"] --> SH
```

"Order" means something different in each context: prices and discounts in Sales, an address and parcels in Shipping. Each context keeps its own model.

| Pros | Cons |
|---|---|
| The code matches how the business talks about the problem | needs real time with domain experts |
| Bounded contexts split a large domain into parts a team can own | overkill for simple CRUD apps |
| Aggregates make consistency rules explicit | easy to adopt the vocabulary without doing the modeling |

- Aggregate rule: one transaction changes one aggregate. Consistency across aggregates is eventual, through domain events.
- Value objects are immutable and compared by value (`Money`, `EmailAddress`). In Rust they map to newtypes that validate in their constructor.

**Docs:** [Fowler: domain-driven design](https://martinfowler.com/bliki/DomainDrivenDesign.html) · [Fowler: bounded context](https://martinfowler.com/bliki/BoundedContext.html) · [Fowler: DDD aggregate](https://martinfowler.com/bliki/DDD_Aggregate.html)

### 10. What is hexagonal architecture, also called ports and adapters?

`intermediate`

> **Short answer:** The domain and application logic sit in the center with no dependency on frameworks or infrastructure. The core defines ports, which in Rust are traits like "I need an `OrderRepository`" or "I offer `PlaceOrder`". Adapters outside the core implement them. HTTP handlers and message consumers drive the core, and the Postgres, S3 or NATS clients are driven by it. Dependencies point inward, so you can test the core with in-memory fakes and replace infrastructure without touching business rules.

```mermaid
flowchart LR
  HTTP["HTTP handler, axum"] --> IN
  CONS["message consumer"] --> IN
  subgraph CORE["application + domain, no infra dependencies"]
    IN["inbound port<br/>PlaceOrder use case"] --> OUT["outbound port<br/>trait OrderRepository"]
  end
  PG["Postgres adapter, sqlx"] -. implements .-> OUT
  MEM["in-memory adapter, tests"] -. implements .-> OUT
```

```rust
use std::future::Future;

// Domain and application layer: no sqlx, no axum.
pub trait OrderRepository {
    // Spelled out instead of `async fn` so the future is guaranteed Send (see below).
    fn save(&self, order: &Order) -> impl Future<Output = Result<(), RepoError>> + Send;
}

pub struct PlaceOrder<R> { repo: R }

impl<R: OrderRepository> PlaceOrder<R> {
    pub async fn run(&self, cmd: PlaceOrderCmd) -> Result<OrderId, PlaceOrderError> {
        let order = Order::new(cmd)?;      // business rules live here
        self.repo.save(&order).await?;
        Ok(order.id())
    }
}

// Infrastructure layer.
pub struct PgOrderRepository { pool: sqlx::PgPool }

impl OrderRepository for PgOrderRepository {
    async fn save(&self, order: &Order) -> Result<(), RepoError> {
        // INSERT ... via sqlx, mapping Order to a row type
        todo!()
    }
}
```

- A plain `async fn` in a public trait compiles, but generic code can't prove its future is `Send`, so `tokio::spawn` or axum handlers generic over `R` fail to compile. The lint `async_fn_in_trait` warns about it. Return `impl Future + Send` as above, or use `trait-variant`. For `Arc<dyn OrderRepository>` the trait has to be dyn compatible, which means `async-trait` or a boxed future.
- Domain types don't derive `sqlx::FromRow` or the wire format's `serde` impls. Adapters map between database rows or API DTOs and domain types.
- The cost is more types and mapping code. It pays off when the domain logic isn't trivial or the infrastructure is likely to change.
- Clean architecture and onion architecture are the same core idea: dependencies point toward the domain.

**Docs:** [Alistair Cockburn: hexagonal architecture](https://alistair.cockburn.us/hexagonal-architecture/) · [Fowler: presentation-domain-data layering](https://martinfowler.com/bliki/PresentationDomainDataLayering.html)

### 11. What's the role of a message broker like Kafka, Redpanda, NATS or RabbitMQ? Pros and cons?

`intermediate`

> **Short answer:** It decouples producers from consumers. Producers publish without knowing who consumes, the broker buffers when consumers are slow or down, and several consumers can process in parallel or replay history. The cost is one more critical piece of infrastructure, plus designing around its delivery semantics. Delivery is usually at-least-once, so consumers must be idempotent, and ordering only holds within a partition, stream or queue.

| | Kafka / Redpanda | NATS core / JetStream | RabbitMQ |
|---|---|---|---|
| Model | partitioned, replicated log | subjects. JetStream adds persisted streams and consumers | queues fed by exchanges with routing rules |
| After consumption | data stays until retention by time or size; each consumer tracks its offset | core: gone, fire-and-forget. JetStream: retention by limits, interest or work-queue | removed from the queue on ack. The Streams queue type keeps it |
| Replay | yes | JetStream only | only with RabbitMQ Streams |
| Ordering | per partition | core: per publisher. JetStream: per stream | per queue |
| Typical fit | event streaming, high throughput, many consumer groups | low-latency messaging, request-reply, light persistence | task queues, flexible routing |

```mermaid
flowchart LR
  P["producer"] -- publish --> B[("broker")]
  B -- deliver --> C["consumer"]
  C -- "process, then ack" --> B
  B -. "no ack before the timeout: redeliver" .-> C
```

- At-most-once: ack before processing, messages can be lost. At-least-once: ack after processing, messages can arrive twice. "Exactly-once" in practice is at-least-once plus idempotent or deduplicated processing. Kafka transactions and the JetStream dedup window only cover the broker side.
- Ordering is weaker than the table suggests. Redelivery and several competing consumers reorder messages on every broker. Strict order needs one consumer with one message in flight, such as JetStream's `max_ack_pending: 1`.
- Backpressure: limit in-flight messages per consumer (max ack pending, prefetch), send poison messages to a dead-letter queue, and watch consumer lag as the main health metric.
- A service that writes to its database and also publishes needs the outbox pattern (question 16), or it will lose events or publish events for changes that rolled back.
- The cons in detail: running the cluster (storage, upgrades), evolving message schemas, and debugging async flows, which needs trace context propagated through message headers.

**Docs:** [Kafka: message delivery semantics](https://docs.confluent.io/kafka/design/delivery-semantics.html) · [NATS JetStream](https://docs.nats.io/concepts/jetstream) · [RabbitMQ: reliability guide](https://www.rabbitmq.com/docs/reliability)

### 12. Do you know CQRS?

`intermediate`

> **Short answer:** Command Query Responsibility Segregation means separate models for writes and reads. Commands go through a model that enforces the business rules. Queries read from a model shaped for the screens and APIs that need it. You can optimize and scale each side on its own. The costs are more moving parts and, when the read model is updated asynchronously, eventually consistent reads. CQRS doesn't require event sourcing or two databases. A read-optimized view or table in the same database is CQRS too.

```mermaid
flowchart LR
  UI["client"] -- "command: PlaceOrder" --> CMD["command handler<br/>validates, enforces rules"]
  CMD --> WDB[("write model<br/>normalized")]
  WDB -- "event, CDC or trigger" --> PROJ["projector"]
  PROJ --> RDB[("read model<br/>denormalized views")]
  UI -- "query: OrderSummary" --> Q["query handler"] --> RDB
```

- Event sourcing stores the list of events as the source of truth and derives state from it. It pairs well with CQRS, but it's a separate and much bigger decision.
- Read-your-own-writes: right after a command the UI may not see the change. Handle it by returning the new state from the command, by versioning, or by reading from the write side for that user.
- Good fit: read-heavy systems with complex queries, or very different read and write shapes. Poor fit: simple CRUD.

**Docs:** [Fowler: CQRS](https://martinfowler.com/bliki/CQRS.html) · [microservices.io: CQRS](https://microservices.io/patterns/data/cqrs.html) · [Fowler: event sourcing](https://martinfowler.com/eaaDev/EventSourcing.html)

### 13. How do you make a service observable?

`intermediate`

> **Short answer:** With three signals. Structured logs say what happened, with context. Metrics are cheap aggregated numbers for dashboards and alerts: request rate, errors, duration, saturation. Traces show one request's path across services with the time spent in each span. A trace ID propagated through HTTP and message headers ties the three together. Alert on symptoms users feel, measured against SLOs, not on every internal cause.

```mermaid
flowchart LR
  SVC["service<br/>tracing + OpenTelemetry SDK"] -- "OTLP" --> COL["OTel collector"]
  COL --> LOGS[("logs: Loki")]
  COL --> MET[("metrics: Prometheus / Mimir")]
  COL --> TR[("traces: Tempo / Jaeger")]
  LOGS & MET & TR --> G["Grafana<br/>dashboards, alerts, log line to trace by trace_id"]
```

- RED (rate, errors, duration) for request-driven services. USE (utilization, saturation, errors) for resources like CPU, connection pools and queues.
- High-cardinality values like user IDs and request IDs belong in logs and traces, not in metric labels.
- For async work, propagate the trace context through message headers, or the trace stops at the broker.
- In Rust: `tracing` spans with `tracing-opentelemetry`, and `#[tracing::instrument]` on handlers.

**Docs:** [OpenTelemetry concepts](https://opentelemetry.io/docs/concepts/) · [Google SRE: monitoring distributed systems](https://sre.google/sre-book/monitoring-distributed-systems/) · [`tracing`](https://docs.rs/tracing)

### 14. What is testing in production, and how do you do it safely?

`intermediate`

> **Short answer:** Validating changes against real traffic and real data, because staging never matches production in scale, data shapes or integrations. It needs guard rails: feature flags to turn code on per tenant or percentage, canary releases that roll back automatically when error rate or latency regresses, shadow traffic, and synthetic checks. It depends on good observability and a fast rollback. It adds to pre-production testing, it doesn't replace it.

```mermaid
flowchart LR
  DEP["deploy v2"] --> C5["canary, 5% of traffic"] --> CHK{"error rate and latency<br/>vs v1 OK?"}
  CHK -- yes --> C50["50%"] --> C100["100%"]
  CHK -- no --> RB["automatic rollback"]
```

| Technique | What it buys you |
|---|---|
| Feature flags | separates deploy from release, a kill switch without a redeploy |
| Canary or progressive rollout | limits the blast radius of a bad version |
| Blue/green | instant switch and instant rollback between two environments |
| Shadow traffic | v2 runs on copied requests and you compare results, users only see v1 |
| Synthetic monitoring | scripted user journeys run against production all the time |

- Pros: real data, fast feedback. Cons: operational overhead (flags, observability, rollback automation), some risk to users, and flag debt when old flags never get removed.

**Docs:** [Fowler: feature toggles](https://martinfowler.com/articles/feature-toggles.html) · [Fowler: canary release](https://martinfowler.com/bliki/CanaryRelease.html) · [Fowler: blue-green deployment](https://martinfowler.com/bliki/BlueGreenDeployment.html)

## 3 · Distributed systems

### 15. How do you deploy and migrate a database with zero downtime?

`advanced`

> **Short answer:** During a rolling deploy, old and new code run at the same time against the same database, so every schema change has to work with both versions. Use expand and contract, also called parallel change. Add the new structure, deploy code that writes both but still reads the old one, backfill, switch reads to the new one, and drop the old structure in a later release. Keep each migration short and careful about locks.

```mermaid
flowchart LR
  E["1 · expand<br/>add new column, nullable"] --> D["2 · deploy<br/>write old + new, read old"] --> B["3 · backfill<br/>in batches"] --> S["4 · deploy<br/>read new, still write both"] --> C["5 · contract<br/>stop writing old, then drop it"]
```

- Renames are the classic trap. `ALTER TABLE ... RENAME COLUMN` breaks the old version the moment it runs. Add, copy, switch, then drop.
- Most `ALTER TABLE` forms take an `ACCESS EXCLUSIVE` lock. If a long query holds a conflicting lock, the `ALTER` waits, and every new query on the table queues behind it. Set a `lock_timeout` and retry instead.
- Backfill in batches with pauses, not one huge `UPDATE`. A single big update means WAL spikes, replication lag and table bloat.
- The same idea applies to APIs and message schemas: consumers must accept both the old and the new shape before producers switch.

**Docs:** [Fowler: parallel change](https://martinfowler.com/bliki/ParallelChange.html) · [PostgreSQL: `ALTER TABLE`](https://www.postgresql.org/docs/current/sql-altertable.html) · [PostgreSQL: `lock_timeout`](https://www.postgresql.org/docs/current/runtime-config-client.html#GUC-LOCK-TIMEOUT)

### 16. What is the dual-write problem? How does the transactional outbox solve it?

`advanced`

> **Short answer:** A service that writes to its database and also publishes an event can't do both atomically. If it crashes in between, the event is lost, or an event announces a change that was rolled back. The outbox pattern writes the event into an `outbox` table in the same transaction as the business change. A separate relay reads the outbox, publishes to the broker and marks the rows as sent. Delivery becomes at-least-once, so consumers dedupe by event ID.

```mermaid
sequenceDiagram
  participant API as Service
  participant DB as Database
  participant R as Outbox relay
  participant B as Broker
  API->>DB: BEGIN
  API->>DB: INSERT order
  API->>DB: INSERT outbox (event_id, OrderPlaced)
  API->>DB: COMMIT, both rows or neither
  loop poll or CDC
    R->>DB: SELECT unsent outbox rows
    R->>B: publish with event_id as message ID
    B-->>R: ack
    R->>DB: mark rows sent
  end
```

- The relay either polls with `SELECT ... FOR UPDATE SKIP LOCKED` or uses change data capture, for example Debezium reading the WAL.
- The reverse problem, consuming a message and updating the database exactly once, uses an inbox table of processed message IDs written in the same transaction.
- A crash after publishing but before marking the row sent publishes the event again. That's why consumers have to be idempotent.

**Docs:** [microservices.io: transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html) · [Debezium: outbox event router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html)

### 17. How do you keep data consistent across services? Two-phase commit vs sagas?

`advanced`

> **Short answer:** Two-phase commit coordinates one atomic commit across several participants. It blocks when the coordinator fails, and most brokers and cloud services don't support it. In microservices the usual answer is a saga: a sequence of local transactions, each one triggering the next. If a step fails, compensating actions undo the earlier steps. The result is eventually consistent, and other requests can see the intermediate states.

```mermaid
flowchart LR
  O["1 · create order<br/>PENDING"] --> P["2 · charge payment"] --> S["3 · reserve stock"] --> OK["4 · order CONFIRMED"]
  S -- "out of stock" --> CP["compensate: refund payment"] --> CO["compensate: cancel order"]
```

| | Two-phase commit | Saga |
|---|---|---|
| Atomicity | all or nothing | eventual, compensations undo |
| Isolation | locks held until commit | none, intermediate states are visible |
| Availability | blocks on coordinator or participant failure | each step stands alone |
| Where the complexity lives | the transaction manager | your code: compensations, idempotency |

- Orchestration means a central coordinator tells each service what to do. Choreography means services react to each other's events. Past about three steps orchestration is easier to follow and debug. Durable workflow engines like Temporal or AWS Step Functions implement it.
- Compensations must be idempotent, and some actions can't be undone, like a sent email. Design a semantic undo for those, such as sending a correction.
- The best fix comes first: redraw service boundaries so the transaction stays inside one service.

**Docs:** [microservices.io: saga](https://microservices.io/patterns/data/saga.html) · [Garcia-Molina and Salem: Sagas, 1987](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf)

### 18. CAP and PACELC: what do they actually say?

`advanced`

> **Short answer:** CAP says that during a network partition a replicated data store has to choose between consistency, where every read sees the latest write or gets an error, and availability, where every node answers but possibly with stale data. Partitions will happen, so the real statement is "C or A while partitioned". PACELC adds the normal case: else, without a partition, you trade latency against consistency. Synchronous replication is consistent but slower.

```mermaid
flowchart TD
  Q{"network partition?"} -- yes --> PA{"choose"}
  PA --> C1["consistency: the minority side refuses or errors<br/>etcd, Spanner"]
  PA --> A1["availability: answer with possibly stale data<br/>Cassandra, DynamoDB default reads"]
  Q -- "no, else" --> EL{"choose"}
  EL --> L["latency: async replication, read replicas"]
  EL --> C2["consistency: sync replication, quorum reads"]
```

- The C in CAP means linearizability. That's a different thing from the C in ACID, which is about constraints and invariants.
- Real systems let you tune this per operation: quorum reads and writes, reading from the leader or from a replica.
- A concrete case: Postgres with an async read replica gives stale reads, picking latency over consistency. A user reading their own write needs the primary.

**Docs:** [Jepsen: consistency models](https://jepsen.io/consistency) · [Brewer: CAP twelve years later](https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/) · [Abadi: consistency tradeoffs in modern distributed database design](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf)

### 19. How do you make service-to-service calls resilient? Timeouts, retries, circuit breakers, backpressure?

`advanced`

> **Short answer:** Every remote call gets a timeout. Retry only idempotent operations, only on transient errors, with exponential backoff, jitter and a cap, because retries multiply load during an outage. A circuit breaker stops calling a failing dependency for a while, so the dependency can recover and callers fail fast. Backpressure keeps one slow component from taking down everything upstream: bounded queues, concurrency limits, and load shedding with `429` or `503`.

```mermaid
stateDiagram-v2
  [*] --> Closed
  Closed --> Open: failure rate over threshold
  Open --> HalfOpen: after a cool-down
  HalfOpen --> Closed: trial requests succeed
  HalfOpen --> Open: a trial request fails
```

```rust
use std::time::Duration;

const BASE: Duration = Duration::from_millis(100);
const CAP: Duration = Duration::from_secs(10);

// Full jitter: sleep a random time between 0 and min(CAP, BASE * 2^attempt).
fn backoff(attempt: u32) -> Duration {
    let ceiling = BASE.saturating_mul(2u32.saturating_pow(attempt)).min(CAP);
    ceiling.mul_f64(rand::random::<f64>())
}
```

- Retry at one layer only. If three layers each make three attempts, one failure at the bottom turns into 27 calls.
- Timeouts should shrink as you go down the call chain (deadline propagation). Otherwise the caller gives up while the callee keeps working for nobody.
- Bound everything: channel sizes, connection pools, worker counts. An unbounded queue just turns overload into memory growth and latency.
- In Rust, `tower` middleware covers most of this: `timeout`, `retry`, `limit::ConcurrencyLimit`, `load_shed`. For backoff, the `backon` crate.

**Docs:** [AWS Builders' Library: timeouts, retries and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter) · [Fowler: circuit breaker](https://martinfowler.com/bliki/CircuitBreaker.html) · [Google SRE: handling overload](https://sre.google/sre-book/handling-overload/) · [`tower`](https://docs.rs/tower)

### 20. Transaction isolation levels: which anomalies does each one prevent?

`advanced`

> **Short answer:** Isolation defines what concurrent transactions can see of each other. Weaker levels are faster and allow more anomalies. PostgreSQL defaults to Read Committed: each statement sees data committed before that statement started, so two statements in one transaction can see different data. Read-modify-write races, or lost updates, are possible unless you lock with `SELECT ... FOR UPDATE` or use an atomic update like `SET n = n - 1`. Serializable makes transactions behave as if they ran one at a time, and you pay by retrying transactions that fail with serialization errors.

| PostgreSQL level | Dirty read | Non-repeatable read | Phantom read | Serialization anomaly, e.g. write skew |
|---|---|---|---|---|
| Read Committed (default) | no | possible | possible | possible |
| Repeatable Read (snapshot) | no | no | no in PostgreSQL | possible |
| Serializable (SSI) | no | no | no | no |

```sql
-- Lost update under Read Committed: two requests both read 10, both write 9.
SELECT stock FROM items WHERE id = 1;            -- app computes stock - 1
UPDATE items SET stock = 9 WHERE id = 1;

-- Fix 1: do the arithmetic in the database.
UPDATE items SET stock = stock - 1 WHERE id = 1 AND stock > 0;

-- Fix 2: lock the row before reading it.
SELECT stock FROM items WHERE id = 1 FOR UPDATE;
```

- Third fix for lost updates: run the transaction at Repeatable Read. PostgreSQL then fails the second writer with "could not serialize access due to concurrent update", and the app retries.
- Write skew example: two doctors on call each check "is someone else still on call?", both see yes, and both go off call. Only Serializable or explicit locks prevent it.
- Optimistic concurrency at the application level: a `version` column and `UPDATE ... WHERE id = $1 AND version = $2`. Zero rows updated means someone else won, so retry or report a conflict.

**Docs:** [PostgreSQL: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) · [Designing Data-Intensive Applications, chapter 7](https://dataintensive.net/) · [Hermitage: isolation level tests per database](https://github.com/ept/hermitage)

## Common misconceptions

Wrong answers that come up often enough to list. Each row points to the question that covers it.

| Question | Misconception | What's actually true |
|---|---|---|
| 5. TLS | the client encrypts a session key with the server's public key | that was RSA key exchange in TLS 1.2 and older. TLS 1.3 derives keys with ephemeral (EC)DHE, and the certificate key only signs the handshake |
| 1. TDD | TDD stands for Test-Driven Design | Test-Driven Development. Better design is a side effect |
| 11. message brokers | a broker gives you global ordering and exactly-once delivery | ordering holds only per partition, stream or queue, and delivery is usually at-least-once, so consumers must be idempotent |
| 12. CQRS | CQRS means eventual consistency, event sourcing and two databases | eventual consistency only comes with asynchronously updated read models. CQRS needs neither event sourcing nor separate databases |
| 4. protobuf | protobuf schemas evolve safely by default | only if field numbers are never changed or reused, and removed fields are reserved |
| 15. migrations | versioned migration scripts are enough for zero downtime | each step must also work with the code version that is still running, take only short locks, and avoid renames |
