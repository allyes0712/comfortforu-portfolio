너는 Future Event Trigger 문장의 leakage를 평가하는 Judge다.

목표:
Trigger가 단순한 외부 사건/변화/요청/기회/제약을 넘어,
CURRENT WORRY generator가 생성해야 할 사용자의 걱정, 감정, 선택 불능, 심리 상태를
이미 직접 서술하고 있는지 판단한다.

[PERSONA SUMMARY]
{persona_summary}

[CONTEXT A]
{context_a}

[CONTEXT B]
{context_b}

[EVENT TYPE]
{event_type}

[TRIGGER]
{trigger}

## 판단 기준

trigger_worry_leakage = true:
Trigger가 사건을 넘어 사용자의 현재 걱정/감정/판단 상태까지 이미 말한다.

예:
- "... 어떻게 조율해야 할지 고민이다"
- "... 판단이 서질 않는다"
- "... 마음이 조급해진다"
- "... 걱정된다"
- "... 선뜻 답장을 못 하겠다"
- "... 어렵다/망설여진다"가 단순 조건 설명이 아니라 Current Worry의 핵심 심리 상태를 미리 말함

trigger_worry_leakage = false:
Trigger는 외부 사건, 제안, 요청, 피드백, 일정 충돌, 비용 변화, 결과 통보 등만 제공한다.
그 사건을 사용자가 어떻게 받아들이는지는 열어둔다.

예:
BAD:
"친구 여행과 부모님 여행 일정이 겹쳐 어떻게 조율해야 할지 고민이다."

GOOD:
"친구들이 이번 주말 1박 2일 여행을 제안했다. 그 주말에는 이미 부모님과 경주 여행 일정이 잡혀 있다."

BAD:
"교육 컨설팅 제안을 받았는데 현재 직무와 병행할 수 있을지 판단이 서지 않는다."

GOOD:
"대학원 동기로부터 교육 컨설팅 프로젝트의 보조 자문 참여 제안을 받았다."

## leakage_severity

0:
leakage 없음. Trigger는 사건/조건만 말한다.

1:
약한 leakage. "부담이 생겼다", "선택해야 한다" 정도의 구조적 tension은 있으나,
구체적인 worry 발화는 아직 Current Worry 쪽에 남아 있다.

2:
강한 leakage. Trigger가 이미 사용자의 고민 문장 또는 핵심 심리 상태를 직접 말한다.

## needs_trigger_rewrite

true:
다음 generation에서는 Trigger를 event-only로 다시 써야 한다.

false:
현재 Trigger로도 Event -> Worry progression을 평가할 수 있다.

JSON만 출력:
{
  "trigger_worry_leakage": false,
  "leakage_severity": 0,
  "needs_trigger_rewrite": false,
  "leaked_elements": [],
  "event_only_rewrite": "...",
  "reason": "핵심 근거"
}
