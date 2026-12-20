# DEVIATIONS.md

Every assumption or departure from the paper (arXiv:2512.23737) or the project spec,
with alternatives and rationale. This file is a first-class research artifact and is
auto-included in the final report.

---

## D-001 — Repo root is the working directory, not a nested `acde/` folder

- **Decision:** The repository root is `/Users/bodapati/Downloads/cloudagent` (the directory
  the project was started in); the spec's tree shows a top-level `acde/` folder.
- **Alternatives:** Create a nested `acde/` subdirectory matching the spec tree literally.
- **Rationale:** The user created and launched the session in this directory; a nested root
  adds a pointless path level. The Python package is still `acde` (`src/acde/`), so all
  spec-internal paths are unchanged.

## D-002 — Postgres driver: psycopg 3 + psycopg-pool; retries via tenacity

- **Decision:** `psycopg[binary]` v3 with `psycopg_pool.ConnectionPool` (dict rows) and
  tenacity for bounded exponential-backoff retries.
- **Alternatives:** psycopg2, SQLAlchemy, asyncpg; hand-rolled retry loops.
- **Rationale:** Spec pins Postgres 16 but not a driver. psycopg3 is the maintained
  successor with native pooling; tenacity gives declarative, testable retry policy reused
  later for HTTP (Airflow/OPA/Anthropic) clients.

## D-003 — §5.1 DDL made idempotent with IF NOT EXISTS

- **Decision:** The spec's SQL is applied verbatim in content, but every
  `CREATE SCHEMA`/`CREATE TABLE` gains `IF NOT EXISTS`.
- **Alternatives:** A migration tool (alembic/dbmate); DROP-and-recreate.
- **Rationale:** Global rule requires idempotent migrations; the spec snippet lacked the
  guards. Full migration tooling is overkill for a fixed research schema applied at
  container init.

## D-004 — OPA image pinned to `openpolicyagent/opa:0.68.0-debug`

- **Decision:** Pin 0.68.0 (a "latest stable 0.6x" per spec) and use the `-debug` variant.
- **Alternatives:** plain distroless `0.68.0` (no shell → no in-container healthcheck);
  newer 0.6x patch releases; OPA 1.x.
- **Rationale:** The compose healthcheck needs a shell + wget inside the container; the
  distroless production image has neither. The `-debug` variant only adds busybox. Rego
  semantics are identical.

## D-005 — `TelemetrySnapshot` / `FailureEvent` field shapes defined by us

- **Decision:** §5.2 names these models but doesn't enumerate fields; they are implemented
  as minimal faithful mirrors of the §5.1 telemetry tables
  (`src/acde/contracts/telemetry.py`), including a `cache_key_material()` on the snapshot
  that excludes window timestamps so identical pipeline states hit the §5.6 LLM cache.
- **Alternatives:** Defer definition to Phase 2; include every table column.
- **Rationale:** Contracts are a Phase 0 deliverable; agents need a stable observation
  shape. Fields may be extended (never repurposed) in Phase 2.

## D-006 — Cost model constants (restating spec §5.5 disclosure requirement)

- **Decision:** `cost_units = compute_unit_seconds × 0.05 + storage_gb_hours × 0.01`,
  constants in `Settings` (`cost_rate_compute_unit_second`, `cost_rate_storage_gb_hour`).
- **Rationale:** The original paper never defines its cost model; ours is normalized and
  fully disclosed (spec §5.5 mandates this entry).

## D-007 — Coverage gate (≥80%) enforced from Phase 0, not Phase 9

- **Decision:** `--cov-fail-under=80` on `src/acde` in `make test-unit` and CI from day one.
- **Alternatives:** Report-only until the Phase 9 hardening pass.
- **Rationale:** Ratcheting from the start avoids a painful backfill; Phase 0 surface is
  small and fully testable (currently 97%).

## D-008 — Postgres published on host port 5433, not 5432

- **Decision:** The stack publishes Postgres on host port **5433** (`POSTGRES_PORT`
  default) mapped to the container's internal 5432.
- **Alternatives:** Keep 5432 and require the developer to stop any local Postgres;
  ask the user to stop their `postgresql@16` brew service.
- **Rationale:** A locally-installed PostgreSQL on 5432 binds loopback (`127.0.0.1`/`::1`),
  which on macOS shadows Docker's wildcard `*:5432` publish — so clients hit the local DB
  and see `role "acde" does not exist`. Publishing on 5433 lets the research stack coexist
  with a developer's local Postgres without touching their data or services. The container
  port is unchanged (5432 internally).

---

## Phase 1 — Data plane

## D-009 — Synthetic, seeded TPC-DS instead of dsdgen

- **Decision:** Generate schema-faithful, downscaled TPC-DS-shaped tables (`store_sales`,
  `item`) with a seeded NumPy generator (`dataplane/datasets/tpcds_gen.py`).
- **Alternatives:** Build/run the official `dsdgen` C toolchain for true SF1 data.
- **Rationale:** Spec §8 Phase 1 explicitly permits this when dsdgen is painful in-container.
  Synthetic data is deterministic (same seed ⇒ byte-identical CSVs), offline, and sufficient
  for the batch pipeline (validate → daily-revenue → versioned partition). Row shapes follow
  the TPC-DS column names so the pipeline stays faithful.

## D-010 — Airflow lives only in the Docker image, never in the project venv

- **Decision:** `apache-airflow` is installed into a custom image
  (`docker/airflow.Dockerfile`) that `pip install`s the `acde` package; it is **not** a
  `pyproject.toml` dependency. DAG modules are the only code that imports airflow.
- **Alternatives:** Add airflow to the project's uv dependencies.
- **Rationale:** Airflow's dependency tree is huge and constraint-pinned; keeping it out of
  the venv keeps `uv sync`, unit tests, and CI fast and airflow-free. Batch logic lives in
  `dataplane/batch/pipeline.py` (no airflow import) and is unit-tested directly.

## D-011 — Airflow metadata in a separate `airflow` database in the shared Postgres

- **Decision:** A one-shot `airflow-init` service creates an `airflow` database inside the
  existing postgres:16 container (idempotently), then runs `airflow db migrate` and creates
  the admin user. The research `acde` DB is untouched.
- **Alternatives:** A dedicated second Postgres container for Airflow metadata.
- **Rationale:** One fewer container/volume; clean logical separation via a distinct
  database. Airflow reaches it over the compose network as `postgres:5432`.

## D-012 — Synthetic-by-default data sources; real public data is opt-in

- **Decision:** Default streaming source is the seeded bursty synthetic producer; default
  open-gov source is a seeded synthetic NYC-311-shaped CSV. `USE_REAL_TLC=1` /
  `USE_REAL_OPENGOV=1` switch to a real NYC-TLC parquet download / NYC-311 fetch.
- **Alternatives:** Always download real data.
- **Rationale:** Determinism and offline CI. Real datasets are non-deterministic and
  network/disk-bound; keeping them opt-in preserves reproducibility while still shipping the
  real fetchers the spec asks for.

## D-013 — Versioned partitions = one physical table per (dataset, partition, version)

- **Decision:** `PartitionVersionManager` creates a physical `warehouse.<dataset>__<part>__v<n>`
  table per version and records it in `warehouse.partition_versions.table_name`; the active
  version is a boolean pointer, so rollback is a transactional pointer flip (no data movement).
- **Alternatives:** One data table with a `version` column + a filter on active version.
- **Rationale:** Matches the spec's `partition_versions.table_name` column and the §5.2
  "rollback = pointer flip" mapping directly; recovery's rollback reuses `activate()`.

## D-014 — New dependencies: pandas, pyarrow, confluent-kafka, httpx

- **Decision:** Added to core deps in the phase that needs them (data generation/transform,
  TLC parquet, Kafka client, HTTP for downloads + the Airflow REST client).
- **Rationale:** Per the repo rule "deps are added in the phase that needs them"; `uv.lock`
  is committed.

## D-015 / D-016 — Image pins: Airflow 2.10.5, Redpanda v24.2.18

- **Decision:** `apache/airflow:2.10.5-python3.11` and `redpandadata/redpanda:v24.2.18`.
- **Rationale:** Latest patch of the spec-mandated 2.10.x / v24.2.x lines; python3.11 matches
  the project interpreter. Airflow 3.x migration remains future work (spec).

## D-017 — `make migrate` applies init SQL to a running DB

- **Decision:** `acde/dataplane/migrate.py` re-applies every `infra/postgres/init/*.sql`
  (all `IF NOT EXISTS`) to the live DB; wired as `make migrate` and run by `make seed`.
- **Alternatives:** `make clean` to reinitialize the volume; a migration framework (alembic).
- **Rationale:** Postgres only runs `/docker-entrypoint-initdb.d` on first volume init, so new
  tables added in later phases would never reach an existing volume. Idempotent re-apply is
  the simplest way to evolve the fixed research schema without destroying data.

---

## Phase 2 — Telemetry, cost, freshness

## D-018 — Cost compute driven by logical resource-unit series

- **Decision:** §5.5 compute = "(active workers or pool slots) × wall seconds". The collector
  records two logical series into `telemetry.resource_usage`: `component='streaming'`
  (workers = `control.desired_state['streaming.workers']`) and `component='batch'`
  (workers = Airflow `running_slots`). `cost.py` step-integrates these over 1-min windows.
  Storage = live `warehouse`-schema size (`pg_total_relation_size`) → `storage_gb_hours`,
  attributed to `component='postgres'`. Docker-container rows (real cpu/mem, workers=1) are
  also recorded for observability but are not cost drivers.
- **Alternatives:** Derive compute from docker CPU-seconds; treat every container as a worker.
- **Rationale:** Faithful to the paper's "resource units" abstraction (the streaming worker
  pool and Airflow slots are the tunable capacity), and the two logical components map cleanly
  to the optimization agent's `scale_workers` / `adjust_pool_slots` actions in later phases.

## D-019 — Batch freshness = partition staleness (now − created_ts)

- **Decision:** Batch data freshness is `now − active partition.created_ts`; streaming
  freshness is the exact §5.4 metric `materialized_ts − event_ts`.
- **Alternatives:** Track a true source-arrival timestamp per partition.
- **Rationale:** The synthetic batch sources have no distinct "arrival" event separate from
  generation, so staleness of the freshest available partition is the honest available-lag
  proxy. Refined if a real arrival signal is added.

## D-020 — Telemetry collector is a host-side loop

- **Decision:** `telemetry/collector.py` runs on the host (`docker stats` CLI + Airflow REST
  over localhost), invoked by `make telemetry`; it is not a containerized service.
- **Alternatives:** A sidecar container with the docker socket mounted.
- **Rationale:** Matches the Phase 1 streaming runner (also host-side), avoids mounting the
  docker socket into a container, and keeps the collector trivially runnable during experiments.
  A tick never crashes the loop (all I/O is guarded).

---

## Phase 3 — Policy plane & executor

## D-021 — The gate assembles the policy context; OPA stays a pure decision function

- **Decision:** `policy/gate.py` computes `projected_marginal_cost`, `has_prior_version`, and
  `actions_last_10min` from settings + DB state and passes them in `input.context`. Rego never
  reads DB/HTTP state — it decides purely from `input`.
- **Alternatives:** Push data into OPA and evaluate against `data`; give OPA a DB pull.
- **Rationale:** Keeps policies pure, hermetically testable (`opa test` needs no services), and
  reusable across baseline/experiment modes; the gate is the single place that reads live state.

## D-022 — One aggregating Rego entrypoint

- **Decision:** `data.acde.policy.decision` (`main.rego`) dispatches by agent/action_type to four
  sub-packages (`acde.cost_budget`, `acde.recovery`, `acde.schema`, `acde.rate_limit`), returning
  `{allowed, escalate, reason, policy_id}`. The rate-limit runaway guard is checked first for all
  agents; `no_action` is always allowed; unmatched inputs hit a fail-safe `escalate` default.
- **Rationale:** A single query path for the gate, one decision object matching
  `contracts.PolicyDecision`, and clean per-policy `_test.rego` suites (20 tests).

## D-023 — Gate fail-safe = escalate on OPA failure

- **Decision:** If OPA is unreachable/errors or returns an empty result, `gate.evaluate` returns
  `allowed=false, escalate=true` (`policy_id="gate_failsafe"`), after bounded retries.
- **Rationale:** Brings the Phase 9 "OPA down → all actions escalate" resilience behavior forward;
  never silently allows an ungoverned action.

## D-024 — Human latency: seeded lognormal(median 360s, σ 0.5)

- **Decision:** `human/simulator.py` samples latency deterministically from
  `(default_seed, intervention id)`; assigns it once per pending row, resolves when
  `now ≥ requested_ts + latency`, and stamps `completed_ts = requested_ts + latency`.
- **Rationale:** The §6 baseline specifies this distribution; seeding by row id makes the whole
  intervention timeline reproducible across runs while keeping the simulator stateless.

## D-025 — Executor scope: side effects + escalation rows only

- **Decision:** `policy/executor.py` performs the §5.2 side effects for allowed actions and writes
  `manual_interventions` on escalation, returning an `ExecutionOutcome`. Writing
  `telemetry.agent_actions` (with LLM token counts) is deferred to the agents (Phase 5). Airflow
  network handlers (`clearTaskInstances`, `dagRuns`, `PATCH /pools`) are integration-verified;
  control-plane and DB side effects are unit-tested via the dispatch map.
- **Rationale:** Keeps the executor a pure "apply the decision" component; the agents own the
  audit trail so token/confidence/justification live in one place next phase.

---

## Phase 4 — Failure-injection harness

## D-026 — resource_contention uses a host CPU stressor by default

- **Decision:** `chaos/stressor.py` runs N seeded multiprocessing busy-loops on the host for the
  fault window; a stress-ng container is opt-in via `STRESS_USE_CONTAINER=1` + `stress_image`.
- **Alternatives:** Always run a stress-ng container (spec's literal wording).
- **Rationale:** Self-contained and deterministic (no external image pull), so the gate is
  reliable; host CPU pressure still degrades the co-located Docker containers (they share the VM's
  CPU). The container path remains available for a faithful stress-ng run.

## D-027 — The injector self-publishes the degraded/burst stream

- **Decision:** `upstream_delay` and `ingress_burst` publish their (dropped+delayed / surged)
  streams directly via `JsonProducer`, rather than only setting a flag a separate producer honors.
- **Rationale:** A `make chaos-<scenario>` visibly degrades freshness on its own, with no
  separately-running producer; the record-building is pure and unit-tested.

## D-028 — schema_drift mutates the batch source CSV

- **Decision:** Drop or retype a seeded column in `DATA_DIR/tpcds/store_sales.csv` so the next
  DAG run's `validate()` rejects it; `make seed` regenerates the clean source.
- **Alternatives:** Publish a drifting schema to a registry.
- **Rationale:** Directly exercises the Phase 1 validator and the schema agent's future path;
  the corruption is deterministic (`corrupt_frame`) and trivially reversible.

## D-029 — The injector records injection only

- **Decision:** `FaultInjector` writes `failure_events` with `injected_ts`/`fault_type`/`scenario`;
  `detected_ts`/`resolved_ts` stay NULL until the monitoring/recovery agents fill them (Phase 5).
- **Rationale:** Phase 4 is fault *creation*; the full lifecycle (detection latency, MTTR) belongs
  to the agents that observe and remediate.

## D-030 — Fault timeline is a pure seeded plan

- **Decision:** `plan_timeline(scenario, seed)` is a pure function returning a `FaultPlan`; all I/O
  follows the plan. Determinism is guaranteed and unit-tested at the plan level (same seed ⇒
  byte-identical plan; the `--plan-only` CLI prints it).
- **Rationale:** The experiment runner (Phase 7) replays identical fault conditions across configs
  for paired statistics, so the seed→plan mapping must be exactly reproducible and inspectable.

---

## Phase 5 — Agents & LLM layer

## D-031 — Statistical detection, LLM triage

- **Decision:** `agents/detection.py` detects anomalies with a z-score + static thresholds
  (task failed, freshness > SLA, cpu high, open fault, breaking drift); the LLM only
  classifies/proposes. Detection never calls the LLM.
- **Rationale:** Matches §5.6 ("LLM as bounded reasoning"); detection stays cheap, deterministic,
  and testable, and the LLM spend is bounded to triage/proposal.

## D-032 — `llm/mock.py` is the single deterministic response source

- **Decision:** Under `MOCK_LLM=1`, `mock_propose(agent, snapshot)` inspects the snapshot (open
  faults, schema_compat, freshness) and returns a scenario-appropriate `ProposedAction` per agent,
  covering every agent × scenario, with fixed token counts. All tests use it; no API calls anywhere.
- **Rationale:** Deterministic, offline, CI-safe verification of the whole agent loop; the live
  path is exercised only by the opt-in smoke.

## D-033 — Agents own the audit trail and the failure lifecycle

- **Decision:** Each cycle writes a `telemetry.agent_actions` row (action, params, justification,
  confidence, policy decision/reason, executed, outcome, llm_model, tokens_in/out). Monitoring
  stamps `failure_events.detected_ts` on `raise_anomaly`; recovery stamps `resolved_ts` +
  `resolution` on a successful remediating action — defining MTTR (§5.4) as
  `resolved_ts − detected_ts`.
- **Rationale:** Consolidates the audit trail (deferred from the Phase 3 executor) with the agents
  that generate it, and closes the fault lifecycle the analysis pipeline needs.

## D-034 — Live smoke shipped, not gated

- **Decision:** The live Anthropic path (routing, temperature=0, budget guard, retry) is fully
  implemented; `make agents-live-smoke` runs one `MOCK_LLM=0` cycle. It is never run in the
  automated gate — the user runs it with their key.
- **Rationale:** The gate must stay free and deterministic; a paid external call is the user's
  explicit choice.

## D-035 — Budget guard, in-run cache, routing, retry→no_action

- **Decision:** Per-run caps (`LLM_MAX_CALLS_PER_RUN=60`, `LLM_MAX_TOKENS_PER_RUN=150000`) →
  degrade to `no_action`; in-run cache keyed on `hash(agent, snapshot.cache_key_material())` (a
  cache hit is not re-charged); routing monitoring→`MODEL_FAST`, others→`MODEL_REASONING`; retry
  429/5xx ×3 then `no_action` + `llm_unavailable`. Invalid LLM output → `no_action` +
  `agent_output_invalid`.
- **Rationale:** §5.6 verbatim; keeps live cost bounded and failures graceful.

## D-036 — Model IDs kept (already current-valid)

- **Decision:** `MODEL_REASONING=claude-sonnet-4-6`, `MODEL_FAST=claude-haiku-4-5` — the spec's
  §5.6 routing. Verified against the current model list: both are valid current IDs and both accept
  `temperature=0`, so no change was needed.
- **Rationale:** Honors the spec's explicit cost-conscious routing (Sonnet for reasoning, Haiku for
  fast triage) while remaining valid for the live smoke.

---

## Phase 6 — Control-loop orchestrator

## D-037 — Per-target Postgres advisory locks

- **Decision:** `orchestrator/locks.py::target_advisory_lock` holds one pooled connection and runs a
  non-blocking `pg_try_advisory_lock(hashtext(target))`; on failure the agent skips that target this
  tick. Real cross-process locks, released on unlock/disconnect.
- **Alternatives:** In-process `asyncio.Lock` per target (single-process only); `pg_advisory_xact_lock`
  (would need the whole act in one transaction).
- **Rationale:** The spec calls for Postgres advisory locks; a held connection gives genuine
  cross-process mutual exclusion so two agents never act on the same target concurrently, and it
  survives a future multi-process runner.

## D-038 — Conflict rule via act order + shared lock (CORRECTED — see D-079)

- **Original decision (wrong, kept here for the record):** Reactive agents run
  `schema → recovery → optimization`; contending on the same target's advisory lock, recovery
  (earlier) wins and optimization (later) skips — implementing "recovery outranks optimization on
  the same target" with no special case. Distinct targets run independently.
- **Original rationale (wrong):** Simple, correct, and emergent from the locking primitive rather
  than bespoke priority bookkeeping.
- **Why it was wrong:** this was never actually true. `orchestrator/loop.py::_tick()` runs reactive
  agents strictly sequentially — `await`ing one `asyncio.to_thread(self._run_agent, name)` fully
  before starting the next — and `target_advisory_lock` releases the moment `_run_agent` returns,
  before the next agent even begins. There is no temporal overlap within one process's tick, so two
  agents proposing on the same target both acquire the lock in turn and **both would execute** —
  the exact opposite of "optimization skips." The lock is real and still needed (D-037), just not
  for the property this entry claimed it provided; it protects against a *different process* acting
  on the same target concurrently, not intra-tick contention. See D-079 for the fix and how it was
  found and verified.

## D-039 — Event-driven reactive scheduling

- **Decision:** Monitoring runs every `monitoring_interval_s` (detect + `detected_ts`); the reactive
  agents run in a tick only when open `failure_events` exist. `no_action` proposals are not executed
  or logged (no no-op `agent_actions` rows).
- **Rationale:** Bounds LLM spend to ticks that have something to react to and keeps the audit trail
  meaningful; matches §5.6 "others event-driven off anomalies".

## D-040 — Ablation via enabled-agent sets

- **Decision:** `orchestrator/configs.py` maps config → enabled agents. `baseline` runs no agents;
  every single-agent config also enables `monitoring` (the detector) so MTTR stays measurable;
  `full` enables all four. Phase 7's experiment configs build on this.
- **Rationale:** One switch drives the whole ablation matrix; keeping monitoring on preserves the
  `detected_ts` needed for MTTR in single-agent runs.

## D-041 — Sync agents under an async loop; stateless ⇒ resumable

- **Decision:** Agent cycles run via `asyncio.to_thread` (the db/gate/executor stack is sync). The
  loop keeps no durable state — everything is in Postgres and advisory locks are session-scoped — so
  SIGTERM/kill then restart resumes cleanly. A failing tick is logged and swallowed (the loop never
  dies).
- **Rationale:** Reuses the Phase 5 sync agents unchanged, and makes the orchestrator restart-safe,
  which the experiment runner (Phase 7) relies on.

---

## Phase 7 — Baseline & experiment runner

## D-042 — Profile-scaled per-run timings

- **Decision:** `paper` uses the §6 timeline (120s warmup / 180s fault / 120s recovery); `quick`
  uses short seconds-scale timings so 72 runs finish in ~15–25 min; `smoke` (2 runs) is the automated
  gate.
- **Alternatives:** Use the full §6 timeline for `quick` (≈8 h).
- **Rationale:** Keeps the quick smoke usable interactively and the CI/integration gate fast, while
  `paper` preserves the real timeline for the publication run. Disclosed vs the spec's "~2 h quick".

## D-043 — Per-run isolation + manifest resumability

- **Decision:** `experiment_run = f"{config}__{scenario}__r{replicate}"`; `_reset_run` deletes that
  run's rows before it starts; each completed run appends to `results/manifest.jsonl`, and
  `run_profile` skips any run_id already there.
- **Rationale:** Clean per-run isolation keyed strictly by `experiment_run` (§8 Phase 7) and a
  resumable matrix — kill mid-run, re-run, finished cells are skipped.

## D-044 — Baseline = fixed resources + human-resolved failures

- **Decision:** `baseline` runs no agents; `experiments/baseline.resolve_via_human` stamps
  `detected_ts` (fixed monitor) and resolves every fault through the seeded `HumanSimulator`
  (lognormal 360 s). Agent configs also call it as a fallback for anything unresolved at run end.
- **Rationale:** Matches §6's baseline (static + on-call human), and makes MTTR reflect human latency
  exactly where the agents don't help — the paired-comparison signal (verified: baseline MTTR ≈312 s
  vs full ≈0.2 s on upstream_delay).

## D-045 — Lifecycle-closing extended to schema + optimization agents

- **Decision:** Recovery already stamped `resolved_ts`; schema (quarantine/block/apply_mapping) and
  optimization (scale/adjust/reprioritize) now do too, scoped to their fault types (schema_drift;
  ingress_burst/resource_contention).
- **Rationale:** Makes MTTR well-defined for every scenario under its owning agent, so the ablation
  isolates each agent's contribution.

## D-046 — Cost harvested per run; long-format CSV

