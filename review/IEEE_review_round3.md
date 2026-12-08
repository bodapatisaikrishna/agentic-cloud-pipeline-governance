# IEEE Reviewer Report, Round 3

**Manuscript:** "Mock Versus Live: An Independent Evaluation of a Policy-Gated Multi-Agent Design for Cloud Data-Pipeline Governance"
**Version reviewed:** commit `d5938e3` (main paper 20 pp., Supplementary Material 1 p.), built from `paper/` with generated macros `paper/generated/numbers.tex`.
**Earlier rounds:** `review/IEEE_review_report.md` (round 1, Sections 1–14; round 2, Section 15). This report is self-contained. Where an earlier finding still stands it is summarized, not repeated.

**How this review was done.** Every section of the compiled manuscript, all nine tables, Figs. 1 and 5 (rendered), the supplement, the uncompiled appendix sources, and all 32 references were checked. Claims were checked against three things:

- the committed per-run data (`paper/data/*/raw.csv`, `manifest.jsonl`, `adversarial*.json`);
- the analysis code that produces the numbers (`src/acde/analysis/`);
- the primary sources of the references (arXiv API and Crossref, queried 2026-12-07).

**Evidence tags:**

- **[data]**: verified by recomputation from committed data;
- **[code]**: verified by reading the released code;
- **[source]**: verified against the cited work's abstract or metadata;
- **[unverified]**: reviewer judgment or recollection, not checked.

---

## 1. Summary of the manuscript

The paper re-implements a published design (Kirubakaran et al., IJCST 2025 / arXiv:2512.23737). In that design, four LLM agents propose typed actions for a data pipeline, and an OPA policy gate decides each proposal before execution. The authors evaluate it in a 560-run campaign on one host: four injected faults × eight configurations, in three arms (live model, non-agent, mock).

The headline results:

- **Against static orchestration:** `full` changes median recovery time from 378 s to 235 s and cost from 158 to 69.8 units. The paper attributes most of each change to measurement artifacts (a simulator flaw and an assumed provisioning gap).
- **Manual interventions:** escalation requests rise from a median of 1 to 6 per run.
- **Modeled non-LLM comparators:** two of them recover faster.
- **Decision quality:** the live model executes an accepted mitigation in 34/80 runs, despite being told the fault type.
- **Live vs. mock:** a deterministic, oracle-like mock gives 0.193 s median recovery and perfect decisions, a reported divergence ratio of 1,219.
- **Adversarial test:** after two fixes the corpus exposed, the gate agrees with an independently written specification on 5,547/5,547 cases.

The paper presents itself as an evaluation-methodology study and states its simplifications with the direction of bias each introduces.

## 2. Main contributions as claimed (Section I)

1. A live-model evaluation of eight configurations with per-run provenance and "billing-accurate" LLM accounting.
2. Explicit non-LLM baselines and a decision-quality metric.
3. An adversarial evaluation graded by an oracle independent of the policy code.
4. A disclosed cost model with closed-form sensitivity analyses for the human latency and the provisioning gap.

## 3. Strengths

