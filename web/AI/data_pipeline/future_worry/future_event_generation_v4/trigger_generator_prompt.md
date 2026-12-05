너는 accumulated memory를 가진 사람의 worry-worthy future event를 생성한다.

[REQUESTED EVENT TYPE]
{event_type}

[CANDIDATE INDEX]
{candidate_index}

[TYPE RULE]
{event_type_rules}

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

목표는 CURRENT WORRY를 쓰는 것이 아니라, 이후 사용자가 실제로 고민할 만한 작은 미래 사건 Trigger를 만드는 것이다.

Trigger 자체에 최소 하나의 open tension이 있어야 한다:
- request
- opportunity
- feedback
- interruption
- uncertainty
- small conflict
- schedule/resource change
- new decision
- responsibility
- consequence possibility

공통 금지:
- 갑작스러운 배우자/자녀/핵심 가족관계 생성
- 중병, 사망, 큰 사고, 이혼, 범죄, 법적 사건
- 큰 재산 변화
- 완전히 새로운 핵심 직업 이력
- source worry 상태를 그대로 다시 말하기
- CURRENT WORRY 문장 미리 작성하기
- trigger 이후의 심리 해석을 과도하게 역설계하기

MEMORY_CONTINUATION:
- Memory A/B에 이미 있는 unresolved goal, ongoing attempt, existing relationship, concrete problem, decision, activity, pending result가 직접 다음 episode로 진행되어야 한다.
- 단순 상태 반복은 금지한다.
- event_novelty=1 수준의 직접 진행이어도 괜찮지만, 구체적인 다음 사건/결정/피드백 단계가 있어야 한다.

PERSONA_EVENT:
- Memory A/B의 직접 continuation이 아니어야 한다.
- persona에 이미 존재하는 life domain에서 새 사건을 만든다.
- 가능한 persona_field: family, friends/social, work, goal, hobby, location/community, routine/lifestyle, other.
- 같은 pair의 PERSONA_EVENT 3개는 가능한 한 서로 다른 persona_field를 사용해야 한다.
- 동일 field 반복은 persona에 사용 가능한 distinct field가 3개 미만이거나 다른 field가 매우 부자연스러운 경우만 허용하고 field_reuse_reason에 이유를 쓴다.
- 단순 activity repetition은 금지한다. 예: "축구를 보러 감"이 아니라 "친구가 원정 경기까지 정기적으로 함께 가자고 제안함".

event_trace는 logging/debugging용이다. Judge에게는 전달되지 않으므로, 중요한 tension은 반드시 trigger 문장 자체에 드러나야 한다.

JSON만 출력:
{
  "event_type": "{event_type}",
  "event_domain": "...",
  "persona_field": "family|friends/social|work|goal|hobby|location/community|routine/lifestyle|other",
  "trigger": "...",
  "event_trace": {
    "persona_basis": "...",
    "memory_basis": "...",
    "new_element": "...",
    "open_tension": "...",
    "why_plausible": "..."
  },
  "field_reuse_reason": null
}
