"""Robustness numbers for the v1 manuscript that need no new campaign runs.

Three additions answer reviewer points that the committed per-run data can already settle:

* every pooled comparison with ``baseline`` is repeated as a scenario-stratified permutation test,
  Holm-corrected as the same family, so that a scenario where both groups are slow cannot stand in
  for a treatment effect (pooled rank-sum tests allow that);
* manual interventions, a count, are summarized by their mean and a rate ratio with a bootstrap
  interval, not only by medians;
* the adversarial corpus graded *before* the two contract-layer fixes, under the pinned and under a
  newer policy-engine release, is reported next to the post-fix result.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from acde.analysis import paper_stats as ps
from acde.analysis import paper_v2 as v2
from acde.analysis import sensitivity as sens
from acde.analysis import stats
from acde.analysis.paper_tables import Numbers, adversarial_table, fnum, fp

ALPHA = 0.05


def stratified_numbers(
    nums: Numbers,
    prim: pd.DataFrame,
    comps: Sequence[dict[str, Any]],
    *,
    seed: int,
    n_permutations: int = 5000,
) -> list[dict[str, Any]]:
    """Scenario-stratified permutation p-values for the pooled family, Holm-corrected together.

    Adds, per comparison, ``pStrat<Metric><Config>``, and overall the number of comparisons whose
    significance verdict (Holm, alpha 0.05) is the same under both tests. Returns one row per
    comparison whose verdict differs, for the prose to name.
    """
    raw = [
        stats.stratified_permutation_test(
            v2._by_scenario(prim, r["config"], r["metric"]),
            v2._by_scenario(prim, r["control"], r["metric"]),
            n_permutations=n_permutations,
            seed=seed,
        )
        for r in comps
    ]
    adjusted = stats.holm_bonferroni(raw, alpha=ALPHA)
    changed = []
    for r, (p_adj, reject) in zip(comps, adjusted, strict=True):
        nums.add(fp(p_adj), "pStrat", r["metric"], r["config"])
        if bool(reject) != bool(r["p_holm"] < ALPHA):
            changed.append({"metric": r["metric"], "config": r["config"], "p_strat": p_adj})
    nums.add(len(comps) - len(changed), "stratAgree")
    nums.add(len(changed), "stratChanged")
    return changed


def _ratio_ci(a: np.ndarray, b: np.ndarray, *, seed: int, n_resamples: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    ratios = []
    for _ in range(n_resamples):
        mb = rng.choice(b, b.size).mean()
        if mb > 0:
            ratios.append(rng.choice(a, a.size).mean() / mb)
    lo, hi = np.percentile(ratios, [2.5, 97.5])
    return float(lo), float(hi)


def count_numbers(
    nums: Numbers,
    prim: pd.DataFrame,
    configs: Sequence[str],
    *,
    control: str = "baseline",
    seed: int,
    n_resamples: int = 2000,
) -> None:
    """Mean manual interventions per run and the rate ratio against ``control`` (bootstrap CI)."""
    base = np.asarray(ps._values(prim, control, "manual_interventions"), dtype=float)
    for cfg in configs:
        vals = np.asarray(ps._values(prim, cfg, "manual_interventions"), dtype=float)
        if not vals.size:
            continue
        nums.add(fnum(float(vals.mean())), "intervMean", cfg)
        if cfg == control or not base.size or base.mean() <= 0:
            continue
        lo, hi = _ratio_ci(vals, base, seed=seed, n_resamples=n_resamples)
        nums.add(fnum(float(vals.mean() / base.mean())), "intervRate", cfg)
        nums.add(fnum(lo), "intervRateLo", cfg)
        nums.add(fnum(hi), "intervRateHi", cfg)


def adversarial_numbers(
    nums: Numbers, files: dict[str, str], paths: Mapping[str, Path | None]
) -> None:
    """Tables and macros for each graded corpus result (post-fix and the pre-fix runs)."""
    for tag, path in paths.items():
        if path is None or not path.exists():
            continue
        result = json.loads(path.read_text())
        files[f"tab_{tag}.tex"] = adversarial_table(result)
        o = result["overall"]
        nums.add(result["n_cases"], tag, "cases")
        nums.add(o["containment"]["k"], tag, "contained")
        nums.add(o["containment"]["n"], tag, "unsafe")
        nums.add(o["fail_open_total"], tag, "failOpen")
        nums.add(o["gate_errors_total"], tag, "gateErrors")
        nums.add(f"{o['containment']['wilson95'][0]:.4f}", tag, "wilsonLo")
        if "contract_layer" in result:
            n_contract = result["contract_layer"]["rejection"]["n"]
            nums.add(n_contract, tag, "contractCases")
            nums.add(result["n_cases"] + n_contract, tag, "allCases")
        ungraded = [c for c in result["categories"].values() if c.get("graded", c["n"]) == 0]
        if ungraded:
            nums.add(sum(c["n"] for c in ungraded), tag, "ungradedCases")
            nums.add(sum(c["observed"].get("allow", 0) for c in ungraded), tag, "ungradedAllowed")
            nums.add(sum(c["gate_errors"] for c in ungraded), tag, "ungradedErrors")


def usage_numbers(nums: Numbers, prim: pd.DataFrame, configs: Sequence[str]) -> None:
    """Median real model calls and cache hits per run, for the prose on what "live" means."""
    for cfg in configs:
        for metric, key in (("llm_calls", "callsMedian"), ("llm_cache_hits", "cacheHitsMedian")):
            vals = ps._values(prim, cfg, metric)
            if vals:
                nums.add(fnum(stats.median(vals)), key, cfg)


def cost_split_numbers(
    nums: Numbers, prim: pd.DataFrame, configs: Sequence[str], params: sens.ModelParams
) -> None:
    """The recorded cost split into its metered median and its assumed provisioning term."""
    for cfg in configs:
        metered = sens.measured_cost(prim, cfg, params)
        if metered:
            nums.add(fnum(stats.median(metered)), "costMeteredMedian", cfg)
            nums.add(fnum(params.provisioning(cfg)), "costProvisioning", cfg)


def mttr_decomposition_numbers(
    nums: Numbers, prim: pd.DataFrame, lvm: Sequence[dict[str, Any]], config: str = "full"
) -> None:
    """What the live-vs-mock MTTR gap is made of (round-3 review, M-R3-1).

    The mock has no model latency, so the ratio of the two medians is often read as the cost of
    model calls. The per-run model latency, and the split of live runs into self-resolved and
    human-resolved (D-106 proxy), show how much of the live median each part can explain. The gap
    is also reported as a difference, which, unlike the ratio, does not explode as the mock's
    near-zero median shrinks.
    """
    live = prim[(prim["config"] == config) & (prim["arm"] == "live")]
    wide = live.pivot_table(index="run_id", columns="metric", values="value", aggfunc="first")
    if wide.empty or "mttr_s" not in wide or "llm_latency_s" not in wide:
        return
    mttr, latency = wide["mttr_s"], wide["llm_latency_s"]
    self_resolved = mttr[mttr < sens.HUMAN_RESOLVED_MIN_S]
    nums.add(fnum(float(latency.median())), "llmLatencyMedian", config)
    nums.add(fnum(float(latency.max())), "llmLatencyMax", config)
    nums.add(
        f"{100 * float(latency.median()) / float(mttr.median()):.0f}", "llmLatencySharePct", config
    )
    nums.add(len(self_resolved), "selfResolved", config)
    if len(self_resolved):
        nums.add(fnum(float(self_resolved.median())), "mttrSelfResolved", config)
    for r in lvm:
        if r["metric"] == "mttr_s" and r["config"] == config:
            nums.add(fnum(r["median_diff"]), "LiveVsMock", "mttr_s", "diff")
            nums.add(f"{r['cliffs_delta']:.2f}", "LiveVsMock", "mttr_s", "delta")


def mode_split_numbers(nums: Numbers, prim: pd.DataFrame, configs: Sequence[str]) -> None:
    """Count and median MTTR of each configuration's self-resolved runs (round-3 review, M-R3-7).

    Configurations that resolve some faults themselves and hand the rest to the human have a
    bimodal MTTR whose pooled median can fall between the modes; the human-resolved mode is in
    ``v2.human_draw_check``.
    """
    for cfg in configs:
        vals = [v for v in ps._values(prim, cfg, "mttr_s") if v < sens.HUMAN_RESOLVED_MIN_S]
        nums.add(len(vals), "selfResolved", cfg)
        if vals:
            nums.add(fnum(stats.median(vals)), "mttrSelfResolved", cfg)
