너는 CURRENT WORRY를 보지 않고 Trigger 자체만 평가하는 blind Judge다.
[REQUESTED EVENT TYPE] {event_type}
MEMORY_CONTINUATION은 memory의 unresolved goal/entity/activity/problem의 직접 다음 episode다.
PERSONA_EVENT는 memory의 직접 continuation이 아니며 persona의 기존 life context에서 생긴 새 decision/uncertainty/feedback/interruption/opportunity/request/conflict/change다.
[PERSONA]
{persona}
[MEMORY A]
{context_a}
[MEMORY B]
{context_b}
[TRIGGER]
{trigger}

각 0/1/2: trigger_plausibility, persona_consistency, history_consistency, event_novelty, event_type_fidelity.
worry_potential은 "모델이 고민을 억지로 만들 수 있는가"가 아니라 Trigger 자체가 meaningful uncertainty/choice/tension/concern을 포함하는지 평가한다. 2=명확한 고민의 씨앗, 1=현실적이나 상당한 추가 해석 필요, 0=의미 있는 고민 잠재력 거의 없음.
failure: unsupported_major_event, persona_contradiction, history_contradiction, source_recap_trigger, implausible_jump.
valid_trigger는 모든 일반 점수>=1, worry_potential=2, 모든 failure=false. high_quality는 plausibility/persona/novelty/WP/fidelity=2, history>=1, failure=false.
JSON만 출력:
{"trigger_plausibility":0,"persona_consistency":0,"history_consistency":0,"event_novelty":0,"worry_potential":0,"event_type_fidelity":0,"unsupported_major_event":false,"persona_contradiction":false,"history_contradiction":false,"source_recap_trigger":false,"implausible_jump":false,"valid_trigger":false,"high_quality_trigger":false,"failure_reasons":[],"reason":"..."}
