import importlib.util,json
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"future_worry/exp/trigger_centric_generation/run_trigger_generation_pilot.py";S=importlib.util.spec_from_file_location("tg",P);M=importlib.util.module_from_spec(S);S.loader.exec_module(M)
def test_trigger_gate():
 v={"trigger_plausibility":1,"persona_consistency":1,"contextual_continuity":1,"trigger_novelty":1,"unsupported_major_event":False,"persona_contradiction":False,"source_recap_trigger":False,"implausible_jump":False,"valid_trigger":False};assert M.parse_tjudge(json.dumps(v))["valid_trigger"]
def test_worry_gate_allows_one_context_background():
 v={"context_a_relevance":2,"context_b_relevance":0,"trigger_connection":2,"context_consistency":2,"emergence":2,"naturalness":2,"recap_failure":False,"redundant_failure":False,"forced_connection":False,"unsupported_major_fact":False,"contradiction":False,"overall_valid":False};assert M.parse_cjudge(json.dumps(v))["overall_valid"]
def test_distances():assert len(M.DISTANCES)==3 and len(set(M.DISTANCES))==3
