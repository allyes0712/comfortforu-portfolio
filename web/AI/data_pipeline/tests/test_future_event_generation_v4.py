import importlib.util
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "future_worry/future_event_generation_v4/run_future_event_generation_v4.py"
S = importlib.util.spec_from_file_location("v4", P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)


def trigger_payload(event_type="MEMORY_CONTINUATION", best="MEMORY_CONTINUATION", wp=2, novelty=1, mpq=1):
    x = {k: 2 for k in M.T_DIMS[:-1]}
    x.update({k: False for k in M.T_FLAGS})
    x.update(
        event_novelty=novelty,
        worry_potential=wp,
        best_matching_event_type=best,
        memory_progression_quality=mpq if event_type == "MEMORY_CONTINUATION" else None,
        valid_trigger=False,
        high_quality_trigger=False,
        failure_reasons=[],
        reason="",
    )
    return x


def worry_payload():
    x = {k: 2 for k in M.C_DIMS}
    x.update({k: False for k in M.C_FLAGS})
    x.update(overall_valid=False, high_quality_worry=False, failure_reasons=[], reason="")
    return x


def test_counts_and_taxonomy():
    assert M.COUNTS == {"MEMORY_CONTINUATION": 2, "PERSONA_EVENT": 3}
    assert "NOVEL_LIFE_EVENT" not in M.TYPES


def test_fidelity_postcheck_caps_score():
    parsed = M.parse_trigger_judge(json.dumps(trigger_payload(best="PERSONA_EVENT")), "MEMORY_CONTINUATION")
    assert parsed["event_type_fidelity"] == 1
    assert parsed["fidelity_postcheck_adjusted"] is True
    assert parsed["best_matching_event_type"] == "PERSONA_EVENT"


def test_memory_high_quality_allows_novelty_one():
    parsed = M.parse_trigger_judge(json.dumps(trigger_payload(novelty=1, mpq=1)), "MEMORY_CONTINUATION")
    assert parsed["valid_trigger"] is True
    assert parsed["high_quality_trigger"] is True


def test_wp1_valid_but_not_production_accept():
    parsed = M.parse_trigger_judge(json.dumps(trigger_payload(wp=1)), "MEMORY_CONTINUATION")
    assert parsed["valid_trigger"] is True
    resolved = M.resolve([{"event_id": "p:MEMORY_CONTINUATION:c1", "event_type": "MEMORY_CONTINUATION", "trigger": "t", "trigger_quality": parsed}], [])
    assert resolved[0]["final_trigger_status"] == "WEAK_TRIGGER"


def test_context_relevance_is_diagnostic_only():
    x = worry_payload()
    x["context_a_relevance"] = 0
    x["context_b_relevance"] = 0
    parsed = M.parse_worry_judge(json.dumps(x))
    assert parsed["overall_valid"] is True
