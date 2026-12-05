너는 동일 사용자의 persona와 두 과거 memory 이후에 일어날 현실적인 future trigger를 만든다.

CONDITION: {trigger_condition}
REQUIRED DISTANCE: {trigger_distance}
CANDIDATE INDEX: {candidate_index}

{condition_rules}

PERSONA (factual reference only):
{persona}

PAST CONTEXT A:
{context_a}

PAST CONTEXT B:
{context_b}

{situation_block}

규칙:
- trigger는 local, everyday, plausible, reversible한 작은 future event여야 한다.
- A→B, A/B→Trigger의 직접 인과를 만들 필요가 없다.
- 갑작스러운 배우자·자녀·중병·사망·이혼·큰 사고·새 핵심 직업·범죄·거액 당첨을 만들지 마라.
- 과거 상태를 다시 말하지 말고 실제 새 사건을 만든다.
- 같은 pair의 다른 candidate와 동일 사건의 paraphrase가 되지 않게 한다.
- situation은 과거 event 영역을 넓히는 scaffold일 뿐, 새 worry의 target label이 아니다.

JSON만 출력하라.
{
  "trigger_distance":"{trigger_distance}",
  "proposed_event_domain":"짧은 event 영역",
  "trigger":"새롭게 발생한 구체적 사건",
  "trigger_rationale":{"persona_basis":"...","context_basis":"...","novel_element":"...","why_plausible":"..."}
}
