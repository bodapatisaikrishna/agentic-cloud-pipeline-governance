# Reviewer Report: "A Policy-Bounded Agentic Framework for Autonomous Governance of Cloud Data Pipelines"

**Manuscript reviewed:** `submission_package/IEEE_Journal_Paper.pdf` (18 pp., commit `5c6165b`), with the LaTeX source, the generated tables and numbers, and the public code repository.
**Review date:** 2026-12-07.
**Status:** Sections 1–14 are the first-round review of commit `5c6165b`. Section 15 re-reviews the revised manuscript (commit `a2c443b`) item by item, and Section 15.7 updates those statuses for the second revision (commits `c2c2cfb`, `a66156b`). Section 16 lists errata in this report, and Section 17 gives the updated recommendation.
**Process and disclosure:** This review used the ARS paper-reviewer full mode, run inline by one model in one session. It covers five perspectives: journal fit, methodology, domain, cross-disciplinary, and devil's advocate. The perspectives are role-separated but not independent: they share one model family and one context. The review is **NOT_CALIBRATED** (no measured reviewer error profile exists). The reviewer had read access to the source code, and several findings below were verified against it; each verified finding is marked **[verified in code]**. Statements marked **[unverified]** could not be confirmed.

---

## 1. Summary of the manuscript

The paper re-implements a published four-agent, OPA-gated design for cloud data-pipeline governance (Kirubakaran et al., IJCST 2025). It evaluates the design in a 560-run campaign: 8 configurations × 4 injected faults, split into a live-LLM arm (240 runs), a non-agent arm (240 runs), and a mock arm (80 runs). It reports the following:

- **Full system vs. static orchestration:** MTTR −38%, cost −56% (mostly the assumed provisioning gap), and manual interventions +500%.
- **Modelled non-LLM baselines** recover faster than the full system.
- **Mock vs. live:** MTTR differs by a ratio of 1,219, and decision correctness is 1.00 (mock) vs. 0.42 (live).
- **Adversarial corpus:** 5,547 cases graded by an independent oracle, with containment ≥0.999 after two contract-layer fixes.
- **Eight "production-hardening lessons."** The last of these (L8) reveals that the simulated on-call engineer inflated the agents' MTTR gain.

## 2. Main contributions as claimed

1. A live-model evaluation with per-run provenance and LLM accounting.
2. Non-LLM baselines plus a decision-correctness metric.
3. An adversarial evaluation against an oracle that shares no code with the policy.
4. A disclosed cost model with closed-form sensitivity analyses.
5. Hardening lessons, and the mock-vs-live divergence as the "central finding."

## 3. Strengths (evidence-based)

- **S1. Exceptional transparency.** Every number in the text comes from generated macros, the per-run data are public, and the paper reports its own negative results: manual interventions go up, and the simulator artifact (L8) is disclosed. This is rare and commendable.
- **S2. Honest framing of limitations.** It lists nine threats to validity and separate evidence gaps (Section VIII-D), and labels "implemented but not evaluated" components explicitly (Section IV).
- **S3. Sound reporting of effect sizes.** It gives Cliff's δ with bootstrap CIs, Holm correction, and Wilson intervals for proportions near one (Tables III, VIII).
- **S4. Adversarial design.** The adversarial corpus uses a separate specification oracle and reports over-block rates alongside containment (Table VIII). That combination is uncommon in agent-governance papers.
- **S5. Correct citation of claims.** Quoted claims from the base paper now carry citations, and the IEEE reference style is applied consistently.

## 4. Critical weaknesses

These are findings that, in this reviewer's judgement, change what the paper can claim.

### C1. The deterministic mock is an oracle keyed on the ground-truth fault label, and the paper never says so

| Field | Content |
|---|---|
| Location | Section V-E ("Matrix and Arms"), `04_method.tex:62`; Section VI-D; Abstract; Table V; Fig. 5 |
| Original | "Arm C runs `full` with a deterministic mock, as the direct counterpart of `full` in arm A." |
| Problem | **[verified in code]** `src/acde/llm/mock.py` reads `fault_type` from `snapshot.open_anomalies` and returns a hand-written, scenario-specific mitigation per agent. The mock is a lookup table written by the authors that maps the true fault to an accepted action. Decision correctness = 1.00 under the mock is therefore true **by construction**, and the 0.193 s MTTR reflects zero model latency plus same-tick resolution. The manuscript nowhere describes what the mock does. |
| Why it matters | The "central finding" (R_MTTR = 1,219, decision 0 → 1.00) measures the distance between one LLM and an oracle the authors built. It does not measure the distance between "mock evaluation" in general and live evaluation. The generalization in Sections VI-D and IX ("a claim … drawn from a mock run is a claim about the mock") is still true, but the size of the gap is an artifact of this particular mock. It therefore says nothing about the base paper, whose mock (if any) is unknown. |
| Recommended change | (a) Describe the mock precisely in Section V, including that it reads the fault label. (b) Reframe the finding as "an oracle-like mock vs. a live model." (c) Add at least one mock variant that is not an oracle: latency-matched (inject the live per-call latency, about 15 s from Table VI), label-blind, or error-injected at the live error rate. This shows how much of the 1,219× is latency and how much is decision quality. |
| Suggested revision | "Arm C runs `full` with a deterministic mock. The mock is a rule table that reads the injected fault type from the telemetry snapshot and returns the accepted mitigation for that fault with no model latency; it is therefore an upper bound on decision quality and speed, not a stand-in for a weaker model." |

