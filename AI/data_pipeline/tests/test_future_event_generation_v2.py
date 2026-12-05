import importlib.util, json
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "future_worry/exp/future_event_generation_v2/run_future_event_generation_v2.py"
S = importlib.util.spec_from_file_location("fev2", P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)


def trigger(**overrides):
    x = {k: 2 for k in M.T_DIMS}
    x.update({k: False for k in M.T_FLAGS})
    x.update(valid_trigger=False, high_quality_trigger=False, failure_reasons=[], reason="ok")
    x.update(overrides)
    return x


def worry(**overrides):
    x = {k: 2 for k in M.C_DIMS}
    x.update({k: False for k in M.C_FLAGS})
    x.update(overall_valid=False, high_quality_worry=False, failure_reasons=[], reason="ok")
    x.update(overrides)
    return x


def test_new_taxonomy_is_exact():
    assert M.EVENT_TYPES == ("MEMORY_CONTINUATION", "PERSONA_EVENT", "NOVEL_LIFE_EVENT")


def test_trigger_gate_includes_worry_potential_and_fidelity():
    assert M.parse_trigger_judge(json.dumps(trigger()))["valid_trigger"]
    assert not M.parse_trigger_judge(json.dumps(trigger(worry_potential=0)))["valid_trigger"]
    assert not M.parse_trigger_judge(json.dumps(trigger(event_type_fidelity=0)))["valid_trigger"]


def test_trigger_high_quality_is_computed_not_trusted():
    assert M.parse_trigger_judge(json.dumps(trigger()))["high_quality_trigger"]
    assert not M.parse_trigger_judge(json.dumps(trigger(history_consistency=0)))["high_quality_trigger"]


def test_context_relevance_is_not_worry_gate():
    assert M.parse_worry_judge(json.dumps(worry(context_a_relevance=0, context_b_relevance=0)))["overall_valid"]


def test_personalization_is_worry_gate():
    assert not M.parse_worry_judge(json.dumps(worry(personalization=0)))["overall_valid"]


def test_generic_worry_is_failure():
    assert not M.parse_worry_judge(json.dumps(worry(generic_worry_failure=True)))["overall_valid"]
