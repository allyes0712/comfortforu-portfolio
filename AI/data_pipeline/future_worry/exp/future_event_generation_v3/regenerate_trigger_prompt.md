이전 후보보다 더 명확한 선택, 불확실성, 관계 변화, 책임 또는 기회가 사건 자체에 포함된 새 Trigger를 생성하라. 이전 Judge의 점수나 reason은 제공되지 않는다.

[EVENT TYPE] {event_type}
[TYPE RULE] {event_type_rules}
[PERSONA]
{persona}
[MEMORY A]
{context_a}
[MEMORY B]
{context_b}
[PREVIOUS WEAK TRIGGER — 반복하지 말 것]
{previous_trigger}

CURRENT WORRY를 쓰지 말고 worry-worthy한 사건만 쓴다. 중요한 새 persona fact를 만들지 않는다.
JSON만 출력:
{"event_type":"{event_type}","event_domain":"...","persona_field":"가족|친구|취미|직업|생활패턴|지역|목표|가치|기타","trigger":"...","event_trace":{"persona_basis":"...","memory_basis":"...","new_element":"...","open_tension":"...","why_plausible":"..."}}
