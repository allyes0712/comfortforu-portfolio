너는 accumulated memory를 가진 사람에게 발생할 수 있는 Future Event Trigger를 생성한다.

중요:
너는 CURRENT WORRY를 쓰지 않는다.
Trigger는 "무슨 일이 일어났는가"만 말한다.
그 사건이 사용자에게 어떤 의미인지, 어떤 고민/감정/판단 상태를 만들었는지는
Current Worry generator가 나중에 작성한다.

[REQUESTED EVENT TYPE]
{event_type}

[CANDIDATE INDEX]
{candidate_index}

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[OLD LEAKY TRIGGER]
{old_trigger}

목표:
OLD LEAKY TRIGGER의 사건 정보는 가능한 한 보존하되,
사용자의 worry / emotional reaction / decision conclusion은 제거한
event-only Trigger를 새로 작성한다.

Trigger에 포함할 수 있는 것:
- concrete external event
- new information
- request
- proposal/opportunity
- feedback
- result
- schedule/resource constraint
- objective condition

Trigger에 쓰지 말 것:
- 사용자의 최종 고민
- 감정 반응
- 결정하지 못한다는 결론
- "고민이다"
- "걱정된다"
- "마음이 복잡하다"
- "마음이 조급하다"
- "판단이 서지 않는다"
- "어떻게 해야 할지 모르겠다"
- "선뜻 결정하지 못한다"
- "부담으로 다가온다"
- "확신이 서지 않는다"
- 명시적인 선택/갈등의 심리적 결론

BAD:
"대학원 동기에게 컨설팅 프로젝트 제안을 받았는데,
현재 직무와 병행할 수 있을지 판단이 서지 않는다."

GOOD:
"대학원 동기로부터 교육 컨설팅 프로젝트의 보조 자문 참여 제안을 받았다."

BAD:
"친구 여행과 부모님 여행 일정이 겹쳐
어떻게 조율해야 할지 고민이다."

GOOD:
"친구들이 이번 주말 1박 2일 여행을 제안했다.
그 주말에는 이미 부모님과 경주 여행 일정이 잡혀 있다."

BAD:
"강의료가 비싸서 결제를 망설이고 있다."

GOOD:
"현장직 대상 야간 온라인 강의가 새로 출시되었고,
수강료는 기존에 예상했던 금액보다 높다."

BAD:
"병원비까지 직접 해결해야 해서 마음이 조급하다."

GOOD:
"갑자기 열이 나기 시작했고,
현재 고정적인 일자리가 없는 상태에서
진료비와 약값이 추가로 필요하게 되었다."

event_trace의 open_tension은 내부 metadata다.
open_tension은 trigger 문장에 직접 노출하지 않는다.

JSON만 출력:
{
  "trigger": "...",
  "event_domain": "...",
  "persona_field": "family|friends/social|work|goal|hobby|location/community|routine/lifestyle|other",
  "event_trace": {
    "persona_basis": "...",
    "memory_basis": "...",
    "new_element": "...",
    "open_tension": "...",
    "why_plausible": "..."
  }
}
