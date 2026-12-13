# Technical research notes

These are findings from building AuditGraph on HydraDB and SelfGraph during the hackathon. Each finding was observed while
running the code in this repository, not copied from marketing material. Where something is an inference, it is labelled
as one.

## 1. HydraDB

| Item | Finding |
|---|---|
| Version used | `graph-node 0.1.0+0deffbc91d26` (HydraDB 0.5.0 line), built from `hydra-db/hydradb` at commit `0deffbc91d262b34048e55af75ed08c80fab4449` |
| How it was obtained | The published container image (`ghcr.io/hydra-db/hydradb:0.5.0`) could not be pulled from our sandbox (registry blob host blocked), so we built it from source: `cargo +1.99.0 build --locked --release --features server-runtime --bin graph-node` with `LAGRAPH_LIB_DIR` pointing at LAGraph v1.0.2. System deps: `libcypher-parser-dev libgraphblas-dev clang libclang-dev cmake`. `scripts/hydradb_local.sh` falls back to the container image when Docker is available. |
| Interfaces | Bolt on `:7687` (used by SelfGraph via the Neo4j driver), HTTP on `:8443`, admin on `:9090` (`/readyz`). Bind addresses: `GRAPH_BOLT_ADDR`, `GRAPH_HTTP_ADDR`, `GRAPH_ADMIN_ADDR`. Auth is a bearer token passed as the Bolt password. |
| Query language | An OpenCypher subset backed by GraphBLAS. Seen in practice: `count(n)` fails, `count(*)` works; `labels()` and `type(r)` are unavailable; a relationship pattern needs exactly one type; `algo.SPpaths` / `SSpaths` / `MSpaths` procedures exist. |
| Data layout written by SelfGraph | Nodes labelled `Entity`, `Chunk`, `Source`, `SourceVersion`, `Evidence` and others, each with an `ns` (namespace) property and a JSON `doc` payload. All edges are `RELATES` with the relation type in the payload. |
| Durability settings used locally | `GRAPH_WAL_FLUSH_INTERVAL_MS=1`, `CLOUD_PROVIDER=local`, `RUST_MIN_STACK=33554432` (deep recursion in the planner needs a larger stack) |

## 2. SelfGraph

| Item | Finding |
|---|---|
| Version used | `0.3.1.dev0` from `hydra-db/selfgraph` at commit `ab2c77bb`. PyPI's 0.3.0 predates parts of the API we use (`find_path`, `relations.versions`, numbered `retrieve`). |
| Store | `HydraDBStore(uri, auth=("neo4j", token))`. SQLite is used only in isolated unit tests. |
| Writing | `insert.text(text, source_id=…, facts=…, event_time=…, contradiction=…)` chunks (512 tokens, 64 overlap, tiktoken), runs LLM extraction against a schema, resolves entities, and writes entities, relations, chunks and evidence. `insert.facts(…)` writes typed facts with evidence directly. |
| Entity ids | `selfgraph.entity_id(type, name)` normalises names and strips legal suffixes (`Meridian Holdings PLC` → `company:meridian`). Never guess ids: resolve with `entities.find(name, fuzzy=True)`. |
| Contradictions | Modes `warn`, `supersede`, `llm`, `off`. A `max_count` on a relation endpoint (for example `SUBSIDIARY_OF.from.max_count = 1`, `CFO_OF.to.max_count = 1`) makes a newer fact supersede the old one, while the history stays readable through `relations.versions`. |
| Time semantics | Every write has an effective `event_time`. **A later write overrides earlier versions from its own effective time onward, even when backdated.** AuditGraph therefore ingests sources in order of the latest date each one speaks for (`pipeline.latest_date`). |
| Time travel | `relations.list(valid_from, valid_to)` reads versions valid in a half-open range and **rejects an empty range**. Our point-in-time read uses a one-second window at the end of the day (`service.point_in_time`); a live integration test caught the bug where we first passed equal bounds. `neighbors` and `find_path` accept `as_of`. |
| Traversal | `neighbors(id, depth, direction, types)` returns relations at the result level, not per neighbour. `find_path(a, b, max_depth ≤ 4, types)` returns a shortest path with typed steps. |
| Retrieval | `retrieve(query, entity_ids=…, numbered=True, budget_tokens=…)` returns evidence-linked passages. `search()` over passages was too slow on 21K chunks (over 5 minutes) for the benchmark's hot path, so the benchmark ranks the graph-selected chunks with the same embedder used by the baseline. |
| Custom LLM | Any object exposing `async generate(system=, user=, output=PydanticModel)`. `llm_tasks` can switch off the agent-memory passes (preferences, decisions) that financial documents don't need. |

