너는 accumulated memory를 가진 사람의 worry-worthy future event를 생성한다.

[EVENT TYPE] {event_type}
[CANDIDATE] {candidate_index}
[TYPE RULE] {event_type_rules}
[DIVERSITY RULE] {diversity_rule}
[PERSONA]
{persona}
[MEMORY A]
{context_a}
[MEMORY B]
{context_b}

현실적이기만 한 행동이 아니라, 이후 실제 고민을 낳을 수 있는 open tension을 사건 자체에 포함하라. 선택, 불확실한 반응, 일정/자원 충돌, 기회, 피드백, 예상 밖 요청, 계획 변경, 책임 증가, 관계 변화 중 하나 이상을 포함한다. CURRENT WORRY 문장을 미리 쓰거나 심리 문제를 역설계하지 마라. local하고 low-stakes인 새 episode로 작성하고 중요한 새 persona fact를 만들지 마라.

PERSONA_EVENT는 단순 취미 반복이 아니며 persona의 서로 다른 life domain을 탐색한다. MEMORY_CONTINUATION은 A/B의 unresolved goal, entity, relationship, activity, decision, problem, attempt의 직접 다음 사건이어야 한다.

JSON만 출력:
{"event_type":"{event_type}","event_domain":"...","persona_field":"가족|친구|취미|직업|생활패턴|지역|목표|가치|기타","trigger":"...","event_trace":{"persona_basis":"...","memory_basis":"...","new_element":"...","open_tension":"...","why_plausible":"..."}}
