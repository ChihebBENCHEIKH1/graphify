# graphify

> Built for the ControlResell workspace and shaped by it — the extractors know Ktor
> `@Resource` trees, Koin bindings, Exposed tables, sealed RabbitMQ payload unions and
> Zodable contracts. It is open source because that shape is not unusual: any team running
> a Kotlin service mesh across separate repos has the same unanswerable questions.
>
> **The knowledge store (`kb/`) is not in this repo.** It holds verified claims about a
> production system, including open security findings, so it ships privately alongside the
> tool. `graphify know` is empty on a fresh public clone; everything else works. See
> [Verified knowledge](#verified-knowledge).

A cross-repo dependency graph for the ControlResell workspace, built so that questions
spanning several repos can be **asked** instead of answered by reading source trees into
a context window.

The workspace is ~474k lines of Kotlin across 15 repos plus ~214k lines of TypeScript.
No single repo contains the answer to "who consumes this DTO", "what breaks if I change
this routing key", or "which service handles this job variant" — those facts only exist
in the *relationships between* repos, which is exactly what this builds.

```bash
./graphify explain RepublishItemWorkflowImpl # ← start here: the full briefing
./graphify build                            # ~2s warm, writes graph.json + ../ARCHITECTURE_GRAPH.md
./graphify key platforms.jobs.response      # publishers, subscribers, payload types
./graphify contract JobPostsCreatePayload    # fields + every consumer, across repos
./graphify callers SendJobUseCase --depth 2  # inbound call / injection hierarchy
./graphify impact JobPayload                 # blast radius, grouped by repo
./graphify deps controlresell-connector-vinted   # pins in, pins out
./graphify routes controlresell-backend      # reconstructed HTTP route table
./graphify workflow Republish                # derived state machine of a workflow
./graphify table ItemOnPlatforms             # columns + DTO mapping + schema drift
./graphify find Account                      # locate anything by name
./graphify trace "Skipping eBay republish"   # a reported message -> the emitting line
./graphify status UserOnPlatformStatus       # where a domain status is written
./graphify docs --drift-only                 # CLAUDE.md claims that no longer hold
./graphify know slave-handlers               # what has already been verified, with evidence
./graphify doctor                            # self-check invariants + report drift
./graphify stats                             # graph composition
```

Add `--json` before any subcommand for machine-readable output:
`./graphify --json key platforms.jobs.payload`.

## Outputs

| File | Size | Purpose |
|---|--:|---|
| `../ARCHITECTURE_GRAPH.md` | ~20 KB | The cross-service surface. Read this once; it fits in context. |
| `out/graph.json` | ~10 MB | The full graph. **Never read directly** — query it. |
| `out/meta.json` | ~2 KB | Provenance: generation time, per-phase stats, repo HEADs. |

## What it extracts

**Contracts and events**
- `@Zodable` / `@Serializable` wire DTOs, with their fields, nullability and defaults.
  `@Zodable` means the type is code-generated into the npm packages the app consumes;
  `@Serializable` alone means it is a real cross-service payload that never reaches TypeScript.
- Sealed wire unions (`JobPayload`, `JobResponse`, …) and their `@SerialName` discriminators.
- The RabbitMQ topology: every `RoutingKey`, who publishes it, who binds it, and the payload
  type on each end — reconstructed from `*MessageBrokerImpl` send methods, `RabbitMQFactoryImpl`
  key lists, and `when (routingKey)` dispatch tables.
- `@ZodImport` cross-package contract edges, and the K8s CronJobs that publish over the
  RabbitMQ management API.

**Structure and call hierarchy**
- `extends` / `implements`, including generic supertypes — which is how a handler declares the
  payload it handles (`TaskHandler<JobPayload.PostsCreate>`).
- Koin DI bindings (interface → implementation) and constructor injection.
- Call edges. Because use cases are `operator fun invoke` interfaces, a dependency call reads
  `getItemUseCase(id)` rather than `getItemUseCase.execute(id)`; each class's constructor is
  used as a symbol table so those bare calls resolve.
- Ktor `@Resource` route trees, with URLs reconstructed by walking the `parent` chain.

**Behaviour** (not just structure)
- KDoc for every declaration and DTO field — the team documents heavily, so most of
  "what does this do" is already written down and just needed indexing.
- Guard clauses: the early returns that stop a use case. Classified by exit scope,
  because `return@mapNotNull` skips one item while a bare `return` stops the work —
  reporting the first as "it stopped here" sends an investigation the wrong way.
- Workflow state machines, derived from the `when(step)` dispatch in each
  `*WorkflowImpl`: synchronous advances, the routing keys a step suspends on, and the
  `ItemHistory` rows it writes.
- Entry points: `explain` walks backwards to whatever actually triggers a class — the
  routing key, cron or HTTP route — rather than just naming its immediate caller.
- Tests mapped to their subject, with backticked case names as behaviour prose.

**Failure index**
- Every `logger.error/warn/info`, `error(...)` and `throw` with a message, indexed by its
  literal segments so a *rendered* message (values already substituted) matches back to
  the template. Interpolation holes are removed, `+` concatenation is joined, and a
  an MCP result helper is detected by what it BUILDS (a `CallToolResult` with
  `isError`) rather than by being named `error`. Kotlin only — the app's and
  vision's messages are not indexed — and ~8% of messages carry no literal run
  long enough to match.


**Domain status writes**
- Where each domain status is set, and by what. Deliberately *not* a transition graph:
  only about half of writes have a statically knowable from-state, so it reports the
  writes it can prove and counts the opaque ones separately. Enums that merely classify
  (`AccountPlatform`, `PreferenceType`) are excluded — nothing transitions through them.

**Doc verification**
- The claims the 16 `CLAUDE.md` files make — file paths, routing keys, symbols, gradle
  modules, version pins — checked against the code. Precision-first: an ambiguous claim
  (a bare filename, a metasyntactic path, an approximate count) is reported as
  *unchecked* rather than guessed at, because a false drift report costs more trust than
  a missed one.

**Data layer**
- All Exposed tables and columns, with nullability, defaults, indexes and references.
  Since there is no migration tool, DTO fields with no matching column are flagged.

**Across languages**
- TypeScript imports from the generated `controlresell*` packages, linked back to the Kotlin
  declaration they were generated from.
- Python/FastAPI routes and the `controlresell-vision` bus handlers.

## How it works

`tree-sitter` for real AST parsing (Kotlin, TypeScript/TSX), Python's `ast` for FastAPI,
and TOML/regex for build files. Parsing the whole workspace takes about 6 seconds.

Symbol resolution is **import-directed**: a bare `Foo` resolves against the file's own import
list first, then its package, then a globally unique simple name. That ordering matters here —
`Account`, `Order`, `Lot`, `Buyer` and `Supplier` all name different things in different repos,
and a naive global match would silently wire `controlresell-wholesale` to the backend.

Everything ControlResell-specific lives in `extract.py`, `messaging.py` and `httproutes.py`.
The parsers in `parsers/` only report what the source says, so they stay correct when the
house style shifts.

## Out of scope

`graphify` is a deterministic AST and regex tool. It does not parse English, and it will
not grow NLP heuristics to look thorough. Three classes of documentation claim are
therefore **OUT_OF_SCOPE**, permanently:

| Shape | Example from these docs | Why not |
|---|---|---|
| Enumerations stated as prose | "i18n **FR+EN** mandatory" (the app ships 8 locales) | Requires knowing a two-item list was meant to be exhaustive |
| Counts whose counting rule is unstated | "~25 route groups" | Three defensible answers: 40 route-builder calls, 21 route directories, 25 registrations |
| Scoped or threshold numbers | "478 issues across **4 modules**", "from **≥3 repos**" | Reads as a total, is not one — both produced false drift before the whitelist tightened |

Cardinality checks are therefore restricted to a **closed whitelist** of nouns whose count
cannot plausibly be scoped — routing keys, Exposed tables, locale directories — plus
version pins and file paths, which are structured by construction.

The consequence is worth stating plainly: real drift exists in these docs that the tool
cannot see. The webhook count (says six repos, is seven), the locale claim, and the
connector prefetch value (says 10, Helm says 50) are all genuine and all invisible here.
A clean `graphify docs` means *the structured claims hold* — not that the docs are true.

## Self-checking

`./graphify doctor` asserts the invariants that would make the graph untrustworthy, and
separately reports drift it merely observed. It exits non-zero on a failure, so it works
in CI:

- parse health (>99% of Kotlin files must parse cleanly)
- publish-site coverage — every `send*` call site in source must have become an edge.
  This is the regression guard that would have caught the top-level-route-function blind
  spot that once dropped 15 publishes.
- no code edge may cross a repo boundary the build graph does not permit
- cross-repo fully-qualified-name collisions must stay distinct nodes

The warnings are facts about the codebase, not bugs: artifacts pinned at several
different versions across repos, and routing keys with no publisher or no subscriber.

## Known limits

- **Static only.** Reflection and runtime-built names are followed only where the pattern is
  recognised. The slave `ServiceLoader` SPI is; a dynamically assembled routing key is not.
- **Test sources are excluded** by default. Pass `--include-tests` to include them.
- **Edges are never guessed.** If a type cannot be resolved, no edge is emitted — so recall is
  imperfect by design and precision is favoured. `graphify stats` reports the counts.
- **Two HTTP surfaces are not covered:** the backend's legacy kaccelero routers
  (`@APIMapping`, ~25 endpoints under 8 routers registered by `configureLegacyRouting()`)
  and route DSL that lives outside a `/routes/` directory or a `*Routes.kt` file
  (connector-slave's `SlaveHttpServerImpl`). The Ktor `@Resource` surface is complete.
- **HTTP coverage:** the Ktor `@Resource` surface and the backend's legacy kaccelero
  routers are both indexed. Route DSL living outside a `/routes/` directory or a
  `*Routes.kt` file is not (connector-slave's `SlaveHttpServerImpl`).
- **A stale checkout makes a stale graph.** Repo versions and commit SHAs are recorded in the
  summary's last table so drift is visible rather than silent.
- **The tree-sitter Kotlin grammar cannot parse `single<Iface> { Impl() }`** — without type
  information it is indistinguishable from a chain of `<` comparisons, so it lands as a
  `binary_expression`. `parsers/koin.py` matches that mis-parse shape deliberately; see the
  comment there before "fixing" it.

## Adding a repo

Nothing to configure. `workspace.py` discovers repos from build files at build time, so a repo
cloned into the workspace is picked up on the next `./graphify build`.

## Verified knowledge

`kb/claims.json` is the one artifact that cannot be rebuilt from source. The graph itself
takes 11 seconds; those claims came from discovery runs that read far more than the parsers
do, and they are re-verified against the tree on every build — a claim that stops holding is
reported stale rather than trusted forever.

**It is deliberately absent from this repo.** A knowledge store describes one workspace's
internals, which makes it both useless to anyone else and unsafe to publish. Point `KB` in
`cli.py` at your own store, or start empty and let `--reseed` build one.

`graphify know <topic>` returns what has already been established about this workspace —
conventions, gotchas and counts — each with its file:line evidence.

The point is to stop paying twice. Facts like "a browser slave registers its handler
through a `META-INF/services` SPI file naming a `TaskHandlerRouterProvider`" or "Exposed
keeps the CamelCase object name verbatim for an unnamed table" were each established once
by a real investigation. Without a store they get re-derived every session.

Claims are **self-verifying**: each carries a declarative check — a count, a file
predicate, a node or edge lookup — re-evaluated on every build. Checks are data, never
executable code. A claim whose check fails is marked `STALE` with the reason, and never
silently trusted. Of 565 seeded claims, 430 carry a working check.

## Freshness

Every query stats the source tree (~110ms) and rebuilds if anything changed, naming the
files that moved. A stale graph answers confidently and wrongly, and nothing about the
answer looks off — that is the failure mode most likely to waste an hour, so it is made
impossible rather than documented. `--stale-ok` skips the check.

Builds are incremental: parsed files are cached and re-used, so a no-op rebuild is ~2s
against ~6s cold. The cache is keyed on the parser source as well as on file content, so
changing a parser invalidates it rather than replaying objects that predate a new field.

## Setup

Nothing to do — the first `./graphify <anything>` creates the virtualenv and installs
requirements (~20s, once), then builds the graph. Python 3.10+ is the only prerequisite;
set `GRAPHIFY_PYTHON=python3.12` to pick a different interpreter.

Team-wide, this ships inside `controlresell-ai`, so `./install.sh` in that repo does the
setup and points the `graphify` Claude skill at this clone.

### Where it thinks the workspace is

The root is **discovered**, not configured: graphify walks up from its own directory until
it finds one holding two or more repos. That covers both layouts it actually runs in — as
a sibling of the repos, and inside `controlresell-ai/graphify/`.

```bash
./graphify root            # the resolved workspace root
GRAPHIFY_ROOT=/path/to/ws ./graphify build   # override for any other layout
```

A wrong root produces an *empty graph rather than an error*, so `build` prints the root it
used and shouts when it finds fewer than two repos.