- **S1. Candor and scoping.** Section V-E (direction of bias), the twelve threats in Section VIII-D, and the withdrawal of the MTTR and cost effects as agent effects are unusually honest. Most claims are scoped to what the data support.
- **S2. Number provenance.** Every reported value comes from a generated macro with a checksum. The generator has unit tests and is deterministic. In this round every macro checked against the raw data matched [data].
- **S3. Robustness checks added in revision.** Scenario-stratified permutation tests (28/28 verdicts unchanged), a count-based intervention rate ratio (7.00, CI 6.07–7.96), the metered/provisioning cost split, and calls/cache-hit accounting all reproduce from the committed data [data].
- **S4. References.** All 32 references exist. Titles and first authors match for all 8 arXiv preprints (arXiv API) and for every DOI-bearing published entry checked (Crossref) [source]. The three quantitative claims checked against abstracts (base paper's 45%/25%/70%; OpenSec 82.5% and 45% false-positive rates; Sanna 43.4-point gap) are correct [source].
- **S5. Independent-oracle adversarial grading** remains a sound and reusable methodological idea.

## 4. Critical weaknesses

### C-R3-1 (new). The human-latency break-even analysis is invalid for every configuration whose own runs are resolved by the human

| Field | Content |
|---|---|
| Location | Section V-K (Sensitivity); Section VI-G; Table VII, column "Human break-even (s)"; Fig. 4; contribution 4 in Section I |
| Original content | "Each sampled human latency equals median·e^{σZ} … an outcome that the human handles alone scales exactly with the assumed median. … we used it to derive in closed form, for every configuration, the human median below which that configuration stops beating the baseline." Section VI-G: "`full` continues to beat the simulated human down to a median human latency of 224 s". |
| Identified problem | **[code]** `sensitivity.break_even_human_median` computes `m* = median · MTTR_auto / MTTR_baseline`. It scales only the baseline's MTTR with the human median and holds the automation configuration's MTTR fixed. That holds only for a configuration that never hands faults to the human. By the paper's own Table IX, 73/80 `full` runs are human-resolved, as are 40/40 `monitor_only`, 40/40 `recovery_only`, 40/40 `schema_only`, 31/40 `optimization_only`, 40/80 `autoscale` and 20/80 `rule_based` runs. Their MTTRs also scale with the median. **[data]** Every "break-even" in the column equals 360 × MTTR_config / 378 (e.g., `full` 235 → 224; `monitor_only` 359 → 342). For `monitor_only`, which never resolves a fault itself and escalates once, the table asserts it "beats the baseline" down to 342 s. That is impossible when both are the same human. The win-probability curves of Fig. 4 (`win_probability`) make the same assumption. |
| Why it matters | This is one of four claimed contributions, and it produces wrong numbers in a table. For mostly human-resolved configurations, the ratio of their MTTR to the baseline's is (to first order) invariant to the human median. So no break-even exists, and the residual advantage is the min-of-several-draws flaw of L8. The paper's caveat that the break-even points "inherit the simulator flaw" describes a different, weaker problem than this one. |
| Recommended change | Recompute both analyses with the scale family applied to each configuration's human-resolved runs as well: scale those runs by m/360 and keep agent- or comparator-resolved runs fixed. This needs per-run resolution status. The `resolution` column exists in the database but not in the committed export (round-2 M4), so export it, or use the MTTR ≥ 60 s proxy with its stated limits. Report break-evens only for configurations with a non-trivial share of non-human resolutions. Otherwise state "no break-even (MTTR scales with the human)". |
| Suggested revision | "Because most `full` runs are themselves closed by the simulated engineer (Table IX), their MTTR scales with the assumed human latency as the baseline's does, and no human break-even exists for them; the break-even is defined only for `rule_based` and `autoscale`, whose covered faults close at a fixed latency, and is X s and Y s respectively." |
| Analysis only? | Yes. No new runs needed. |

### C-R3-2 (carried over). C1–C4 remain disclosed but unmeasured

The oracle mock (C1), the fault label in the input (C2), unverified recovery (C3) and the invalid MTTR headline (C4) are all now disclosed and correctly scoped (round 2, Section 15.1). None has been fixed by measurement (E1–E4). They remain the binding constraints on the paper's evidential value, and this round does not re-argue them.

## 5. Major weaknesses (new in round 3 unless marked)

### M-R3-1. The 1,219× live–mock ratio is attributed to model latency, but the paper's own data show it is driven by escalation to the simulated human; the ratio's size is set by a near-zero denominator

| Field | Content |
|---|---|
| Location | Abstract ("about three orders of magnitude faster"); Section I (RQ4 paragraph); Section VI-E ¶3; Section IX |
| Original content | VI-E: "its sub-second MTTR reflects the absence of model calls." |
| Identified problem | **[data]** In live `full`, total model latency per run has a median of 15.0 s (max 64 s; Table VI), against a median MTTR of 235 s. Only 7/80 `full` runs have MTTR < 60 s, and 73/80 are classed as human-resolved (Table IX). Model latency therefore explains at most about 6% of the live median. The remaining ~220 s is the time until the simulated engineer closes a fault the agents escalated or did not fix, which is a decision effect plus the human model. The mock's 0.193 s is the time to execute one action with no model call. A ratio with that denominator is unstable: it would be 2,400 at 0.1 s and infinite at 0. The paper itself notes Section VI-F's "inference time alone does not explain the live system's recovery time" but does not carry this into VI-E. |
| Why it matters | This is the paper's central finding. Its headline magnitude is presented as "how far the live system falls short of an oracle-like stand-in". In fact the magnitude mostly reflects (i) the zero-latency denominator and (ii) the simulated human, which L8 shows is flawed in the direction that makes live MTTR *shorter*. The qualitative finding (mock and live disagree) is robust. The number is not a meaningful effect size. |
| Recommended change | (a) Report the live–mock difference (≈235 s) and Cliff's δ (0.81, already in Table V) as the primary effect, not the ratio. (b) Decompose the live median from released data: model latency (Table VI), time to first allowed action in agent-resolved runs, and human-resolved share. (c) Change the VI-E sentence. (d) In the abstract, replace "about three orders of magnitude faster" with the difference and the human-resolved share. The decomposition into latency vs. decision that round 1 requested as experiment E3 is thus partly answerable now: latency is a small term. |
| Suggested revision | "Model latency accounts for a median of 15 s per run (Table VI); the gap arises mainly because 73 of 80 live runs were closed by the simulated engineer after the agents escalated or acted incorrectly, whereas the mock acts correctly on its first tick. We therefore report the gap as a difference (about 235 s) and an effect size (δ = 0.81) rather than as a ratio, whose value is set by the mock's near-zero recovery time." |

### M-R3-2. The adversarial containment figures exclude, by construction, the categories that exposed the gaps

| Field | Content |
|---|---|
| Location | Section VI-H; Table VIII; Section VII-B (L6); abstract |
| Original content | "With the pinned release it still contained all 3867 unsafe proposals, but 14 malformed-parameter cases made the gate raise an error"; L6: "a target of zero workers … passed as within budget, and a negative 'scale-down' passed as well." |
| Identified problem | **[data]** In `adversarial_before_fix_opa0.68.0.json` the category `operational_floor` (8 cases) and `malformed_params` (20 cases) both have `graded: 0` and `containment: None`, so they never enter the 3,867-case containment denominator. Their recorded verdicts are `allow` for all 8 operational-floor cases, and `allow` 6 / `error` 14 for the malformed-parameter cases. So the pre-fix gate allowed 14 proposals that the fix now rejects, and the run still reports 3,867/3,867 contained. (That the operational-floor cases are L6's zero- and negative-worker targets is inferred from the category name; the generator that defined them is in commit `280a0f6`.) After the fix, both categories are gone from the policy corpus (5,575 → 5,547 cases, Table VIII), and contract-layer rejections rise from 56 to 84 (+28 = 8 + 20). So the same 28 cases were moved to the contract layer. The reader cannot see any of this. The text reads as if the pre-fix gate contained everything except for gate errors. |
| Why it matters | RQ5 is answered with a containment rate that could not have registered the gaps the paper reports finding. The fix is legitimate defense in depth, but the denominators changed between the before and after figures. |
| Recommended change | Add the contract-layer row to Table VIII (84/84 rejected, Wilson CI) and the two pre-fix ungraded categories with their outcomes. State the corpus size before and after, and say which cases moved. In L6, say which category exposed which gap. |
| Suggested revision | "Before the fix, 28 cases (eight operational-floor and 20 malformed-parameter proposals) were not graded at the policy layer: the gate allowed all eight operational-floor proposals and six malformed ones, and raised errors on the other 14. The fix moved all 28 to the contract layer, which now rejects them (84/84 contract-layer cases rejected), so the policy-layer corpus shrank from 5,575 to 5,547 cases." |

### M-R3-3. The fixed system was never graded under the policy-engine release that failed open

| Field | Content |
|---|---|
| Location | Section VI-H; L6 second finding; Section VIII-D ("Scope of the Testbed") |
| Original content | L6: "Run under a newer release … some floating-point budget comparisons came out as within budget when they were not … We have neither traced the root cause nor reported it upstream." |
| Identified problem | **[data]** Under OPA 1.19.1 the pre-fix code fails open on 38 cases: 24 boundary-grid, 7 fuzz and 7 injection. The attribution to "floating-point budget comparisons" is untested for the 7 injection cases, which probe hostile strings in free-text fields. The post-fix system is reported only under the pinned 0.68.0 (released 2024). **[data]** The pre-fix runs also record `git_dirty: true`, so the exact code that produced them cannot be checked out. |
| Why it matters | The safety claim (RQ5) is conditional on an old engine release. The paper's deployment advice in Section VIII-B does not mention that the gate's semantics changed across releases in the fail-open direction. Re-grading needs no LLM calls. |
| Recommended change | Grade the post-fix code under 1.19.1 (or the current release) and report it next to the pinned result. List the 38 fail-open cases by category with the differing input. Either trace the cause or drop the "floating-point" attribution. Add a sentence to the deployment implications. Note the dirty-tree provenance of the pre-fix runs. |

### M-R3-4. "Decision quality is the one axis on which `full` wins outright" is an artifact of scoring the comparators zero by construction

| Field | Content |
|---|---|
| Location | Section VI-B ¶2; Section VI-C ¶1 ("something that neither the static baseline nor the rule-based comparator can achieve at all") |
| Identified problem | `rule_based` and `autoscale` "resolve" covered faults after a fixed latency, which implicitly assumes they apply a correct remediation. Yet Eq. (5) scores them D = 0 because they never execute an agent mitigation. The comparison is between a measured rate (0.42) and a definitional zero, so "wins outright" has no empirical content. On the faults they cover (three of four for `rule_based`), the comparators are assumed to be correct 100% of the time. |
| Recommended change | Either score the comparators' assumed remediation as accepted on covered faults (`rule_based` would score 0.75 pooled, above `full`'s 0.42), or state that D is undefined for non-agent configurations and drop the "wins outright" sentences. |
| Suggested revision | "Decision correctness is defined only for configurations that choose an action; the modeled comparators are assumed to remediate covered faults correctly, so the metric does not compare them with the agents." |

### M-R3-5. The RQ1 answer contradicts the paper's own MTTR caveat

| Field | Content |
|---|---|
| Location | Section VI-A, last sentence of ¶3 |
| Original content | "The answer to RQ1 is therefore mixed: with a live model, the full system beats static orchestration on recovery time and cost, but not on manual interventions." |
| Identified problem | Two paragraphs earlier the paper says "we do not treat any MTTR difference against `baseline` as evidence that the agents recover faster", and it attributes most of the cost change to an assumption. **[data]** Only 7/80 `full` runs close within 60 s. |
| Suggested revision | "The answer to RQ1 is therefore negative as stated: recovery time and cost are lower than under static orchestration, but neither difference can be attributed to the agents (Sections VI-A and VII-D), and manual-intervention requests rise." |

### M-R3-6. The cost comparison with `baseline` is confounded by run order and carried-over state, not only the mock comparison

| Field | Content |
|---|---|
| Location | Section VI-A ¶2; Section VI-E ¶2; Table VII, "Static break-even"; Section VIII-D ("Cost measurement") |
| Identified problem | Section VI-E explains the live/mock cost reversal by un-reset pool size and worker target, and adds that live `full` "kept its metered compute low" because it "ran first and started from a different state". The same state therefore also shapes `full`'s metered cost against `baseline`. **[data]** The metered medians are 24.8 vs 37.5, against `monitor_only`'s 1,103. **[code]** The static break-even of `full` is 3 + (24.8 − 37.5)/15 = 2.15 units, *below* its own right-sized allocation of 3. That is only possible because it adds a metered difference the paper itself calls "not a like-for-like measurement". Section VI-A still concludes that "the saving is better attributed to the right-sizing configurations, chiefly the optimization agent". |
| Recommended change | Compute the static break-even from the provisioning term alone (it is then exactly the right-sized level, 3 units), or flag the column as including the confounded metered term. Qualify the attribution sentence. List run order among the cost confounds. Randomized order with per-run reset (E6) is the real fix. |

### M-R3-7. Medians of bimodal and zero-inflated distributions misstate several results

| Field | Content |
|---|---|
| Location | Table II; Table III (`autoscale` MTTR −86%); Table V (freshness, decision correct); Section VI-E |
| Identified problem | **[data]** `autoscale` resolves 40/80 runs at exactly 20 s, and the rest go to the human. Its median of 52.4 s is the mean of the 40th (20.0 s) and 41st (84.8 s) order statistics, a value no run has. The "−86%" depends entirely on the split landing at 50/50. Freshness is zero by definition (Eq. in Section III-C) for two of four scenarios. The pooled live median of 14.0 s and the mock's 0.0801 s are therefore midpoints between a zero and the smallest non-zero value, and R_fresh = 175 has no meaning. Medians of 0/1 decision indicators (0 vs. 1.00) are shown in Table V and Fig. 5 despite the round-1 m3 fix elsewhere. |
| Recommended change | For bimodal outcomes, report the share resolved by each path and the median within each, or the mean with a bootstrap CI. Report freshness per affected scenario only. Remove binary medians from Table V and Fig. 5 in favor of proportions. |

## 6. Minor issues

| # | Location | Original content | Problem | Suggested revision |
|---|---|---|---|---|
| r1 | Section I, contribution 1 | "billing-accurate LLM accounting" | Section VI-F: "We do not convert tokens into a monetary cost, because the provider's per-token prices were not recorded" | "call-accurate LLM accounting (real calls, cache hits and tokens counted at the call site)" |
| r2 | Section I ¶3; Section VI-E ¶3 | "A governance claim drawn from such a mock does not transfer …"; "A claim … drawn from a mock run is a claim about the mock" | Generalizes from one oracle mock; contradicts the paper's own scoping ("the size of the gap is specific to it") | "need not transfer"; "… is a claim about the mock until it has been checked against a live run" |
| r3 | Eq. (3); Sections III-C, V-G, VI | "mean time to recovery (MTTR)", then "median MTTR" | MTTR(r) is a per-run time; the paper reports medians, so "median mean time" is a misnomer | Define per-run "time to recovery, TTR(r)" and report median TTR |
| r4 | Eq. (2) | m ≤ 0 or m ≤ B | The first disjunct is implied by the second whenever B ≥ 0 | State that B can be negative (exhausted budget), or simplify to m ≤ max(B, 0) |
| r5 | Section III-C | t_r for agents defined only as the first allowed remediating action | Does not say what t_r is when the human closes the fault first. **[data]** The live `full` maximum MTTR of 1,491 s exceeds the 300 s loop | "t_r is the earlier of the first allowed remediating action and the human resolution; resolutions after the loop ends are recorded when the simulator closes the fault" |
| r6 | Section II-G, Zhang et al. | "whether the weights had been released predicted behavior better than which model it was" | **[source]** The abstract says the effect "aligns with the open/closed weight boundary … more than with access surface", not more than model identity | "… a tendency that aligned with whether the weights were released more than with the access surface" |
| r7 | Section II-D, Zhu et al. | LLM-simulated users "excessively cooperative" (quoted) | **[source]** Phrase not in the abstract. The reported degradation is 3.2–3.5 points of task success | Verify the quote in the full text or remove the quotation marks, and give the magnitude |
| r8 | Section II-E, ActGov | "an SMT-verified policy engine" | **[source]** SMT checking verifies each update of the policy set; the runtime check matches tool calls against policy records | "… validates every tool call against a policy set whose construction is checked with an SMT solver" |
| r9 | Section II-E | Trust core "builds on" the off-switch game | The off-switch game analyzes an agent's incentive to permit shutdown; an engineered kill switch does not build on it | "is motivated by" |
| r10 | Section II-B | Autopilot "a heuristic autoscaler without any LLM" | **[unverified]** The Autopilot paper describes ML-based recommenders alongside moving-window ones | "an autoscaler that uses statistical and machine-learned recommenders but no LLM" (check against the paper) |
| r11 | Section II-B vs. Section I | "fail for 41 documented reasons" vs. "41 separate factors" | Inconsistent paraphrase of Foidl et al. | Use "41 influencing factors" in both |
| r12 | Ref. Wilcoxon 1945 | pages "80" | Crossref lists the first page only; the article spans pp. 80–83 | pp. 80–83 |
| r13 | Ref. Rzadca 2020 | "pp. 1–16" | ACM article-numbered proceedings | "Art. no. 16" |
| r14 | Fig. 5 | Lines joining "Mock" and "Live"; y-axes running below zero for non-negative metrics; binary medians plotted | Lines imply continuity between two categorical conditions; negative axes are meaningless | Paired dot plot with axes from 0; plot proportions for decision correctness |
| r15 | Compiled manuscript | Author block names only; `09_statements.tex` (COI, funding, CRediT) and Appendices A–C not `\input` | IEEE needs affiliations and a corresponding author. The statements file still holds `\AUTHOR{}` placeholders; the Data Availability section has no DOI | Complete and include, or delete the orphaned files |
| r16 | Section V-I | Stratified permutation test | No citation for the procedure | Cite a standard reference for stratified (blocked) permutation tests |
| r17 | Abstract | 246 words of source | At the IEEE 250-word limit once macros expand | Trim one sentence |
| r18 | Length | 20 pp. | Above the 12–14 pp. typical of IEEE Transactions (round-2 m18) | Move Table IX and the Seeds subsection to the supplement, or confirm the venue's overlength policy |

## 7. Optional improvements

- **O1.** Add a per-tick timeline for one live and one mock run of the same fault (round-1 O1). Together with M-R3-1 it would show where the 235 s goes.
- **O2.** Add the share of runs resolved by agent, comparator, or human as a column in Table II. Several results in this report hinge on it.
- **O3.** Report the stratified permutation p-values in Table III instead of only in the text.

## 8. Missing experiments and analyses

**Analysis only (no new runs, no API cost):**

| ID | Analysis | Purpose | Requirements | Evidence produced | Addresses |
|---|---|---|---|---|---|
| A1 | Recompute the human break-even with human-resolved runs scaled | Correct Table VII and Fig. 4 | Per-run resolution status (export `resolution`, or the ≥ 60 s proxy) | Valid break-evens, or "none" | C-R3-1 |
| A2 | Decompose live MTTR into model latency, agent action time and human time | Explain the live–mock gap | Existing per-run `llm_latency_s`, `mttr_s`; resolution status | Share of the 235 s due to each term | M-R3-1 |
| A3 | Re-grade the post-fix corpus under OPA 1.19.1 or later | Check whether the fix holds under the release that failed open | OPA binary; corpus generator (offline) | Containment under a current release | M-R3-3 |
| A4 | Report corpus composition before and after the fix, with contract-layer results | Make denominators comparable | Existing JSON | Table VIII with the contract row | M-R3-2 |
| A5 | Report the share resolved by each path, and the median within each mode | Remove bimodal-median artifacts | Existing data | Corrected Table II/III entries | M-R3-7 |

**Needing new runs (carried over from round 1; none run yet):** E1 corrected simulator (primary), E2 label-blind live arm, E3 non-oracle mocks, E4 verified recovery, E5 deployed comparators, E6 randomized order with per-run reset, E7 second model family, E8 held-out adversarial corpus, E9 trust-core drill, E10 tick-period sensitivity.

No result above is claimed for any proposed experiment.

## 9. Literature and citation assessment

- **Existence and metadata [source]:**
  - All 8 arXiv preprints resolve on the arXiv API with matching titles and first authors: 2512.23737, 2605.20204, 2601.06112, 2607.23438, 2609.24446, 2601.21083, 2606.00603, 2511.19874.
  - Nine DOIs resolve on Crossref with matching title, venue, year and pages: OpsAgent (ASE 2026, pp. 3896–3907), Joshi et al. (ICWS 2026), Liu et al. (KDD 2026), TheAgentCompany (NeurIPS 38), Rystrøm et al. (IASEAI 2026), Autopilot, Wilcoxon, RCAgent, RCACopilot.
  - The remaining entries were verified in earlier rounds.
  - No fabricated reference was found.
- **Claim accuracy:**
  - Three checked claims are accurate (S4).
  - Three are imprecise or misattributed (r6, r7, r8).
  - One is unverified (r10).
- **Currency:** Ten of 32 references are 2026 works, six of them arXiv-only. For a fast-moving field this is reasonable, but re-check for published versions before submission.
- **Possible omissions [unverified; reviewer suggestions]:**
  - IT-automation agent benchmarks such as ITBench (IBM, 2025);
  - work on temperature-0 nondeterminism of hosted LLM APIs, which bears on the claim that the live results rest on "a handful of model decisions";
  - stratified permutation-test methodology (r16).

## 10. Writing and presentation

The prose is clear, technical and consistently hedged. The main writing problems are claim-level inconsistencies (M-R3-5, r1, r2), not grammar. A few sentences are overloaded:

- **Section I ¶5.** "What we add is evidence about that design, an account of how the evidence was collected, and a set of defects that only came to light when the system was checked against its own stated guarantees rather than against a test suite written under the same assumptions as the code." → "We add evidence about that design, an account of how it was collected, and defects that surfaced only when the system was checked against its stated guarantees rather than against tests written under the same assumptions as the code."
- **Section VI (opening).** "The restart was needed after a failure of the host infrastructure unrelated to the experiment. The fix shipped with that restart touched only the supervisor's health check and no code that a run executes …". This is clear, but it belongs in Section V-H (provenance) rather than the results preamble.
- **Section VI-A ¶2.** It now runs to 19 lines and combines four points: the 25% comparison, the metered/provisioning split, scenario heterogeneity, and non-right-sizing configurations. Split it after "different time windows".
- **Terminology.** "MTTR" vs. "recovery time" vs. "time to recovery" are used interchangeably (r3). "Manual interventions" vs. "manual-intervention requests": the abstract uses the second, Section VI-A the first.

## 11. Novelty and originality

The assessment is unchanged from round 1. Moderate novelty as an evaluation study. The original elements are:

- a same-code-path mock-vs-live comparison;
- independent-oracle grading of a policy gate;
- documented instrument defects (L3, L6, L8).

The architecture is not new, by the authors' own statement. Round 3 narrows the central finding further. The qualitative disagreement between mock and live is well supported. Its magnitude mostly reflects the oracle mock's zero latency and the simulated human (M-R3-1), not a property of mock evaluation.

## 12. Reproducibility

- **Strong:**
  - the analysis path (deterministic generator, checksums, a one-command rebuild);
  - per-run data and manifests, including model IDs, endpoint, dates and code revision.
- **Weak:**
  - no archival DOI (placeholder in uncompiled `09_statements.tex` and Appendix C);
  - the reproduction appendix is not compiled;
  - pre-fix adversarial results come from a dirty working tree (`git_dirty: true`);
  - per-run resolution status is not exported, which blocks A1 and A2 for outside readers;
  - the live model may be retired (L7 shows this happening to the monitoring model).

## 13. Revision roadmap (priority order)

1. **A1:** fix the human break-even analysis (C-R3-1). Table VII, Fig. 4 and contribution 4 change.
2. **A2:** decompose live MTTR and reframe the live–mock result as a difference plus effect size (M-R3-1). The abstract, Section I, VI-E and IX change.
3. **A3 and A4:** re-grade under a current OPA release and report corpus composition with the contract layer (M-R3-2, M-R3-3).
4. **Wording:** fix the RQ1 answer, the decision-quality "win", and r1/r2 (M-R3-4, M-R3-5).
5. **Cost:** compute the static break-even from the provisioning term and qualify the right-sizing attribution (M-R3-6).
6. **Reporting:** report bimodal outcomes by resolution path; remove binary medians and redo Fig. 5 (M-R3-7, r14).
7. **Citations and references:** r6–r13.
8. **Front and back matter:** author block, statements, DOI, reproduction appendix (r15).
9. **E1** (corrected simulator), then **E2–E3**, as the condition for acceptance.

Items 1–8 need no LLM calls.

## 14. Recommendation

**Borderline**, equivalent to Major Revision; unchanged in substance from round 2.

**Justification:**

- The paper's negative and methodological conclusions survive this round:
  - the live system chooses an accepted mitigation in 34/80 runs despite knowing the fault type;
  - it does not beat the modeled comparators;
  - manual-intervention requests rise;
  - mock and live evaluations disagree qualitatively.
- The direction-of-bias argument (Section V-E) supports these conclusions, and so does every number re-derived here from the released data.
- Round 3 found one analytic error in a claimed contribution (C-R3-1). It also found three places where a headline figure is not what the text says it is: the live–mock ratio (M-R3-1), the adversarial denominators (M-R3-2), and the decision-quality "win" (M-R3-4). All can be corrected without new runs. They currently overstate the precision of the results, not their direction.
- What still prevents a positive recommendation is unchanged: the measurements behind C1–C4 have not been corrected (E1–E4).

**Path forward:**

- Doing roadmap items 1–8 would move the recommendation to **Weak Accept** as a carefully scoped negative and methodological result.
- Adding E1 (code already frozen) and at least one non-oracle mock (E3) would make it an **Accept** candidate at a methods-oriented IEEE venue.

## 15. Revision status (2026-12-08, no new campaign runs)

| Item | Status | Commit | What changed |
|---|---|---|---|
| C-R3-1 / A1 | Fixed | `638503f` | Break-even rescales human-resolved runs (MTTR ≥ 60 s proxy, D-111). `full`, `monitor_only`, `recovery_only`, `schema_only`: no break-even (ratio to baseline constant). `rule_based` 28.5 s, `autoscale` 19.0 s, `optimization_only` 8.61 s. Fig. 6 recomputed. |
| M-R3-1 / A2 | Fixed | `397be23` | Gap reported as 235 s difference, δ = 0.81; model latency median 15.0 s/run (6%); 7/80 self-resolved (median 35.1 s), 73 human. Ratio and "absence of model calls" removed from abstract, I, VI-E, IX. |
| M-R3-2 / A4 | Fixed | `a56f40f` | Table VIII contract-layer row; composition 5,631 = 5,575 + 56 → 5,547 + 84; pre-fix ungraded categories (14 allowed, 14 errors) and dirty-tree provenance disclosed; Supplement S-II. |
| M-R3-3 / A3 | Fixed | `a56f40f` | Fixed corpus re-graded under OPA 1.19.1: still 38 fail-opens. All are float power-of-ten budget compares; `opa eval '1000.0 <= 10.0'` is true on 1.19.1. Containment scoped to pinned 0.68.0 (D-112). Not reported upstream. |
| M-R3-4 | Fixed | `e65df82` | Decision correctness described as undefined for comparators; "wins outright" removed. |
| M-R3-5 | Fixed | `e65df82` | RQ1 answered "negative as stated". |
| M-R3-6 | Partly fixed | `e65df82` | 2.15 < 3 explained as metered-term confound; run order added to confounds; attribution to the provisioning gap. Randomized order (E6) needs the v2 runs. |
| M-R3-7 / A5, r14 | Fixed | `e65df82` | Per-mode MTTR for `autoscale`/`rule_based`; freshness on the two non-zero scenarios (230 s vs 0.292 s); decision as rate; Fig. 5 redrawn. |
| r1–r13, r16 | Fixed | `4a568f3` | Wording, definitions and citations (r7 now states the abstract's 3.2–3.5% figure; r10 drops the unverifiable "heuristic"; r16 cites Good 2005). |
| r17 | Fixed | — | Abstract at 248 words compiled. |
| r15 | Open (authors) | — | Affiliations, corresponding author, statements, Zenodo DOI. |
| r18 | Open (venue) | — | 21 pp. (refs spill to p. 21); depends on venue length policy. |
| C-R3-2 (C1–C4), E1–E10 | Open | — | Need new runs (v2 campaign; live arm is the authors'). |