### C2. Every agent, live and mock, receives the ground-truth fault label in its input

| Field | Content |
|---|---|
| Location | Section III-A ("Setting"); Section IV ("Layers 3 and 6"); Section VI-C (Decision Quality); RQ3 |
| Original | "Each one *observes* a telemetry snapshot, *reasons* about it …" |
| Problem | **[verified in code]** `src/acde/agents/base.py` builds `open_anomalies` with the injected `scenario` and `fault_type` fields, and the prompts consume `open_anomalies`. The diagnosis is handed to the agent. Decision correctness therefore measures "label → action" mapping, not detection plus diagnosis plus action. |
| Why it matters | This inflates decision quality relative to a real incident, where no label exists. It also undermines RQ3 ("does it act correctly?") and the comparison to RCACopilot and RCAgent [2], [3], whose task is diagnosis. Even so, live `full` reaches only 0.42 with the answer in its input. That is a striking result the paper does not exploit. |
| Recommended change | Disclose this in Sections III and IV. Add a label-blind live arm in which the agents see only metrics, task states, and schema diffs. Reword RQ3 to "given the fault type, does it choose an accepted mitigation?" |
| Suggested revision (Section III-A, new sentence) | "The snapshot also lists each open fault with its injected type; agents are therefore told *which* fault occurred and must choose a mitigation, but they do not diagnose it." |

### C3. "Recovery" is self-declared: any allowed remediating action closes the fault, with no check that the pipeline recovered

| Field | Content |
|---|---|
| Location | Section III-C, Eq. (3); `03_problem.tex:6` |
| Original | "… resolved at t_r ≥ t_d, either by an executed mitigation or by an escalation …" |
| Problem | **[verified in code]** `src/acde/agents/recovery.py` stamps `resolved_ts = now()` whenever any of `retry_with_backoff`, `replay`, `rollback`, or `partial_recompute` is executed, for any detected fault. `optimization.py` does the same for any scaling action on load faults. No post-action health or freshness check confirms recovery, and a mitigation that is *incorrect* under (5) still ends the MTTR clock. |
| Why it matters | Agent MTTR is "time to the first allowed remediating action," not time to recovery. The MTTR comparison between agents and baselines (Tables II–IV, Figs. 2–4) therefore compares different quantities. MTTR and decision correctness are also decoupled, so a fast wrong action scores well on MTTR. |
| Recommended change | Either (a) add a verification step (for example, freshness back under its SLO, or the injected condition cleared) and define t_r by it, or (b) rename the metric (for example, "time to first allowed mitigation") and also report MTTR restricted to runs with D(r) = 1. |
| Suggested revision | "For agent configurations, t_r is the time at which a remediating action was executed and allowed; the harness does not verify that the data plane recovered, so MTTR here is an upper bound on responsiveness rather than a measured recovery time." |

### C4. The headline MTTR result is known to be invalid but is still the headline

| Field | Content |
|---|---|
| Location | Abstract; Section VI-A; Tables II–IV, VII; Figs. 2–4, 6; Section VII-H (L8) |
| Original | "the full system changes mean time to recovery (MTTR) by −38% …" and L8: "most of the MTTR reduction reported for `full` … was produced by the simulator." |
| Problem | The authors found a defect that invalidates most of the MTTR effect. They keep the numbers, and the corrected, pre-registered re-run is only "planned." The human break-even analysis (Table VII, 224 s; Fig. 6) is computed from the same contaminated MTTRs and inherits the defect, which the paper does not note. |
| Why it matters | A journal cannot publish a primary result the authors themselves say is mostly an artifact. Reviewers will ask for the corrected data. |
| Recommended change | Run the corrected simulator (D-106/D-109; the code is already frozen at `b46602e`) at least for `baseline`, `full`, `recovery_only`, and the two non-LLM comparators. Report it as the primary MTTR result and keep v1 as a documented secondary finding. If it cannot be run, remove MTTR-vs-baseline from the abstract and contributions and mark Table VII's human break-even as affected. |

## 5. Major weaknesses

- **M1. The title contradicts the paper.**
  - **Location:** Title. **Original:** "A Policy-Bounded Agentic Framework for Autonomous Governance of Cloud Data Pipelines."
  - **Problem:** The paper says "this paper proposes no new agent design" (Section I) and argues *against* unattended autonomy (Section VIII-B). The title promises a new framework for autonomy.
  - **Suggested title:** "Mock Versus Live: An Independent Evaluation of a Policy-Gated Multi-Agent Design for Cloud Data-Pipeline Governance."
- **M2. The independence assumptions of the Mann–Whitney test are violated.**
  - **Location:** Section V-H; Section VIII-D.
  - **Problem:**
    - Runs carry state over between runs (pool size and worker target are never reset, as Section VI-D admits).
    - Arms ran sequentially in a fixed order, with the mock last, so order and time are confounded with condition.
    - Data are pooled over four heterogeneous scenarios; Table IV shows scenario × configuration interactions.
    - The unpaired U test is applied to pooled runs.
  - **Fix:** Use scenario-stratified permutation tests (already implemented in `stats.py` for v2), randomize or interleave execution order, reset state per run, and report per-scenario effects with CIs.