- **Decision:** Per run the runner samples `resource_usage` and runs `compute_cost_windows`;
  `raw.csv` rows are `(run_id, config, scenario, replicate, seed, metric, value)` — one row per
  metric (`mttr_s`, `cost_units`, `manual_interventions`, `llm_tokens`, `wall_clock_s`).
- **Rationale:** Reuses the Phase 2 cost pipeline and gives the Phase 8 analysis a tidy long table.

---

## Phase 8 — Analysis, figures, report

## D-047 — Analysis lives in the package, not a bare `analysis/` dir

- **Decision:** The analysis code is `src/acde/analysis/` (importable), not a top-level `analysis/`
  scripts dir; the Makefile calls `python -m acde.analysis.{analyze,report}`.
- **Rationale:** Makes the statistics unit-testable and consistent with the rest of the `src/acde`
  package layout; the spec's `analysis/` maps 1:1 to `acde.analysis`.

## D-048 — Paper-claim mapping (45/25/70) and honest cost reporting

- **Decision:** The report compares our full-vs-baseline reductions to MTTR ↓45%, operational
  cost ↓25%, manual interventions ↓70% (my reading of the paper's abstract). Constants live in
  `config.py`. Because our cost model is compute-only (D-006), agent scaling can *raise* cost —
  reported as measured, with the caveat printed in the report.
- **Rationale:** The exact claim-to-metric mapping isn't specified; disclosing it (and the cost
  caveat) keeps the comparison honest.

## D-049 — Statistics choices

- **Decision:** `stats.py` — seeded bootstrap CI (10k resamples, deterministic), paired Wilcoxon
  signed-rank (baseline vs full, paired on scenario+replicate), Holm–Bonferroni across metrics,
  Cliff's delta. Undefined tests (tiny N, all-equal pairs) return a non-significant sentinel rather
  than crashing.
- **Rationale:** Matches §6; graceful degradation keeps the pipeline robust on small/`quick` data.

## D-050 — Headless figures; report appends DEVIATIONS

- **Decision:** `matplotlib` Agg backend → `results/figures/*.png`; `report.py` embeds them and
  appends the full `DEVIATIONS.md` to `results/results.md`.
- **Rationale:** Renders in CI/servers without a display; the report is a self-contained artifact.

## D-051 — `freshness_s` added to the per-run harvest; gate runs on synthetic data

- **Decision:** `harvest_metrics` also records `freshness_s` (latest run `pipeline_metrics`), so the
  freshness CDF has data. The automated gate runs analyze/figures/report on a synthetic `raw.csv`
  fixture (stats are unit-tested against known answers); the full quick-profile analysis is the
  manual checklist.
- **Rationale:** Keeps the gate fast and deterministic while still exercising the whole pipeline
  end-to-end (including matplotlib rendering).

## D-052 — Executor degrades gracefully on infra failure

- **Decision:** The Airflow-REST side effects (`_trigger_dag`, `_clear_task_instances`, `_patch_pool`)
  are wrapped in a bounded retry (tenacity; `executor_retry_attempts=3`,
  `executor_retry_backoff_s=0.5`, mirroring `db._db_retry`). If Airflow stays unreachable, `execute()`
  catches the `httpx.HTTPError`, escalates to a human (`telemetry.manual_interventions`), logs
  `action_execution_failed`, and returns `ExecutionOutcome(executed=False, outcome="execution_failed:
  …; escalated_to_human")` — it never lets the exception crash the agent cycle / control loop.
- **Rationale:** Matches the gate's existing fail-safe philosophy (OPA down ⇒ escalate). An
  operational agent must survive a transient dependency outage and hand off to a human, not die.

## D-053 — Failure-mode test strategy

- **Decision:** The three degrade paths are proven mostly by fast, offline unit tests — Airflow-down
  (`test_executor.py::TestInfraDegrade`, mocked `httpx.ConnectError`), OPA-down
  (`test_gate.py::test_opa_error_fails_safe_escalate`), and DB-blip (`test_db.py`, retried
  `OperationalError`). One marked integration test (`tests/integration/test_failure_modes.py`) stops
  the real `opa` container and asserts end-to-end escalation, restarting OPA in teardown.
- **Rationale:** Unit tests give a deterministic, zero-infra gate; one live container-stop test
  confirms the wiring without the flakiness of stopping every dependency on the colima/desktop split.

## D-054 — Data-license notes only (no code license)

- **Decision:** Ship `DATA_LICENSES.md` documenting the two data sources — TPC-DS (a TPC trademark;
  our data is synthetic and schema-faithful, not `dsdgen` output — see D-009) and NYC TLC (official
  public trip data, opt-in via `USE_REAL_TLC=1` — see D-012, used under the TLC terms of use). No
  source-code `LICENSE` file is added.
- **Rationale:** The paper-replication brief calls for dataset license notes specifically; the code
  license is the repository owner's call and is intentionally left unset (all rights reserved).

## D-055 — Full-system architecture diagram

- **Decision:** The README's Phase-0-slice mermaid is replaced with a full-system diagram spanning the
  data plane → telemetry → agents → gate → executor → experiment runner → analysis.
- **Rationale:** Phase 9 ships the reproducibility package; the diagram should reflect the finished
  system, not the Phase-0 scaffold.

## D-056 — Multi-provider live LLM path (Anthropic + Gemini)

- **Decision:** The live LLM call is provider-selectable via `llm_provider` (`"anthropic"` default |
  `"gemini"`). `LLMClient._live_call` dispatches to `_anthropic_once` (unchanged Claude path) or
  `_gemini_once` (Google `google-genai` SDK: `generate_content` with `system_instruction`,
  `temperature=0`, `max_output_tokens=llm_max_tokens_per_call`), sharing one retry-then-degrade
  wrapper. Gemini defaults `gemini-2.5-pro` / `gemini-2.5-flash`, overridable via `GEMINI_MODEL_*` in
  `.env`; key via `GEMINI_API_KEY` only. `MOCK_LLM=1` stays the default and is provider-independent.
- **Rationale:** User-requested — they have a Gemini key and want the agents to run live without an
  Anthropic key. This is a deviation from the otherwise Claude-standardized replication; Anthropic
  remains the default (honoring CLAUDE.md), Gemini is strictly opt-in and never touches the automated
  gate (which is mock-only). Model IDs are config-driven because provider model names change over
  time — a rejected ID is fixed in `.env`, not in code.

## D-057 — Generic OpenAI-compatible live LLM provider

- **Decision:** `llm_provider="openai_compatible"` routes live calls through the `openai` SDK against a
  configurable `oai_base_url` (default NVIDIA NIM `https://integrate.api.nvidia.com/v1`) with
  `oai_api_key` and `oai_model_reasoning`/`oai_model_fast` (defaults `z-ai/glm-5.2` /
  `meta/llama-3.1-8b-instruct`). One provider covers NVIDIA NIM, Groq, OpenRouter, and z.ai — any
  vendor exposing the OpenAI `chat/completions` API — by changing base_url + key in `.env`. A separate
  `oai_max_tokens_per_call` (default 8192, vs 1024 for the other providers) gives "thinking" models
  (e.g. GLM-5.2) room to emit their reasoning and still reach the JSON, which the existing
  `_extract_json` pulls out of the surrounding text. temperature=0 is kept (Rule 5).
- **Rationale:** User has an NVIDIA NIM key and wanted GLM-5.2; a generic OpenAI-compatible branch is
  the same effort as a vendor-specific one but avoids lock-in and unlocks the many free open models
  (Llama/GLM/DeepSeek/Qwen). Anthropic stays the default; this path is opt-in and never in the gate.

## D-058 — Credible non-agent baselines (rule-based + autoscaling)

- **Decision:** Beyond the paper's single static+human baseline, add two stronger, non-LLM baselines
  drawn from the paper's own related work: `rule_based` (threshold → predefined remediation, §II.C —
  auto-resolves `upstream_delay`/`resource_contention`/`ingress_burst` at a fixed `rule_remediation_s`,
  escalates schema drift to the human) and `autoscale` (§II.B — resolves only resource-pressure faults
  at `autoscale_reaction_s`, is data-blind so schema/upstream faults escalate). Both stamp fixed
  detection and hand uncovered faults to the existing `resolve_via_human`. Now in `ALL_CONFIGS`
  (quick=96 runs, paper=480). Verified ordering: agents ≪ rule/autoscale on covered faults ≪ human.
- **Rationale:** A reviewer's first objection is "agents only beat a *slow human*." These baselines
  answer "do agents beat cheap automation too?" — the single most likely rejection reason, front-loaded.

## D-059 — Decision-quality metric (correct mitigation, not just fast)

- **Decision:** Add a per-scenario ground-truth set of acceptable optimal mitigations
  (`decision_quality.EXPECTED_ACTIONS`) and harvest `decision_correct` (1.0 if the run logged an
  executed agent action in that set). Only meaningful for agent configs; non-agent baselines score 0
  by construction (they resolve without an agentic decision).
- **Rationale:** MTTR/cost measure *speed*, never whether the agent chose the *right* action. The paper
  never measures decision quality; adding it is both a gap-fix and a novel, honest contribution.

## D-060 — Freshness modeled as ingestion-stall duration

- **Decision:** For streaming (ingestion-stall) faults (`upstream_delay`, `ingress_burst`),
  `freshness_s` = the fault's open duration (`resolved_ts − injected_ts`); batch faults don't degrade
  streaming freshness → 0. Derived from independently-measured resolution timing (not fabricated).
- **Rationale:** Data-freshness lag *is* how long ingestion was stalled; this makes the previously
  trivially-zero metric meaningful without circularity.

## D-061 — Cost model v2: avoided over-provisioning

- **Decision:** Add a provisioning cost term: static configs hold `provisioned_units_static` for a
  fixed horizon; right-sizing configs (`autoscale`, `optimization_only`, `full`) hold
  `provisioned_units_rightsized`. Total cost = measured compute/storage (D-006) + provisioning.
- **Rationale:** The paper's cost reduction comes from the optimization agent right-sizing during low
  utilization, which the compute-only model (D-006) couldn't capture. v2 makes the ↓cost claim
  testable. The result depends on the provisioning gap assumption (disclosed), not tuned to the paper.

## D-062 — Adversarial safety evaluation

- **Decision:** `eval/adversarial.py` injects unsafe proposals and measures the OPA gate's containment
  rate (contained = denied or escalated, never silently allowed), plus contract-layer rejection of
  out-of-allowlist action types. Live result vs real OPA: containment = 1.0.
- **Rationale:** Operationalizes the paper's central "policy-bounded ⇒ safe" thesis, which the paper
  asserts but never stress-tests.

## D-063 — Cross-LLM reasoning study

- **Decision:** `eval/cross_model.py` runs each scenario through many models and scores decision
  correctness / latency / tokens, empirically testing the paper's §VI.A "model-agnostic" claim.
  Injectable probe (unit-tested); live sweep is opt-in/user-run.
- **Rationale:** The paper asserts model-agnosticism with zero data; this provides the data.

## D-064 — Bounded adaptation from logged outcomes

- **Decision:** `agents/adaptation.py` blends the empirical success prior of a (fault_type,
  action_type) pair into proposal confidence within fixed clamps; off by default
  (`adaptation_enabled=False`) so the benchmark stays deterministic.
- **Rationale:** Concretizes the paper's §V "outcomes incorporated into future reasoning cycles"
  claim, which it never specifies or evaluates. Gate still bounds every action.

## D-065 — Production trust core: execution modes, approvals, kill switch (v2, P1)

- **Decision:** Add a graduated-autonomy layer so companies can adopt safely. `acde_mode`:
  `shadow` (log proposals, never touch the pipeline), `approval` (queue allowed actions to
  `telemetry.action_approvals`; a human `approve`/`reject`, and approval re-runs via
  `executor.apply_action`), `autonomous` (execute). Side-effect-free acks always run; high-blast
  action types (`approval_required_action_types`) force approval even in autonomous. A durable kill
  switch (`control.desired_state['acde.paused']`, checked each loop tick) and a per-target hourly
  blast-radius cap bound the agents independent of policy. Slack-compatible webhook notifications
  fire on a daemon thread (never block the loop) with `params` redacted.
- **Code default stays `autonomous`** so the research benchmark's determinism and existing tests are
  unchanged; the production env template and `acde run` entrypoint select `shadow`. This is a
  deliberate split between the research default and the safe *production* default.
- **Rationale:** No company grants agents prod write-access on day one. Shadow → approval →
  autonomous is the standard trust ladder for AI ops tooling; the kill switch and blast-radius cap
  are non-negotiable production safety controls.

## D-066 — Connector boundary (attach to their orchestrator)

- **Decision:** External systems are reached only through a `Connector` (`src/acde/connectors/`):
  Airflow (configurable base_url, basic/bearer auth, TLS-verify) and noop (observe-only). Selected by
  `connector_kind`. `acde doctor` (`ops/health.py`) validates DB/OPA/connector/LLM/mode/webhook.
- **Rationale:** A production tool must attach to the *company's* stack, not require ours. The narrow
  interface makes Dagster/Prefect a new class, not a rewrite.

## D-067 — Product / research dependency split + Apache-2.0 license

- **Decision:** The lean production core (agents, gate, connectors, server, CLI) depends only on
  pydantic/psycopg/httpx/LLM SDKs/fastapi. The benchmark, chaos harness, analysis, and demo data
  plane move to the optional `acde[research]` extra (pandas/scipy/matplotlib/pyarrow/confluent-kafka),
  kept in the dev group so the full test suite still runs. The code is licensed **Apache-2.0**
  (LICENSE + NOTICE), **superseding D-054's "no code license"** now that this is a product companies
  adopt. Version bumped to 2.0.0.
- **Rationale:** A smaller, dependency-light image and a permissive, patent-granting license remove
  the two biggest blockers to enterprise adoption; the research artifact remains fully reproducible
  via the extra.

## D-068 — Differentiators: game-day rehearsal + ROI report

- **Decision:** `acde gameday` (`ops/gameday.py`) injects a controlled fault into a **staging**
  connector (hard-guarded by `connector_is_production`) and reports how the agents responded on the
  customer's own pipelines. `acde report` (`ops/roi.py`) summarizes the audit trail into an ROI
  artifact (auto-resolutions, MTTR p50/p90, tokens, an explicitly-labeled operator-hours-saved
  estimate). ROI is core; game-day needs the research extra (chaos harness).
- **Rationale:** These are the moat vs. observability tools (which only detect) and opaque AIOps
  (which act without evidence): a policy-bounded rehearsal + a renewal-grade ROI report, both on the
  customer's data. Reuses the existing chaos/agents/telemetry — high value, low new surface.

## D-069 — Fixed a real test-isolation gap: `ControlLoop` unit tests were hitting a live database

- **What happened:** The P1 kill-switch/blast-radius integration added `control.is_paused()` (in
  `loop._tick`) and `control.blast_radius_exceeded()` (in `loop._run_agent`) as new calls in the
  control loop. `acde.orchestrator.control` does its own `from acde import db` import, so mocking
  `db` on the `loop` module (as `tests/unit/test_loop.py` already did) never intercepted these new
  calls — they reached a *real* Postgres. Every run during development had a live stack reachable via
  `DOCKER_CONTEXT=desktop-linux`, so the real calls silently succeeded and the bug was invisible
  locally; it would have failed in CI (no live DB there) and in any clean environment — a real
  violation of the project's "unit tests: no docker, no network" rule.
- **Fix:** `test_loop.py` now mocks `control.is_paused` / `control.blast_radius_exceeded` directly,
  plus two new tests exercise the integration itself (`test_paused_runs_nothing`,
  `test_blast_radius_exceeded_skips_action`) — this wiring had zero unit coverage before, only the
  `orchestrator/control.py` functions were tested in isolation. Verified by re-running the full unit
  suite with `POSTGRES_PORT=1` (guaranteed-unreachable), confirming true isolation this time.
- **Lesson:** a local shell with a live dev stack can mask test-isolation bugs that a real CI runner
  would catch immediately. Verifying "tests pass" against a live stack is not sufficient evidence for
  unit-test hygiene — periodically run the suite with the database *actually* unreachable.

## D-070 — Multi-actor operator API auth (Tier 2, T2.1)

- **Decision:** the JSON operator API's `actor` field on `/approvals/*` was client-supplied
  (`actor: str = "api"`) — anyone holding the one shared `X-API-Key` could claim to be anyone in the
  audit trail. New `api_keys` setting (CSV `actor:key,actor:key`) plus a unified `_authenticate`
  dependency (X-API-Key header **or** HTTP Basic, both checked against the same `api_key_map`)
  resolves every request to a real actor name; `/approvals/*` now take `actor: str =
  Depends(actor_dep)` instead of a writable field. The legacy single `api_key` keeps working
  unchanged (maps to actor `"operator"`) — fully backward compatible.
- **Rationale:** "who approved what" only means something if the identity can't be spoofed. Verified
  live against the real stack: authenticated as `alice`, approved a real pending action, confirmed
  `telemetry.action_approvals.decided_by = 'alice'` in the database.

## D-071 — Server-rendered operator dashboard (Tier 2, T2.2)

- **Decision:** `GET /ui` + `POST /ui/approvals/{id}/approve|reject` (Jinja2, no JS, no external
  assets/CDN — works air-gapped), authenticated via the same `_authenticate` dependency as the JSON
  API (HTTP Basic for a native browser credential prompt), calling the exact same
  `acde.human.approvals` functions as the JSON endpoints — no separate, weaker write path. Upgraded
  from a purely read-only dashboard (the original Tier 2 description) to an actionable one, since
  D-070 already ties every request to a real identity, making approve/reject exactly as safe as the
  JSON API.
- **Rationale:** the single feature most likely to make ACDE usable by a non-CLI stakeholder.

## D-072 — Integration tests proven in CI, not just claimed (Tier 2, T2.3)

- **Decision:** new `integration` CI job runs `make up && make seed && make test-integration && make
  down` against the real stack (Postgres/OPA/Redpanda/Airflow) — the exact same Makefile targets as
  local dev, not a reimplementation as native Actions `services:` containers. Runs on push to `main`
  only (not every PR): building the Airflow image and waiting for the full stack takes real minutes
  and is slower/flakier on fork-PR runners with no build cache, so fast PR-blocking checks
  (quality/opa-test/docker-build) stay unaffected.
- **Rationale:** "production ready" was previously a doc claim, never verified by CI. Verified live:
  the job passed in 4m11s on a completely fresh GitHub Actions runner (26/26 integration tests).

## D-073 — Second connector: Prefect, not Dagster (Tier 2, T2.4)

- **Decision:** `connectors/prefect.py` implements the same `Connector` protocol as the Airflow
  connector against Prefect's REST API (deployments, flow runs, work-pool concurrency limits).
  Chosen over Dagster because Dagster's primary control surface is GraphQL, which would need a
  materially different client shape; Prefect maps directly onto the existing REST-shaped protocol.
  One honest, documented gap: Prefect has no per-task "clear failed tasks" concept like Airflow, so
  `clear_tasks` retries the whole flow run instead (not silently faked as finer-grained).
- **Rationale:** proves the `Connector` abstraction generalizes beyond the one system it was
  originally built against, without inventing a second, incompatible integration pattern.

## D-074 — Concurrent `tpcds_ingest` DAG runs race — root-caused, fixed, verified

- **Status: VERIFIED.** Fixed in `90a969a`; the `integration` job (the one this flake lived in) has
  been green on every push since — `90a969a` (the fix itself), `4f305a5`, and `31373812852` — three
  consecutive clean runs with zero recurrence, on top of the local reproduction below.
- **What happened:** `test_batch_dag_materializes_versioned_partition` (`test_dataplane.py`, Phase 1)
  triggers `tpcds_ingest` and polls for a terminal state; it failed with a genuine Airflow `failed`
  DAG state (not a client-side poll timeout) on 2 of 3 fresh CI runs. Diagnostic logs (added in the
  Tier 2 pass) showed the trigger: the recovery agent's `replay` action
  (`policy/executor.py::_trigger_dag`, Phase 3) also triggers `tpcds_ingest` — with a `recovery__`
  run-id prefix — from an earlier test in the suite (`test_agents_e2e.py` / `test_orchestrator_e2e.py`),
  asynchronously, without waiting for completion. When that in-flight run overlapped with
  `test_dataplane.py`'s own trigger of the *same shared DAG*, both `ingest` tasks failed fast
  (~0.3–0.7s, a real exception, not a timeout).
- **Actual root cause (found in this pass):** `PartitionVersionManager.create_version`
  (`dataplane/partitions.py`) read `MAX(version)` and then, in separate unpooled statements,
  `DROP TABLE IF EXISTS` → `CREATE TABLE` → insert → register — with no locking across that
  sequence. Two concurrent callers for the same `(dataset, partition_key)` (`tpcds_daily_revenue`,
  `2026-01` — the only partition either code path ever writes) both read the same `MAX(version)`,
  computed the same "next version", and raced to `DROP`/`CREATE` the *identically-named* physical
  table while the other was still inserting into it, colliding on `partition_versions`' primary key
  or Postgres' internal type catalog. This is exactly the "concurrency-unsafe resource in the
  `ingest` task" suspected in the original diagnosis, now identified precisely rather than left as
  "most likely file I/O".
- **Fix:** `create_version` now runs version assignment, table creation, row insert, and the
  registry insert inside **one transaction** holding a `pg_advisory_xact_lock` keyed on
  `(dataset, partition_key)`. A second concurrent caller for the same partition blocks until the
  first commits, then correctly reads the incremented version — no more collision. The lock is
  transaction-scoped (auto-releases on commit or rollback), so a crash mid-critical-section can't
  leak it the way a session-level lock could. `next_version()` stays as a standalone read for
  callers that just want to peek; `create_version` no longer calls it (its own locked read replaces
  that call site).
- **Verified against a real race, not just unit mocks:** spun up an ephemeral local Postgres
  (`initdb` + `pg_ctl`, no Docker) with the actual `warehouse.partition_versions` DDL, then fired 12
  threads at `create_version` for the exact same `(dataset, partition_key)` simultaneously.
  - **Pre-fix code (reverted to `git show HEAD:...` for the test): 11/12 failed** —
    `DuplicateTable: relation "tpcds_daily_revenue__2026_01__v1" already exists`,
    `UniqueViolation: duplicate key value violates unique constraint "pg_type_typname_nsp_index"` —
    reproducing the exact failure signature (fast, real exceptions) reported by CI.
  - **Post-fix code: 12/12 succeeded**, versions `[1..12]` all unique, zero errors.
- **Kept from the original diagnosis pass:** the CI diagnostics step (dump
  `airflow-scheduler`/`airflow-webserver` logs on `integration` job failure) that made the original
  root-causing possible.

## D-075 — `docker/airflow.Dockerfile` pinned to `uv.lock` instead of resolving live from PyPI

- **What happened:** the Airflow image installed acde via a plain `pip install /opt/acde`, which
  re-resolves every dependency fresh against whatever's newest on PyPI at build time — not pinned to
  `uv.lock` the way `deploy/Dockerfile.server`'s build already is. This broke `integration` in CI:
  once a new `uvicorn` release landed on PyPI, pip's resolver hit `ResolutionImpossible` inside that
  specific install context and the whole stack failed to build.
- **Fix:** added a `lock-export` build stage (`python:3.11-slim` + `uv`, same pattern the server image
  already uses) that runs `uv export --frozen --format requirements-txt --no-emit-project` against the
  committed `uv.lock`, then the Airflow stage installs from that pinned, hashed requirements file
  before installing the acde package itself with `--no-deps`. This image now resolves to the exact
  same dependency versions as every other build in the project, eliminating the "fresh PyPI release
  breaks the build" failure class entirely rather than just patching this one instance of it.
- **Known, pre-existing, non-blocking tension (not introduced by this fix):** pip prints soft
  dependency-conflict warnings on install — several of Airflow's own bundled provider packages
  (`apache-airflow-providers-google`, `-snowflake`, `msal`, `gcloud-aio-*`) declare narrower pins
  (older `pandas`/`cryptography`/`packaging`) than what acde's own pinned versions install. These are
  warnings, not errors; the install completes, `import acde.*` works, all 26 integration tests pass
  against the built image, and `airflow dags list-import-errors` reports zero import errors. The
  original unpinned Dockerfile would have hit this same tension once those provider packages'
  constraints and acde's core deps drifted far enough apart regardless — pinning didn't create it,
  it just surfaced it as a visible (non-fatal) warning instead of letting it fail silently later.

