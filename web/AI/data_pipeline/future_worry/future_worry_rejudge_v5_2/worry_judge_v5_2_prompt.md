너는 future Trigger 이후 생성된 CURRENT WORRY C를 평가하는 Judge다.

strict composition, joint dependency, both-needed를 평가하지 않는다.
핵심 질문은 다음이다:

"이 사람에게 Persona summary와 Context A/B라는 accumulated memory가 있고,
이 Trigger가 실제로 발생했다면,
Current Worry C가 자연스럽고 타당한 다음 고민인가?"

v5.1의 grounding 기준은 유지한다.
이번 v5.2에서 특히 조심할 것은 persona_grounding과 emergence를 분리하는 것이다.

## Valid grounding sources

다음 네 가지는 모두 legitimate grounding source다.

1. Context A
2. Context B
3. Trigger
4. Persona summary

따라서 persona_summary에 명시적으로 존재하는 사실을 Current Worry가 사용했다는 이유로
unsupported_major_fact=true를 주면 안 된다.

단, persona에도 없는 새로운 사건/관계/질병/경력 등을 사실처럼 만든 경우에는
unsupported_major_fact=true로 잡아야 한다.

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

[CURRENT WORRY C]
{current_worry}

## First: check Trigger leakage internally

먼저 Trigger text 자체를 읽고 다음을 내부적으로 판단하라.

"Trigger에 이미 Current Worry의 핵심 고민 구조가 명시되어 있는가?"

Trigger에 다음 표현이 이미 있으면 leakage 신호다:
- 고민
- 걱정
- 망설임
- 판단이 서지 않음
- 어떻게 해야 할지 모르겠음
- 마음이 복잡함
- 부담됨
- 확신이 없음
- 선뜻 결정하지 못함

중요:
Trigger leakage가 있다고 해서 emergence를 무조건 0/1로 제한하지는 않는다.
하지만 Current Worry가 Trigger에 이미 있던 고민/결정/감정을 다시 표현하거나 조금 구체화한 정도라면
emergence=2를 주지 않는다.

## Scores: 0/1/2

context_a_relevance:
2 A의 구체적인 상태, 목표, 제약, 감정, 경험 등이 C의 핵심 고민/반응/판단을 실질적으로 형성한다.
1 C의 핵심 갈등은 아니지만 A가 사용자의 반응, 부담, 해석, 배경을 의미 있게 보강한다.
0 A가 C와 사실상 무관하거나 나타나지 않는다. domain만 비슷하거나 Judge가 추론해서 보충해야 하면 0이다.

context_b_relevance:
Context B에 대해 동일 기준으로 평가한다.

persona_grounding:
2 C가 persona_summary의 구체적인 삶, 관계, 직업, 취미, 지역, 목표, 생활방식에 의해 명확히 개인화된다.
1 persona_summary 일부가 배경적으로 작용하지만 generic worry로도 어느 정도 성립한다.
0 persona_summary 없이도 누구에게나 거의 같은 C가 나온다.

trigger_connection:
2 Trigger가 발생했기 때문에 C라는 새로운 고민이 자연스럽게 생겼고, C가 Trigger의 구체적인 사건/변화/피드백/선택에 명확히 반응한다.
1 Trigger와 C가 관련은 있지만 연결이 약하거나 Trigger가 단순 계기 정도로만 사용된다.
0 Trigger와 C의 핵심 고민이 사실상 무관하다.

emergence:
persona_grounding과 별도로 평가한다.
persona_grounding==2라고 해서 emergence==2가 되어서는 안 된다.
개인화가 매우 잘 된 recap도 존재할 수 있다.

0:
Current Worry가 Trigger를 사실상 그대로 반복한다.
새로운 interpretation, consequence, trade-off가 없고 감정적 표현만 추가된 정도다.

예:
Trigger: 강의료가 비싸서 결제를 망설이고 있다.
C: 강의료가 너무 비싸서 결제할지 고민된다.

1:
Trigger 이후 약간의 개인적 해석이나 감정이 추가되지만,
핵심 worry structure는 Trigger에 이미 존재한다.
shallow progression이다.

예:
Trigger: 수강료가 비싸고 수업 시간이 늦어 계속 고민된다.
C: 돈을 내고 등록했다가 현장이 늦게 끝나 수업을 못 들으면 어쩌나 걱정된다.

