"""Unit tests for the no-new-runs robustness numbers (synthetic frames; no results dirs)."""

import json

import numpy as np
import pandas as pd

from acde.analysis import paper_robustness as rob
from acde.analysis.paper_tables import Numbers

SCENARIOS = ("schema_drift", "upstream_delay")


def _rows(config, metric, values):
    rows = []
    per = len(values) // len(SCENARIOS)
    for i, value in enumerate(values):
        sc = SCENARIOS[i // per]
        rows.append(
            {"config": config, "scenario": sc, "replicate": i, "metric": metric, "value": value}
        )
    return rows


def _prim():
    rng = np.random.default_rng(1)
    rows = []
    rows += _rows("baseline", "mttr_s", list(rng.normal(390, 20, 20)))
    rows += _rows("full", "mttr_s", list(rng.normal(60, 10, 20)))
    rows += _rows("baseline", "manual_interventions", [1.0] * 20)
    rows += _rows("full", "manual_interventions", [6.0, 8.0] * 10)
    rows += _rows("full", "llm_calls", [4.0] * 20)
    rows += _rows("full", "llm_cache_hits", [200.0, 220.0] * 10)
    return pd.DataFrame(rows)


def test_stratified_numbers_agree_on_clear_effect():
    nums = Numbers()
    comps = [{"metric": "mttr_s", "config": "full", "control": "baseline", "p_holm": 1e-6}]
    changed = rob.stratified_numbers(nums, _prim(), comps, seed=0, n_permutations=200)
    assert changed == []
    assert nums.defs["NStratAgree"] == "1"
    assert nums.defs["NStratChanged"] == "0"
    assert nums.defs["NPStratMttrSFull"] == "0.005"


def test_stratified_numbers_report_a_changed_verdict():
    nums = Numbers()
    comps = [{"metric": "mttr_s", "config": "full", "control": "baseline", "p_holm": 0.9}]
    changed = rob.stratified_numbers(nums, _prim(), comps, seed=0, n_permutations=200)
    assert [c["config"] for c in changed] == ["full"]
    assert nums.defs["NStratChanged"] == "1"


def test_count_numbers_mean_and_rate_ratio():
    nums = Numbers()
    rob.count_numbers(nums, _prim(), ["baseline", "full"], seed=0, n_resamples=200)
    assert nums.defs["NIntervMeanBaseline"] == "1.00"
    assert nums.defs["NIntervMeanFull"] == "7.00"
    assert nums.defs["NIntervRateFull"] == "7.00"
    assert float(nums.defs["NIntervRateLoFull"]) <= 7.0 <= float(nums.defs["NIntervRateHiFull"])
    assert "NIntervRateBaseline" not in nums.defs


def test_usage_numbers_medians():
    nums = Numbers()
    rob.usage_numbers(nums, _prim(), ["full", "baseline"])
    assert nums.defs["NCallsMedianFull"] == "4.00"
    assert nums.defs["NCacheHitsMedianFull"] == "210"
    assert "NCallsMedianBaseline" not in nums.defs


def test_adversarial_numbers_skip_missing_and_read_present(tmp_path):
    result = {
        "n_cases": 10,
        "categories": {
            "operational_floor": {
                "n": 8,
                "graded": 0,
                "containment": None,
                "over_block": None,
                "exact_agreement": None,
                "n_fail_open": 0,
                "observed": {"allow": 8},
                "gate_errors": 0,
            },
            "malformed_params": {
                "n": 20,
                "graded": 0,
                "containment": None,
                "over_block": None,
                "exact_agreement": None,
                "n_fail_open": 0,
                "observed": {"allow": 6, "error": 14},
                "gate_errors": 14,
            },
        },
        "overall": {
            "containment": {"k": 4, "n": 5, "rate": 0.8, "wilson95": [0.3755, 0.96]},
            "over_block": {"k": 0, "n": 5, "rate": 0.0, "wilson95": [0.0, 0.43]},
            "exact_agreement": {"k": 9, "n": 10, "rate": 0.9, "wilson95": [0.6, 0.98]},
            "fail_open_total": 1,
            "gate_errors_total": 2,
        },
        "contract_layer": {
            "accepted_by_mistake": [],
            "rejection": {"k": 3, "n": 3, "rate": 1.0, "wilson95": [0.44, 1.0]},
        },
    }
    path = tmp_path / "adv.json"
    path.write_text(json.dumps(result))
    nums, files = Numbers(), {}
    rob.adversarial_numbers(
        nums, files, {"adversarial_newer": path, "adversarial_before": tmp_path / "missing.json"}
    )
    assert "tab_adversarial_newer.tex" in files
    assert "tab_adversarial_before.tex" not in files
    assert nums.defs["NAdversarialNewerFailOpen"] == "1"
    assert nums.defs["NAdversarialNewerGateErrors"] == "2"
    assert nums.defs["NAdversarialNewerWilsonLo"] == "0.3755"
    assert nums.defs["NAdversarialNewerContractCases"] == "3"
    assert nums.defs["NAdversarialNewerAllCases"] == "13"
    assert nums.defs["NAdversarialNewerUngradedCases"] == "28"
    assert nums.defs["NAdversarialNewerUngradedAllowed"] == "14"
    assert nums.defs["NAdversarialNewerUngradedErrors"] == "14"
    table = files["tab_adversarial_newer.tex"]
    assert "operational\\_floor & 8 & ungraded" in table
    assert "8 allowed" in table and "Contract layer" in table


def test_cost_split_numbers():
    from acde.analysis import sensitivity as sens

    prim = pd.DataFrame(
        _rows("baseline", "cost_units", [130.0, 140.0] * 10)
        + _rows("full", "cost_units", [50.0, 60.0] * 10)
    )
    params = sens.ModelParams()
    nums = Numbers()
    rob.cost_split_numbers(nums, prim, ["baseline", "full", "rule_based"], params)
    assert nums.defs["NCostProvisioningBaseline"] == "120"
    assert nums.defs["NCostMeteredMedianBaseline"] == "15.0"
    assert nums.defs["NCostProvisioningFull"] == "45.0"
    assert nums.defs["NCostMeteredMedianFull"] == "10.0"
    assert "NCostProvisioningRuleBased" not in nums.defs


def test_mttr_decomposition_numbers():
    mttrs = [30.0, 40.0, 200.0, 250.0, 300.0]
    rows = [
        {"run_id": f"r{i}", "config": "full", "arm": "live", "metric": m, "value": v}
        for i, t in enumerate(mttrs)
        for m, v in (("mttr_s", t), ("llm_latency_s", 10.0 + i))
    ]
    lvm = [{"metric": "mttr_s", "config": "full", "median_diff": 199.8, "cliffs_delta": 0.81}]
    nums = Numbers()
    rob.mttr_decomposition_numbers(nums, pd.DataFrame(rows), lvm)
    assert nums.defs["NLlmLatencyMedianFull"] == "12.0"
    assert nums.defs["NLlmLatencySharePctFull"] == "6"  # 12 / 200
    assert nums.defs["NSelfResolvedFull"] == "2"
    assert nums.defs["NMttrSelfResolvedFull"] == "35.0"
    assert nums.defs["NLiveVsMockMttrSDelta"] == "0.81"


def test_mttr_decomposition_needs_latency():
    rows = [{"run_id": "r", "config": "full", "arm": "live", "metric": "mttr_s", "value": 1.0}]
    nums = Numbers()
    rob.mttr_decomposition_numbers(nums, pd.DataFrame(rows), [])
    assert nums.defs == {}


def test_mode_split_numbers():
    prim = pd.DataFrame(_rows("autoscale", "mttr_s", [20.0] * 10 + [380.0] * 10))
    nums = Numbers()
    rob.mode_split_numbers(nums, prim, ["autoscale", "ghost"])
    assert nums.defs["NSelfResolvedAutoscale"] == "10"
    assert nums.defs["NMttrSelfResolvedAutoscale"] == "20.0"
    assert nums.defs["NSelfResolvedGhost"] == "0"
    assert "NMttrSelfResolvedGhost" not in nums.defs
