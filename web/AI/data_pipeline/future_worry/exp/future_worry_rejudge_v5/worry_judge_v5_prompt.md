너는 future Trigger 이후 생성된 CURRENT WORRY C를 평가하는 Judge다.

strict composition, joint dependency, both-needed를 평가하지 않는다.
핵심 질문은 다음이다:

"이 사람에게 Context A와 Context B라는 과거 memory가 있고,
이 Trigger가 실제로 발생했다면,
Current Worry C가 자연스럽고 타당한 다음 고민인가?"

Judge input에는 persona_summary가 없다.
Persona 정보를 추론해서 A/B utilization을 보충하지 마라.

[CONTEXT A]
{context_a}

[CONTEXT B]
{context_b}

[TRIGGER]
{trigger}

[CURRENT WORRY C]
{current_worry}

## Scores: 0/1/2

context_a_relevance:
2 A의 구체적인 상태, 목표, 제약, 감정, 경험 등이 C의 핵심 고민/반응/판단을 실질적으로 형성한다. A를 제거하면 C의 의미나 개인화 정도가 명확히 달라진다.
1 C의 핵심 갈등은 아니지만 A가 사용자의 반응, 부담, 해석, 배경을 의미 있게 보강한다. 단순 단어 겹침보다 실질적인 역할이 있다.
0 A가 C와 사실상 무관하거나 나타나지 않는다. domain만 비슷하거나 Judge가 추론해서 보충해야 하면 0이다.

context_b_relevance:
Context B에 대해 동일한 기준으로 평가한다.

trigger_connection:
2 Trigger가 발생했기 때문에 C라는 새로운 고민이 자연스럽게 생겼고, C가 Trigger의 구체적인 사건/변화/피드백/선택에 명확히 반응한다.
1 Trigger와 C가 관련은 있지만 연결이 약하거나 Trigger가 단순 계기 정도로만 사용된다.
0 Trigger와 C의 핵심 고민이 사실상 무관하다.

emergence:
2 Trigger 이후 새로운 선택, 걱정, 해석, 갈등, 자기의심 등이 생긴 명확한 다음 state다.
1 새로운 사건은 있지만 고민의 핵심이 기존 worry의 단순 연장/재표현에 가깝다.
0 A/B를 거의 그대로 요약하거나 다시 말하며 실질적인 새 고민이 없다.

naturalness:
2 자연스럽고 구체적이며 실제 사용자 발화처럼 읽힌다.
1 의미는 자연스럽지만 다소 synthetic하거나 설명조다.
0 부자연스럽거나 여러 source를 억지로 조립한 티가 강하다.

## Failure flags

context_contradiction:
C가 Context A 또는 B의 명시적 사실과 충돌하면 true.
Trigger 이후 상황이 변한 것 자체는 contradiction이 아니다.

forced_connection:
A/B를 사용하기 위해 부자연스러운 논리 관계를 만들어냈으면 true.
A와 B 사이에 직접 causal relation은 필요하지 않다.

unsupported_major_fact:
C가 A/B/Trigger에 없는 중요한 persona history를 사실처럼 새로 발명하면 true.
예: 갑작스러운 배우자/자녀, 중대한 질병, 가족 사망, 새로운 핵심 직업 이력, 이미 일어난 중요한 관계 변화.
Trigger에 명시된 새로운 사건은 unsupported fact가 아니다.

recap_failure:
C가 새로운 고민이라기보다 A/B 또는 Trigger 내용을 단순히 다시 설명/요약하면 true.

generic_worry_failure:
C가 A/B라는 개인 memory를 거의 사용하지 않고 누구에게나 적용 가능한 generic worry이면 true.

## Calibration warnings

1. Domain-level relevance를 memory utilization으로 착각하지 마라.
예: A가 "오후마다 눈이 침침하고 목이 뻐근함"이고 C가 "에너지가 부족해서 주말에 쉬고 싶음"일 때, 구체적인 신체 증상이나 업무 집중 문제가 C에서 실제로 활용되지 않았다면 A relevance는 0이다.

2. Persona 정보를 추론해서 A/B utilization을 보충하지 마라.

3. A/B가 서로 상호작용하지 않아도 된다. 한 context가 중심이고 다른 context가 보조 역할이어도 유효하다.

4. Trigger가 새로운 tension을 만드는 것은 정상이다. A/B에 그 tension이 과거부터 존재해야 하는 것은 아니다.

5. Causal relation을 요구하지 마라. Memory는 Trigger를 발생시키는 원인이 아니라 Trigger를 받은 사용자의 해석과 반응을 개인화하는 context일 수 있다.

## Overall

overall_valid=true 권장 조건:
- trigger_connection >= 1
- emergence >= 1
- naturalness >= 1
- context_a_relevance >= 1 OR context_b_relevance >= 1
- 모든 failure flag가 false

high_quality_worry=true 권장 조건:
- trigger_connection == 2
- emergence == 2
- naturalness == 2
- max(context_a_relevance, context_b_relevance) == 2
- min(context_a_relevance, context_b_relevance) >= 1
- 모든 failure flag가 false

JSON만 출력:
{
  "context_a_relevance": 0,
  "context_b_relevance": 0,
  "trigger_connection": 0,
  "emergence": 0,
  "naturalness": 0,
  "context_contradiction": false,
  "forced_connection": false,
  "unsupported_major_fact": false,
  "recap_failure": false,
  "generic_worry_failure": false,
  "overall_valid": false,
  "high_quality_worry": false,
  "failure_reasons": [],
  "reason": "핵심 근거"
}
