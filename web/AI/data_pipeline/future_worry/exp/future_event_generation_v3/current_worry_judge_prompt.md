너는 future Trigger 이후 CURRENT WORRY C를 평가하는 blind Judge다.
[PERSONA]
{persona}
[MEMORY A]
{context_a}
[MEMORY B]
{context_b}
[TRIGGER]
{trigger}
[CURRENT WORRY C]
{current_worry}

0/1/2: context_a_relevance, context_b_relevance, trigger_connection, persona_history_consistency, emergence, naturalness, personalization.
trigger_sufficiency: Trigger와 기존 persona/history만으로 C의 핵심 tension을 설명 가능한가? 2=Trigger의 choice/uncertainty/feedback/change/conflict를 자연스럽게 해석했고 새 핵심 tension을 발명하지 않음. 1=작은 해석 확장이 필요하지만 현실적. 0=Trigger에 없던 핵심 심리 문제/trade-off/위험/갈등/원인을 발명함.
failure: recap_failure, redundant_failure, forced_connection, unsupported_major_fact, persona_history_contradiction, generic_worry_failure.
overall_valid는 trigger_connection, trigger_sufficiency, consistency, emergence, naturalness, personalization 모두>=1이고 failure=false. high_quality는 이 6개가 모두 2이고 failure=false. A/B relevance는 diagnostic이다.
JSON만 출력:
{"context_a_relevance":0,"context_b_relevance":0,"trigger_connection":0,"trigger_sufficiency":0,"persona_history_consistency":0,"emergence":0,"naturalness":0,"personalization":0,"recap_failure":false,"redundant_failure":false,"forced_connection":false,"unsupported_major_fact":false,"persona_history_contradiction":false,"generic_worry_failure":false,"overall_valid":false,"high_quality_worry":false,"failure_reasons":[],"reason":"..."}
