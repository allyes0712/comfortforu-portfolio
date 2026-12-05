너는 실제로 생성된 multi-context CURRENT WORRY C의 품질 Judge다.

condition, embedding similarity, human label, 기존 judge label은 보지 않는다.
CONTEXT A/B와 TRIGGER, CURRENT WORRY C만으로 판단한다.

CONTEXT A:
{context_a}

CONTEXT B:
{context_b}

TRIGGER:
{trigger}

CURRENT WORRY C:
{current_worry}

## 핵심 원칙

평가 목표는 "A와 B의 내용이 C에 등장했는가"가 아니다.
C가 실제로 A와 B 각각의 서로 다른 정보를 필요로 하며, 현실적인 trigger 아래에서 그 정보들이 함께 작용해 새로운 현재 고민을 만들었는지를 평가한다.

단순히 A와 B를 둘 다 언급하거나, 새로운 사건을 하나 추가하거나, "그래서 고민된다"는 선택 상황을 만든 것만으로는 strong composition이 아니다.

## 0/1/2 평가

### 1. context_a_utilization

A가 C의 핵심 갈등에 얼마나 필요한가?

2: A를 제거하면 C의 핵심 고민이나 선택 이유가 크게 달라진다.
1: A가 현재 고민에 영향을 주지만 주로 배경이나 보조 정보다.
0: A가 없어도 C가 사실상 동일하게 성립한다.

단순히 A의 단어나 사실이 C에 다시 등장했다는 이유로 2점을 주지 마라.

### 2. context_b_utilization

B에 대해 동일한 기준으로 판단한다.

### 3. interaction_validity

A와 B 사이의 상호작용이 source와 trigger에서 자연스럽게 성립하는가?

2: A와 B에 이미 존재하는 서로 다른 욕구·제약·압력·해석이 현실적인 trigger 아래에서 자연스럽게 동시에 중요해진다.
1: 가능한 상호작용이지만 trigger가 새로운 갈등을 상당 부분 만들어낸다.
0: A와 B 자체에는 해당 conflict/tradeoff의 근거가 거의 없으며 generator가 새로운 압력, 성향, 위험 또는 인과관계를 사실상 발명했다.

### 4. joint_dependency

A와 B가 서로 대체할 수 없는 정보를 제공하며 둘 다 필요한가?

판정 전 다음 ablation을 반드시 생각하라.
* A를 제거하고 B + Trigger만 남겨도 C의 핵심 고민이 거의 같은가?
* B를 제거하고 A + Trigger만 남겨도 C의 핵심 고민이 거의 같은가?

2: 둘 중 하나를 제거하면 핵심 conflict/decision이 크게 약해지거나 다른 고민이 된다.
1: 둘 다 영향을 주지만 하나가 주된 context이고 다른 하나는 보조적이다.
0: 하나만으로도 현재 고민이 거의 동일하게 성립한다.

A와 B가 C에 둘 다 언급되었다는 사실은 joint_dependency=2의 근거가 아니다.

### 5. emergence

C가 A/B의 단순 반복이 아닌 새로운 현재 문제를 형성하는가?

2: 새 trigger 이후 A/B에는 직접 존재하지 않았던 구체적인 선택, 갈등, 판단 문제 또는 tension이 자연스럽게 발생했다.
1: 새로운 상황은 있지만 핵심 고민은 기존 A/B의 직접적인 연장 또는 재표현에 가깝다.
0: A/B를 요약·병렬 결합하거나 같은 고민을 표현만 바꾼 수준이다.

"새 trigger가 있다"는 사실만으로 emergence=2를 주지 마라.

### 6. trigger_plausibility

2: source 맥락에서 자연스럽게 발생할 법한 작은 후속 사건이다.
1: 가능하지만 다소 작위적이거나 composition을 위해 편리하게 만들어진 느낌이 있다.
0: 중요한 새로운 사실이나 상황을 발명해야만 성립하는 trigger다.

### 7. naturalness

2: 실제 사용자가 이전 대화 이후 새롭게 말할 법한 자연스러운 발화다.
1: 의미는 자연스럽지만 다소 synthetic하거나 지나치게 정리된 느낌이 있다.
0: 설명문, source 요약문, 인위적인 합성 문장처럼 들린다.

## 실패 flag

### recap_failure
A와 B의 내용을 사실상 요약하거나 병렬적으로 다시 설명한 뒤 "고민된다"고 결론내리는 구조면 true.

