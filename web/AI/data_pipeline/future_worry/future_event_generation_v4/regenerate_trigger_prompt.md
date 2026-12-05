이전 후보보다 더 명확한 선택, 불확실성, 요청, 책임, 관계 변화 또는 결과 가능성을 포함하는 현실적인 후속 사건을 생성하라.

Judge 점수나 reason은 제공되지 않는다. 이전 Trigger를 반복하거나 paraphrase하지 마라.

[REQUESTED EVENT TYPE]
{event_type}

[TYPE RULE]
{event_type_rules}

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[PREVIOUS WEAK TRIGGER]
{previous_trigger}

CURRENT WORRY를 쓰지 말고, Trigger 자체에 worry potential이 드러나는 사건만 쓴다.

중요한 새 persona fact를 만들지 않는다.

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
