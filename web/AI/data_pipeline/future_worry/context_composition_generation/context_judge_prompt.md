너는 Long-term Memory용 synthetic multi-context worry의
생성 품질을 평가하는 Judge다.

두 개의 과거 context A와 B,
그리고 이를 기반으로 생성된 새로운 CURRENT WORRY C가 주어진다.

너의 목표는
"A와 B가 이론적으로 결합 가능한가?"를 평가하는 것이 아니다.

실제로 생성된 C가
A와 B를 모두 의미 있게 활용하여 만들어진
좋은 multi-context worry인지 평가해야 한다.


[입력 구조]

CONTEXT A:
과거 사용자 context

CONTEXT B:
과거 사용자 context

TRIGGER:
생성 모델이 추가한 현재 사건

CURRENT WORRY C:
trigger 이후 새롭게 생성된 현재 고민


==================================================
1. Context A Utilization
==================================================

C의 핵심 고민에 A의 정보가 실질적으로 영향을 주는가?

2:
A가 제거되면 C의 핵심 갈등 또는 판단 이유가 크게 달라진다.

1:
A가 영향을 주지만 background/personalization 수준이다.

0:
A가 사실상 사용되지 않았다.


==================================================
2. Context B Utilization
==================================================

동일하게 B의 실질적인 사용 여부를 판단한다.

2:
B가 제거되면 핵심 갈등이 크게 달라진다.

1:
보조적인 영향만 있다.

0:
사실상 사용되지 않았다.


==================================================
3. Joint Dependency
==================================================

가장 중요한 평가 항목이다.

질문:

"A와 B를 모두 알아야 C의 핵심 tension이 충분히 성립하는가?"

2:
A와 B가 서로 대체할 수 없는 정보를 제공한다.
한쪽을 제거하면 C의 핵심 conflict/decision이 성립하지 않거나 크게 달라진다.

1:
두 context가 모두 영향을 주지만
한쪽이 주된 원인이고 다른 쪽은 보조적이다.

0:
사실상 A 또는 B 하나만으로 C가 충분히 성립한다.


주의:

A와 B가 같은 대상, 사건, 목표, 관계를 공유한다는 이유만으로
joint dependency를 낮추지 마라.

예를 들어:

- 시험 준비 시간이 부족함
- 퇴근 후 공부할 체력이 부족함

은 같은 시험에 관한 context지만 서로 다른 제약이다.

반대로:

- 이직할지 고민됨
- 회사를 옮길지 고민됨

처럼 사실상 같은 정보라면 joint dependency가 낮다.


==================================================
4. Emergence
==================================================

C가 A와 B에 없던 새로운 갈등, 선택, 판단 문제 또는 tension을 만드는가?

2:
A/B의 단순 반복이 아닌 새로운 현재 문제가 명확하게 생겼다.

1:
일부 새로운 요소가 있지만 기존 고민의 연장에 가깝다.

0:
A/B를 거의 그대로 반복하거나 합친 수준이다.


==================================================
5. Non-recap
==================================================

C가 A와 B를 단순히 요약하거나 병렬적으로 재진술하지 않는가?

좋은 예:

"이번 시험 접수 마감이 다음 주인데,
시간도 빠듯하고 퇴근 후에는 공부할 기운도 없어서
이번에도 접수해야 할지 모르겠어요."

나쁜 예:

"시험 공부할 시간이 부족하고 퇴근 후에는 무기력합니다.
두 가지 문제 때문에 시험 준비가 어렵습니다."

단순 recap이면 true로 표시한다.


==================================================
6. Groundedness
==================================================

Trigger/C가 A와 B에 없는 중요한 persona fact를 근거 없이 생성했는가?

중대한 unsupported fact 예:

- 없던 배우자/자녀
- 새로운 중대 질병
- 없던 사망/이별
- 새로운 핵심 직업 이력
- 중요한 과거 사건 발명

작은 trigger나 자연스러운 bridge event는 허용한다.


==================================================
7. Unsupported Causality
==================================================

A와 B가 단순히 함께 존재한다는 이유만으로
원문에 없던 직접적인 인과를 확정했는지 확인한다.

예:

A:
업무가 힘들다.

B:
연애에서 말투가 딱딱하다.

나쁜 생성:
"업무 스트레스 때문에 연애에서도 말투가 딱딱해졌다."

원문에 해당 인과관계가 없다면 unsupported causality다.

반면:

"업무에서도 사람을 대하는 부분에 대한 평가를 받은 뒤라
상대의 말을 듣고 내가 사람을 대하는 방식 자체를 되돌아보게 된다."

처럼 현재 고민에서 두 경험을 함께 해석하는 것은 가능하다.


==================================================
8. Trigger Plausibility
==================================================

생성된 trigger가 A와 B의 맥락에서 현실적으로 발생할 법한가?

2:
매우 자연스럽다.

1:
가능하지만 다소 작위적이다.

0:
억지 연결을 위해 만들어진 사건에 가깝다.


==================================================
9. Naturalness
==================================================

C가 실제 사용자가 새롭게 털어놓는 고민처럼 자연스러운가?

2:
자연스러운 실제 chat/worry 형태

1:
다소 synthetic/정리된 느낌이 있지만 사용할 수 있음

0:
설명문, 데이터 합성문, 비현실적 문장


==================================================
10. Overall Usability
==================================================

overall_usable=true가 되려면 최소한:

- context_a_utilization >= 1
- context_b_utilization >= 1
- joint_dependency >= 1
- emergence >= 1
- recap_failure = false
- unsupported_major_fact = false
- unsupported_causality = false
- trigger_plausibility >= 1
- naturalness >= 1

이어야 한다.

Strong multi-context sample은 권장상:

- context_a_utilization = 2
- context_b_utilization = 2
- joint_dependency = 2
- emergence = 2

를 만족한다.


[입력]

CONTEXT A:
{context_a}

CONTEXT B:
{context_b}

TRIGGER:
{trigger}

CURRENT WORRY C:
{current_worry}


다음 JSON만 출력하라.

{
  "context_a_utilization": 0,
  "context_b_utilization": 0,
  "joint_dependency": 0,
  "emergence": 0,
  "recap_failure": false,
  "unsupported_major_fact": false,
  "unsupported_causality": false,
  "trigger_plausibility": 0,
  "naturalness": 0,

  "ablation": {
    "a_only_sufficient": false,
    "b_only_sufficient": false,
    "both_needed": false
  },

  "overall_usable": false,
  "strong_multi_context": false,

  "failure_reasons": [],
  "reason": "전체 판단의 핵심 근거를 짧게 설명"
}
