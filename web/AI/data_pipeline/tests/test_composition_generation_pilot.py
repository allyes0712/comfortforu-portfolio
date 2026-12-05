import importlib.util
import json
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "future_worry/context_composition_generation/run_composition_generation_pilot.py"
SPEC = importlib.util.spec_from_file_location("composition_generation_pilot", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_generation_and_quality_parsers():
    generated = MODULE.parse_generation(json.dumps({"trigger": "접수 마감", "current_worry": "접수할지 고민돼요.", "generation_trace": {"context_a_contribution": "시간", "context_b_contribution": "체력", "interaction": "동시 제약", "expected_joint_dependency": True}}, ensure_ascii=False))
    assert generated["generation_trace"]["expected_joint_dependency"] is True
    quality = MODULE.parse_quality(json.dumps({"context_a_utilization": 2, "context_b_utilization": 2, "joint_dependency": 2, "emergence": 2, "recap_failure": False, "unsupported_major_fact": False, "unsupported_causality": False, "trigger_plausibility": 2, "naturalness": 2, "ablation": {"a_only_sufficient": False, "b_only_sufficient": False, "both_needed": True}, "overall_usable": True, "strong_multi_context": True, "failure_reasons": [], "reason": "ok"}))
    assert quality["computed_usable"] is True
    assert quality["computed_strong_multi_context"] is True


def test_pair_realizability_uses_computed_gate():
    pair = {"pair_id": "p", "old_composition_score": 0}
    candidate = {"pair_id": "p", "candidate_id": "p-c1", "quality": {"computed_usable": True, "computed_strong_multi_context": False, "joint_dependency": 1, "emergence": 2, "naturalness": 2}}
    result = MODULE.pair_results([pair], [candidate], 3)[0]
    assert result["realizable"] is True
    assert result["robustness"] == 1.0


def test_selection_is_deterministic_and_prefers_information_strata():
    rows = []
    for index, (human, old) in enumerate([(2, 0), (2, 1), (1, 2), (0, 0)] * 5):
        rows.append({"pair_id": f"p{index}", "persona_id": "x", "node_a": "a", "node_b": "b", "composition_judge.worry_a": "A", "composition_judge.worry_b": "B", "similarity": str(index / 20), "similarity_bin": ["LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH"][index % 5], "human_composition_score": str(human), "judge_composition_score": str(old), "judge_temporal_score": "1"})
    first = MODULE.select_pairs(rows, 15, 3407)
    second = MODULE.select_pairs(rows, 15, 3407)
    assert [row["pair_id"] for row in first] == [row["pair_id"] for row in second]
    assert len(first) == 15
    assert {row["selection_stratum"] for row in first} >= {"H2_OLD0", "H2_OLD1", "H01_OLD2"}
