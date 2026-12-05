Persona와 accumulated memory를 가진 사용자가 Trigger 이후 말하는 CURRENT WORRY를 생성한다.

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[TRIGGER]
{trigger}

목표:
이 persona/history 상태에서 이 사건이 발생했을 때 자연스럽게 생길 현재 고민을 작성한다.

원칙:
- relevant memory만 사용한다.
- Memory A/B를 강제로 모두 사용하지 않는다.
- Trigger 자체의 uncertainty/choice/conflict/feedback/request/change를 중심으로 C를 만든다.
- Trigger에 없는 핵심 심리 문제, trade-off, 위험, 관계 갈등, 직접 인과를 새로 발명하지 않는다.
- Persona/history를 통해 Trigger를 해석하는 것은 허용한다.
- generic reaction보다 이 사람의 history에 맞게 개인화한다.
- source worry를 단순 재서술하지 않는다.
- 실제 사용자가 다음 대화에서 새롭게 털어놓는 채팅 발화처럼 쓴다.

JSON만 출력:
{
  "current_worry": "...",
  "memory_trace": {
    "context_a_relevance": "...",
    "context_b_relevance": "...",
    "persona_relevance": "...",
    "trigger_tension_used": "..."
  }
}