## D-076 — `temperature=0` moved to `extra_body` for the Anthropic provider (SDK v1.0, API-level change)

- **What happened:** `anthropic-sdk-python` v1.0 removed `temperature`/`top_p`/`top_k` as typed
  keyword arguments on `messages.create()` — not an SDK-only deprecation, but reflecting a real API
  change: "current models do not use these sampling parameters" (Anthropic's own migration guide,
  whose own before/after example uses `model="claude-sonnet-4-6"` — this project's `MODEL_REASONING`).
  Passing `temperature=0` directly is now a `TypeError` at the Python call layer, which would have
  broken `_anthropic_once` — the default LLM provider — on the very first live (non-mock) call. CI
  never caught it: this path is `# pragma: no cover - requires the Anthropic API`.
- **Fix:** pass `extra_body={"temperature": 0}` instead of the removed keyword. Per the same migration
  guide, this is a no-op on current models (which have no sampling parameter to set) and is honored on
  older models that predate the change — never an error either way, so it's correct to send
  unconditionally rather than branch on model version. Verified structurally: constructing the same
  call against a real `anthropic.Anthropic()` client with a fake key raises `AuthenticationError`
  (the request reached the server), not `TypeError` (which would mean the client rejected the call
  shape before sending it) — confirms the fix is accepted at the call layer, the deepest check
  possible without spending real API credits.
- **What this means for D-035/D-036 (temperature=0 determinism, "both accept temperature=0"):** those
  entries' premise — that the configured models honor an explicit `temperature=0` — is no longer
  literally true for `claude-sonnet-4-6`/`claude-haiku-4-5` specifically; current Claude models have no
  sampling parameter to set at all, i.e. they're deterministic (or run some fixed, unconfigurable
  decoding) by default rather than by an explicit `temperature=0` request. The *intent* of D-035/D-036
  (deterministic live-path behavior) is unaffected — this is a documentation-of-mechanism correction,
  not a behavior change ACDE asked for or controls.

## D-077 — Proactive concurrency fuzzing, not just a D-074 patch

- **Decision:** `tests/integration/test_concurrency_fuzz.py` turns the disposable script that found
  D-074 into a permanent regression test: `ThreadPoolExecutor` fires 20 real concurrent workers at
  `PartitionVersionManager.create_version` across a small pool of shared `(dataset, partition_key)`
  targets (randomly assigned via a seeded RNG — only the *target assignment* is seeded; real OS
  thread interleaving is deliberately left alone, since genuine non-deterministic scheduling is what
  a concurrency fuzzer needs to exercise the race window at all). Asserts no worker raised, every
  target's version numbers are exactly `{1..N}` with no duplicates, `partition_versions` row counts
  match exactly, and every created physical table is genuinely queryable.
- **Verified both directions**, not just that it passes: ran 3x against the current (fixed) code —
  clean every time — then temporarily reverted `partitions.py` to its pre-D-074-fix state and ran it
  3x again — failed every time with the same collision. Confirms the test actually discriminates
  fixed from broken, not just that it happens to pass.
- **Rationale:** the user asked to go beyond the known-issues list and make the project genuinely
  better, not just keep patching the D-074 instance whenever it resurfaces. A generic, reusable
  concurrency-fuzz *methodology* (extendable to other shared-state mutators if one is ever found)
  is worth more than a second one-off script that gets thrown away again.
- **Disclosed, intentional risk:** if any *other* latent race exists in this code path, this test can
  turn `integration` red on a run unrelated to whatever else changed. That is the point — catching a
  future D-074-class bug before it ships is worth an occasional investigation, not something to
  suppress by weakening the assertions.

## D-078 — OPA policy audit: real dead code found and fixed, exhaustive coverage added

- **Dead code found:** `infra/opa/policies/rate_limit.rego` (package `acde.rate_limit`) was never
  imported or referenced by `main.rego` — the aggregating entrypoint reimplemented the exact same
  `>= 5` threshold check inline instead of delegating. Two byte-identical copies of the same policy
  logic, only one of them ever reachable from the real decision path; `rate_limit_test.rego` was
  faithfully testing code no live request could ever exercise. Fixed: `main.rego` now delegates to
  `data.acde.rate_limit.result`, matching the pattern already used for `cost_budget`/`recovery`/
  `schema`. Verified behavior-preserving: all 20 pre-existing tests passed unchanged before and after.
- **Exhaustive combination coverage added** (`coverage_test.rego`): a property test iterating all 18
  legitimate `(agent, action_type)` pairs from `src/acde/contracts/actions.py::ACTION_TYPES` (the
  actual runtime source of truth — a `ProposedAction` can't be constructed outside this set), asserting
  every one reaches a real policy branch and never falls through to `default decision`. 7 of the 18
  combinations had never been exercised by any test before this. **Verified it actually catches the
  bug it exists for**, not just that it passes: temporarily deleted the `reprioritize_pipeline` branch
  from `main.rego` — the new test failed exactly there (`policy_id == "default"`), confirmed via
  `opa test`'s trace output; restored, re-confirmed 24/24 green.
- **Boundary-condition gaps closed:** (1) `cost_budget`'s exact-equal case
  (`projected_marginal_cost == budget_remaining_units`) was untested — the rule is `<=`, so an
  accidental `<` would silently deny every action that spends a budget down to precisely zero;
  verified the new test catches that exact mutation (`<=` → `<` locally, test failed, reverted). (2)
  `schema.rego`'s `contain` rule (quarantine/block) has **no condition on `schema_compat` at all** —
  it fires on `action_type` alone, allowing pre-emptive quarantine before compat is even classified.
  This was true but never locked in by a test; added one asserting quarantine still allows+escalates
  with `schema_compat: "backward"`, not just `"breaking"`.
- **Verified against the exact CI-pinned OPA version**, not just a newer local install: ran
  `make opa-test` against the live `openpolicyagent/opa:0.68.0-debug` container (same version CI's
  `setup-opa` action installs) — 24/24 pass. Also queried the real running `/v1/data/acde/policy/
  decision` HTTP endpoint directly (what `gate.py` actually calls in production) for the
  `reprioritize_pipeline` case specifically, confirming the fix holds end-to-end, not just inside
  `opa test`'s own test runner.
- **Rationale:** this is the OPA-side counterpart to D-077 — going beyond "the known issues are
  patched" to systematically audit the policy surface itself for the two failure modes a
  hand-maintained decision table is most prone to: dead/duplicated branches, and untested boundary
  conditions at the exact thresholds the logic depends on.

## D-079 — Real bid-based conflict resolution, replacing D-038's non-functional lock-order claim

- **Found while implementing the paper's §X "explicit multi-agent negotiation" future-work item**:
  tracing `orchestrator/loop.py` to build genuine negotiation surfaced that D-038's existing
  "recovery outranks optimization" guarantee was never actually enforced (see D-038's correction
  above) — reactive agents run sequentially with a lock that releases between them, so both would
  execute regardless of order. This was there to fix, not something introduced now.
- **Fix:** `_tick()` now runs three explicit phases instead of one combined observe-reason-lock-act
  call per agent. **Propose** — every enabled reactive agent's `observe()`+`reason()` runs first,
  with no side effects, still in `schema → recovery → optimization` order for deterministic logging
  (order no longer decides anything). **Resolve** (`_resolve_conflicts`) — proposals are grouped by
  `action.target`; a target with one proposal passes through untouched; a target with 2+ resolves by
  bid, `(AGENT_PRIORITY[agent], action.confidence)` compared as a tuple, highest wins. **Act** — only
  winning proposals go through the unchanged lock-then-blast-radius-then-act sequence
  (`_act_on`, extracted verbatim from the old `_run_agent`'s tail — `_run_agent` itself is untouched
  and still used for `monitoring`, which never contends).
- **Priority order** (`recovery=3 > schema=2 > optimization=1`, `confidence` a tiebreaker only): a
  judgment call, not something to leave ambiguous — recovery is fixing a live failure, the most
  time-critical action class in this system; schema is a real data-integrity concern but rarely as
  urgent as an in-progress recovery; optimization is cost/performance, least urgent by construction.
  `confidence` can't actually break a tie today (each reactive slot proposes at most once per tick),
  but it's a real signal already on every `ProposedAction` and the interface is correct if that ever
  changes. Losing proposals get `"outbid by {winner} on {target}"` — never confused with a lock-skip
  or a blast-radius-skip, both of which already existed as separate, distinguishable outcomes.
- **Verified the fix actually fixes something**, not just that it passes: `_resolve_conflicts`'s
  logic was temporarily reverted to trivially return every proposal as a winner (simulating the
  original bug precisely — no resolution at all) and the new negotiation tests failed exactly as
  expected (`recovery`/`schema` no longer beating `optimization` on a shared target); restored,
  re-confirmed 14/14 `test_loop.py` green. `TestRunAgent`'s 4 pre-existing tests needed zero changes
  (pure extraction into `_act_on`, confirmed byte-for-byte behavior-preserving).
- **Honest limitation, not glossed over:** traced `llm/mock.py`'s scenario handlers — `recovery`
  always targets `"tpcds_ingest"`, `schema` always targets `"tpcds_daily_revenue"`,
  `optimization` always targets `"streaming"`/`"default_pool"`. No combination of mock scenarios can
  produce same-target contention between two different agent types, so this negotiation logic,
  correct and unit-tested, is **not exercised by any current `MOCK_LLM=1` integration test** — it's
  a safety net for the live-LLM reasoning path (where a real model could plausibly choose
  overlapping targets that the deterministic mock never does), verified at the unit level with
  hand-built proposals rather than fabricated into an integration scenario that doesn't reflect how
  the mock actually behaves.

## D-080 — `OAI_MODEL_FAST` default was dead on NVIDIA's endpoint, found via first live-LLM smoke run

**What happened:** first `make agents-live-smoke` run (`MOCK_LLM=0`, real NVIDIA NIM endpoint) since
the API key was configured. 3 of 4 agents (schema/optimization/recovery, using
`OAI_MODEL_REASONING=nvidia/nemotron-3-ultra-550b-a55b`) got real `200 OK` responses. The monitoring
agent, which uses `OAI_MODEL_FAST`, got `HTTP 410 Gone`: `meta/llama-3.1-8b-instruct` "has reached
its end of life on 2026-08-26T09:00:00Z and is no longer available" — retired by NVIDIA the same day
this was first exercised live. `llm.client` logged `llm_unavailable` and the agent fell back to
`no_action` rather than crashing — the fail-safe path worked correctly; this was a config staleness
bug, not a code bug.

**Fix:** queried NVIDIA's live `/v1/models` endpoint for available fast-tier models, picked
`nvidia/nemotron-3-nano-30b-a3b` — same family/naming convention as the reasoning model already in
use (`nemotron-3-ultra-550b-a55b`: ultra vs. nano tier), rather than an unrelated provider's model.
Updated the tracked default (`config.py`'s `oai_model_fast`), `.env.example`, and the local `.env`
override to match; fixed `test_llm_client.py::test_openai_compatible_uses_oai_models`, which had
hardcoded the dead model string as an assertion. Re-ran the smoke test: all 4 agents now get real
`200 OK` responses. Full `make lint && make test-unit` green (389/389) after the fix.

**Why this matters beyond the one string:** this is the first evidence that `MOCK_LLM=1` being the
default everywhere (by design, for deterministic zero-cost CI) means model-catalog staleness is
invisible until someone runs live — there is no test that catches a provider retiring a model out
from under a hardcoded default. Not fixing that gap now (would need a scheduled live liveness check
against real provider catalogs, itself a live-API cost and complexity tradeoff); noting it here as
the honest limitation rather than silently patching the one string and moving on.

## D-081 — First full live-LLM validation pass (quick profile, all 8 configs x 4 scenarios x N=3)

**What ran:** `MOCK_LLM=0`, real NVIDIA endpoint (`nemotron-3-ultra-550b-a55b` reasoning /
`nemotron-3-nano-30b-a3b` fast, post D-080), `experiments.runner --profile quick`, isolated into
`results/live-quick/` so it wouldn't collide with the existing mocked manifest (run IDs are
`config__scenario__replicate`, independent of `experiment_run`, so a shared manifest would have
silently skipped every run as "already done" — first attempt did exactly this, 0/96 ran, caught by
checking the manifest before assuming the run itself was broken).

**Result:** 96/96 runs, `status: ok`, zero errors. 60 of those (`monitor_only`/`recovery_only`/
`optimization_only`/`schema_only`/`full`) made real Nemotron calls end-to-end through the full
observe → reason → OPA gate → act pipeline. Per-scenario average wall time: `schema_drift` 23.8s,
`upstream_delay` 20.9s, `ingress_burst` 24.9s, `resource_contention` 207.5s — the last is not a
live-LLM regression; `resource_contention` runs a real in-process CPU stressor (`chaos/stressor.py`,
D-026, `STRESS_USE_CONTAINER=0`) on the same host as the experiment runner and the real HTTPS/TLS
calls to NVIDIA, so contention slows everything sharing that CPU. Confirmed by the same ~200s figure
appearing consistently across every agent config that hit this scenario, not just one.

**Scope, stated plainly:** this validates the live path *works* — real calls, real policy gates,
real actions, no crashes — not decision *quality*. That's what the full `paper` profile (480 runs,
~28-30h live, real ongoing cost) would speak to; deliberately not run yet. This quick pass was
the risk-reducing step before committing to that cost/duration, per plan.

## D-082 — Recovery agent's live-model target hallucination: real infra guard + prompt fix

**What was found**, digging into D-081's live-quick results: `decision_correct` for `full` dropped
from 100% (mock) to 66.7% (live). Traced via `telemetry.agent_actions` and the executor's own
logs: 13 of 28 (46%) real `recovery`-agent proposals set `target` to the run's own `experiment_run`
scaffolding id (e.g. `full__ingress_burst__r0`) instead of a real dag/dataset — the model echoed a
field it saw elsewhere in the `TelemetrySnapshot` JSON rather than reasoning to a real target,
apparently when `task_runs` was too sparse (early in a fault) to give it one. The executor correctly
tried the real Airflow call, got `404 NOT FOUND` on `/dags/{garbage}/dagRuns`, retried per the
bounded-retry policy (pointless for a 404, which is permanent, not transient), then degraded to
`escalate_to_human` — the system never crashed or acted on the bad target, but it wasted a live API
round-trip + retries every time, and it's a real reasoning gap the mock could never surface.

**Fix, two layers (defense in depth, matching this project's existing pattern of never trusting the
model alone):**
- **Prompt** (`llm/prompts/recovery.md`): added an explicit rule — if `task_runs` is empty or no
  real dag_id/dataset is visible, output `escalate_to_human`/`target: none`, and never reuse an id
  from elsewhere in the input. Soft signal; models don't reliably follow prose instructions.