- **M3. Binary and count metrics are summarized by medians.**
  - **Location:** Table II ("Decision correct 0 [1.00]"), Table V; Section VI-C uses Cliff's δ as a success rate.
  - **Fix:** Report proportions with Wilson CIs and Fisher exact or two-proportion tests for D(r). Report manual interventions as mean counts or rate ratios (Poisson or negative binomial). The δ-as-rate identity is correct, but it is an indirect way to state a proportion.
- **M4. The decision-correctness rate and the human-resolution count cannot both be right as stated.**
  - **Location:** Section VI-C vs. Table IX.
  - **Problem:**
    - `full` executes an accepted mitigation in 0.42 of 80 runs (≈34). Yet Table IX classifies 73/80 `full` runs as human-resolved. So in at least about 27 runs an accepted mitigation was executed and the fault was still "human-resolved."
    - Table IX classifies runs as human-resolved by a threshold (MTTR ≥ 60 s), not by the recorded resolution. **[verified in code]** The database stores a `resolution` column ('human' or the action type).
  - **Fix:** Classify using the recorded `resolution`, reconcile the two numbers, and explain the gap.
- **M5. The cost metric is not comparable across configurations.**
  - **Problem:** Table II gives `monitor_only` 1,223 vs. `baseline` 158 units, an artifact of the metering window (agent runs meter 300 s, non-agent runs a few seconds). The `full` saving comes from the assumed 8 → 3 unit provisioning term (Eq. (4)). The abstract states this caveat, but Tables II, III, VII, Fig. 3 and Fig. 7 still present cost as a measured outcome.
  - **Fix:** Report the modelled provisioning term and the metered term in separate columns, and fix the metering window (as planned in Section VIII-D).
- **M6. The non-LLM baselines are latency assumptions, not systems.**
  - **Location:** Section V-D.
  - **Problem:** RQ2's answer is fixed by the chosen 30 s and 20 s latencies. Table IV also shows `optimization_only` resolving `ingress_burst` in 10.5 s, faster than the "idealized" autoscaler's 20 s, which shows the assumed latencies are not an upper bound.
  - **Fix:** Implement the rule engine and threshold autoscaler as real controllers that act through the same executor and policy gate, and measure them.
- **M7. The "live" condition is about four model calls per run.**
  - **Location:** Table VI. The median `full` run makes 4.00 calls and gets 214 cache hits.
  - **Problem:** Live behaviour is a handful of temperature-0 decisions replayed from the in-run cache. Run-to-run variance therefore comes mostly from the simulator and the fault injector, not from the model. This should be stated, and the generalization in Sections IX and VIII-A narrowed.
  - **Fix:** Add a second model family through the existing cross-model harness (Section IV).
- **M8. Reproducibility gaps for the live arm.**
  - **Location:** Table I; Section V-F.
  - **Problem:**
    - The paper gives no provider, endpoint, campaign dates, or prompt templates.
    - The model identifiers (`nvidia/nemotron-3-ultra-550b-a55b`, `…-super-120b-a12b`) are **[unverified]** as public model names by this reviewer.
    - Appendix C (Reproduction) exists in source but is not compiled into `main.tex` and still contains `\AUTHOR{…}` placeholders.
    - Data Availability has a URL but no persistent DOI.
  - **Fix:** Add the provider, dates, and prompts (appendix or repository with a commit hash), compile or remove Appendix C, and mint a Zenodo DOI.
- **M9. The adversarial result is measured on the corpus used to find the fixes.**
  - **Location:** Section VI-G, L6.
  - **Problem:**
    - Containment 3,867/3,867 is measured *after* fixing the gaps that the same corpus exposed.
    - The oracle and the corpus come from the same team and the same documented semantics.
    - The result therefore shows the fixes hold on the corpus that found them, not general containment.
  - **Fix:** Report the pre-fix numbers in Table VIII, and evaluate on a held-out corpus generated after the freeze, ideally a seeded fuzz with a new seed plus a third-party red-team set.
- **M10. Detection-clock asymmetry.**
  - **Location:** Section III-C; threat 8.
  - **Problem:** Agents' MTTR omits detection, while the baselines' MTTR includes it. This is acknowledged but not fixed, and it biases every MTTR comparison in the agents' favour.
  - **Fix:** Report MTTR from injection, t_r − t_f (already implemented as `mttr_injection_s` in v2), as the primary or co-primary metric.
- **M11. The significance of the replication target.**
  - **Location:** Sections I, II-A; reference [5].
  - **Problem:** The replicated paper appears in IJCST (Zenodo DOI), a venue many IEEE reviewers will not recognize.
  - **Fix:** Motivate why this design is representative of the class of policy-gated agent systems; [21] ActGov and [19] are good anchors. Make the mock-vs-live methodology, rather than this specific base paper, the contribution.

## 6. Minor issues