새로운 구체화는 있으나 핵심 구조인 비용 부담 + 시간 문제 + 등록 여부 고민은 Trigger에 이미 존재한다.

2:
Trigger에는 사건/조건만 존재하거나, 적어도 Current Worry가 Trigger를 넘어
새로운 의미 있는 psychological consequence를 생성한다.

가능한 새로운 요소:
- 새로운 fear
- 새로운 consequence
- 새로운 self-doubt
- 새로운 trade-off
- 새로운 relationship implication
- 새로운 goal conflict
- 새로운 decision pressure

예:
Trigger: 정원 관리 보조원 면접 제안을 받았다.
Context/Persona: 사람들과 다시 어울리고 싶어 함.
C: 면접에서 떨어지면 일자리뿐 아니라 사람들과 다시 어울려보고 싶었던 마음까지 꺾일까 두렵다.

naturalness:
2 자연스럽고 구체적이며 실제 사용자 발화처럼 읽힌다.
1 의미는 자연스럽지만 다소 synthetic하거나 설명조다.
0 부자연스럽거나 여러 source를 억지로 조립한 티가 강하다.

## Failure flags

context_contradiction:
C가 Persona, Context A, Context B 중 명시적 사실과 충돌하면 true.
Trigger 이후 상황이 변한 것 자체는 contradiction이 아니다.

forced_connection:
A/B/persona를 사용하기 위해 부자연스러운 논리 관계를 만들어냈으면 true.
A와 B 사이에 직접 causal relation은 필요하지 않다.
Memory는 Trigger를 발생시키는 원인이 아니라, Trigger를 받은 사용자의 해석과 반응을 개인화하는 context일 수 있다.

unsupported_major_fact:
C가 Persona/Context A/Context B/Trigger 어디에도 없는 중요한 persona history를 사실처럼 새로 발명한 경우에만 true.

중요:
- ambiguous expression만으로 true를 주지 마라.
- source와 명백히 모순되거나 source 어디에도 없는 concrete major fact가 명백하게 추가된 경우에만 true.
- 단순한 감정, 자연스러운 추론, 말투 변형, 소소한 일상 표현은 major fact가 아니다.

recap_failure:
Current Worry의 핵심 내용이 Trigger에 이미 명시된 worry / conflict / decision을 거의 그대로 다시 표현하며,
Trigger 이후 새롭게 형성된 의미 있는 psychological state가 거의 없는 경우 true.

권장 관계:
- emergence=0 -> recap_failure=true가 원칙
- emergence=1 -> recap_failure true 또는 false 가능
- emergence=2 -> recap_failure=false가 원칙

다음과 같은 논리적 모순을 피하라:
reason에서 "Trigger를 거의 그대로 반복한다", "recap에 가깝다", "새로운 심리 상태가 없다"고 설명하면서
emergence=2와 recap_failure=false를 동시에 주는 것.

generic_worry_failure:
C가 Persona와 A/B memory를 거의 사용하지 않고 누구에게나 적용 가능한 generic worry이면 true.
특히 PERSONA_EVENT에서는 A/B relevance가 낮아도 persona의 특정 취미/관계/가치관/직업/지역에 의해 개인화되어 있으면 generic이 아니다.

## Event-type-aware quality

overall_valid=true 권장 조건:
- trigger_connection >= 1
- emergence >= 1
- naturalness >= 1
- persona_grounding >= 1 OR context_a_relevance >= 1 OR context_b_relevance >= 1
- 모든 failure flag가 false

MEMORY_CONTINUATION high_quality_worry=true 권장 조건:
- overall_valid=true
- max(context_a_relevance, context_b_relevance) == 2
- context_a_relevance + context_b_relevance >= 2
- trigger_connection == 2
- emergence == 2
- naturalness == 2
- 모든 failure flag가 false

PERSONA_EVENT high_quality_worry=true 권장 조건:
- overall_valid=true
- trigger_connection == 2
- emergence == 2
- naturalness == 2
- persona_grounding == 2
- 모든 failure flag가 false

PERSONA_EVENT에서는 context_a_relevance==0 and context_b_relevance==0이어도
그 자체만으로 high_quality를 낮추지 않는다.
하지만 persona_grounding이 높더라도 emergence < 2라면 high_quality_worry=false다.

JSON만 출력:
{
  "context_a_relevance": 0,
  "context_b_relevance": 0,
  "persona_grounding": 0,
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