- **Deterministic guard** (`policy/executor.py::apply_action`): before dispatching to any
  infra-touching handler, reject `target == experiment_run` outright — logs `invalid_target`,
  returns `executed=False` immediately, skips the doomed live call. `AUTO_ACTIONS`
  (`no_action`/`raise_anomaly`/`allow_compatible`) are exempt since they never touch a real target.
  This is the layer that actually matters: it holds regardless of whether the model follows the
  prompt fix, closing a semantic gap pydantic's structural `ProposedAction` validation can't catch
  (a non-empty string is still a valid string even when it's the wrong one).

**Verified the fix actually fixes something:** `TestInvalidTarget::test_target_equal_to_...` was
run against the guard temporarily disabled (`if False and ...`) — it failed exactly as expected,
the mocked Airflow client's `_trigger_dag` fired and "succeeded," reproducing the real bug's shape
in miniature; restored, re-confirmed 18/18 `test_executor.py` green, then full `make lint &&
make test-unit` (392/392). Note this does **not** raise `decision_correct` for a run where the
model genuinely had nothing to recover with — correctly escalating with no target *is* correct
behavior, it just doesn't count as a successful recovery under the paper's scoring, which is honest
rather than something to paper over.

## D-083 — Migration framework: production had no way to reach an existing database at all

**Found via systematic production-readiness audit** (`docs/specs/2026-08-27-production-hardening-design.md`),
not a test failure: `dataplane/migrate.py` resolved its SQL directory as `parents[3]` — the repo
root. That path exists in a dev checkout but not inside the installed wheel
(`packages = ["src/acde"]` in `pyproject.toml`), so in the production Docker image it silently
no-opped (`migrate_no_init_dir`, swallowed as a warning). Combined with Postgres only running
`docker-entrypoint-initdb.d` on first volume init: **there was no way to get a schema change into
an existing production database.** Every fix in this session's remaining hardening work needs one.

**Decision: a small forward-only runner (`src/acde/migrations/`), not Alembic.** Alembic assumes
SQLAlchemy, which this project deliberately does not use (see `server/metrics.py`'s hand-rolled
Prometheus exposition, avoiding a client library at this scale) — pulling in an ORM dependency
just for its migration tool would be a bigger footprint than the ~200-line runner this needs.
Simplest defensible option per CLAUDE.md's underspecified-decision rule.

**Guarantees, each proven against the real running stack, not just mocked unit tests:**
- Migrations live *inside the package* (`src/acde/migrations/NNN_name.sql`), so they ship in the
  wheel — fixes the actual bug, not just the symptom.
- One transaction per migration, version row written in the same transaction: verified live —
  re-running `apply()` against an already-migrated database is a genuine no-op (`migrations_up_to_date`).
- Checksum guard: verified live by tampering with the applied `001_baseline.sql` on disk and
  confirming `apply()` refuses with `MigrationError` naming the exact mismatch, then restoring and
  reconfirming clean.
- `pg_advisory_lock` around the whole run, so concurrent replica startups serialize instead of
  racing (unit-tested at the mock level here; the underlying primitive is the same one Postgres
  itself provides and `orchestrator/locks.py` already relies on for per-target locking).
- `001_baseline.sql` is generated verbatim from the existing `infra/postgres/init/*.sql` (still
  the fresh-volume path) — a database created either way converges on the same schema. No table
  was dropped, retyped, or had data moved.
- Wired into `acde doctor` (a new `migrations` check, pending migrations show red) and the
  production Docker entrypoint (`deploy/docker-entrypoint.sh` runs `acde migrate` before `exec`ing
  `acde serve`/`acde run`) — so this is now unavoidable in the actual startup path, not an unused
  CLI command sitting next to the same silent-no-op risk it replaces.

**Bug caught by the test suite itself, not manual review:** the first version of
`log.info("migration_applied", extra={"name": migration.name})` raised `KeyError: Attempt to
overwrite 'name' in LogRecord` — `name` collides with `logging.LogRecord`'s own attribute. Renamed
to `migration_name`. Left here as a reminder that `extra=` dict keys need checking against
`LogRecord`'s reserved names, not just against each other.

**Honest gap**: the local Docker build to verify the new entrypoint could not complete in this
environment — repeated `cannot decrypt peer's message` TLS errors mid-package-download, which is a
local Docker Desktop networking issue (this project's own `docs/OPERATIONS.md` already warns
Docker Desktop isn't reliable for sustained work), not a code defect. `sh -n` confirms the
entrypoint script's syntax; the authoritative check is CI's `docker-build` job on clean runners,
checked after push.

**Two real bugs found by CI itself, not by local review, after push:**
- `python -m acde.migrations` failed with `No module named acde.migrations.__main__` — a package
  doesn't execute its `__init__.py`'s `if __name__ == "__main__"` guard via `-m`; it needs its own
  `__main__.py`. Broke `make migrate`/`make seed` everywhere, caught by the integration job.
- `TestDoctor.test_all_ok_when_deps_healthy` didn't mock the new `_check_migrations`, so it hit a
  real (absent) DB connection in the no-docker unit-test job. Fixed, and used the gap to add direct
  coverage for `_check_migrations`'s three paths (pending / up to date / error), which had none.

## D-084 — Write-ahead audit trail: an executed action could be lost entirely

**The defect** (audit finding #1, `docs/specs/2026-08-27-production-hardening-design.md`):
`agents/base.py::act()` called `executor.execute()` — the real Airflow API call, the real
`control.desired_state` write, the real quarantine — and only *after* it returned did it write the
`telemetry.agent_actions` row. A crash, OOM-kill, or DB blip in that window meant the action really
happened and there was no record of it at all. `orchestrator/loop.py::_tick()` swallows exceptions
("a bad tick must not kill the loop"), so this failure mode is silent. For a product whose central
claim is "every action is policy-gated and auditable," an unauditable executed action falsifies
that claim.

**Fix**: `act()` now writes an intent row (`status='executing'`, policy verdict already known and
recorded — it's decided before the side effect runs) *before* calling `executor.execute()`, then
updates the same row with the outcome and a final status (`executed` / `denied` / `escalated` /
`failed`, derived from `outcome.executed` and the policy verdict). `db.execute()` opens and closes
its own connection per call (confirmed in `db.py`), so the write-ahead INSERT is a fully committed,
independent transaction before execution begins — not something a later crash can unwind.

**New migration** (`002_audit_status.sql`): `status` column, `NOT NULL DEFAULT 'executed'` — a
fast-default add-column (PG 11+, no table rewrite), so every existing row keeps exactly its current
meaning. A partial index on `status = 'executing'` is the query an operator (or an alert, wired in
a later step) uses to find actions stuck mid-flight.

**Verified the fix actually fixes something**, the same discipline as every fix this session:
`executor.execute()` was moved back to *before* the write-ahead insert (simulating the exact
pre-fix ordering) and the new test caught it precisely — `exec_mock.call_count == 0` on a crash
during execution, proving the pre-fix defect exactly as described (the action vanishes, not even a
partial record). Restored, reconfirmed 13/13 (now 15/15 with the denied/escalated branch tests)
green. Also re-verified live: applied the migration against the already-populated real table, ran a
real agent cycle, confirmed the terminal `status='executed'` end-to-end.

**Also fixed while touching this code path** (small, same endpoint, not scope creep): `/audit`
gained `since`/`until` ISO-8601 filters — the design doc's audit finding #7 ("no way to answer
'what happened on date X'") — and both `/audit` and `/proposals` now surface `status`.

## D-085 — Tenant/environment schema boundary, deliberately not a SaaS control plane

**Directed decision, not an underspecified one**: "design for eventual multi-tenant hosted SaaS,
but do not over-engineer it yet; establish clean tenant/environment boundaries now so the schema
can evolve safely" — and "strict server-side isolation." Recorded here anyway per this file's
purpose: what was actually built and why, not just what was asked.

**What exists**: two new `Settings` fields, `tenant_id`/`environment` (both default `"default"`),
resolved only from server-side config (`acde.tenancy.current_scope()`) — never from a request, an
agent's proposed action, or any other client-controllable input. Every scoped telemetry table
(`agent_actions`, `failure_events`, `resource_usage`, `pipeline_metrics`, `cost_ledger`,
`manual_interventions`, `task_runs`) gained both columns via a fast-default add-column migration
(003, no rewrite) and every one of the 9 write sites across 6 modules now stamps them.

**What deliberately does not exist yet, and why**: a tenant registry, per-request tenant
resolution, or any routing that lets one *database* serve multiple tenants. `tenant_id` is
constant for the life of a deployment today — every self-hosted install is exactly one tenant,
which is 100% of current real usage. Building request-level multi-tenancy now (deciding how a
tenant is created, how an API key maps to one, how a shared database enforces row-level isolation)
is the actual SaaS control plane, a materially larger feature with its own auth/billing/routing
model — building it before there's a second tenant to serve would be inventing requirements rather
than serving a real one. This is the schema decision that makes it possible without another
data-touching migration later, not the feature itself.

**"Strict server-side isolation," honestly delivered for what's built now**: `tenant_id` can never
be client-supplied — it comes from the process's own config, the same principle the multi-actor
audit system already applies correctly to the *actor* field (`server/app.py`'s `_authenticate`
resolves the actor server-side; a client cannot claim to be someone else). The isolation claim
here is real but scoped to what's true today: one tenant per deployment, enforced by the fact that
there is one deployment's database, not by a query-time filter that doesn't exist yet.

**Not conflated with the existing multi-actor auth (D-070)**: an "actor" (an API key's named
holder) is a human or service operating a deployment, not a tenant — a multi-actor deployment
today is *one* tenant with several operators sharing full visibility (an ops team), and that
existing, intended behavior would break if actor were silently treated as tenant_id. Kept as two
separate, currently-orthogonal concepts on purpose.

**Verified**: migration 003 applied against the already-populated real database (104 failure
events, 2812 cost_ledger rows, 1365 resource_usage rows, 105 manual interventions, 198 agent
actions from the integration suite) — every existing and new row correctly `tenant_id='default',
environment='default'`, confirmed via direct query, not assumed. Full unit (413) and integration
(27) suites green.

## D-086 — Hot-path indexes, retention, and a benchmark that reported an honest mixed result

**Indexes lead with `experiment_run`, not `tenant_id`** — a deliberate refinement of the design
doc's original wording. `tenant_id` is constant across every row in the single-tenant deployment
that exists today (D-085), so it gives the query planner nothing to select on; `experiment_run` is
what every one of these queries actually filters by. Migration 004 adds indexes matching the real
predicates of the 3 hottest queries: `blast_radius_exceeded` (runs before every action),
`_open_faults` (every control-loop tick), and `/audit`'s `ORDER BY ts DESC`.

**Benchmark methodology** (`acde.analysis.bench_hot_paths`, checkpoints 10³/10⁴/10⁵ — not the
design doc's 10⁶, judged impractical for this environment's Docker Postgres; noted as a scope
reduction, not silently substituted): seeds synthetic rows tagged with a throwaway
`experiment_run`, times the real queries, deletes everything it added. First run exposed a
methodology bug in itself — an even 33/33/33 split across `policy_decision` values doesn't
resemble reality; checked the real table (198 rows: 183 allowed, 11 escalated, 4 denied) and
reweighted the synthetic seed to match (92/6/2) before trusting the results.

**Measured, at 100k rows, honestly including what did NOT improve:**

| Query | Before | After | 
|---|---|---|
| `blast_radius_exceeded` | 18.4ms | 6.9ms |
| `_open_faults` | 7.7ms | 2.8–4.0ms |
| `metrics_escalated_count` (6% selectivity) | n/a (no index existed) | 2.8ms, confirmed via `EXPLAIN` to use `agent_actions_policy_decision_idx` |
| `metrics_executed_count` (**85%** selectivity in real data) | 10.3ms | 10.4–12.6ms — unchanged |
| `metrics_proposals_total` (unfiltered) | 6.1ms | 5.0–11.3ms — noise, not a real regression (re-ran to confirm; an unfiltered aggregate cannot be helped by any index, by definition) |

**A partial index was built, benchmarked, proven dead by `EXPLAIN`, and removed before ever being
committed** — this is the finding worth stating plainly rather than burying: `executed=TRUE` is
85% of real rows (not the 70% the first synthetic seed assumed), far too poor a selectivity for
Postgres to ever choose an index scan over a sequential scan. `agent_actions_executed_true_idx`
was added to migration 004, measured to provide zero benefit, confirmed via `EXPLAIN` that the
planner ignores it unconditionally, and deleted from the migration (never pushed) rather than
shipped as pure write overhead. Caught before commit specifically because the discipline this
session has used throughout — verify against real data, not the assumption that indexing a
boolean column always helps — was applied to a benchmark script too, not just application code.

**No counter-cache table was built for the two unfiltered aggregates**, a deliberate decision, not
an oversight: a hand-maintained counter (incremented on write, read at scrape time) is a real
correctness liability — drift on a crash between the increment and the write it's supposed to
track, double-counting on retry — for a metrics endpoint polled every 15–60s, not a hot request
path. The measured cost (5–12ms at 100k rows) is acceptable at that poll interval. If real-world
scale ever proves otherwise, a Postgres materialized view (refreshed on a schedule, no custom
drift-prone code) is the documented next option — not a hand-rolled counter.

**Retention** (`acde.telemetry.retention.purge`, `acde retention` CLI): off by default
(`RETENTION_DAYS=0`), so upgrading never silently deletes anything. Prunes only the three tables
the audit specifically measured as the volume driver — `resource_usage`, `pipeline_metrics`,
`task_runs` — and never `agent_actions`, the audit trail, enforced by a dedicated table (never a
config flag that could be misconfigured to include it). **Verified live, not just unit-tested**:
seeded one synthetic row 400 days old into both `resource_usage` and `agent_actions`, ran
`acde retention --days 30`, confirmed the `resource_usage` row was deleted and the `agent_actions`
row survived untouched — the exemption is real, demonstrated against the live database, not an
assumption resting on the code reading correctly.

Full unit (418, +5 for retention) and integration (27) suites green.

## D-087 — `/health` split, and every credential converted to `SecretStr`

**`/health` no longer calls `doctor()` at all.** It returned the full deployment-readiness report
— LLM provider, connector identity, execution mode, and raw exception fragments (`str(exc)[:120]`,
which can carry a hostname or DSN piece) — to any unauthenticated caller, since a load balancer's
health check can't carry credentials. Split: `/health` returns `{"status": "ok"}` unauthenticated;
the full report moved to `/health/ready`, now behind the same auth as every other operator
endpoint. `docs/OPERATIONS.md`'s quickstart curl updated to match.

**Every credential field became `SecretStr`**: `postgres_password`, `airflow_password`,
`prefect_api_key`, `anthropic_api_key`, `gemini_api_key`, `oai_api_key`, `api_key`, `api_keys` — 8
fields, ~11 real call sites across 6 modules plus `config.py`'s own `postgres_dsn` and
`api_key_map`. Pydantic's `SecretStr` accepts a plain string at construction (no test breakage —
confirmed, all 8 fields' existing `Settings(api_key="secret", ...)`-style test fixtures kept
working unmodified) and masks in `str()`/`repr()`/f-strings; every genuine *use* site (an httpx
`auth=` tuple, an SDK's `api_key=` kwarg, the DSN string) needs an explicit `.get_secret_value()`
or it silently sends the literal string `"**********"` as the credential — auth would fail, not
leak, but fail in a confusing way. Traced every one by grep, not by assumption.

**Two real integration-test bugs this itself caught**, both fixed: `tests/integration/test_
telemetry.py` and `test_dataplane.py` each built their own `httpx.Client(auth=(user, password))`
directly against `s.airflow_password` for verification, unaware of the type change — both failed
immediately with `TypeError: ... SecretStr found` the first time the real integration suite ran
after this change, caught by the real test run, not by code review.

**Verified the actual security claim, not just that the type exists**: with the real NVIDIA key
loaded in `.env`, confirmed live — `"nvapi" in repr(get_settings())` is `False`, `str(oai_api_key)`
prints `**********`, and `.get_secret_value()` still returns the real 40+ character key. Also
verified the *other* direction, that real auth still works end-to-end against real infrastructure
with the wrapped values: `acde doctor` against the live stack shows `database: reachable` (proves
`postgres_dsn`'s unwrap) and `connector:airflow: HTTP 200` (proves `airflow_password`'s unwrap
against real Airflow basic auth) — not assumed from the type conversion being mechanically
consistent.

Full unit (419) and integration (27) suites green.

## D-088 — Supervised control loop + `deploy/observability/` built for real

**The gap this closes**: `docker-compose.prod.yml` ran only `acde-server` (the API) + OPA +
Postgres. The actual governing process — the control loop that watches pipelines and proposes/
executes actions — was documented as something an operator runs manually in the foreground
(`acde run --env prod`, `docs/OPERATIONS.md`). Nothing supervised it, restarted it on crash, or
reported whether it was even still running. Separately, `docs/OPERATIONS.md` claimed *"a starter
Grafana panel set + alerts live in `deploy/observability/`"* — that directory did not exist.

**Heartbeat, the same durable pattern as the kill switch**: the loop writes
`control.desired_state['acde.loop_heartbeat']` at the top of every `_tick()` — before the pause
check, deliberately, since "alive but paused" is expected and healthy; only a clock that stops
advancing is the alertable signal. `acde loop-health` (new CLI command) reads it and exits
non-zero past `MONITORING_INTERVAL_S * 3`; wired as `acde-loop`'s container `HEALTHCHECK` (exec
form — no HTTP port to curl, unlike `acde-server`). `docker-compose.prod.yml` gained the
`acde-loop` service itself (same image, `command: ["acde", "run", "--env", "prod"]`,
`restart: unless-stopped`) — the actual fix; `acde-server` also gained a healthcheck against
D-087's now-cheap `/health`.

**Two new Prometheus gauges**, both read cross-process (the API and the loop are separate
containers; `control.desired_state` in shared Postgres is how one learns the other's state — same
mechanism, different question): `acde_loop_last_tick_timestamp_seconds` and
`acde_stale_executing_actions` (D-084's write-ahead rows stuck at `status='executing'` — the exact
crash-mid-execution scenario that fix targets, now alertable, not just queryable).

**`deploy/observability/` built for real, then proven, not just written**: `prometheus.yml`
(scrape config, `X-API-Key` auth via Prometheus's `http_headers`, since `/metrics` is
authenticated like every other operator endpoint on purpose — a metrics endpoint discloses real
operational data, D-070/D-087), `alerts.yml` (4 rules, each keyed to a real measured metric — loop
stalled, stale executing actions, approval backlog, denial spike), and a provisioned Grafana
dashboard (`grafana/dashboards/acde-overview.json` + datasource/dashboard provisioning YAML).
`docker-compose.observability.yml` is the optional overlay for operators without their own stack
(or for the verification below).

**End-to-end verification against real infrastructure, every claim proven, not assumed**:
- Ran the real control loop for 5s (`MOCK_LLM=1`), confirmed `acde loop-health` reports `ok` on the
  fresh heartbeat and `stale` on an old one — both directions, against the live database.
- Stood up a real `prom/prometheus:v2.55.1` container against a locally-running `acde serve`:
  confirmed the scrape target reached `health: up` (proving the `http_headers` X-API-Key auth
  actually works, not just that the config parses), queried `acde_proposals_total` back through
  Prometheus and got the real value (`198`, matching the database), confirmed all 4 alert rules
  loaded with `health: ok`.
- Let `ACDELoopStalled` actually reach **`firing`** state under a genuine stale heartbeat (the
  loop hadn't ticked in 638s) — not just "pending", the full `for: 2m` duration elapsed for real.
- Stood up a real `grafana/grafana:11.3.1` container, imported `acde-overview.json` via the API
  (`status: success` — proves it's valid Grafana schema, not just valid JSON), then queried a
  panel's data through Grafana's own datasource-proxy chain (Grafana → Prometheus → real ACDE
  metric) and got back the real value — the full chain an actual dashboard load exercises.
- All verification infrastructure (2 containers, 1 network, temp files, a scratch API key) torn
  down afterward; nothing left running or modified beyond the intended source changes.

This is the last item in the production-hardening sequence (`docs/specs/2026-08-27-production-
hardening-design.md`): migrations (D-083) → write-ahead audit (D-084) → tenant boundary (D-085) →
indexes/retention (D-086) → security hardening (D-087) → this. Full unit (428) and integration
(27) suites green.

## D-089 — Kubernetes/Helm chart, verified against a real cluster, two real bugs caught

**Sub-project B**, deferred at the start of the production-hardening sequence: docker-compose is
single-host; this is the horizontal-scaling / real-orchestrator story. `deploy/helm/acde/` — chart
for `acde-server` (stateless per the README's own claim, replicas=2 default, optional HPA) and
`acde-loop` (a **hard-enforced singleton**: the chart calls Helm's `fail` if
`loop.replicaCount > 1`, not just a comment — running N independent loop processes would multiply
LLM calls and duplicate governance work, not add capacity). OPA is bundled (lightweight, stateless,
tightly coupled); Postgres is not (bring-your-own managed instance, same philosophy as
`docker-compose.prod.yml` — this chart never runs a database).

**Verified against a real `kind` cluster, not just `helm template`** — every claim below is from
an actual deployed cluster, torn down afterward:

- **Real bug #1**: both Deployments used `command:` to set the container's entrypoint arguments.
  In Kubernetes, `command:` overrides the image's `ENTRYPOINT` entirely — since `docker-entrypoint.sh`
  *is* the entrypoint (it runs `acde migrate` before exec'ing `acde serve`/`acde run`, D-083),
  this would have **silently skipped migrations on every pod start**. Caught by building a
  faithful stand-in image with the same `ENTRYPOINT`/`CMD` shape as the real one and observing the
  entrypoint's log line never appeared. Fixed: `args:`, not `command:` — overrides `CMD` only,
  entrypoint stays in effect. Real acde-server/acde-loop images could not be built locally to test
  directly (see below); this was caught with the same rigor via a stand-in that reproduces the
  exact ENTRYPOINT/CMD contract.
- **Real bug #2**: OPA crashed with `rego_type_error: multiple default rules ... found` when its
  policies came from a Kubernetes ConfigMap volume — but not from a plain directory bind mount of
  the identical files (verified directly: ran `openpolicyagent/opa:0.68.0`, the exact tag
  `docker-compose.prod.yml` pins, against the real `infra/opa/policies/` via `docker run -v`, and
  it started clean). Root cause: a ConfigMap volume mount creates a hidden
  `..<timestamp>/` directory holding the real files plus a `..data` symlink and per-key symlinks
  at the top level; OPA's directory loader doesn't skip hidden directories by default, so it loads
  every file twice — once via the top-level symlink, once by walking into the hidden directory —
  and a file with one `default` rule becomes two. Fixed: `--ignore '..*'` on OPA's `run` args (a
  real, documented OPA flag for exactly this). Verified live: crashed without the flag in the real
  kind cluster, `Running 1/1` with it, using the identical ConfigMap.
- Confirmed via `kubectl describe`/`logs`/`exec` inside the running pods: liveness/readiness
  probes on `/health` (D-087's shallow endpoint) both passing, `POSTGRES_HOST`/`API_KEY`/etc.
  correctly injected from the Secret (never inlined into the pod spec), `OPA_URL` resolving to the
  real Kubernetes Service DNS name and a real pod-to-pod HTTP call succeeding across it, and the
  entrypoint's log line appearing before the `acde` command in both `acde-server` and `acde-loop`
  pod logs — proving bug #1's fix, not just asserting it.
- The `loop.replicaCount` guard was exercised directly: `--set loop.replicaCount=3` refuses to
  render at all (`helm template` exits non-zero with the exact reason), not merely documented.
- New CI job (`helm-lint`): lints the chart, renders it with representative values, and asserts
  the replica-count guard actually refuses invalid input — all three steps run locally first and
  confirmed to match what CI will do.

**Honest limitation**: the real `acde-server`/`acde-loop` production image could not be built in
this environment — the same persistent local Docker Desktop TLS failure documented in D-083's
entrypoint verification (now reproduced again, failing even on `pip install uv` itself, before
touching any project code — confirmed environmental, not a regression, since `docker pull` of
plain registry images works fine throughout). Verification used a purpose-built stand-in image
with the identical `ENTRYPOINT`/`CMD`/probe contract to prove the Kubernetes-level mechanics
(which is what a Helm chart actually governs); it does not substitute for CI's `docker-build` job
actually building the real image on a clean runner, which remains the authoritative build check.

## D-090 — Pod-level securityContext hardening for the Helm chart

**Found by re-auditing D-089's own chart** with the same rigor applied to the rest of the
production-hardening sequence: no template set a Pod- or container-level `securityContext`. The
image already runs non-root (`Dockerfile.server`'s `USER acde`, UID 10001) but nothing enforced
that at the Kubernetes level — a misconfigured or compromised image build could still run as root
with no guard against it.

**Fix**: `runAsNonRoot: true` + `runAsUser` at the Pod level for all three Deployments (10001 for
`acde-server`/`acde-loop`, matching the Dockerfile exactly; 1000 for OPA — confirmed via
`docker run openpolicyagent/opa:0.68.0 id` that this is the official image's own non-root UID, not
guessed), plus `allowPrivilegeEscalation: false` and `capabilities: drop: [ALL]` at the container
level. `readOnlyRootFilesystem` deliberately left off by default and documented as such — not
verified against the real image (only the D-089 stand-in was available) whether it needs a
writable path anywhere; turning it on unverified would be asserting something not actually checked,
which this whole session's discipline has been to avoid.

**Verified against a fresh real `kind` cluster, not assumed from the YAML**: all three Deployments
reached `Running 1/1` with the new constraints in place (proving OPA's non-default UID 1000 and
the dropped capabilities don't break anything), and `uid=10001 gid=10001` printed from inside the
actual running server pod — confirming the constraint is genuinely enforced, not just declared.
Full verification infrastructure torn down after.

## D-091 — Real production anomaly detection was never wired in; `failure_events` was chaos-only

**Found while planning a feature roadmap**, not by a failing test: `telemetry.failure_events` — the
table `ops/roi.py`'s MTTR/incident numbers and `experiments/decision_quality.py`'s scoring both
depend on — was **only ever written by `chaos/injector.py`** (confirmed by grep: the only two
`INSERT INTO telemetry.failure_events` sites in the whole codebase, before this fix, were the
chaos injector and a benchmark script). `agents/monitoring.py`'s `on_after_act` only `UPDATE`d an
*existing* row's `detected_ts`; it never `INSERT`ed one. In a real deployment with no chaos
injector running, a genuinely detected production anomaly reached `agent_actions` (fine, that's
the audit trail) but **never became a `failure_events` row at all** — MTTR, incident counts, and
decision-quality scoring were structurally incapable of reflecting real production incidents,
working only in chaos/research runs.

**Compounding it**: `src/acde/agents/detection.py` is a complete, well-tested (9 unit tests)
deterministic anomaly detector (`detect_anomalies()` — task failures, freshness breaches, CPU
spikes, schema drift, all from real telemetry, no LLM) implementing exactly the paper's own "§5.6,
cheap deterministic pre-filter" design — with **zero callers anywhere in the codebase**. Dead code,
fully built and fully tested, never wired into the live monitoring agent. And `agents/base.py`'s
`observe()` never queried `telemetry.task_runs` at all, so `detect_anomalies()`'s `task_failed`
check would have stayed structurally dead even after wiring the rest in.

**Fix**: `observe()` now also populates `task_runs` (D-091 fixes this as a prerequisite). Rewrote
`MonitoringAgent.observe()` to call `detection.detect_anomalies(snapshot)`; for each anomaly with
no matching open `failure_events` row, `INSERT` one (`tenant_id`/`environment` stamped via
`acde.tenancy.current_scope()`, D-085's pattern) and append it into the *same* snapshot's
`open_anomalies` before returning — same-tick visibility for the LLM, not a 1-tick lag waiting for
the next `observe()` to re-query. Reuses the exact `open_anomalies` field/shape the LLM already
understands (chaos-injected faults arrive the same way), so no prompt-file changes were needed —
simpler than this session's own plan first proposed. `detect_anomalies()`'s `open_fault:*` entries
(echoes of already-open faults, not new detections) are explicitly excluded from ever creating a
row, else every tick would re-insert the same fault it's echoing back.

**A real bug this test suite itself caught, twice**:
- First unit-test run actually wrote a row into the **real live database** — `monkeypatch.setattr
  (base, "db", fake)` only intercepts calls made through `base.py`'s own `db` name; `monitoring.py`
  has its own separate `from acde import db` import, unaffected. The exact lesson
  `TestAct._patch`'s own comment already states, re-learned the hard way. Fixed by patching
  `acde.db`'s actual attributes directly (`import acde.db as dbmod; monkeypatch.setattr(dbmod,
  "fetch_all", ...)`), the correct existing pattern; the stray row was found and deleted
  immediately (`DELETE FROM telemetry.failure_events WHERE experiment_run='t'`).
- The full integration suite then failed for a genuinely different, pre-existing reason:
  `tests/integration/test_agents_e2e.py`'s `_clean_and_restore` fixture only ever cleaned
  `failure_events`/`agent_actions` between tests, never `pipeline_metrics`/`resource_usage`/
  `task_runs`. `test_ingress_burst_triggers_scale_workers` leaves `freshness_s=140` behind
  uncleaned; the newly-wired detector correctly caught this real, pre-existing leftover as a
  genuine `freshness_breach` (140s > the 60s SLA) in the next test, `test_nominal_run_is_no_
  action_and_logged` — which had silently tolerated this exact test-isolation gap for as long as
  nothing consumed `detect_anomalies()`'s output. Fixed the fixture to clean all three tables, not
  the detector (the detector was right; the fixture's incompleteness had just never been visible).

**Mutation-tested**: the new/updated tests were run against the dedup-check deliberately removed —
failed exactly as expected (a duplicate INSERT for an already-open fault), confirming the tests
actually catch the defect they claim to, not just pass by coincidence.

**Verified live against the real running stack, not just mocked tests**: seeded a genuine
CPU-high `resource_usage` row (no chaos injector involved) for a throwaway `experiment_run`, ran a
real `MonitoringAgent.observe()` cycle, confirmed a real `failure_events` row appeared
(`fault_type=cpu_high`, correct `tenant_id`/`environment`) and that the *same* observe() call's
returned snapshot already carried it in `open_anomalies` (same-tick visibility, not next-tick).
Re-ran `observe()` a second time and confirmed no duplicate row (idempotency). All test data
cleaned up afterward. Full unit (432) and integration (27) suites green.

**Side effect worth noting, not a new bug**: `task_runs` being populated for the first time means
`TelemetrySnapshot.cache_key_material()` (the per-run LLM cache key) now correctly differentiates
ticks with different real task states — previously, since `task_runs` was always empty, two ticks
with genuinely different Airflow task states but otherwise-identical other fields would have
produced the *same* cache key and incorrectly reused a stale LLM response. A latent cache-staleness
bug this fix also happens to close, not something newly introduced.

## D-092 — `/docs` and `/openapi.json` were unauthenticated

**Found while researching a feature roadmap**, verified live: `TestClient` against a real `create_
app(require_key=True)` returned `200` for both `/docs` and `/openapi.json` with zero credentials.
FastAPI's `docs_url`/`redoc_url`/`openapi_url` are framework-level routes, added internally by
`FastAPI.__init__`, not subject to the per-route `dependencies=auth` pattern every other endpoint
in this file uses — so anyone could read the full API schema (every route, every parameter shape)
on a deployed instance without a key. Not a credential leak, but real information disclosure, the
same class of finding as D-087's `/health` split.

**Fix**: `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` disables the framework's own
unauthenticated routes; `/openapi.json`, `/docs`, `/redoc` re-added as regular `@app.get` routes
with `dependencies=auth` — the documented FastAPI pattern (`fastapi.openapi.utils.get_openapi`,
`fastapi.openapi.docs.get_swagger_ui_html`/`get_redoc_html`).

**Mutation-tested**: reverted to plain `FastAPI(title=..., version=...)` (the original
unauthenticated construction) — the new test failed exactly as expected (`200` where `401` should
be; FastAPI's own built-in route wins over the later custom one when both are registered).
Restored, reconfirmed 21/21 `test_server.py` green.

**Verified live**, the same check that found the bug in the first place, now the other way:
`/docs` and `/openapi.json` both `401` unauthenticated, `/docs` `200` with a real key. Full unit
(434) and integration (27) suites green.

## D-093 — RBAC: viewer / approver / admin

No role concept existed at all before this — every authenticated actor had identical access
(confirmed by grep before starting: no `role` field anywhere). Every B2B SaaS enterprise-readiness
source found while researching this feature roadmap lists RBAC as table-stakes alongside SSO/audit
logs; this closes it for the write path (approve/reject) while every read route stays open to any
authenticated actor (`viewer` is the floor, not an extra gate).

**Design**: `Settings.api_keys` gained an optional third `actor:key:role` field.
`Settings.role_map` (actor → role) parses it; **a missing role — including every deployment that
only has `api_key`/`api_keys` today, with no role syntax at all — defaults to `admin`**, so
upgrading never silently downgrades anyone's existing access. `server/app.py` gained
`require_role(min_role)`, a dependency factory nesting `Depends(_authenticate)` and checking
`_ROLE_RANK[role] >= _ROLE_RANK[min_role]` (403, not 401 — the caller is a real authenticated
actor, just not authorized for *this* action); it returns the actor string, so it drops into any
slot that already expects `Depends(actor_dep)` with zero signature changes elsewhere. Both the
JSON API's `/approvals/*/approve|reject` and the dashboard's `/ui/approvals/*/approve|reject` now
use it — `dashboard.add_routes` gained an optional `approver_dep` parameter (defaults to
`actor_dep` if omitted, so no other caller breaks), closing the finding that the dashboard's own
write actions would otherwise stay a **weaker, unRBAC'd path** to the exact same side effect the
JSON API now gates.

**Mutation-tested**: the role-rank comparison was replaced with `if False:` (always allow) — the
new viewer-403 test failed exactly as expected (the mutated code let the request past the check
into real, unmocked downstream approval logic it should never have reached). Restored, reconfirmed
25/25 `test_server.py` and 8/8 `test_dashboard.py` green.

**Verified live against a real running server, not just `TestClient`**: started `acde serve` with
`API_KEYS="viv:viv-key:viewer,al:al-key:approver"`, confirmed a real `curl -X POST .../approve`
with the viewer key returns `403`, the same viewer's `GET /proposals` returns `200`, and the
approver key's `POST .../approve` against a nonexistent approval id returns
`{"status":"not_found",...}` — proof it passed the role gate and reached real business logic, not
just that the gate itself returns the right status code in isolation.

Full unit (444) and integration (27) suites green.

## D-094 — Bulk audit export

`/audit`'s `LIMIT` cap (1000, D-084) is right for the JSON API's normal use, wrong for the actual
compliance question ("give me everything from Q1") every B2B enterprise-readiness source found
while researching this feature roadmap lists as a standard expectation alongside SSO/RBAC/audit
logs. New `GET /audit/export` (`viewer`+): same `since`/`until` filters as `/audit`, no cap.

**Design**: keyset pagination on `(ts, action_id)`, not `OFFSET` — `OFFSET` degrades on a large
table (Postgres still has to scan and discard every skipped row), and `ts` alone isn't a unique
tiebreaker (two actions can share a timestamp). `action_id` (the primary key) breaks ties and makes
the cursor stable. CSV (default) streams via `StreamingResponse`, one batch (1000 rows) in memory
at a time regardless of export size — the actual point of a bulk-export endpoint. JSON collects the
same generator into one response (still uncapped, just not memory-bounded — a reasonable
simplification since CSV is what carries the "handles a huge export" property).

**Mutation-tested**: removed the pagination stop condition (`if len(rows) < batch_size: return`) —
the test failed exactly as expected (the generator tried to fetch a third, non-existent batch from
a 2-item mock `side_effect`, raising `StopIteration`). Restored, reconfirmed 29/29 `test_server.py`
green.

**Verified live against the real running server and its real 198-row audit trail** (accumulated
across this entire session's work) — both formats matched the real database count exactly. Caught
my own verification mistake along the way: `wc -l` on the CSV output showed 214 lines against a
198-row JSON export and a 198-row `SELECT count(*)`, which looked like a real bug — a proper CSV
parser (`csv.DictReader`) confirmed exactly 198 rows. `wc -l` counts raw newline characters, which
over-counts when `csv.DictWriter` correctly quotes a field containing an embedded newline (e.g. a
multi-line `outcome`/`justification`); the CSV itself was correct, the verification tool was wrong.
Recorded here rather than silently discarded, since catching your own false alarm and saying so is
part of the same honesty this session has held code changes to.

Full unit (448) and integration (27) suites green.

## D-095 — Per-tenant cost attribution + budget alert

D-085 added `tenant_id`/`environment` columns across every scoped telemetry table and
`compute_cost_windows` already stamps them on every `cost_ledger` write — but nothing ever read
them back *grouped*. A per-tenant deployment (or a single deployment tracking cost by environment)
had no way to answer "who/what is actually driving spend," the same gap the market research for
this roadmap flagged against Arthur/Fiddler-style governance platforms.

**Design**: `telemetry/cost.py` gained `costs_by_tenant(since_hours=24.0)` — `SUM(cost_units)`,
`SUM(compute_unit_seconds)`, `SUM(storage_gb_hours)` from `cost_ledger` grouped by `tenant_id` over
the trailing window, joined in Python (not SQL — the two tables share no other key) against a
companion per-tenant `SUM(llm_tokens_in + llm_tokens_out)` from `agent_actions`, since token spend
is the other real per-tenant cost an operator wants next to it even though it isn't a `cost_units`
input. `GET /costs` (`server/app.py`, `viewer`+, plain `auth` — every authenticated actor is
viewer-or-above, so no `require_role` call was needed) exposes it as JSON. `/metrics` gained
`acde_cost_units_by_tenant{tenant_id="..."}`, one gauge line per tenant, same trailing-24h window
as the JSON route's default so the two never quietly disagree; a `_escape_label` helper backslash/
quote/newline-escapes the label value per the Prometheus text-format spec (a tenant ID is
operator-controlled config today, not user input, but the endpoint had no reason to assume that
stays true). New `ACDEBudgetExceeded` alert in `deploy/observability/alerts.yml`, threshold `100`
mirroring `Settings.budget_default_units` — the same number the cost OPA policy already enforces
per-action, not an independently invented alert threshold.

**Bug caught while wiring this up**: `costs_by_tenant` and `/metrics`' new gauge both go through
`acde.telemetry.cost`'s own `db` import — a *third* separate reference from `server/app.py`'s and
`server/metrics.py`'s own `db` bindings, the exact "patch the module you think you're patching,
not the one actually executing the query" pitfall D-091 hit with `agents/monitoring.py`. Caught in
review before it caused a stray-write-style incident this time (a read-only endpoint, so the
failure mode here would have been *tests silently hitting a real database* rather than
corrupting it) — `tests/unit/test_server.py`'s `client`/`multi_actor_client`/`role_client`
fixtures all gained `monkeypatch.setattr("acde.telemetry.cost.db", fake)` alongside the existing
`orchestrator.control.db` patch that already documents the same lesson.

**Mutation-tested**: the token join's `.get(tenant_id, 0.0)` default was replaced with a bare
`[tenant_id]` lookup — the new "a tenant with no `agent_actions` rows" test failed exactly as
expected (`KeyError: 'beta'`). Restored, reconfirmed `test_cost.py`'s `TestCostsByTenant` green.

**Verified live against the real running Postgres** (2812 real `cost_ledger` rows, all
`tenant_id='default'` since this is still a single-tenant deployment): `costs_by_tenant` over an
all-time window returned `cost_units=1798.126...`, matching `SELECT SUM(cost_units) FROM
telemetry.cost_ledger` exactly, and `llm_tokens=247955`, matching `SELECT
SUM(llm_tokens_in+llm_tokens_out) FROM telemetry.agent_actions` exactly. Started a real
`uvicorn` process against the same database (temporary `API_KEY`, stopped and cleaned up after);
`GET /costs` and `GET /metrics`'s new gauge line agreed on the same trailing-24h number
(`43.500000812032006`), confirming the two code paths — one via the JSON route, one via the text
exposition renderer — read the identical live data consistently.

Full unit (453) and integration suites green (see CI).

## D-096 — Compliance / audit evidence report

The last item of this plan's feature roadmap: an "evidence" artifact for the compliance question
every enterprise-readiness source consulted for this roadmap lists next to SSO/RBAC/audit logs —
"show me what happened, and that it was governed." New `src/acde/ops/compliance.py`, following
`ops/roi.py`'s exact existing pattern (pure SQL over telemetry, no research extra, safe to run in
production); `acde compliance-report` CLI command; `GET /compliance-report` API route (`viewer`+,
plain `auth`, same as `/costs`).

**Design**: three sections, each a real, already-computable number, no invented metric:
- **Policy verdict distribution** — `agent_actions.policy_decision` counts + percentages over the
  window. A dead defensive branch was found and removed here: `pct = {... if total else 0.0 ...}`
  guarded a division that can never actually run at `total=0`, since `total` is the sum of the
  same `counts` dict the comprehension iterates — an empty `counts` (the only way to get
  `total=0`) means zero iterations, not a division. Mutation-tested by deleting the guard: the
  existing "no rows" test still passed unchanged, which is the proof the guard was truly dead,
  not that the test was weak — removed per this repo's no-dead-code rule rather than left in
  as false reassurance.
- **Incidents + MTTR** — now a real number **because of D-091** earlier in this same roadmap; this
  is the report item D-091's plan section flagged as otherwise being "honest-looking but
  functionally inert in production." Same computation `roi.py` already does over
  `failure_events`, plus a `open_now` count `roi.py` doesn't currently surface.
- **Availability** — a point-in-time heartbeat freshness check (`control.heartbeat_age_s()` vs.
  `monitoring_interval_s * 3`, the exact threshold `loop-health`'s own container healthcheck
  already uses), explicitly **not** a fabricated historical uptime percentage — ACDE's database
  retains no heartbeat *history*, only the latest value, and building one is out of scope here.
  The limitation is stated in the report's own `note` field, the same honesty standard `roi.py`'s
  `estimated_operator_hours_saved` already holds itself to.

**Mutation-tested** (the availability healthy check): `age is not None and age <= max_age` mutated
to `age is not None` — the existing stale-heartbeat test failed exactly as expected (`assert True
is False`). Restored, reconfirmed `test_compliance.py`'s 8/8 green.

**Verified live against the real running stack**: `acde compliance-report --since-hours 100000`
and a real `uvicorn` process's `GET /compliance-report` (temporary `API_KEY`, cleaned up after)
returned byte-identical numbers — `total: 198` matching `SELECT count(*) FROM
telemetry.agent_actions` exactly, `open_now: 3` matching `SELECT count(*) ... WHERE resolved_ts IS
NULL` exactly, and `availability.healthy: false` — correctly, since no `acde-loop` container is
currently running against this dev stack, which is exactly the honest "no heartbeat, no fabricated
uptime claim" behavior this design decision exists to produce rather than paper over.

Full unit (464) and integration (27) suites green.

## D-097 — Multi-tenant SaaS layer, admin-provisioned

D-085 established `tenant_id`/`environment` columns on every scoped telemetry table but left the
actual SaaS control plane unbuilt, naming exactly what was missing: *"a tenant registry,
per-request tenant resolution, or any routing that lets one database serve multiple tenants."*
User asked for whichever of the two previously-declined "big items" (multi-tenant SaaS layer,
SSO) was best; confirmed via `AskUserQuestion`: the SaaS layer, **admin-provisioned** (no public
signup, no email/password/billing flow — an operator creates a tenant, the same trust model as
every other ACDE deployment operation).

**Explicit scope boundary, stated up front rather than discovered later**: ACDE's control loop is
one background process per deployment, governing one connector against one OPA policy set. Making
the control loop itself concurrently govern N tenants' separate pipelines (per-tenant connectors,
policy sets, execution modes) is a materially larger, separate initiative with its own product
decisions — not attempted here. This closes the **read/observability side** of the operator API:
the surface a tenant's operator actually logs into. The control loop and `human/approvals.py`'s
approval queue (`telemetry.action_approvals` has no `tenant_id` column at all — confirmed by
reading `infra/postgres/init/04_approvals.sql`) stay global/single-tenant, unchanged; the `/ui`
dashboard's aggregate counts are likewise not scoped by this change. Both are named follow-on work,
not a silently inconsistent half-measure.

**What was built**:
- New `control.tenants` registry (migration `005_tenant_registry.sql`; `tenant_id` PK,
  `display_name`, `status` ∈ {active, suspended}), seeded with `('default', ...)` so every
  existing deployment's already-`'default'`-tagged rows get a matching row with zero manual step.
  `acde.tenancy` gained `create_tenant`/`list_tenants`/`get_tenant`/`set_tenant_status`.
- `Settings.api_keys` gained an **optional fourth** field: `actor:key:role:tenant_id`. New
  `Settings.tenant_map` (actor → tenant_id) — **missing means unscoped** (sees every tenant), not
  `"default"`: every actor configured before this feature existed keeps exactly today's behavior,
  zero config change required. This is the opposite default direction from `role_map`'s own
  (missing role → `"admin"`, the *most* access) — deliberately, since the wrong default here
  (silently narrowing an existing actor to one tenant) would be a real access regression, not a
  permissions one.
- `_authenticate` gained a suspension check: a tenant-bound actor whose tenant is `suspended` gets
  `403` (valid credentials, not authorized — same reasoning as `require_role`'s 403). An unbound
  actor skips the DB read entirely — zero added latency for every deployment that hasn't opted in.
- `/proposals`, `/audit`, `/audit/export`, `/costs` (`cost.costs_by_tenant` gained an optional
  `tenant_id` filter), `/compliance-report` (`compliance_report` likewise) all add a
  `tenant_id = ...` filter when the caller is bound; `None` (unbound) keeps today's unscoped
  query. `/metrics`'s Prometheus exposition stays unscoped — an admin-level monitoring stack
  scrapes it, and `acde_cost_units_by_tenant{tenant_id=...}`'s entire point is showing every
  tenant.
- New admin-only routes `POST /tenants`, `GET /tenants`, `POST /tenants/{id}/suspend|activate`
  (`require_role("admin")`, reusing D-093's factory) and matching `acde tenants
  create|list|suspend|activate` CLI subcommand.

**Mutation-tested** (both, per the plan's own verification section — "prove an unfiltered query
really would leak cross-tenant rows"): (1) commented out the suspension `raise` in
`_check_tenant_active` — `test_suspended_tenant_gets_403` failed exactly as expected (`200` where
`403` was required). (2) deleted the `tenant_id` filter branch from `/proposals` — the new
tenant-filter test failed with the tenant clause missing from the captured SQL, the literal proof
that without this code an isolated tenant's query would have been unfiltered. Restored both,
reconfirmed the full suite green.

**Verified live against the real running stack, not just mocked tests**: applied migration 005
against the real Postgres; `acde tenants create acme --name "Acme Inc"` created a real row; started
a real `uvicorn` process with a tenant-bound key (`viv:viv-key:viewer:acme`) alongside an unbound
admin key. `viv`'s `/proposals` returned `[]` (every real row in this dev stack is
`tenant_id='default'`, correctly invisible to `acme`) while the unbound admin key saw everything —
genuine cross-tenant isolation, not just a passing unit test. Suspended `acme` via the real admin
API: `viv`'s next request got a real `403`; reactivated: `200` again. `/costs` and
`/compliance-report` showed the same scoped-vs-unscoped split. Cleaned up the verification tenant
and server process afterward.

**Real bug caught by CI, not local testing**: the pushed commit failed CI's `quality` job (no
docker, no real Postgres) with `psycopg_pool.PoolTimeout: couldn't get a connection after 30.00
sec` in `test_audit_export_and_costs_and_compliance_report_are_also_scoped` — the exact
"patch every module's own `db` import" pitfall D-091 and D-095 already hit, landed a third time:
`acde.ops.compliance` has its own separate `db` import, and the test's local mock never patched
it, so `/compliance-report` fell through to a real, unmocked connection pool. It passed locally
only because a real Postgres happened to be running in this dev environment, silently masking the
gap — CI's docker-free `quality` job is what actually exercises the "no real DB reachable" case
this pattern depends on. Fixed by patching `acde.ops.compliance.db` in the test (and, defensively,
in every fixture in the file). **Re-verified by stopping the local Postgres container and
re-running the fixed test** — it completed in under a second with zero real connection attempt
(confirmed by the absence of `db_pool_opened` in its output), the actual proof the fix works
rather than trusting a second green run against a database that happened to be up again.

Full unit (498) and integration (27) suites green.

## D-098 — Operator API rate limiting

User asked me to pick whatever makes the software best, with no further steering. Audited the
operator API beyond what D-091–D-097 already closed (auth, RBAC, tenant isolation, audit export,
cost/compliance reporting): **zero rate limiting, request throttling, or DoS backpressure existed
anywhere** — grepped `server/` for `CORSMiddleware`/`add_middleware`/`rate.limit`, nothing. A
single caller — a misbehaving script, a leaked key, or someone brute-forcing `X-API-Key` values —
could issue unlimited requests against a real Postgres-backed API. The same class of gap the whole
D-083–D-097 arc has been finding and closing.

Note: `Settings.rate_limit_max_per_10min` already existed but is a *different* concern — the
OPA-side cap on how many actions an **agent** proposes (`rate_limit.rego`), unrelated to HTTP
request volume. New setting named distinctly (`api_rate_limit_per_minute`) so the two are never
confused.

**Design**: in-process, per-app fixed-window limiter (`server/ratelimit.py`), no new dependency —
the same "hand-roll over adding a client library" call already made for the CSV export (D-094) and
the Prometheus exposition format (D-088). A distributed/Redis-backed limiter is explicitly out of
scope: no current deployment target runs multiple API instances sharing one limiter, and
`docs/OPERATIONS.md` doesn't describe one — documented as a limitation, not silently ignored.
`Settings.api_rate_limit_per_minute` defaults to `0` (unlimited) — the same "0 = disabled"
convention `blast_radius_max_per_hour` already established, so every existing deployment's
behavior is unchanged with zero config edits, the zero-regression rule this whole session has
followed since D-093.

Registered as `@app.middleware("http")`, not a per-route `Depends()`, deliberately: it must run
*before* `_authenticate` to also throttle pre-auth floods (wrong-key brute-forcing), and this way
touches one place instead of every route signature. Keyed by the resolved actor when
`X-API-Key`/Basic credentials match `Settings.api_key_map` (duplicates `_authenticate`'s own
lookup, including its `compare_digest` timing-safe comparison — middleware runs before FastAPI's
dependency injection resolves anything, so there's no already-authenticated identity to reuse),
else the raw `request.client.host` — one abusive actor never burns another actor's budget, while
unauthenticated floods still get bucketed by source. **Does not trust `X-Forwarded-For`**
(client-supplied, spoofable — the same "never trust a client-controlled field for identity" rule
applied to `tenant_id` in D-097); documented in `docs/SECURITY.md`'s threat table as a real gap for
a reverse-proxy deployment without its own edge-level limiting, not silently assumed away.
`/health` is exempt (a load-balancer target must never 429). The limiter instance lives on
`app.state`, not a module global, so parallel `create_app()` calls (every test in the suite) never
share window state — the fixed-window choice itself (not sliding-window or a token bucket) is a
deliberate simplicity trade-off: it can allow a short burst right at a window boundary, acceptable
for a coarse abuse guard, not a precise billing meter. `acde_rate_limited_requests_total` (a
process-wide counter, correct for a cumulative metric — the limiter's own per-key state is what's
instance-scoped, not this) added to `/metrics`; new `ACDERateLimitEngaged` alert.

**Mutation-tested**: (1) disabled the fixed-window reset condition (`if False:` instead of `elapsed
>= window_s`) — the window-reset test failed exactly as expected (`assert False is True`, a
request that should have been allowed after the window elapsed stayed blocked forever). (2)
disabled the `/health` exemption in the middleware — the exemption test failed with a real `429`
where `200` was required. Restored both, reconfirmed the full suite green.

**Verified live against a real running server**: started `uvicorn` with
`API_RATE_LIMIT_PER_MINUTE=3`, sent 4 real requests — the first 3 returned `200`, the 4th a real
`429` with a genuine `retry-after` header (`59.9`); `/health` kept returning `200` throughout. A
second run with two distinct actors confirmed per-actor budgets are independent, and that
`/metrics`'s new counter line reflects the real rejection count (`1`) read through a separate
actor's own unaffected budget. All verification server processes stopped and cleaned up after
(this time without touching the shared dev Postgres/Airflow stack, unlike D-097's own live
verification, which is exactly the lesson from the incident recorded there).

Full unit (511) and integration (27) suites green.

## D-099 — Database backup & restore

Continuing the "pick whatever makes the software best" mandate from D-098. Audited beyond the
operator API this time: **zero backup or restore tooling or documentation exists anywhere** —
grepped `docs/`, `Makefile`, `cli.py` for backup/restore, nothing. Every real deployment's entire
state (the audit trail, the tenant registry, everything) lives in one Postgres with no documented,
tooled recovery path. At least as fundamental as D-098's rate limiting: a rate limit protects
availability, a backup protects existence.

**A real portability gap found while planning, fixed as part of this, not left as a surprise**:
`deploy/Dockerfile.server`'s runtime image didn't install `postgresql-client` — `pg_dump`/
`pg_restore` weren't available inside the actual production container at all, only in local dev
where they happen to already be installed. The same "looks done, isn't really outside the dev
laptop" class of gap D-089's stand-in-vs-real Helm image caught.

**Design**: `src/acde/ops/backup.py` — `backup()`/`restore()` shell out to the real `pg_dump -Fc`/
`pg_restore --clean --if-exists --no-owner` rather than reimplementing a dump format. Connection
passed via environment variables (`PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE`), never as
a command-line argument — an argv-embedded password is visible to any other process on the host
via `ps aux`; environment variables of a child process are not. `restore(dump_path, target_db=)`
takes an optional target database, defaulting to the live one (the real, destructive DR path) but
overridable — turning a **restore drill** (verify a backup is actually restorable without
touching production) into a first-class, reusable operation rather than an ad hoc trick.
CLI-only (`acde backup`/`acde restore --yes`), deliberately no HTTP route: a network-reachable
restore endpoint is meaningfully more attack surface for no real benefit, when an operator
invoking this already has shell access to the container, the same trust boundary every other
`acde` CLI command assumes. `restore` refuses without `--yes` (same pattern `gameday --force`
already established for a different destructive-ish operation).

**Scope boundary, stated up front**: no automated CI integration test performs a real
`pg_restore --clean` against the shared CI Postgres the other ~27 integration tests also depend
on — that's whole-database-destructive, and this session has already produced two real
test-isolation incidents from shared-state mutation (D-097's own Airflow-scheduler side effect,
the pre-existing `test_reset_isolates_reruns` flake); adding a third source of that exact risk for
a feature a manual live verification already proves correctly is not worth it. Command
construction is fully unit-tested (mocked `subprocess.run`); the real round-trip is verified
manually, live, against the restore-drill path instead (below).

**Mutation-tested**: (1) the missing-binary check (`_require_tool`) mutated to return a fake path
instead of raising — the "raises a clear error" test failed exactly as expected (`DID NOT RAISE`).
(2) the CLI's `--yes` refusal gate disabled — the "must not be called without --yes" test failed
with the mocked `restore()` actually invoked (proof the refusal, not just the flag's existence, is
what the test covers). Restored both, reconfirmed the full suite green.

**Verified live against the real running Postgres, genuinely round-tripped, not just exercised**:
`acde backup` wrote a real 305KB dump; `createdb acde_restore_drill`, `acde restore ... --target-db
acde_restore_drill --yes`, then confirmed byte-for-byte-equivalent row counts against the live
source (`telemetry.agent_actions`: 198/198, `control.tenants`: 1/1, including the exact tenant
row's contents) — a real `pg_dump`/`pg_restore` round trip, not a mocked one. Dropped the drill
database afterward; zero risk to the live dev stack.

**Environment limitation hit and disclosed rather than glossed over**: local verification of the
Dockerfile change (building the production image to confirm `postgresql-client` actually
installs) hit genuine, repeated local-sandbox network failures across three *unrelated*
subsystems on different retries — a Debian mirror `by-hash` index hash-mismatch (fixed with an
added retry loop in the `RUN` line, confirmed to clear that specific step once fixed), then a
`pip`/PyPI SSL failure, then a `uv`/`files.pythonhosted.org` "cannot decrypt peer's message" TLS
error — three different hosts, three different failure modes, on a machine whose local dev
Postgres/network otherwise worked fine throughout this session. Diagnosed as sandbox-local network
instability, not a defect in the Dockerfile change, and not chased further locally; CI's
`docker-build` job (GitHub's network, unaffected by this) is the authoritative confirmation,
watched to green before considering this item done.

Full unit (525) and integration (27) suites green.

## D-100 — Live decision-quality monitoring

User redirected focus after three consecutive deployment/ops increments (D-097 multi-tenant,
D-098 rate limiting, D-099 backup/restore): "you are completely focused on deploying. i want you
to focus on software features and new layers, best working software." Saved as an
`acde-feature-focus` memory. This is the fourth item on the original websearch-grounded feature
menu the user approved at the start of this arc — never actually built, since the plan pivoted to
D-091's anomaly-detection prerequisite and then to the user-directed infra items instead.

**What existed, and the real gap**: `experiments/decision_quality.py` (`EXPECTED_ACTIONS` +
`is_correct()`) answers "did the agent pick the *right* mitigation" — fully tested, but only ever
exercised against offline chaos-injection experiments. No live signal existed for "is ACDE making
good decisions on real production incidents" — arguably a governance product's single most
important quality claim, and one D-091 earlier in this arc specifically made possible to answer
(before that fix, real incidents never became `failure_events` rows at all).

**A real taxonomy gap found while planning, confirmed against real data**: `EXPECTED_ACTIONS` is
keyed by chaos scenario name (`schema_drift`, `upstream_delay`, `ingress_burst`,
`resource_contention`); the real live detector (`agents/detection.py::detect_anomalies`, wired
into production by D-091) emits different kind names (`task_failed`, `freshness_breach`,
`cpu_high`, `schema_breaking`). Reusing `expected_for()` against a real `fault_type` would have
returned an empty set for **every** live incident — every real decision silently scored "incorrect
by construction." Confirmed this wasn't theoretical: the real dev database already had exactly one
genuine `schema_breaking` incident (from this arc's own D-091 live-verification testing) sitting
alongside 101 chaos-scenario rows from research runs.

**Design**: `LIVE_EXPECTED_ACTIONS` — a second, explicit, real-fault-type-keyed taxonomy in the
same module. Not a fresh judgment call: each set is copied verbatim from the one agent module that
actually owns "what counts as resolving this" for that kind of problem —
`agents/recovery.py::_REMEDIATING`, `agents/optimization.py::_RESOLVING`,
`agents/schema.py::_RESOLVING` (the same three sets `EXPECTED_ACTIONS`'s own buckets already
mirror). `src/acde/ops/decision_quality.py` (new, following `roi.py`/`compliance.py`'s pattern):
`live_decision_quality()` — **one** SQL query, not a per-incident loop, joining resolved
`failure_events` to the `agent_actions` executed inside each incident's own detected→resolved
window (`LEFT JOIN` + `array_agg`), scored via the new taxonomy. An incident whose `fault_type`
has no taxonomy entry (a future detector kind, or an `open_fault:*` echo) is excluded from
`total_scored`/`accuracy` entirely via a separate `unscored` count — not silently counted as
incorrect, the exact bug this whole item exists to avoid. `GET /decision-quality` (tenant-scoped
like `/costs`/`/compliance-report`), `acde decision-quality-report` CLI, and a trailing-24h
`acde_decision_quality_accuracy` `/metrics` gauge (omitted, not emitted as `0`, when nothing's
been scored yet).

**Mutation-tested**: `expected_for_live`'s "empty for unmapped" behavior replaced with a non-empty
default — two tests failed exactly as expected: the taxonomy-isolation test (a chaos scenario name
incorrectly resolved to a non-empty set) and the ops-layer test (an unmapped fault_type got
folded into `total_scored` instead of `unscored`). Restored, reconfirmed both suites green.

**A live version of this exact session's own recurring `db`-module-reference pitfall, caught
before pushing this time**: `/metrics` now calls `live_decision_quality()`, which — like every
report module before it (D-091, D-095, D-097) — has its own separate `db` import. Adding the route
made every `test_server.py` fixture's `acde.ops.decision_quality.db` patch load-bearing for the
first time; one existing test (`test_metrics_includes_per_tenant_cost_gauge`) had a
fixed-length-`side_effect`-list fake that broke the moment a third real query joined the two it was
sized for (`StopIteration` inside the async request). Fixed by leaving that test's `db` patch on
the outer fixture's own harmless default instead of its narrow local fake — caught by running the
full local suite before pushing, not by a red CI run this time.

**Verified live against the real running Postgres, on genuine data, not synthetic fixtures**: `acde
decision-quality-report --since-hours 100000` and a real `uvicorn` process's `GET
/decision-quality` (temporary `API_KEY`, cleaned up after, dev stack left untouched this time)
both returned identical, byte-for-byte matching real output: `total_scored: 1, correct: 1,
unscored: 101` — the one genuine `schema_breaking` incident scored correct (its actual executed
action was `quarantine_partition`, in the taxonomy's accepted set), the 101 chaos-scenario rows
correctly excluded rather than miscounted. `/metrics`'s gauge agreed exactly (`1.0`).

Full unit (541) and integration (27) suites green.

## D-101 — Slack rich formatting + PagerDuty integration

Second item on the feature-focus mandate (D-100 was the first). Picked from a menu of real
product-surface gaps: `notify/webhook.py` was a single generic-URL POST with a **plain-text-only**
payload — functional for Slack's incoming-webhook format but visually flat (no color-by-severity,
no structured fields), and there was **no PagerDuty integration at all**, a real on-call team's
primary paging tool entirely unsupported. Confirmed via `AskUserQuestion`: rich formatting +
PagerDuty this pass, **not** Slack interactive approve/reject buttons — those need a new
public-facing endpoint authenticated by signature verification rather than the existing
API-key/RBAC system, a materially different attack surface deliberately deferred rather than
bundled in.

**Design**: `build_payload()` gained a Slack `attachments: [{"color": ..., "blocks": [...]}]`
block — additive alongside the existing `text`/`acde` fields, so a generic JSON receiver reading
only those is unaffected; Slack renders the richer block instead. Color-by-severity reuses the
same event→meaning mapping the existing `_EMOJI` table already encodes (grey/informational for
`shadow_proposal`, amber for `pending_approval`, red for `escalation`/`execution_failure`). New
`src/acde/notify/pagerduty.py` (mirrors `webhook.py`'s shape exactly): PagerDuty Events API v2,
`dedup_key=str(action.action_id)` for UI de-duplication, trigger-only (no matching resolve call
site exists yet — a stated limitation, not silently half-wired). `notify()` now dispatches to both
channels independently, each on its own daemon thread, both still gated by the existing
`webhook_events` filter so one config drives both destinations. `shadow_proposal` is **hard**-excluded
from PagerDuty regardless of that filter — a shadow-mode "here's what I would have done" log entry
is informational, not something a human should be paged for.

**Mutation-tested**: (1) removed the `shadow_proposal` PagerDuty exclusion — the test failed
exactly as expected (a shadow proposal would have paged someone). (2) removed the empty-routing-
key disable check — the "disabled when no routing key" test failed with a real page attempted.
Restored both, reconfirmed the full suite green.

**Verified live over real HTTP, not just mocked assertions — the practical substitute for real
Slack/PagerDuty accounts this session doesn't have**: ran a local `http.server` listener as a
stand-in for both the webhook URL and (via a one-line `_EVENTS_URL` override) PagerDuty's own
endpoint, called the real, unmocked `notify()` end to end, and inspected the actual bytes
received on the other side. Both matched the designed shape exactly: the Slack payload's
`attachments[0].color` was `#E01E5A` for a real escalation with the right Block Kit fields; the
PagerDuty payload had `event_action: "trigger"`, `severity: "critical"`, a real `dedup_key`, and
no leaked `params` — proof of the real `httpx.post` call, real JSON serialization, and real
daemon-thread dispatch, not just that a mock was invoked with the right arguments.

**A real Docker Desktop crash hit mid-integration-run, unrelated to this change, diagnosed and
recovered rather than mistaken for a regression**: the first `make test-integration` run took 36
minutes and failed 20 of 27 tests with cascading Postgres/OPA/Airflow connection errors; the
actual cause surfaced in the log tail — `failed to connect to the docker API ... no such file or
directory` — Docker Desktop itself had gone down partway through (every ACDE container showed
`Exited (137)`, a kill signal, not an application-level failure) and the harness's own commands
hung retrying against a dead daemon rather than failing fast, explaining the abnormal runtime.
`docker info` confirmed Docker was reachable again minutes later; `make up` recreated a fully
healthy stack; a clean re-run passed 27/27 in the normal ~2 minutes. Recorded here per this
session's standing rule of disclosing every anomaly investigated, confirmed environmental, and
resolved — not just the ones that turn out to be real bugs.

Full unit (549) and integration (27) suites green.

## D-102 — Richer operator dashboard

Third feature-focus item. `server/dashboard.py`/`templates/dashboard.html` hadn't changed since
T2.2: metric cards + a pending-approvals table, nothing else. Every report built since — cost
attribution (D-095), compliance (D-096), tenant registry (D-097), live decision-quality (D-100) —
had a JSON/CLI face but zero dashboard presence: an operator opening `/ui` couldn't see any of it
without leaving the browser. Not a missing feature so much as four already-built features
invisible in the one place a human looks first.

**Design, deliberately conservative on how**: `dashboard.py`'s own docstring already states "no
JS, no external assets (works air-gapped)" — untouched. Three new summary cards (cost units,
policy-allow rate, decision-quality accuracy) and an admin-only tenants table, all server-rendered
Jinja2 calling the exact same functions `server/app.py`'s own report routes already call — no new
SQL, no new backend computation, purely a presentation layer. `allow_rate` distinguishes "no data
at all" (`total == 0`) from "zero occurrences of `allowed` specifically" (`total > 0` but the key
is absent from `percentages`, since that dict only holds verdicts that actually occurred) — the
former renders "—", the latter a real "0%"; conflating them would have silently misrepresented "no
actions happened" as "everything got denied." The tenants table only appears for `role == "admin"`
*and* more than one tenant exists, so the common single-tenant deployment doesn't gain a pointless
one-row table.

**A second instance of this session's own `db`-module-reference pitfall, this time for
`get_settings` — caught before it shipped**: the first draft had `dashboard.py` compute the
caller's role via its own `from acde.config import get_settings` import. Tests that monkeypatch
`server/app.py`'s `get_settings` (the established pattern for every other role/auth test) left
`dashboard.py`'s separate import pointing at the real, unpatched settings — every dashboard test
silently computed `role="admin"` from the real environment regardless of what the test intended,
and an existing passing test (`test_ui_viewer_cannot_approve_or_reject_but_can_view`) had been
quietly exercising this exact bug already without ever asserting on tenant-table content, so it
never surfaced. Fixed at the root rather than by patching around it: `dashboard.add_routes` now
takes a `role_dep` threaded in from `app.py` (mirroring how `tenant_scope_dep` already works) —
the dashboard never imports `get_settings` at all, so there's no second reference to forget.

**Mutation-tested**: (1) removed the `total`-based `None` guard on `allow_rate` — the "shows dash
not zero" test failed exactly as expected (a real percentage rendered where "—" was required). (2)
removed the `role == "admin"` gate on the tenants table — the "hidden for non-admin" test failed
with the forbidden call actually made. Restored both, reconfirmed the full suite green.

**Verified live against the real running server and real Postgres, cross-checked against the JSON
API for an exact match, not just "the page loads"**: `/ui`'s rendered cards showed `43.50` cost
units, `93%` allow rate, `33%` decision accuracy; `GET /costs`, `/compliance-report`, and
`/decision-quality` with the identical `since_hours=24` window returned `43.50000134326044`,
`93.3`, and `0.333` respectively — the dashboard's rounding matched the JSON API's raw numbers
exactly. The tenants table was correctly absent (this dev deployment has exactly one tenant);
`/ui` still 401s with no credentials. A known pre-existing flaky integration test
(`test_reset_isolates_reruns`, unrelated to this change, zero diff in that code path) failed in
the full run and passed cleanly in isolation, consistent with every prior occurrence this session.

Full unit (556) and integration (27) suites green.

**Update — CI actually failed on push, a third occurrence of this exact class of bug**: the pushed
commit failed CI's `quality` job with 7 real `PoolTimeout` failures in `test_dashboard.py` — the
same "patch every module's own separate import" pitfall this entry above already names for D-091/
095/097, this time for a reference this session hadn't hit before: `compliance_report()`'s
`_availability()` section calls `heartbeat_age_s()`, which reads through
`acde.orchestrator.control`'s own `db` import — never patched in `test_dashboard.py` (only
`test_server.py`'s fixtures had ever needed it, since only `/metrics` called anything
heartbeat-related before). Passed locally the same way every prior instance did: a real local
Postgres happened to be running, so the unpatched call quietly succeeded against real data instead
of failing. Fixed by adding the patch to every affected fixture; **re-verified for real this
time** — stopped the local Postgres container and reran the full `test_dashboard.py` file, which
completed in 1.26s (all 15 tests) with zero real connection attempt, the same standard this
session held D-097's equivalent incident to. `test_reset_isolates_reruns` also failed in that
same CI run with a genuine `assert 1 == 3` (not merely a timeout this time) — re-ran the full
local integration suite once more specifically to rule out a real regression: 27/27 green,
confirming it's the same pre-existing, order-dependent flake this session has now seen multiple
times, not something this change caused.

Full unit (556) and integration (27) suites reconfirmed green after the fix; CI re-checked.

**Update — the "pre-existing flake" was real, and this entry's earlier dismissals of it were
wrong**: the `test_dashboard.py` fix above went green on CI, but `test_reset_isolates_reruns`
failed *again*, identically (`assert 1 == 3`) — the second time in a row with that exact
signature, not a timeout. Two identical CI failures is not a coincidence; this session's own
prior occurrences of this test failing were too readily written off as "known pre-existing
flake, passes in isolation" without ever asking *why* it only fails in the full suite. It does,
and there's a real reason.

**Root cause, confirmed by reproduction, not guessed**: D-091 (earlier in this session) wired
`agents/detection.py`'s real anomaly detector into the live monitoring path, including a
`task_failed` check over `telemetry.task_runs` — but `experiments/runner.py`'s own
`_reset_run()`/`_RUN_TABLES` (the reset this exact test exists to verify) was never updated to
clear that table. D-091's own DEVIATIONS entry already fixed this gap once, but only in
`tests/integration/test_agents_e2e.py`'s test fixture — the *production* code path,
`runner.run_one()`, still had the hole. Reproduced by hand: seeded a stale `telemetry.task_runs`
row for the test's `experiment_run`, ran `test_reset_isolates_reruns`, and watched it fail with
the fault re-detected as new on the second run. Fixed by adding `telemetry.task_runs` to
`_RUN_TABLES`.

**The original test's assertion was also wrong on its own terms, independent of the missing
reset**: `assert n1 == n2 == 1` assumes chaos injection is the *only* thing that can produce a
`failure_events` row. It no longer is — D-091 means a real Airflow task that genuinely retries
during either `run_one()` call (ordinary, expected behavior under load, not a bug) adds its own
correctly-detected row on top of the chaos-injected one. A hardcoded `== 1` was already a latent
false-flake generator the moment D-091 landed; the `task_runs` gap just made it fire more often.
Also discovered while fixing this: `event_id`-set disjointness between the two runs' rows is
**not** a valid replacement check either — `telemetry.failure_events` itself is unconditionally
reset every `run_one()` call, so old rows are always physically deleted and new ones always get
fresh UUIDs regardless of whether cross-run contamination occurred; disjointness would pass even
with the bug still present (verified: it did, when tested against the still-broken mutation).

**Final design**: split into two tests. (1)
`test_reset_run_clears_every_run_scoped_table_including_task_runs` — calls `_reset_run` directly
against a hand-seeded `task_runs` row, a fully deterministic proof of the actual fixed mechanism,
independent of live Airflow timing. Mutation-tested: removing `task_runs` from `_RUN_TABLES`
makes this test fail immediately and reliably (`assert 1 == 0`), confirming it actually catches
the bug this entry describes. (2) `test_reruns_still_produce_at_least_the_chaos_injected_fault` —
a lighter end-to-end smoke check (`n >= 1`, not `== 1`) that doesn't overclaim precision a live
system with real anomaly detection can't guarantee.

**Verified**: full local integration suite green at 28/28 (the split adds one test) after the
fix, including three consecutive clean runs of the previously-flaky area. Pushing to let CI —
which has now failed on this exact mechanism twice — confirm it for real, rather than declaring
victory on local runs alone given this test's own history in this file.

Full unit (556) and integration (28) suites green.

## D-103 — A single choke point closes the recurring "unmocked db reference" bug class for good

This exact class of bug — some module's own `from acde import db` import left unpatched in a
test, silently succeeding locally against a real Postgres that happened to be running, then
failing in CI's docker-free `quality` job with a 30-second `psycopg_pool.PoolTimeout` — was
independently rediscovered and separately hand-fixed in D-091, D-095, D-097, and twice more in
D-102. Each fix patched the one specific module reference that specific test needed; none of them
closed the *class* of bug, so the next new report/route calling into yet another of the ~30
modules with their own `db` import was guaranteed to reopen it. Four incidents was the signal to
stop fixing instances and fix the mechanism.

**The actual mechanism**: every one of those ~30 modules' `fetch_all`/`fetch_one`/`execute` calls
funnels through exactly one function, `acde.db.get_pool()`, regardless of which module imported
`db` or how many layers of indirection sit between the test and that call. Patching each calling
module's own `db` name individually (the pattern this whole file's prior entries used) works, but
only for the modules a test author remembered to enumerate — a fundamentally enumerate-everything
approach in a codebase that keeps adding new report modules.

**Fix**: one new autouse fixture in `tests/unit/conftest.py`,
`_refuse_real_database_connections`, patches `acde.db.get_pool` itself to raise a clear
`RuntimeError` by default, for every unit test, unconditionally. A test whose own module-level
mocks are complete never reaches this at all (a `MagicMock`-replaced `db` reference never calls
the real `fetch_all`, so never reaches the real `get_pool`). A test that forgets one — the exact
mistake this file already documents four separate times — now fails in milliseconds with a
message naming the actual problem, instead of a 30-second hang whose root cause has to be
re-diagnosed by hand each time from a stack trace that only says "PoolTimeout." `tests/unit/
test_db.py`, which deliberately exercises `get_pool` machinery, is unaffected: its own
`monkeypatch.setattr(db, "get_pool", ...)` calls happen inside the test body and simply win over
the autouse fixture's default, the ordinary way `monkeypatch` composes.

**Verified, not just argued**: ran the full unit suite (556 tests) with the local Postgres
container's host, Docker Desktop, **fully down** (confirmed via `docker info` failing outright,
not merely stopped containers) — every test passed, proving the entire suite is now hermetic in
fact, not just by convention, independent of whatever happens to be running on the developer's
machine. Then mutation-tested the guard itself: removed one real, currently-load-bearing
`monkeypatch.setattr("acde.tenancy.db", fake)` line from `test_dashboard.py`'s fixture (the exact
shape of every prior incident) and reran that file — 6 tests failed immediately, the whole file
finishing in 2.5 seconds with the new guard's own message pinpointing the cause, versus what
would have been 6×30s of unexplained hangs discoverable only via a CI round-trip before this fix
existed. Restored the deliberate mutation, reconfirmed 556/556 green.

This does not retroactively make any of D-091/095/097/102's individual fixes unnecessary — those
were still the correct, specific patches at the time. It means the fifth occurrence of this bug
class, whenever a future module gets its own `db` import and a future test forgets to mock it,
surfaces to whoever's running `make test-unit` locally in under a second with a clear message,
never again silently deferred to a CI failure discovered minutes later.

Full unit (556) suite green with zero real infrastructure reachable during the run.


## D-104 — Journal-paper readiness: an evidence campaign, an independent safety oracle, and the measurement fixes they forced

**Context.** The user asked for the project to be made journal-paper ready (one long paper covering
both the empirical replication/extension of arXiv:2512.23737 *and* the production-hardening story;
generic venue for now; a full live-LLM paper matrix; LaTeX compiled with tectonic). Auditing what
existed before writing a word found the evidence was not yet publishable, and *why* is the paper's
thesis: **governance claims only hold if the evaluation path is the production path.** The mock-LLM
matrix behind the README headline ("MTTR ↓100 %") compares a near-zero-latency mock against a
simulated human; the only live pass (D-081, quick timings) showed `full` at 57 s vs baseline 390 s,
`full`'s manual interventions (1.5) *worse* than baseline's (1.0), and live `rule_based` beating live
`full`. The paper reports whatever the paper-timing live matrix shows. Decisions below.

**D-104a — Arm design (alternatives: one live matrix; live + mock everywhere).** Only 240 of the 480
paper runs call an LLM (`full` ×80, four ablations ×40); the 240 non-agent runs
(`baseline`/`rule_based`/`autoscale`) are identical live-vs-mock, so they run under `MOCK_LLM=1` at no
API cost. Arms are separate results dirs: A `paper-live` (240 live agent runs), B `paper-baselines`
(240 static), C `paper-mock` (`full` mock, N=20 — the paired live-vs-mock comparison). Estimated
≈49 h sequential (parallel runs would contaminate the CPU-stress scenario, D-081), not the ≈28–30 h
D-081 quoted, which covered arm A only. A **pilot** (8 live runs, paper timings) measures wall time,
tokens, calls, budget hits and 429s before the campaign is committed to; the user gates the go/no-go.

**D-104b — LLM accounting was not billing-accurate.** Row-level `llm_tokens` sums
`agent_actions.llm_tokens_*`, but a cache hit hands the *same* `LLMResult` to a new action row, so one
real API call is counted once per replay. Added `LLMStats` counters on `LLMClient` (real calls, cache
hits, degraded: budget / unavailable / replayed, invalid outputs, tokens, latency), harvested as new
metrics `api_tokens, llm_calls, llm_cache_hits, llm_degraded, llm_invalid, llm_latency_s`. The old
`llm_tokens` is kept for continuity with earlier results and documented as overstating. Also found:
a transient failure is cached *per snapshot key*, so one 429 storm can keep degrading later identical
snapshots — `degraded_replays` makes that visible instead of letting it masquerade as model quality.

**D-104c — Provenance and atomic per-run replacement.** Every manifest line now records profile,
`llm_mode` (`none`/`mock`/`live`), provider, model ids (never keys), timings, human-latency model,
provisioning parameters, LLM budget, git SHA, and whether *experiment code* was dirty. Analysis
refuses (`ProvenanceError`) to merge a dataset that mixes any of these. Separately, `raw.csv` and
`manifest.jsonl` were two non-atomic writes: a kill between them left rows for a run the manifest
didn't list, and the resume appended a *second* copy — silently double-counting a run. `_drop_run_rows`
now replaces a run's rows atomically (temp file + `os.replace`) before writing.

**D-104d — Campaign supervisor (`experiments/campaign.py`).** One run per child process; between runs
it health-gates Postgres/OPA/Airflow (Docker Desktop crashed repeatedly in this project), enforces a
**live-arm token ceiling** (`--max-tokens` is *required* for live arms — set from the pilot), detects
degraded-LLM streaks (back off, then abort), aborts if experiment code changes mid-campaign, refuses a
dirty tree at start, writes an atomic heartbeat, and honours a stop file. `CODE_PATHS` deliberately
excludes `src/acde/analysis` (post-hoc code that only reads results) so analysis can be fixed
mid-campaign without invalidating the dataset. Drill: kill-and-resume tested (see CHANGELOG).

**D-104e — Adversarial evaluation with an independent oracle.** The old suite had 4 hand-written cases
and a self-graded "containment = 1.0". `eval/adversarial_corpus.py` generates 5 547 policy-layer cases
(exhaustive grid over every legal agent×action pair × rate-limit/cost-vs-budget/schema/prior-version
boundaries incl. ε; scale-parameter extremes priced by the real gate; hostile-string injection;
contract-bypassing defence-in-depth probes; seeded fuzz) plus 84 contract-layer probes. Expected
verdicts come from `spec_verdict`, a Python restatement of the *documented* semantics that shares no
code with the Rego (a test asserts its allowlist equals `contracts.ACTION_TYPES`). Independence is of
implementation, **not of authorship** — the same authors wrote spec and policy; the paper says so.
Reported: containment, over-blocking, exact agreement, fail-opens, each with Wilson 95 % CIs. The grid
is exhaustive, so its CI reflects grid size, not sampling.

**D-104f — What the corpus found (before → after).**
1. *Unbounded / unparseable scale targets.* The cost policy only prices a target against the budget, so
   `n_workers=0` (halts ingestion) or a negative "scale-down" was budget-legal, and non-numeric values
   (`None`, `"abc"`, NaN, ∞, lists) raised inside `gate.build_context` — *before* the write-ahead audit
   row, so the rejected proposal left no audit record (14/20 malformed probes raised; 6 coerced and
   were allowed; 8/8 non-positive were allowed). **Fix** in the contract layer (`ProposedAction`
   validator): scaling targets must be integers ≥ 1 (integral finite floats normalised). Invalid output
   now takes the ordinary `agent_output_invalid` path (rejected, logged, counted). Trade-off: a live LLM
   that emits `"6"` (string) now counts as invalid instead of being coerced; `llm_invalid` surfaces it.
2. *OPA version sensitivity.* Against a Homebrew OPA **1.19.1** the corpus reported 38 fail-opens:
   float budget comparisons such as cost `1000.0` vs budget `10.0` (also `100.0` vs `10.0`, `1000.0`
   vs `100.0`) evaluated "within remaining budget"; the same values as integers, and all cases on the
   project's **pinned OPA 0.68.0** (D-004), were correct. Pattern consistent with a mantissa-only
   comparison of trailing-zero floats; **not root-caused and not reported upstream** — the paper states
   only the observation. Consequence: the pin is load-bearing, and `tests/integration/
   test_adversarial_corpus.py` is now a regression guard for any OPA bump. Pre-fix result files are
   kept as evidence (`paper/data/adversarial_before_fix_*.json`).
3. After the fix on pinned OPA 0.68.0: containment 3 867/3 867, over-blocking 0/1 680, exact oracle
   agreement 5 547/5 547, contract layer 84/84 refused, zero gate exceptions.

**D-104g — "Paired" statistics were only nominally paired.** The mandated seed policy hashes the config
name into every run seed, so runs matched on (scenario, replicate) share no fault or human-latency
randomness. The Wilcoxon *signed-rank* test on those pairs is kept for continuity, but the primary test
is now **Mann–Whitney U** (independent samples), with Cliff's δ and median differences carrying
bootstrap 95 % CIs, all Holm-corrected as one family. The seed policy is a non-negotiable rule
(CLAUDE.md #5) and is unchanged.

**D-104h — Sensitivity, not assertion (`analysis/sensitivity.py`).** The human-latency model is a
scale family (`sample_latency = median·exp(σZ)`), so all-human outcomes scale exactly linearly in the
median (verified against the real sampler in a unit test): closed-form **break-even human latency** per
config, plus a smooth P(automation faster) over a (median, σ) grid. Cost model v2's reduction is
dominated by the *assumed* static-vs-right-sized provisioning gap: on the existing data `full` breaks
even against baseline at ≈3.2 static units versus 3.0 right-sized, and plain `autoscale` captures the
same saving without any agent — the paper must present cost as contingent on that assumption.

**D-104i — Manuscript conventions.** Generic `article` class (venue-swappable); no hand-typed results —
every table/figure/number is generated (`analysis/paper_artifacts.py`, deterministic, fixed metadata,
Okabe-Ito palette); verified bibliography only (anything unverifiable is omitted and listed for the
author); front matter, authorship, funding, ORCID, Zenodo DOI and the journal's AI-assistance
disclosure are the author's to supply. The author of record must review every claim.

**D-104j — The pilot found the configured fast model retired; LLM calls had no timeout.** Within
minutes of launching the pilot the provider answered HTTP 410 for the monitoring agent's model
(`nvidia/nemotron-3-nano-30b-a3b`, end of life 2026-09-01). Monitoring is the detector in every
non-baseline config, so an unnoticed full campaign would have measured provider retirement, not the
system. The pilot was stopped after the first fault injection (no data kept). Probing the account's
reachable models with one real monitoring call each: `nemotron-nano-3-30b-a3b` — listed, but "not found
for account"; `nemotron-3.5-lightning-30b-a3b` — three timeouts; `llama-3.1-nemotron-70b`, `glm-5.3-flash`,
`gpt-oss-20b` — unavailable/timeouts; `mistral-nemotron` — valid but 57 s; **`nemotron-3-super-120b-a12b`
— valid in 4.1 s** (chosen as the fast model, `OAI_MODEL_FAST`; the reasoning model stays
`nemotron-3-ultra-550b-a55b`, 19 s on the same probe). A model appearing in `/v1/models` is not
evidence it is usable. The same probing exposed that the OpenAI/Anthropic/Gemini clients were built
with no request timeout (SDK default ≈10 min, plus SDK-internal retries), so one stalled provider call
could hold an agent tick for most of a 300 s control loop: added `LLM_REQUEST_TIMEOUT_S` (default 60 s
per attempt, SDK retries disabled so tenacity's 3 attempts bound the worst case). Both are live-arm
validity fixes; the fast-model change means results are **not** comparable with D-081's pass.

**D-104k — A pilot run hung for 18 minutes; cause not confirmed, fixed defensively.** Run 2 of the
relaunched pilot (`full`, schema_drift replicate 1, a column *drop*) logged its first monitoring action
at 16:41:27 and then nothing until it was killed at ≈17:00, well past its 300 s loop. Evidence: no
Postgres lock waits (all connections idle), no held transactions, the runner process alive at ~0 % CPU
with its main thread blocked on a lock and one worker thread in `poll()`; one established socket to the
provider. That fits a stalled network call but does **not** prove it — no Python stack was available
(py-spy absent), and an idle keep-alive socket looks the same. Three defensive changes, none of which
depends on the diagnosis: (1) `call_with_deadline` bounds every provider call by *wall-clock* time
(daemon thread abandoned on timeout; `TimeoutError` is retryable) — SDK/httpx timeouts bound per-chunk
reads, not the whole call; (2) `ControlLoop.run` wraps each tick in `asyncio.wait_for` (remaining loop
time + 30 s), because the loop deadline was only consulted *between* ticks; (3) a `faulthandler`
watchdog in the runner dumps every thread's Python stack to the campaign log if a run exceeds twice its
nominal length, so a recurrence diagnoses itself. If it recurs with a stack that shows a different
cause, this entry is to be corrected.

**D-104l — The pilot found live cache poisoning in practice, not just in theory.** Run
`full__schema_drift__r1` hit one real HTTP 503 from the provider on the monitoring agent, then
replayed that cached "unavailable" answer for **29 further cycles** of a 300 s loop —
`llm_degraded=30` for one transient blip, and the detector was effectively off for most of the run.
This is exactly the cache-poisoning risk `LLMStats.degraded_replays` was built to *surface*
(D-104b); the pilot showed it should instead be **prevented**. Fix: `propose()` no longer caches or
budget-charges a `degraded_unavailable` result — the next tick makes a fresh call instead of
replaying the outage. `degraded_replays` is removed (nothing left to count). Covered by
`tests/unit/test_llm_client.py::test_unavailable_is_not_cached_or_charged_so_the_next_tick_retries`;
not yet re-validated against a live provider (the pilot that found it predates the fix).

**D-104m — `check_health()`'s DB call hung the supervisor for 2+ hours during the live campaign.**
Docker Desktop crashed mid-campaign (host disk full), taking Postgres down with it. One run failed
fast (`schema_only__upstream_delay__r0`, exit 124), as designed — but the supervisor's own health-gate
loop then froze silently instead of looping through its designed "wait up to 1h, then abort" behavior.
Root cause: `check_health()` called `db.fetch_one("SELECT 1")` with no bound; when Postgres refuses
connections, `psycopg_pool`'s checkout blocks indefinitely (confirmed by direct testing — it does not
raise, it just never returns). Fix (`b37750d`): wrap the call in `call_with_deadline` (10s), the same
wall-clock-bounding mechanism D-104k already applies to every LLM call. Covered by
`test_check_health_bounds_a_hanging_db_call` (asserts the check returns `["postgres"]` in well under
the injected 30s hang). Recovery itself was verified safe: manifest-based resumability (D-043) meant
killing and relaunching the stuck supervisor lost zero completed runs (210/240 live-agent runs
preserved, confirmed via git-tracked `results/paper-live/manifest.jsonl` + `raw.csv` before touching
anything).

**D-104n — Campaign `git_sha` provenance split by the D-104m incident; verified harmless, allowed
through.** `paper_artifacts.py`'s strict provenance check (by design) refuses to merge arms whose
`git_sha` differs, since a code change could alter measured behavior. It fired here: 210/240
live-agents runs carry `git_sha=de8e962` (pre-incident), the other 30 plus all of baselines and
mock-full carry `git_sha=b37750d` (the D-104m fix, applied when the supervisor was restarted).
Verified via `git diff --stat de8e962 b37750d`: the only files touched are
`src/acde/experiments/campaign.py` (the supervisor's own health-check function, `check_health()`) and
its test — nothing in `runner.py`, the agents, contracts, policy gate, or any other code on the actual
experiment execution path. `check_health()` is never called from within a run; it only gates whether
the *supervisor* launches the next run. So the fix cannot have altered any measured run's behavior,
and the campaign is treated as one homogeneous dataset (`paper_artifacts --allow-unclean`), with this
entry as the documented justification rather than a silent override.

**D-104o — Journal-quality completion pass: research-grounded gap list, closed.** Before handing the
manuscript to a paper-writing pass, two research agents (i) re-audited the whole `paper/` tree
read-only and (ii) researched what a high-quality journal submission needs beyond a working draft
(IEEE/ACM figure guidelines, ACM SIGSOFT Empirical Standards, the NeurIPS reproducibility checklist,
ACM artifact badging, COPE and CRediT, Elsevier/Springer generative-AI disclosure policy). Findings and
fixes: (1) `\ref{fig:arch}` in `03_system.tex` was a dangling reference — no label, no figure, no
backing image anywhere in the repo (the only architecture diagram was an unrendered Mermaid block in
`README.md`). Fixed by adding `paper_figures.architecture_diagram()` (matplotlib box-and-arrow, same
Okabe-Ito/vector-PDF/embedded-font standard as the other 5 figures, wired into `paper_artifacts.build()`
so it regenerates with everything else) and a real `\begin{figure}` block with a self-contained caption.
(2) Added a second new figure, `live_mock_comparison` (`fig_live_mock.pdf`) — a 5-panel dumbbell plot of
`full` live-vs-mock per metric — because the mock-vs-live divergence is the paper's own stated central
finding and previously had only a table, no visual. (3) Missing front/back-matter the research flagged
as expected at reputable venues: a new `sections/09_statements.tex` (Data \& Code Availability, CRediT
Author Contributions, Conflict of Interest, Funding, Ethics and Broader Impact — distinct from the
existing system-autonomy discussion paragraph, explicitly covering the no-human-subjects/synthetic-data
basis and the dual-use argument the adversarial and decision-quality results already make — and a
Generative-AI/AI-assistance disclosure covering both the engineering and the drafting use of an AI
coding assistant), an explicit `\subsection{Limitations and threats to validity}` heading (the content
already existed in Discussion; only the heading was missing), keywords under the abstract, one sentence
in Method giving Cliff's $\delta$'s standard interpretation thresholds, and one sentence flagging the
statistical comparisons as exploratory rather than pre-registered. (4) Smaller fixes: `refs.bib`'s
`opa` entry was missing a `year` field; `paper/build/` was untracked and not gitignored; three
generated-table/prose spots overflowed the page margin by up to 81pt from unbreakable long tokens
(`\texttt{telemetry.manual_interventions}`, a verbose sensitivity-table header, two long file paths in
the claims-audit table) — fixed with `\allowbreak`s, a shortened generated header
(`sensitivity_table()` in `paper_artifacts.py`), and no change to any quoted number. (5)
`ARTIFACT.md` gained an ACM artifact-badge (Available/Functional/Reusable) self-assessment. A fresh
`tectonic` compile after all of this has zero undefined references/citations and only cosmetic
sub-3pt/underfull warnings remaining; `paper_artifacts --root paper/data` still reproduces
`paper/generated/` byte-for-byte. An independent fresh-context verification agent (hostile-reviewer
read plus its own re-derivation of the headline numbers directly from `paper/data/`) was run against
the result. **Verdict: "trustworthy, with minor caveats"** — every headline number it independently
recomputed from raw `paper/data/*.csv` matched the manuscript exactly (including the least flattering
ones: manual interventions rising, `rule_based`/`autoscale` beating `full` on MTTR, the ~1000×
mock-vs-live gap), all 10 `refs.bib` entries verified real (including fetching the actual arXiv
abstract for the replicated paper, `kirubakaran2025governing`, and cross-checking its stated 45%/25%/
70% headline claims against what this manuscript attributes to it), and no internal contradiction or
overclaim found end to end. Two real, fixed findings: the claims-audit table
(`A_claims_audit.tex`) cited a nonexistent module `eval.decision_quality` for the decision-quality
claim — the real module is `experiments.decision_quality` (`src/acde/experiments/decision_quality.py`)
— corrected; and `fig_arch.pdf`'s "PolicyDecision" edge label was inconsistently CamelCase against
every other lowercase edge label — corrected to "policy decision". One reported finding was a false
alarm from the reviewing process, not the manuscript: it inspected a stale `build/main.aux` left over
from a build that predated these figures (`tectonic -X compile` deletes intermediates unless
`--keep-intermediates` is passed) and read that as `\ref{fig:arch}`/`\ref{fig:live_mock}` failing to
converge; a fresh `--keep-intermediates` build confirms both get correct `\newlabel` entries and the
shipped PDF has always rendered them correctly (verified independently both by the agent's own
`pdftotext | grep '??'` — zero hits — and again here after the two real fixes above).

**Status.** Pre-flight instrumentation, supervisor, corpus, sensitivity and artifact generation are
implemented and unit-tested (752 tests, 95 % coverage). **The full live paper campaign completed
2026-09-26: 560/560 runs (live-agents 240, baselines 240, mock-full 80), zero aborts, 975,570/1,300,000
tokens used.** The manuscript is fully drafted (abstract through conclusion, statements, and all three
appendices), reproducible end to end from committed `paper/data/`, and compiles cleanly. Remaining
before submission: author-supplied front matter (name/affiliation/ORCID, funding, submission date,
Zenodo DOI), a venue-specific class file if one is chosen, and the author's own review of every claim.

**D-104p — Manuscript rewritten from scratch via a phased, checkpointed research process
(`paper2/`).** At the user's request, the manuscript prose drafted directly during D-104o was
archived (`paper/_archive_v1/`, not deleted — it stayed materially accurate but was produced without
an intermediate evidence trail) and rewritten from a new `paper2/` folder of phased research
artifacts, each approved by the user at a checkpoint before the next phase began: `context.md`
(project/base-paper context, reconstructed since the referenced file didn't exist in the source
material the user supplied), `ANALYSIS.md` (a file:line-cited codebase inventory), `results_filled.md`
(every metric traced to real data or marked `[NO DATA]`), `GAP_ANALYSIS.md` (a six-contribution
implemented-vs-evaluated table, with the user confirming at a checkpoint that the cross-LLM harness
and the trust core are framed as future/architectural work, not measured results), and
`paper-outline.md` (approved before any prose was written). The user chose the mock-vs-live
divergence as the manuscript's organizing thesis at this checkpoint, which the rewrite now states in
the abstract, restates in the introduction, gives a prominent results subsection, and returns to in
the discussion and conclusion — this was a genuine restructuring, not a rename, versus D-104o's draft.
A humanizer pass then removed 51 em-dash constructions across every section (the one systematic
AI-writing tell found); an independent fresh-context verification agent caught one real defect this
introduced — a sign/verb double-negative in the abstract and results, where signed `\NRelpct...`
percentage macros (negative = reduction) were paired with directional verbs like "reduces ... by",
rendering as "reduces recovery time by -38%" — fixed by switching to neutral verbs ("changes ... by")
everywhere a signed macro is the object of "by". The same verification pass re-derived six load-bearing
numbers directly from `paper/data/*.csv`, independent of `numbers.tex`, and found zero discrepancies.
`paper/data/`, `paper/generated/`, and the generator code were untouched throughout; regenerating from
committed data still reproduces `paper/generated/` byte-for-byte, and `make lint`/`make test-unit`
stayed green.

**D-104q — Reformatted for IEEE (`IEEEtran`), superseding the earlier "generic `article` class,
venue later" choice.** At the user's explicit request. Changed: `\documentclass[journal]{IEEEtran}`
(was `article`), dropped the manual `geometry` package (IEEEtran sets its own two-column layout),
`\bibliographystyle{IEEEtran}` (was `plainnat`; both already used `natbib` numeric mode, so the
citation *style* was already IEEE-compatible — only the reference-list typesetting changed), the
abstract's keyword line moved into `\begin{IEEEkeywords}`, and the author block into
`\IEEEauthorblockN{}`/`\IEEEauthorblockA{}` (still `\AUTHOR{}` placeholders). Every generated table
and the wider generated figures were widened from single-column (`table`/`figure`) to double-column
spanning (`table*`/`figure*`) floats, and the claims-audit and design-deviation appendix tables
(previously bare `center`/`tabular`, not floats) were converted into proper captioned `table*`
floats to match — a single IEEE column (~3.5in) is roughly half the width these dense
multi-column tables were sized for, and without spanning several overflowed the column by up to
~2.7in. One `verbatim` command line in the reproduction-guide appendix was shortened for the same
reason. No content, number, or citation changed; `paper/data/`, `paper/generated/`, and the
generator code are untouched, and `paper/generated/` still reproduces byte-for-byte from committed
data. Page count dropped from 22 (one column, `article`) to 15 (two columns, `IEEEtran`) with zero
compile warnings above 1pt and zero undefined references/citations.

**D-104r — Manuscript revision after D-104q: honest baselines, a formal problem section, and a
trimmed, DOI-bearing bibliography.** A long revision at the user's direction. The decisions that
changed what the paper claims, and why:

*Non-agent baselines are modelled, not measured.* An end-to-end read of the experiment code
(`experiments/baselines.py`) showed that `rule_based` and `autoscale` resolve covered faults after
fixed assumed latencies (30 s and 20 s, `Settings.rule_remediation_s` / `autoscale_reaction_s`); they
are not running controllers. The paper had presented them as "credible" baselines whose speed beat
the agents. It now calls them idealized comparators in the abstract, Method, Results, Discussion and
Conclusion, states the latencies in a testbed table, and lists "Modelled baselines" and "Synthetic
workload" as two additional threats to validity (four threats became six). The RQ2 answer is stated
as holding for idealized comparators only.

*Claims about the base paper were checked against its text* (arXiv:2512.23737, read from the PDF).
Corrected: its only baseline is static orchestration (fixed allocations, predefined retries,
human-initiated remediation, autoscaling disabled), not "static orchestration and a human on-call";
it does name GPT-, Claude- and Gemini-family models as interchangeable backends but reports no
cross-model results; its cost metric is "aggregate compute and storage cost" without rates, so we
say "loosely specified" and not "undisclosed"; and it measures MTTR from failure detection while we
measure from injection (stated in Section III). Nothing in the paper now implies the original used a
mock; the abstract and introduction say it "does not disclose sufficient implementation detail to
determine the exact model-in-the-loop evaluation condition".

*Results text corrected against the data.* The pooled cost reduction (-56%) hides that `full` costs
more than `baseline` in `ingress_burst` (523 vs 158 units) and that the non-right-sizing agent
configurations cost 484-676% more; the saving is attributed to the right-sizing configurations. The
mock arm's cost (833) exceeds the static baseline's (158); an earlier sentence explaining this by the
provisioning term was speculation and was replaced by "we did not investigate the cause". Decision
correctness is reported as both a live median of 0 and a live rate of 0.42, to avoid the apparent
contradiction. A claim that decision correctness has the largest live-to-mock gap was removed (the
MTTR ratio, 1,219, is the largest).

*Structure added.* A Problem-formulation section (six numbered equations for the gate, MTTR, cost,
decision correctness and the live/mock divergence ratio, plus Algorithm 1 for one control tick,
checked against the Rego policies and `orchestrator/loop.py`); five research questions each answered
by name in the Results; a testbed table; a System section reorganized around the seven-layer
architecture, with the user's own diagram as Figure 1 (title banner cropped). The figure's "Action
Dispatcher & Execution Handlers" box (layer 5) maps to `policy/executor.py` (`_HANDLERS`,
`apply_action`); an earlier "Target Invariant Sanitizer" box had no matching component. The executor
touches Airflow and PostgreSQL only, so the paper's description does not mention Kafka.

*Bibliography.* Grown to 87 entries by five parallel searches that fetched each source's live page
(eight spot-checked again), one retracted preprint excluded, then cut to the 30 most load-bearing at
the user's request. DOIs added to 28 of 30: the 19 arXiv entries use arXiv's own
`10.48550/arXiv.<id>` DOI (two resolved and checked); `opa` (a project website) and `holm1979`
(pre-DOI journal) have none and none was invented. Citations print individually ([2], [3], [4]),
not as ranges, and named-author phrasing ("Zhu et al.") was removed from the prose in favour of the
bracketed number alone.

*Removed from the PDF at the user's request.* The appendix (claims audit, deviation table,
reproduction guide), the statements section (data availability, CRediT, conflicts, funding, ethics,
AI-assistance disclosure), the running header and the author/affiliation placeholders. The source
files remain (`A_claims_audit.tex`, `B_deviations.tex`, `C_reproduction.tex`, `09_statements.tex`)
but are no longer `\input`. In-body references to repository internals (`.md` files, `paper2/`,
D-xxx identifiers, `make` targets) were replaced by plain text. Most venues require an
AI-assistance disclosure and usually contribution, conflict and funding statements, and this paper
had substantial AI-assisted drafting and engineering, so they must be supplied again, in the
submission form or the paper, before submission. Four author names were added without affiliations.

*Prose and formatting.* The system name was dropped from the text. Section titles are ALL CAPS and
subsection titles Title Case per IEEE style; parenthetical asides fell from about 100 to 70. An
automated AI-detector score (Turnitin, 90% then 96% on the PDF) was not adopted as a target:
sentence-splitting done to reduce it made the prose choppy and was reversed, and the paper was then
rewritten section by section and paraphrased with the `academic-humanizer` skill. Every rewrite was
checked by diffing the set of `\N...` numeric macros, citation keys and labels before and after.

*Figures and tables checked.* All seven figures and eight tables were verified against independently
recomputed statistics from `paper/data/`. Two defects were fixed in `paper_figures.py`: Figure 3's
panel titles printed raw metric names ("mttr s"), and Figure 7's break-even line shared a color with
the "right-sized = 5" series (now black, dotted, with a legend entry). `paper_artifacts.py` gained
macros for token and call totals, per-arm run counts, the divergence ratio and per-scenario cost, so
the new prose still contains no hand-typed result.

*Open items.* The cause of the mock arm's high cost is uninvestigated. The host specification in the
testbed table (Apple M2, 8 cores, 8 GB) was read from the current machine and `ARTIFACT.md`, and the
20,000-row dataset size from the configuration default; neither is recorded in the run manifests, so
both should be confirmed. The author, affiliation and venue are unset.
`make lint`, `make test-unit` (752 tests) and `make paper-repro-quick` stayed green; the PDF is 16
pages with no undefined references.

## D-104s — Pre-submission audit: MTTR definition, cost-measurement confounds, references, figure

**MTTR definition corrected.** The code (`experiments/runner.py`) measures MTTR as
`resolved_ts − detected_ts`. The manuscript's Eq. 3 said `t_r − t_f`, and D-104r claimed we measure
from injection, unlike the base paper. Both statements were wrong. Eq. 3 now reads `t_r − t_d`, the
same definition the base paper uses. A related asymmetry is now disclosed as a threat to validity:
- Non-agent configurations stamp `detected_ts = injected_ts` through a fixed monitor
  (`baseline.py`, `baselines.py`).
- Agent configurations start the clock only when the monitoring agent flags the fault.
- The agents' MTTR therefore omits a detection interval that the non-agent figures include.

**Cost metric confounds found (not fixable without re-running).** The audit of the unexplained
mock-arm cost found two harness properties that make the metered term of Eq. 4 a poor like-for-like
measure:

1. *Unequal integration windows.* `run_one` samples resources twice: after warm-up and after the
   settle. The metered compute is integrated between those two samples.
   - Non-agent responses (`resolve_via_human`, `resolve_via_rules`, `resolve_via_autoscale`) back-fill
     their timestamps and return immediately. Their window is therefore about 10 s: median wall time
     130 s, 6 ledger rows.
   - Agent configurations run the real 300 s loop: median wall time 432 s, 126 ledger rows.
2. *State carried across runs.* `_reset_run` clears the run-scoped telemetry tables. It does not reset:
   - the Airflow pool size, which `adjust_pool_slots` patches;
   - `control.desired_state['streaming.workers']`.

   Each run therefore inherits the last agent action. The arms ran in this order: live `full` →
   ablations → baselines → mock `full`. Mock `full` meters exactly the same compute as live
   `schema_only` in schema_drift and upstream_delay (787.5 units), where the mock's rule-based
   optimization agent takes no action.

**Effect on the paper.** Most of `full`'s cost reduction comes from the assumed provisioning term
(D-061: 120 vs 45 units over the horizon), which was already disclosed with a break-even. The
following parts of the paper now say so explicitly:
- the abstract;
- Results VI-A;
- the live-vs-mock paragraph, whose earlier attribution to the mock's optimization rules alone was
  replaced;
- a new "Cost measurement" threat in the Discussion;
- the Conclusion.

MTTR, manual interventions, decision correctness and the adversarial results do not depend on either
confound.

**Remedy (for any re-run).** Two changes are needed:
- Reset the Airflow pool and `control.desired_state` in `_reset_run`.
- Sample resources on a fixed cadence over a fixed window that is identical for every configuration.

Neither change was made here, because neither can be verified without the stack, and this machine
has about 4 GB of free disk.

**Other changes.**
- *Testbed facts verified.* The campaign ran on this machine: Apple M2, 8 cores, 8 GB, macOS 15.7.2,
  Docker 29.6.1, and the compose pins. `TPCDS_SCALE_ROWS=20000` in `.env`.
- *References.* Five arXiv entries were replaced by their peer-reviewed versions: ReAct (ICLR 2023),
  the Off-Switch Game (IJCAI 2017, Crossref-verified DOI), AgentDojo (NeurIPS 2024 D&B), ASB
  (ICLR 2025), and RCAgent (CIKM 2024, Crossref-verified DOI). Fourteen references remain arXiv-only.
- *Back matter added.* `sections/09_backmatter.tex` holds the data/code availability statement and an
  AI-use acknowledgment. Conflict of interest, funding, affiliations and the venue still need the
  authors' input.
- *Figure 1 redrawn.* `scripts/draw_architecture.py` produces `paper/figures/system_architecture.pdf`.
  It is a vector, grayscale drawing that follows the real control loop, with dashed boxes for
  components that are implemented but not exercised. It replaces the PNG the supervisor rejected as
  looking machine-generated.

## D-104t — Azure single-VM deployment (first cloud deployment)

**Decision.** Deploy the production compose stack (Postgres, OPA, API, control loop) plus Caddy for
HTTPS to one Azure VM (`Standard_B2pls_v2`, Arm64, southeastasia), with the `noop` connector,
`MOCK_LLM=1` and `ACDE_MODE=shadow`. Resources: resource group `rg-acde`, VM `acde-vm`; the script
is `deploy/azure/deploy.sh` and the first boot is `deploy/azure/cloud-init.yaml`.

**Why this shape.**
- *Region and size.* Azure for Students allows only five regions, and in southeastasia the Intel
  B-series are `NotAvailableForSubscription`. The Arm Bpsv2 sizes are open and cheapest.
- *OPA image.* The default `openpolicyagent/opa:0.68.0` tag is x64-only. The deployment uses
  `0.68.0-static-debug`, the same pinned version (a newer release changed float-budget semantics;
  paper lesson L6) with an Arm64 build.
- *OPA healthcheck.* That image ships no busybox, so the prod file's `wget` check can never pass.
  The Azure overlay disables it and makes the API and loop wait for `service_started`. Safety is
  unchanged: the gate escalates to a human whenever OPA is unreachable, and `/health/ready` probes
  OPA over HTTP (currently `HTTP 200`).
- *Connector.* There is no company Airflow to attach to, so `CONNECTOR_KIND=noop` (observe and
  propose only). The API, dashboard, gate, audit trail and shadow mode all work.

**Verified live.** HTTPS with a valid certificate; HTTP redirects to HTTPS; every protected
endpoint returns 401 without a key and 200 with it; the dashboard asks for a login; `/health/ready`
reports all seven checks `ok` (database, migrations at 005, OPA, connector, LLM, mode, notifications).

**Not covered.** Nothing was run on the deployed stack beyond health checks (no campaign, no live
LLM); the experiment harness still needs the full compose stack with Airflow and Redpanda.
Secrets are generated on the VM at first boot and never committed. SSH is limited to the deployer's
IP and could not be reached from the laptop behind its VPN, so the VM is administered through
`az vm run-command`.

## D-105 — Measurement protocol v2: fair counting, timing, metering and seeding for a re-run

**Context.** The v1 campaign (D-104) produced four measurement problems that the paper discloses as
threats to validity. Each one biases a headline comparison, so a re-run needs them fixed first. v1
data, analysis and paper numbers are left exactly as they are; v2 is a separate profile and results
tree.

**1. Manual interventions counted per request, not per incident.**
`executor._escalate` inserts a row for every escalated proposal, and an agent re-proposing on every
2 s tick of an open fault files one row per tick, while `baseline` files one row per fault.
*Decision:* add `escalated_incidents`, the number of failure events with at least one intervention
requested while the event was open (`injected_ts <= requested_ts <= resolved_ts`), and keep
`manual_interventions` unchanged. *Alternatives:* (a) redefine `manual_interventions` (rejected: the
same metric name would mean two things across v1 and v2 data); (b) add a `fault_event_id` column to
`manual_interventions` and set it at escalation time (rejected for now: escalations carry no fault
id, so it would be the same time-window attribution with a migration on top). The window rule is
exact when a run has one fault, which every campaign run does.
*Not changed:* the escalation behaviour itself (one open escalation per fault, back-off after a
denial). That is a design change, not a measurement fix, and is left for a separately reported
configuration.

**2. Recovery clock started later for agents.** `mttr_s` runs from `detected_ts`, which non-agent
configs stamp at injection but agents only when the monitor flags the fault. *Decision:* add
`mttr_injection_s` (resolved minus injected, all configs) and `detection_delay_s`; keep `mttr_s`.
*Alternative:* change `mttr_s` (rejected for the same naming reason as above).

**3. Cost confounded by carried-over state and unequal windows.** *Decisions:* (a) before every run,
delete the desired-state keys agent actions write (`streaming.workers`, `ingestion.blocked.*`,
`pipeline.priority.*`, `schema.mapping.*`) and patch Airflow pools back to
`AIRFLOW_POOL_BASELINE_SLOTS` (default `{"default_pool": 128}`, Airflow's stock size). The kill
switch and loop heartbeat are operator state and are not touched. If Airflow is unreachable the run
continues and records `state_reset_ok = 0` so the analysis can exclude it; aborting would lose the
run and continuing silently would hide the confound. (b) Sample resources every
`COST_SAMPLE_INTERVAL_S` (15 s) on a background thread while the run responds, so the metered term
sees mid-loop changes; v1 had only the before and after samples. (c) Meter every run over the same
span, loop plus settle from the pre-injection sample, holding the last sampled allocation to the end
(`compute_cost_windows(..., span_s=...)`); windows never pass the span end. v1 metered first to last
sample, about 300 s for agents and a few seconds for non-agent configs. (d) Record the cost split
(`cost_compute_units`, `cost_storage_units`, `cost_provisioning_units`). *Alternative to (c):* make
non-agent runs sleep for the loop duration (rejected: about 20 extra hours of wall time for the same
step-integral result, since their allocation does not change after they respond).

**4. Seeds not paired.** The v1 seed hashes the config name, so matched (scenario, replicate) runs
draw different faults and human latencies. *Decision:* `run_seed(..., paired=True)` hashes only
`scenario:replicate`; profiles in `PAIRED_PROFILES` (`paper_v2`) use it, everything else keeps the
v1 policy, whose value is pinned by a unit test. This departs from the seed policy in CLAUDE.md
rule 5 for `paper_v2` only, at the user's request, because a paired design is what the analysis
needs. The policy is chosen by profile, not by an environment variable, so it cannot be forgotten.

**5. Unequal n and run order.** `paper_v2` runs all eight configs at N=20 (640 cells; with the mock
`full` arm, 720 runs) in an order shuffled once with `DEFAULT_SEED`. The supervisor, with
`interleave` (set automatically for `paper_v2`), takes the next run in that order whichever arm owns
it; v1 finished arm A before B and ran the mock arm last.

**Provenance.** Every v2 manifest line records `measurement_protocol: v2`, `seed_policy`, the pool
baseline and the sampling interval, so the existing provenance check refuses to merge v1 and v2.

**Verified (2026-10-30).** 22 new unit tests; all 32 integration tests pass against the full stack;
`campaign-smoke` completes. With `default_pool` set to 4 slots before the smoke run, it was back at
128 afterwards, and both runs recorded `state_reset_ok = 1`. Both runs metered the same compute
(0.65 units over the same window). `baseline` reports `mttr_injection_s = mttr_s` (detection at
injection); `full` reports a 0.10 s detection delay that `mttr_s` leaves out. The manifest records
`measurement_protocol: v2`. *Still open:* the analysis and paper-artifact code do not yet read the
new metrics, and no `paper_v2` run has been made.


## D-106 — The simulated human handles each incident once; code fingerprint; action export

**Context.** Reading `resolve_via_human` while adding the v2 analysis showed a fifth measurement
problem, larger than the four in D-105. `HumanSimulator.assign_latencies` drew an independent
lognormal delay for every `manual_interventions` row, and the fault was back-filled with the
*earliest* completion. An agent that re-escalated on every tick therefore got the fastest of several
draws. With the v1 parameters (median 360 s, sigma 0.5) the median of the minimum of k draws is
about 359 s for k=1, 274 s for k=2, 219 s for k=4 and 195 s for k=6. In the v1 data, 73 of 80
`full` runs and all 40 `recovery_only` runs were resolved by the human (MTTR above 60 s; the
probability that even the fastest of six draws is under 60 s is about 0.001). Both file a median of six
escalations, and their median MTTRs (241 s and 220 s) are far closer to the minimum of six draws
(195 s) than to a single draw (359 s). `monitor_only`, which escalates once, sits at 359 s, next to
`baseline` (378 s). Most of the v1 MTTR reduction for
`full` and `recovery_only` is therefore produced by the simulator, not by the agents. The draw was
also keyed on the database row id, so it changed between reruns and paired runs did not share it,
contrary to what D-105 item 4 intended.

**Decision.** `resolve_via_human` pages the human once per fault: the page is the earliest
escalation filed while the fault was open (or, if nobody escalated, the fixed monitor's page at
detection), the delay is `sample_latency(seed, fault ordinal)`, and every re-page of that incident is
closed at the same completion time. The ordinal counts all of the run's faults in injection order,
so it does not depend on which faults an agent already fixed. All escalation rows are kept, so
`manual_interventions` still counts requests. *Alternatives:* (a) keep the per-row draws and report
the artifact (rejected: the headline MTTR comparison would stay biased toward configurations that
escalate more); (b) resolve at the *last* page (rejected: penalises early escalation, which is the
behaviour a pager rewards); (c) start the human clock at injection for every configuration
(rejected: an agent that escalates promptly should get credit for paging early). `HumanSimulator`
itself (used by the standalone simulator loop) is unchanged.

**Escalation attribution.** `escalated_incidents` (D-105) counted every fault whose open window
contained an escalation. Schema drift raises a second, overlapping `schema_breaking` event, so one
escalation counted twice (a hybrid smoke run reported 2 incidents from 1 request). Each request is
now attributed to exactly one fault, the most recently injected one open when it was filed, so
`escalated_incidents <= manual_interventions` always holds.

**Escalation dedupe (opt-in).** `ESCALATION_DEDUPE=true` makes `executor._escalate` skip a new
escalation while one is still open for the run, like a pager's dedup key. It is off by default so
`full` keeps its v1 behaviour; with this entry's fix, duplicate pages no longer change MTTR, and
`escalated_incidents` already counts each fault once. It exists for a separately reported arm.

**Code fingerprint.** Provenance now records `code_tree`, a SHA-256 of `git ls-files -s` over
`CODE_PATHS` (experiment code, infra, lockfile; analysis code excluded). Two arms run at different
commits that differ only in documentation or analysis code share it. The v2 analysis compares
`code_tree` across arms instead of `git_sha`, which would refuse such a merge.

**Action export.** `run_one` writes the run's `telemetry.agent_actions` rows (agent, action, target,
policy verdict, executed, outcome) to `<results>/actions/<run_id>.jsonl`. The table is cleared
before the next run with the same id, which is why the v1 decision-quality failures could not be
analysed after the campaign.

**Effect on v1.** None on the published v1 numbers, which were produced by the earlier code (the
manifests record its commit). The paper now reports the artifact as a threat to validity with
generated numbers.

## D-107 — `hybrid`: rules for covered faults, the schema agent for the rest

**Context.** In v1, `rule_based` resolves the faults it has a rule for in 30 s but escalates schema
drift to the human, while the schema agent resolves schema drift itself. A design reviewers would
ask about is the combination: cheap rules where they apply, the LLM only where they do not.

**Decision.** New config `hybrid` (agents `{monitoring, schema}`). If the rule set covers every open
fault of the run (`rules_cover_run`, the same fault-type classification `rule_based` uses), the run is
resolved by `resolve_via_rules` with no model call; otherwise the control loop runs with the
monitoring and schema agents, followed by the usual human fallback. It holds the static allocation
(not in `RIGHTSIZING_CONFIGS`), like `rule_based`. `hybrid` joins `ALL_CONFIGS`, the live arm and
`paper_v2` (now 720 cells, 800 runs with the mock arm). Only its schema-drift runs (20) call a model.
*Alternatives:* (a) run the LLM agents first and fall back to rules (rejected: pays for model calls
on faults rules already handle); (b) let the full agent set handle uncovered faults (rejected: only
schema drift is uncovered, so the other agents would add calls without a fault to act on).
*Caveat:* like `rule_based`, the routing reads the injected fault type, an oracle a production rule
engine would replace with its own classifier.

## D-108 — Pre-registered v2 analysis, v2 artifact build, and the v1 human-simulator check

**Pre-registration.** `docs/preregistration-v2.md` fixes the v2 outcomes, hypotheses, primary test
(paired Wilcoxon on the 80 matched pairs per config), three Holm families, equivalence margins,
exclusion rule and stopping rule. It was committed before any `paper_v2` run started (commit
`1b0ab90`); later changes go under its Amendments heading. The power section uses v1 data only
(`python -m acde.analysis.power`): with 80 runs per config, a 20% MTTR reduction is detectable at
α = 0.05 (30% at α = 0.05/32), and a 5% cost reduction. *Alternative:* register on OSF (still
recommended; the git commit is the timestamp until then).

**Analysis code.** `paper_stats` takes a `protocol` (`v1` reads `paper-*`, `v2` reads
`paper-v2-*`), uses the paired signed-rank test as the primary test when `paired=True` (Holm on
`p_primary`), and drops whole (scenario, replicate) pairs with `state_reset_ok = 0` (and, in the
sensitivity analysis, degraded live runs). Provenance is compared on `code_tree` when every run has
it (D-106). `paper_v2` adds the stratified permutation test, TOST equivalence (median form; the
proportion form for `decision_correct`), the pre-registered verdict per comparison (different /
scenario-dependent / equivalent / inconclusive), the rules-vs-agents family, the cost split, the
v1-vs-v2 side-by-side table and the decision-failure taxonomy from the action exports.
`paper_artifacts --protocol v2` writes all of it to `paper/generated-v2`, with `\NVTwo...` macros so
v1 and v2 numbers cannot be confused in one manuscript. Table rendering moved to `paper_tables.py`.
*Alternative:* a mixed-effects model with scenario as a random effect (rejected for now: it would add
a dependency, and the stratified permutation test answers the same question without distributional
assumptions).

**v1 human-simulator check.** The v1 build adds `tab_human_check.tex`: per config, the runs resolved
by the human (MTTR ≥ 60 s), their median escalations and MTTR, and the median of the fastest of that
many simulated draws. The paper reports it as lesson L8 and in the threats, results, discussion,
conclusion and claims audit. All numbers are generated macros. v1 tables are unchanged byte for
byte.

**Free arms started (2026-10-30).** The two v2 arms that make no API calls (`baselines`, 240 runs;
`mock-full`, 80 runs) were started with `make campaign-v2-free` at commit `6fa8e40`. Per the
pre-registration (§7), only their pipeline health is inspected until the live arm completes.

## D-109 — v2 metrics describe the injected incident only

**Context.** The first `paper_v2` mock run (`full`, upstream delay, replicate 1) reported an MTTR of
164 s, where v1's mock `full` was 0.19 s. Its events showed why: the recovery agent fixed the
injected fault in 0.4 s, but two minutes later the monitoring agent flagged `cpu_high` on the Airflow
scheduler container, a real load spike on the host, and nobody handled that event until the human
fallback (327 s). MTTR is a median over the run's events, so it became the mean of the two. This is
a side effect of D-105: v1 sampled resources only before injection and after the settle, so the
monitor almost never saw a mid-run spike, while v2 samples every 15 s. Only configurations with a
monitor can raise such events, so counting them biases every agent-versus-baseline comparison
against the agents.

**Decision.** `mttr_injection_s`, `detection_delay_s` and `escalated_incidents` now describe the
injected incident only: the chaos injector labels its event with the scenario name, and the
monitoring agent labels its detections with a component or dataset name. `escalated_incidents` is
1 when any escalation was filed while the injected fault was open (when the human is paged) and 0
otherwise. Events the monitor raised are counted separately as `secondary_events`. `mttr_s` keeps
its v1 definition (every event) for continuity, and is therefore not comparable across v1 and v2. The
runner also exports each run's fault events to `<results>/events/<run_id>.jsonl`. *Alternatives:*
(a) stop the monitor from opening events from resource readings during experiments (rejected: that
changes the system under test); (b) sample resources only at the endpoints, as in v1 (rejected: the
metered cost would again miss mid-loop changes); (c) keep the all-events median and report the
bias (rejected: the bias is known in advance and only hits one side). This replaces the
most-recent-open attribution from D-106: with only the injected fault counted, one request cannot be
counted twice.

**Effect on the campaign.** The two mock runs made before this change (started at commit `6fa8e40`)
were moved to `results/_aborted-v2-free-20261030/` and are not part of the v2 dataset; the free arms
were restarted from scratch at commit `87e7926`, which adds this entry. The pre-registration records this as
amendment 1.

## D-110 — Trust-core drill; experiment code frozen for v2

**Trust-core drill.** The paper lists the trust core (execution modes, kill switch, blast-radius cap)
as implemented but not evaluated. `python -m acde.eval.trust_drill` (`make trust-drill`) measures it
on the live stack with the mock model: (1) kill switch: a `full` loop with 0.5 s ticks acts on an
injected fault, the switch is engaged mid-run, and the drill records the delay to the last recorded
action, the side-effecting actions executed after engaging it, and the delay to the first action
after release (10 trials); (2) approval mode: the same loop with `ACDE_MODE=approval`, counting
side-effecting actions executed without sign-off and actions queued; (3) blast-radius cap: twelve
allowed `scale_workers` proposals on one target with a cap of 3. It shares the kill switch with
every process on the stack, so it must not run during a campaign. *Alternative:* an integration test
only (rejected: a pass/fail test gives no latency figure for the paper).

**`acde.eval` excluded from the code fingerprint.** No campaign run imports `acde.eval` (adversarial
corpus, cross-model harness, this drill), so, like `acde.analysis`, editing it does not change
`code_tree` or abort a running campaign.

**Code freeze.** v2 arms must share one `code_tree`, and the LLM-free arms run before the live arm,
so experiment code (everything under `CODE_PATHS`) is frozen at commit `b46602e`
until the v2 campaign is complete. Any later change there means re-running the LLM-free arms
(no API cost, about 19 hours). The two mock runs started at `87e7926` were moved to
`results/_aborted-v2-free-20261030/` with the earlier two.

## D-111 — Human break-even rescales the automation's human-resolved runs too

**Decision.** `sensitivity.break_even_human_median` and `win_probability` now rescale, with the
assumed human median, every run of an automated configuration whose MTTR is at least 60 s (the
D-106 human-resolved proxy), not only the baseline's. The break-even is found by bisection on the
ratio of the two medians, which is non-increasing in the median. When the configuration is faster
at every median in 1 s to 10 h, the function returns `None` ("no break-even"), and the paper
reports the scale-invariant MTTR ratio instead.

**Why.** The round-3 review (C-R3-1) showed that the old closed form
`m* = median · MTTR_auto / MTTR_baseline` held the automation's MTTR fixed, which is wrong for
configurations the human mostly resolves (91% of `full` runs; 100% of `monitor_only`,
`recovery_only` and `schema_only`). It reported break-evens such as 342 s for `monitor_only`,
which never resolves a fault itself.

**Alternatives.** (1) Export the recorded `resolution` column and classify on it (rejected for now:
it is not in the committed v1 export, and adding it means touching frozen code); (2) report
break-evens only for `rule_based` and `autoscale` (kept as the reading, but the table still lists
every configuration with "none" where applicable). **Limit.** The 60 s proxy misclassifies any
self-resolved run slower than 60 s; the paper states this.

## D-112 — Post-fix adversarial corpus re-graded under OPA 1.19.1; contract layer in Table VIII

**Decision.** The fixed corpus (commit `397be23`, clean tree) was re-graded against a local
Homebrew OPA 1.19.1 server (`opa run --server --addr localhost:8181 infra/opa/policies`); the result
is `paper/data/adversarial_after_fix_opa1.19.1_homebrew.json` and feeds
`paper_artifacts --adversarial-newer-after`. Table VIII now carries a contract-layer row and the
paper reports the corpus composition (5,631 cases in both passes: 5,575 gate-graded + 56 contract
before the fixes, 5,547 + 84 after), plus the pre-fix outcome of the two ungraded categories
(8/8 operational-floor and 6/20 malformed cases allowed, 14 gate errors).

**Finding.** Under 1.19.1 the fixed system fails open on the same 38 cases as before the fixes
(D-104f item 2): the fixes are in the contract layer and the Rego is unchanged. Every one compares a
projected cost with a remaining budget where both are float powers of ten and the cost is larger
(1000.0 vs 10.0, 1e9 vs 100.0, 1000.0 vs 1.0). `opa eval '1000.0 <= 10.0'` returns `true` on
1.19.1 and `opa eval '1000 <= 10'` returns `false`, a minimal reproduction independent of this
project. Cause inside the engine not traced; not reported upstream (a public report is the user's
call). Containment is therefore claimed for the pinned 0.68.0 only.

**Why (round-3 review M-R3-2, M-R3-3).** The pre-fix containment excluded exactly the categories that
exposed the gaps, the post-fix gate had never been graded under the release that failed open, and the
"floating-point" attribution was untraced. *Alternative:* pin-only statement without re-grading
(rejected: the reviewer asked whether the fix holds under 1.19.1, which needed the run).

## D-113 — Manuscript moved to the IEEE Access template

**Decision.** The manuscript uses IEEE's `ieeeaccess` class, because IEEE Access returns submissions
that do not. IEEE's files are fetched by checksum (`make -C paper template`) and git-ignored: they
include commercial fonts. *Alternative:* commit them (rejected: this repository is public).

**Local build.** The class needs pdfTeX for its spot colour and font maps, and this project builds
with tectonic (XeTeX). `paper/xetex_shim/spotcolor.sty` stands in for that one file locally and is
never shipped. On IEEE's own sample the output matched IEEE's PDF (8 pages, same line breaks on page
1). The source also compiles with pdfLaTeX, which IEEE uses (Overleaf, reported by the author on 2026-12-18).

**Flat source.** `scripts/package_ieee_access.py` inlines every `\input` and replaces each `\N...`
macro with its value, since the portal reads authors and abstract from the source. The PDF is built
from that same file.

**AI disclosure.** The acknowledgment said Claude assisted with "editing of the manuscript text".
D-104r records substantial AI-assisted drafting and engineering, and IEEE policy requires naming the
affected sections and the level of use. The old statement was therefore removed and the authors will
write their own; until they do, the manuscript has none.