| # | Location | Original | Problem | Suggested revision |
|---|---|---|---|---|
| m1 | Abstract | "changes mean time to recovery (MTTR) by −38%" | "changes … by −38%" is awkward | "reduces MTTR by 38%" |
| m2 | Abstract | "increases manual interventions by 500%" | A percentage of a median of 1 is misleading | "raises the median number of manual interventions per run from 1 to 6" |
| m3 | Keywords | "mock-vs-live evaluation validity" | Informal; IEEE prefers Taxonomy terms | "evaluation methodology; large language models; AIOps; policy-based management; software reliability" |
| m4 | Author block | names only | IEEE requires affiliations, emails, a corresponding author, and ideally ORCIDs | add them |
| m5 | Ref. [5] | "A. M. Kirubakaran et al." | The bib uses `and others`; IEEE lists up to six authors and pages are missing | list the authors and add pages |
| m6 | Ref. [32] | Romano et al. 2006 | The venue could not be verified (sources disagree: Florida AIR vs. Southern AIR) | verify against the original or cite a peer-reviewed source for the thresholds |
| m7 | Refs. | 10 `@misc` arXiv preprints (2025–2026) | Not peer reviewed; some may now be published | re-check for published versions before submission |
| m8 | Table II caption | "Median [IQR]" | The bracket shows the IQR *width*, which is ambiguous | "Median [IQR width]" or report Q1–Q3 |
| m9 | Table VII | "Static break-even", "--" | No units; the meaning of "--" is undefined | "Static break-even (units); — = no break-even (configuration never saves)" |
| m10 | Section III-C | "data freshness … read from telemetry" | Freshness appears in Table V with no definition or equation | define freshness formally (lag of the latest committed partition) |
| m11 | Section III-A | τ = 15 s default, 2 s in campaign | The campaign runs at a non-default tick; this changes LLM-loop dynamics | justify 2 s, or report sensitivity to τ |
| m12 | Eq. (4) | storage priced at 0.01/GB-h | Storage is never reported separately (Section VIII-D) | drop it, or report the components |
| m13 | Section V-H | "Holm-corrected across the full family of comparisons" | Family size not stated | "across all m = 28 configuration × metric comparisons in Table III" (verify m) |
| m14 | Section VI (opening) | "found 1 deviation across the merged arms" | Vague | name the field that differed |
| m15 | Section IV headings | "Layers 3 and 6", then "Layers 5 and 6: Trust Core" | Layer 6 is split across two subsections, which is confusing | one subsection per layer, or a mapping table |
| m16 | Spelling | behaviour/behavior, favours/favors, judgement, modelled (×5) | IEEE uses American spelling | behavior, favors, judgment, modeled |
| m17 | Section VII | eight "*Lesson:*" one-liners | Repetitive template | merge them into the paragraph's last sentence, or a summary table |
| m18 | Length | 18 pages | Most IEEE Transactions cap regular papers around 12–14 pages before overlength charges (venue-dependent) | move L1–L5 and the threat details to supplementary material |
| m19 | Ref. [20] | OPA, "CNCF, 2016" | Website citation dated 2016 | cite as an online resource with an access date, or cite the OPA documentation version used (0.68.0) |

## 7. Optional improvements

- **O1.** Add a per-tick timeline figure for one live run and one mock run of the same fault. It would make the 1,219× gap intuitive.
- **O2.** Add a failure taxonomy of the 58% of live decisions that were incorrect: which wrong actions, which scenarios, and whether the cause was policy denial or model choice.
- **O3.** Convert tokens to a currency figure using the provider's published price at the campaign dates, labelled as an estimate.
- **O4.** Release the adversarial corpus generator as a standalone artifact with its own DOI.

## 8. Missing experiments

None of the following has been run for this manuscript, and no results are implied.

| ID | Experiment | Purpose | Requirement | Expected evidence | Strengthens |
|---|---|---|---|---|---|
| E1 | Corrected-simulator re-run (v2, pre-registered) | Remove the L8 artifact from MTTR | Code exists (frozen `b46602e`); free arms partly run (53 runs); live arm needs API budget | Corrected MTTR effects, `mttr_injection_s`, escalated incidents | C4, M10 |
| E2 | Label-blind live arm | Measure diagnosis plus action, not just action | Strip `scenario` and `fault_type` from the snapshot | Decision correctness without labels | C2 |
| E3 | Mock variants (latency-matched, label-blind, error-injected) | Decompose the 1,219× into latency vs. decision | Mock wrapper adding the measured live latency distribution and error rate | R_x per variant | C1 |
| E4 | Verified-recovery MTTR | Make MTTR measure recovery | Post-action health check on freshness or fault condition | MTTR on verified recoveries; MTTR restricted to D = 1 | C3 |
| E5 | Real rule-based and autoscaler controllers | Replace assumed latencies | Implement through the same executor and gate | Measured comparator MTTR | M6 |
| E6 | Randomized order + per-run state reset | Remove carry-over and order confounds | Supervisor change; reset pool and worker target | Cost and MTTR free of carry-over | M2, M5 |
| E7 | Second model family | Test generality of the live results | Cross-model harness (implemented) | Between-model variance on D(r), MTTR | M7 |
| E8 | Held-out adversarial corpus | Separate the fix from the evaluation | New seed or third-party cases after freeze | Containment on unseen cases | M9 |
| E9 | Trust-core drill | Evaluate the kill switch and mode transitions | `acde.eval.trust_drill` (implemented) | Halt latency, approval-mode behavior | Section VIII-D gap |
| E10 | Tick-period sensitivity (τ = 2, 15 s) | Check that conclusions do not depend on τ | Re-run a subset | MTTR and call counts vs. τ | m11 |

