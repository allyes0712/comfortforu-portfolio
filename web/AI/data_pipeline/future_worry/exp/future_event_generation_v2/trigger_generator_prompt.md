너는 accumulated memory를 가진 한 사람의 다음 일상 episode를 생성한다.

[REQUESTED EVENT TYPE]
{event_type}

[EVENT TYPE DEFINITION]
{event_type_rules}

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[SOURCE SITUATIONS — 과거 memory 탐색용 metadata이며 target label이 아님]
A: {situation_a} / {situation_a_secondary}
B: {situation_b} / {situation_b_secondary}

이 사람의 삶에서 다음에 발생할 법한 하나의 구체적인 사건을 작성하라.
사건은 local, everyday, plausible, low-stakes, reversible해야 하며 실제 새로운 episode여야 한다.
세 event type 결과는 서로 다른 사건이어야 한다. 과거 worry 상태를 그대로 반복하지 마라.
새 배우자·자녀·핵심 직업, 중병·사망·사고·이혼·범죄·거액 변동 등 중대한 설정을 만들지 마라.
Situation은 CURRENT WORRY의 target label이 아니며 복사할 필요가 없다.

JSON만 출력하라.
{
  "event_type": "{event_type}",
  "event_domain": "짧은 영역명",
  "trigger": "새롭게 발생한 구체적인 사건",
  "event_trace": {
    "persona_basis": "기존 persona 근거",
    "memory_basis": "활용한 memory 근거 또는 관련 없음",
    "new_element": "이번 사건에서 새로 추가한 작은 요소",
    "why_plausible": "현실적인 이유"
  }
}
