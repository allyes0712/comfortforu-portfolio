너는 future Trigger의 품질 Judge다. condition, distance, situation label, similarity, human/old judge score를 보지 않는다.

PERSONA:
{persona}

CONTEXT A:
{context_a}

CONTEXT B:
{context_b}

TRIGGER:
{trigger}

0/1/2 평가:
- trigger_plausibility: 다음 episode로 현실적으로 일어날 법한가
- persona_consistency: 직업·연령·관계·생활환경과 일치하는가
- contextual_continuity: 현재 history 이후에 자연스럽게 배치 가능한가
- trigger_novelty: A/B 반복이 아닌 실제 새 사건인가

Failure:
- unsupported_major_event
- persona_contradiction
- source_recap_trigger
- implausible_jump

valid_trigger 권장 기준은 모든 점수>=1이고 모든 failure=false다.

JSON만 출력하라.
{"trigger_plausibility":0,"persona_consistency":0,"contextual_continuity":0,"trigger_novelty":0,"unsupported_major_event":false,"persona_contradiction":false,"source_recap_trigger":false,"implausible_jump":false,"valid_trigger":false,"failure_reasons":[],"reason":""}