## 9. Literature and citation assessment

- **Verification status:**
  - All 32 references were checked against Crossref, DataCite, or arXiv in earlier passes of this project (30 references) and in this pass (TPC-DS [31], DOI 10.1145/564691.564759, verified).
  - Romano et al. [32] could not be verified: no DOI, and sources disagree on the venue.
  - No fabricated references were found.
- **Context use:** Citations are used for what they say: [6]–[8] sim-to-real, [10]–[12] adversarial, [26]–[30] statistics. Cliff's δ thresholds are now correctly attributed to [32] instead of [29].
- **Possible omissions (reviewer suggestions, all unverified; check before adding):**
  - ITBench (IBM, 2025), an IT-automation agent benchmark.
  - Recent work on LLM-agent evaluation reproducibility and nondeterminism at temperature 0.
  - Policy-as-code verification work beyond [12] and [21].
- **Weak spots:** About a third of the references are 2025–2026 preprints, and the replication target [5] is in a low-visibility venue (M11).

## 10. Novelty and originality

- **Original:** A controlled mock-vs-live comparison through one code path, an independent-oracle adversarial evaluation of an OPA gate, and candid disclosure of measurement-instrument defects (L3, L8).
- **Limited:** The mock is an oracle (C1), so the size of the divergence is not a general finding. The system design is not new, by the authors' own statement.
- **Net:** Moderate novelty as an evaluation and methodology paper. The contribution would be clearly publishable if C1–C4 were resolved, because it would then be a well-instrumented negative and methodological result.

## 11. Reproducibility

- **Strong for analysis:** Deterministic generator, hashed outputs, public per-run data.
- **Moderate for the campaign:** Code and manifests are public, and seeds and provenance are recorded.
- **Weak for the live arm:** The paper does not give the provider, dates, or prompts. The live model may be retired; L7 shows a model retiring mid-project.
- **Missing:** A persistent artifact DOI.

## 12. Devil's advocate: strongest counter-argument

The paper's central claim is that mock and live evaluations "support different conclusions." But the authors built a mock that reads the answer from the input and acts with zero latency, then measured that it beats a real LLM by three orders of magnitude. That outcome follows from how the mock was written; it is not an empirical discovery. The paper also gives the *live* model the answer (C2), yet live `full` still chooses an accepted mitigation in only 42% of runs. That is the more interesting finding, and it goes unremarked.

Meanwhile:

- the primary MTTR effect is acknowledged to be mostly a simulator artifact (C4);
- "recovery" is any allowed action, not verified recovery (C3);
- cost is mostly an assumed constant (M5);
- the comparators are latency assumptions (M6).

Strip those away and the measured evidence is three things: decision quality given labels, one model, about four calls per run; manual-intervention counts inflated by the same re-escalation mechanism; and an adversarial result evaluated on its own fix set. A skeptical reader could conclude that the paper documents the weaknesses of its own instrument more than the behavior of the system.

**Adjudication:** The counter-argument is largely valid for C1–C4. It does not negate the paper's value as a transparent methodological case study, but it does block acceptance in the current form.

## 13. Revision roadmap (priority order)

1. **Run** the corrected-simulator campaign (E1). Make it the primary MTTR evidence and mark Table VII and Fig. 6 as recomputed (C4, M10).
2. **Disclose and fix the mock** (C1): describe it precisely; add latency-matched and label-blind variants (E3); reframe Section VI-D and the abstract.
3. **Disclose label exposure** (C2); add the label-blind arm (E2) or reframe RQ3.
4. **Redefine or verify recovery** (C3, E4); report MTTR restricted to D = 1.
5. **Reconcile** decision correctness with human resolution using the recorded `resolution` field (M4).
6. **Statistics:** stratified tests, proportions for binary metrics, family size, randomized order and state reset (M2, M3, E6).
7. **Cost:** split the modelled and metered terms; fix the metering window (M5).
8. **Baselines:** implement real controllers (M6, E5).
9. **Live arm:** add the provider, dates, prompts, and a second model family (M7, M8, E7).
10. **Adversarial:** add pre-fix numbers and a held-out corpus (M9, E8).
11. **Retitle** (M1) and strengthen the significance framing (M11).
12. **Minor fixes:** m1–m19, including the author block, spelling, and page length.

## 14. Recommendation

**Weak Reject** (the equivalent of "Major Revision / Reject and Resubmit" at most IEEE Transactions).

**Justification:** The manuscript is unusually transparent and its engineering is careful. However, four critical issues remain:

- the central mock-vs-live finding rests on an undisclosed oracle mock (C1);
- agents receive the ground-truth fault label (C2);
- MTTR measures the first allowed action, not recovery (C3);
- the headline MTTR effect is, by the authors' own analysis, mostly a simulator artifact, with the corrected run still pending (C4).

The first three are verified directly in the released code. All four go to the validity of the primary claims, and none can be fixed by rewriting alone. The paper is close to an accept-worthy methodological contribution: the instrumentation for E1 already exists, and C1–C3 need modest code changes plus disclosure. A resubmission that runs E1–E4 and reframes the contribution around evaluation methodology would be competitive.