### Issues found (possible SelfGraph OSS contribution)

1. **Type aliases bleeding into entity aliases.** When the schema gave entity *types* aliases (for example Company: "corporation, firm"), a smaller model copied them into extracted *entity* aliases and produced `Thing` entities. Removing type aliases and using a stronger extraction model fixed it on our side. A prompt that separates "type synonyms" from "names this entity is also known as" would fix it upstream. This is a candidate for the $50 OSS prize and will be filed only if we can reproduce it on a minimal case.
2. **Forced tool calls on some Groq models.** Through litellm, `openai/gpt-oss-20b` rejected the forced `tool_choice` that instructor uses ("Tool choice is required…"). We worked around it with a JSON-mode client (`backend/app/services/selfgraph_llm.py`) that implements SelfGraph's LLM protocol.

## 3. Groq (LLM provider)

- Models used: `openai/gpt-oss-120b` for app extraction and investigator answers, `openai/gpt-oss-20b` as the benchmark answer model (switched from 120b, see BENCHMARK_METHODOLOGY.md) and `openai/gpt-oss-20b` for question interpretation in the investigator, and `qwen/qwen3.8-27b` as the benchmark judge. The judge comes from a different model family to reduce self-preference bias.
- Chat models on this Groq account: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` (from `/openai/v1/models`).
- Free-tier limits seen: 8,000 tokens/minute and 1,000 requests/day per model, and (confirmed by a 429 on 2026-12-13) **200,000 tokens/day for `openai/gpt-oss-120b`**. Measured answer calls average ~3,030 tokens (2,896 prompt + 138 completion), so the full run's 300 answer calls need ~910K tokens: about 5 days on the free tier, or one sitting on Groq's paid Dev tier (~$0.16 of answer tokens at the list prices in the config). `GroqClient` has a per-model sliding-window limiter, records queueing time separately from latency, and `RESUME=1` continues a run.
- Costs are computed from token counts × the published per-token prices in `benchmarks/configurations/financebench.json`. Verify prices at groq.com/pricing before quoting them.

## 4. FinanceBench

- Patronus AI, CC BY-NC 4.0. The open-source split has 150 questions over 84 documents. By source type, 112 questions are on 10-Ks, 15 on 10-Qs, 14 on earnings releases and 9 on 8-Ks. Each question has one gold document plus gold evidence pages.
- Question types: domain-relevant, novel-generated and metrics-generated. Many need numbers from statements or a calculation (for example a ratio).
- Why it fits AuditGraph: the core skill is the same as an investigator's. You must find the right filing for the right company and period, then the right statement inside it. That is a structural question a graph answers well (Company → FILED → Filing → COVERS_PERIOD → FiscalPeriod, and Filing → HAS_SECTION → statement chunks), and one where semantic similarity alone often lands in the wrong company or year.

## 5. Architecture decisions

| Decision | Reason |
|---|---|
| FastAPI backend on a persistent host, Next.js frontend on Vercel | HydraDB is a stateful server; Vercel functions are ephemeral and cannot host it. |
| App metadata (investigations, jobs, notes) in SQLite; all graph data in HydraDB | Keeps the graph store pure, with no second graph database and no graph facts outside HydraDB. |
| Risk indicators are deterministic rules over graph facts, not LLM judgements | Every lead is reproducible and explainable, and the rule text ships with each indicator. |
| Investigator answers only from retrieved graph facts, paths and passages, with citation validation | Rule 10 forbids invented sources. Citations that don't match the retrieved evidence are removed and reported. |

## 6. Known limitations

- LLM extraction is not perfect. Long entity names can be dropped, an occasional entity gets the generic `Thing` type, and jurisdiction names vary ("England and Wales" vs "United Kingdom"), which can register as a change. The Data Sources page shows the warnings for each job.
- Risk indicators are leads for review, not findings. Thresholds (25% concentration, 80% retained funds) are configurable heuristics, not regulatory definitions.
- Benchmark cost covers the answer LLM only. Local embedding and HydraDB compute are reported as time, not dollars.
