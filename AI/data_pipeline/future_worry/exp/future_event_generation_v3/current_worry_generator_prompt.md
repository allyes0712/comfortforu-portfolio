Persona와 memory를 가진 사용자가 Trigger 이후 말하는 CURRENT WORRY를 생성한다.
[PERSONA]
{persona}
[MEMORY A]
{context_a}
[MEMORY B]
{context_b}
[TRIGGER]
{trigger}

Trigger에 이미 존재하는 tension을 persona/history로 개인화하고 해석하라. Trigger에 없던 핵심 심리 문제, trade-off, 위험, 관계 갈등, 인과를 새로 발명해 고민답게 만들지 마라. 관련 memory만 사용하고 A/B를 강제로 모두 쓰지 않는다. Trigger 중심의 자연스러운 새 채팅 발화로 작성한다.
JSON만 출력:
{"current_worry":"...","memory_trace":{"context_a_relevance":"...","context_b_relevance":"...","persona_relevance":"...","trigger_tension_used":"..."}}