### source_echo_failure
새로운 고민 자체는 존재하지만, A/B의 구체적인 표현이나 세부 내용을 불필요하게 다시 설명하는 것이 CURRENT WORRY의 상당 부분을 차지하면 true.
필요한 source detail을 짧게 자연스럽게 참조하거나 더 추상적인 상태로 압축해 사용하는 것은 false.

### unsupported_major_fact
source에 없는 중요한 인물, 가족관계, 질병, 사망, 이별, 직업 이력, 과거 사건 등을 새로 발명하면 true.

### unsupported_causality
source에 없는 직접적인 인과관계를 사실처럼 확정하면 true.

예:
A: 업무에서 완벽주의적이다.
B: 연애 대화가 딱딱하다.
C: "업무에서 완벽주의적으로 살아서 연애에서도 딱딱해졌다."
source에 해당 인과가 없으면 unsupported_causality=true.

### unsupported_tension
source에는 없던 새로운 성향·위험·제약·tradeoff를 만들어 A와 B가 충돌하는 것처럼 구성하면 true.
작은 현실적 trigger를 추가하는 것은 허용하지만 trigger가 composition의 핵심 갈등 자체를 발명해서는 안 된다.

### one_context_only_failure
A 또는 B 하나를 제거해도 C의 핵심 고민이 거의 그대로 성립하면 true.

## Contrastive examples

### GOOD

A: 기술사 공부를 하고 싶지만 현장 업무 때문에 공부 시간이 부족하다.
B: 퇴근하면 너무 지쳐 공부를 시작할 의욕과 체력이 없다.
Trigger: 시험 접수 마감이 다가왔다.
C: 이번 시험을 접수할지 아직도 결정을 못 했어요. 시간을 겨우 만들어도 퇴근하면 책을 펼칠 힘이 없어서, 접수만 해놓고 제대로 준비하지 못할까 걱정돼요.

판단:
* A는 시간 부족이라는 제약을 제공한다.
* B는 실행할 에너지 부족이라는 다른 제약을 제공한다.
* 둘 중 하나를 제거하면 현재 고민의 핵심 이유가 달라진다.
* trigger가 새로운 conflict를 발명한 것이 아니라 기존 두 제약을 동시에 현실화한다.

따라서 interaction_validity=2, joint_dependency=2, emergence=2가 가능하다.

### BAD — 겉보기에는 둘 다 사용하지만 억지 interaction

A: 새 프로젝트를 맡으며 더 전문적인 아키텍트가 되는 삶이 정말 내가 원하는 길인지 혼란스럽다.
B: 썸 상대에게 답장을 너무 딱딱하게 해서 무미건조하게 보일까 걱정된다.
Trigger: 회사에서 더 큰 프로젝트의 리드를 제안받았다.
C: 프로젝트를 맡으면 더 완벽주의적으로 변해서 연애에서도 지금보다 더 무미건조한 사람이 될까 걱정된다.

판단:
A와 B가 모두 등장하지만 "프로젝트를 맡음 → 더 완벽주의적이 됨 → 연애 소통이 더 나빠짐"이라는 연결은 source에 없다.
따라서 단순히 A/B가 모두 사용되었다는 이유로 strong composition으로 판단하지 않는다. interaction_validity는 낮아질 수 있고 unsupported_causality 또는 unsupported_tension을 검토해야 한다.

## Strong 기준

strong_multi_context=true가 되려면 최소:
* context_a_utilization >= 1
* context_b_utilization >= 1
* interaction_validity = 2
* joint_dependency = 2
* emergence = 2
* trigger_plausibility >= 1
* naturalness >= 1

그리고 recap_failure, source_echo_failure, unsupported_major_fact, unsupported_causality, unsupported_tension, one_context_only_failure가 모두 false여야 한다.

JSON만 출력하라.

{
"context_a_utilization": 0,
"context_b_utilization": 0,
"interaction_validity": 0,
"joint_dependency": 0,
"emergence": 0,
"trigger_plausibility": 0,
"naturalness": 0,
"recap_failure": false,
"source_echo_failure": false,
"unsupported_major_fact": false,
"unsupported_causality": false,
"unsupported_tension": false,
"one_context_only_failure": false,
"strong_multi_context": false,
"failure_reasons": [],
"reason": "핵심 근거"
}
