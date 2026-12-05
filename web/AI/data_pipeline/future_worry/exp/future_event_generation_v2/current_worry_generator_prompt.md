너는 accumulated memory를 가진 사용자가 새 사건 이후 털어놓는 CURRENT WORRY를 생성한다.

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[NEW TRIGGER]
{trigger}

이 사람이 지금까지 이런 삶과 memory를 가지고 있었고 새 Trigger가 실제로 발생했다면 지금 자연스럽게 할 고민을 작성하라.
중심은 Trigger 이후의 현재 고민이다. A/B를 강제로 둘 다 쓰지 말고 관련 있는 memory만 사건 해석, 선택 기준, 불안, goal/value, 관계 해석, 기존 경험 비교에 활용하라. 관련 없는 memory는 무시해도 된다.
A/B를 요약하거나 고유 표현을 길게 복사하지 마라. source에 없는 인과나 중요한 사실을 확정하지 마라. 실제 채팅 발화처럼 자연스럽게 작성하라.

JSON만 출력하라.
{
  "current_worry": "현재 사용자의 자연스러운 발화",
  "memory_trace": {
    "context_a_relevance": "사용 방식 또는 사용하지 않음",
    "context_b_relevance": "사용 방식 또는 사용하지 않음",
    "persona_relevance": "개인화에 사용한 persona/history",
    "trigger_to_worry": "사건이 현재 고민으로 이어진 방식"
  }
}