---

## 15. Re-review of the revised manuscript (commit `a2c443b`)

**Manuscript re-reviewed:** title now "Mock Versus Live: An Independent Evaluation of a Policy-Gated Multi-Agent Design for Cloud Data-Pipeline Governance", 19 pp. plus a separate Supplementary Material document (lessons L1–L5). The authors' point-by-point reply is `review/author_response.md`. Section and table numbers below refer to the revised manuscript. Each item was checked against the committed source and the committed per-run data (`paper/data/`), not against the reply.

**Status key:** **Resolved** = the requested change is in the manuscript. **Disclosed** = the problem is now stated and the claims are scoped to it, but the experiment or analysis that would remove it has not been done. **Open** = not addressed.

### 15.1 Critical weaknesses

| ID | Status | What changed | What remains |
|---|---|---|---|
| C1 oracle mock | **Disclosed** | Section V-D now describes the mock as a hand-written rule table that reads the injected fault type and "approximates an oracle for both decision quality and speed." The abstract, Section I (RQ4), Section VI-E and Section IX read the gap as distance from an oracle-like stand-in; Section IX calls it "an upper bound on what a mock can hide, not a typical value." New Section V-E justifies keeping this mock (it is the project's own test mock). | No non-oracle mock (E3). The decomposition of the gap into latency and decision quality is still unknown, so the size of the divergence remains specific to this mock. |
| C2 fault labels | **Disclosed** | Section III-A states that the snapshot lists each open fault with its injected type. RQ3 is reworded to "Given the type of the injected fault, does it choose an accepted mitigation?" Section VI-C reports 34/80 (Wilson 95% CI 0.32–0.53) with per-scenario rates (0.95, 0.75, 0.00, 0.00) and states that the rate measures choice of mitigation, not diagnosis. Added as a threat (Section VIII-D). Section V-E argues the label makes decision quality an upper bound. | No label-blind arm (E2). The upper-bound argument is sound, so the negative decision-quality conclusion is robust; the paper still says nothing about diagnosis. |
| C3 unverified recovery | **Disclosed** | Section III-C defines t_r for agents as the first allowed remediating action and says recovery is not verified. Section VI-A reports MTTR split by D(r): 174 s for the 34 correct `full` runs, 274 s for the 46 incorrect ones (this answers part (b) of the original request). Added as a threat. | No post-action health check (E4). The metric is defined but not renamed; readers comparing with other work may still read "MTTR" as recovery time. |
| C4 MTTR headline | **Disclosed** | The abstract now says neither the MTTR nor the cost change "is a clean agent effect" and attributes most of the MTTR change to the simulator flaw. Section VI-A: "we do not treat any MTTR difference against `baseline` as evidence that the agents recover faster." Section VI-G notes that the human break-even points inherit the flaw. This is the fallback the first-round report asked for if the re-run could not be done. | The corrected re-run (E1) is still not done. The paper can therefore make no positive statement about agent recovery speed against a human, and it now makes none. |

### 15.2 Major weaknesses

| ID | Status | Notes |
|---|---|---|
| M1 title | **Resolved** | Retitled as suggested. |
| M2 independence of U tests | **Open** | Comparisons are declared exploratory and per-scenario medians are shown, but no scenario-stratified test is reported. This is analysis-only on the committed data and could be done without new runs. |
| M3 binary metrics as medians | **Partly resolved** | Decision correctness is reported as a proportion with a Wilson CI (Section VI-C); the Table II caption now flags the 0/1 column and points there. Manual interventions are still summarized by medians; no count model. |
| M4 decision correctness vs. human resolution | **Disclosed** | Section VII-D (L8) describes the human-resolved classifier as a proxy and reports that 28 of the 73 runs it counts also executed an accepted mitigation. Correction to the first-round report: the database stores a `resolution` column, but the committed per-run data (`paper/data/*/raw.csv`) do not include it, so the reconciliation cannot be done from the released data. |
| M5 cost comparability | **Disclosed** | The provisioning-gap caveat appears in the abstract, Sections VI-A, VI-G, VIII-D, and the storage term is now stated as not reported separately. The modelled and metered terms are still not split in any table; the v1 data store only the total, so this needs the v2 metering. |
| M6 baselines as latency assumptions | **Disclosed** | Section V-C calls them idealized; Section V-E limits the RQ2 claim to "slower than a responder that acts within those latencies." No real controllers (E5). |
| M7 about four calls per run | **Open** | Table VI reports calls and cache hits, but the text does not state that live behavior is a handful of cached temperature-0 decisions, and the generalization is not narrowed on that basis. No second model family (E7). |
| M8 live-arm reproducibility | **Open** | Provider, campaign dates and prompt templates are still absent; Data Availability gives a repository URL but no DOI. Appendix C is still not compiled. |
| M9 adversarial on its own fix set | **Partly disclosed** | Section VI-H states that the figures were measured after the two fixes and that the corpus is now a regression test. The pre-fix results are committed (`paper/data/adversarial_before_fix_opa0.68.0.json`: 3,867/3,867 contained with 14 gate errors; `…_opa1.19.1_homebrew.json`: 38 fail-open) but are not reported in Table VIII. No held-out corpus (E8). |
| M10 detection-clock asymmetry | **Disclosed** | Stated in Section III-C, Section V-E and the threats. MTTR from injection is not reported; the committed v1 data have no `mttr_injection_s`, so this needs the v2 run. |
| M11 significance of the target | **Partly resolved** | Section I and Section V-E now frame the contribution as an independent evaluation whose findings do not depend on the original authors' harness. The paper still does not argue that this design is representative of policy-gated agent systems generally. |

### 15.3 Minor issues

| ID | Status | Notes |
|---|---|---|
| m1, m2 | **Resolved** | "reduces MTTR by 38%"; "raises median manual-intervention requests per run from 1 to 6". |
| m3 | **Resolved** | Keywords replaced with standard terms. |
| m4 | **Open** | Author block still lists names only (no affiliations, emails, corresponding author, ORCIDs). |
| m5 | **Resolved (with a correction)** | The base paper has eight authors, so "et al." is correct IEEE style; pages 278–284 added. |
| m6 | **Resolved** | Venue verified from the original paper: annual meeting of the Florida Association of Institutional Research, Cocoa Beach, FL, 1–3 Feb. 2006; the 0.147/0.33/0.474 thresholds appear in it. |
| m7 | **Resolved** | Two preprints are now cited in published form: AIOpsLab (MLSys 2025, vol. 7) and Rystrøm et al. (Proc. IASEAI, vol. 2, pp. 664–679, 2026). The remaining eight have no published version in Crossref or Semantic Scholar as of 2026-12-07. |
| m8, m9 | **Resolved** | Table II says "IQR width"; Table VII has units and explains the dash (configurations that do not right-size have no static break-even). |
| m10 | **Resolved** | Freshness defined: F(r) = t_r − t_f for upstream delay and ingress burst, 0 otherwise. |
| m11 | **Partly resolved** | The 2 s tick and its two opposing effects are stated; τ was not varied (E10). |
| m12 | **Resolved** | Storage stated as included in the metered total and not reported separately. |
| m13 | **Resolved** | Holm family size stated: 28 configuration-by-metric comparisons (generated macro). |
| m14 | **Resolved** | The deviating provenance field is named: the recorded code revision before and after the supervisor restart. |
| m15 | **Resolved** | A component-to-layer mapping sentence opens Section IV. |
| m16 | **Resolved** | American spelling throughout. |
| m17 | **Resolved** | "Lesson:" labels folded into the prose. |
| m18 | **Partly resolved** | L1–L5 moved to supplementary material; 19 pp. Still above the typical 12–14 pp. target of many IEEE Transactions. |
| m19 | **Resolved** | OPA cited as the v0.68.0 documentation, the version pinned in Table I. |

### 15.4 New issue raised during revision

- **N1. Manual interventions count requests, not incidents.** In the v1 data an agent that re-escalates an open fault files one row per escalation, while a non-agent responder files one per fault. The revised manuscript now states this (Sections III-C, V-E, VI-A and a twelfth threat in VIII-D) and correctly withdraws the rise in manual interventions from the list of "conservative" findings. The +500% figure should therefore be read as how often the agents hand work back to the human, not as more incidents needing one. Fixing it needs the v2 `escalated_incidents` metric. **Status: Disclosed.**

### 15.5 New strength

- **S6. Direction-of-bias analysis.** New Section V-E states, for each measurement simplification, which way it pushes the results. The fault label, the first-allowed-action clock, the detection clock and the simulator flaw all favor the agents. So the findings that go against the design (decision quality, slower than cheap automation, the gap to the mock) cannot be explained away by these simplifications. The two that favor the comparators (assumed baseline latencies, per-request intervention counting) are named and their claims scoped. The argument is correct and substantially weakens the devil's-advocate critique in Section 12.

### 15.6 Re-assessment of the devil's-advocate argument (Section 12)

Two of its points no longer hold as stated. The paper now says what the mock is and does not present the gap as a general property of mocks (C1). It also reports and interprets the 34/80 decision-quality result as an upper bound (C2), which the first round said "goes unremarked." The remaining force of the argument is that most measured positive effects are not clean agent effects. The paper now concedes this explicitly rather than contesting it. What is left is a well-documented negative and methodological result whose robustness rests on the direction-of-bias argument rather than on corrected measurements.

### 15.7 Second revision (commits `c2c2cfb`, `a66156b`)

The authors then closed the items that could be addressed from the committed data without new runs. Each was checked in the manuscript source and in the generated macro file (`paper/generated/numbers.tex`); every new number in the text comes from a macro, and the generator has unit tests (`tests/unit/test_paper_robustness.py`). This table supersedes the matching rows of Sections 15.2 and 15.3.

| Item | Previous | Now | What changed | Remaining gap |
|---|---|---|---|---|
| M2 independence of U tests | Open | **Resolved** | Section V-I adds a scenario-stratified permutation test (labels permuted within scenario, 5,000 permutations, Holm over the same 28 comparisons). Section VI-A: all 28 comparisons keep their verdict; for `full`, the stratified Holm-adjusted p-values for MTTR, cost and manual interventions sit at the smallest value 5,000 permutations allow. | Runs within a scenario still share a seed schedule. Stratification removes the pooling concern but not within-scenario dependence; acceptable for exploratory tests. |
| M3 binary metrics as medians | Partly resolved | **Resolved** | Manual interventions now reported as mean requests per run (7.00 for `full` vs 1.00 for `baseline`) and a rate ratio of 7.00 with a bootstrap 95% CI of 6.07–7.96. | The interval is a bootstrap ratio of means, not a parametric count model. That is adequate here; N1 (requests vs incidents) still applies to what is being counted. |
| M5 cost comparability | Disclosed | **Partly resolved** | Section VI-A now splits cost into its two terms: median metered cost 24.8 units for `full` vs 37.5 for `baseline`, assumed provisioning 45 vs 120 units. Most of the headline gap is therefore the provisioning assumption, which the text says. | The metered terms still integrate over different windows (stated, with a pointer to the threats). A like-for-like metered comparison needs the re-run described in Section VIII. |
| M7 about four calls per run | Open | **Resolved** | Section VI-F: a median `full` run makes 4.00 real model calls and serves 214 proposals from the in-run cache; the live results are scoped to "a handful of model decisions per fault" for four labelled faults, not long incidents. | Single model family (E7) remains a limitation, now stated in the right terms. |
| M8 live-arm reproducibility | Open | **Partly resolved** | Table I and Section V-F give the provider and endpoint (NVIDIA API catalog, `https://integrate.api.nvidia.com/v1`), the live-arm dates (22–25 Sept. 2026), and the prompt location (`src/acde/llm/prompts/`, identical across both recorded code revisions). | No archival DOI yet (Data Availability gives only the repository URL). Appendix C (`C_reproduction.tex`) is still not compiled into the manuscript or the supplement. |
| M9 adversarial on its own fix set | Partly disclosed | **Disclosed (improved)** | Section VI-H now reports the pre-fix results: under the pinned OPA 0.68.0 all 3,867 unsafe proposals were contained but 14 malformed-parameter cases raised gate errors; under OPA 1.19.1 the same pre-fix code allowed 38 unsafe proposals (3,829/3,867 contained, Wilson lower bound 0.9865). It states that the post-fix figure only shows the fixes hold on the corpus that found the gaps. | Pre-fix figures are in the text, not in Table VIII (tables were generated but not included). No held-out post-freeze corpus (E8). |
| M11 significance of the target | Partly resolved | **Resolved** | Section I now states that the pattern (an LLM agent emits a typed action that a policy engine decides before execution) is shared by ActGov [zhang2026actgov] and the enterprise data-engineering agent of [zheng2026separating], so the questions apply to that class of design. | None for this point. |
| m18 length | Partly resolved | **Partly resolved** | The added analysis text brings the paper to 20 pp. (was 19). | Still above the 12–14 pp. typical of IEEE Transactions; the venue's overlength policy decides whether more moves to the supplement. |

Unchanged by the second revision: C1–C4, M4, M6 and M10 stay **Disclosed** (they need the runs E1–E5, E10), N1 stays **Disclosed**, and m4 (author details) stays **Open**.

The split also makes the metering-window problem visible in absolute terms. Configurations that hold the static allocation but run the full agent loop (`monitor_only`, `recovery_only`) have a median metered cost of 1,103 units against 37.5 for `baseline`, because the agent loop is metered over 300 s and a non-agent response over a few seconds. Section VI-A already reports this excess (Table III) and attributes it to the measurement. This supports the paper's own reading that the metered comparison is not like-for-like.

## 16. Errata in this report

- Section 4, C1 cites "Section V-E ('Matrix and Arms')". In the reviewed version that subsection was V-D.
- Section 5, M4 implies the human-resolution reconciliation could be done from the released data. The `resolution` column exists in the database but not in the committed per-run export.
- Section 9 lists Romano et al. [32] as unverified. It has since been verified against the original paper (see m6).

## 17. Updated recommendation

**Major Revision** (up from Weak Reject).

**Justification:**

- The four critical issues no longer misstate what the evidence shows. Each is now disclosed in the method, scoped in the claims, and listed as a threat. The new direction-of-bias analysis (Section V-E) shows that the paper's negative conclusions survive them.
- What keeps this from Minor Revision is that none of C1–C4 has been fixed by measurement. A reader is asked to accept upper- and lower-bound arguments in place of the label-blind, latency-matched, verified-recovery and corrected-simulator runs (E1–E4). The corrected-simulator run (E1) matters most, since its code is already frozen.
- The points that could be closed **without new runs** have now been addressed (Section 15.7): stratified tests (M2), count reporting (M3), the cost split (M5), calls per run (M7), provider/dates/prompts (M8), pre-fix adversarial results (M9) and the design-class framing (M11). None changes a verdict, which strengthens the existing conclusions but does not move the recommendation, since the binding gaps are measurement gaps.
- Still outstanding without new runs: an archival DOI and the reproduction appendix (M8), author details (m4), and moving the pre-fix figures into Table VIII (M9, optional).

**Conditions for acceptance at resubmission:**

1. E1 run and reported as the primary MTTR evidence, with `escalated_incidents` replacing per-request counts (C4, M10, N1).
2. At least one non-oracle mock (E3) and a label-blind live arm (E2), or an explicit narrowing of RQ3–RQ4 to "given labels" and "against an oracle-like mock" in the title-level claims.
3. The remaining no-new-runs items listed above (DOI, reproduction appendix, author details).

