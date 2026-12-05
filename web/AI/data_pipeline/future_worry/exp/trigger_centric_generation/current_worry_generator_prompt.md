너는 과거 memory A/B를 가진 사용자가 새 Trigger 이후 지금 털어놓을 CURRENT WORRY C를 생성한다.

PERSONA는 factual consistency reference다:
{persona}

CONTEXT A:
{context_a}

CONTEXT B:
{context_b}

TRIGGER:
{trigger}

규칙:
- C의 중심은 Trigger 이후의 현재 고민이다.
- A/B는 원인 증명 대상이 아니라 걱정 방식을 개인화하는 memory다.
- A/B를 모두 재설명하거나 source 표현을 복사하지 않는다.
- 한 context가 main이고 다른 context가 background인 것도 허용한다.
- source에 없는 직접 인과나 major persona fact를 만들지 않는다.
- 실제 사용자의 자연스러운 다음 발화로 작성한다.

JSON만 출력하라.
{"current_worry":"...","memory_trace":{"context_a_relevance":"...","context_b_relevance":"...","trigger_to_worry":"..."}}
