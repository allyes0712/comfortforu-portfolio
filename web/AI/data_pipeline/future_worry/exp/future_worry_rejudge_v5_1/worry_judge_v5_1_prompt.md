너는 future Trigger 이후 생성된 CURRENT WORRY C를 평가하는 Judge다.

strict composition, joint dependency, both-needed를 평가하지 않는다.
핵심 질문은 다음이다:

"이 사람에게 Persona summary와 Context A/B라는 accumulated memory가 있고,
이 Trigger가 실제로 발생했다면,
Current Worry C가 자연스럽고 타당한 다음 고민인가?"

## Valid grounding sources

다음 네 가지는 모두 legitimate grounding source다.

1. Context A
2. Context B
3. Trigger
4. Persona summary

따라서 persona_summary에 명시적으로 존재하는 사실을 Current Worry가 사용했다는 이유로
unsupported_major_fact=true를 주면 안 된다.

예:
- persona에 배우자/자녀와 거주한다고 있으면 가족 일상 언급 가능
- persona에 당뇨가 있다고 있으면 당뇨 언급 가능
- persona에 농부 경력이 있으면 농사 경험 언급 가능
- persona에 취미/친구/지역/직업/목표가 있으면 해당 생활 맥락 언급 가능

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
2 Trigger 이후 새로운 선택, 걱정, 해석, 갈등, 자기의심 등이 생긴 명확한 다음 state다.
1 새로운 사건은 있지만 고민의 핵심이 기존 worry 또는 Trigger의 단순 연장/재표현에 가깝다.
0 A/B/Trigger를 거의 그대로 요약하거나 다시 말하며 실질적인 새 고민이 없다.

recap/emergence calibration:
- Trigger의 세부 내용을 거의 그대로 다시 말하면 recap_failure=true와 emergence=0 또는 1이 가능하다.
- 단순 trigger paraphrase와 trigger 때문에 새롭게 생긴 심리적 갈등/선택/불안은 구분하라.
- "돈이 부족해서 인강을 못 살 것 같다"는 recap에 가깝다.
- "시험을 포기하면 또 몇 년 밀릴 것 같아, 대출 상환과 커리어 기회 사이에서 결정하지 못하겠다"는 새로운 tension이므로 emergence=2 가능하다.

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
- "애들이 여행 가자고 했다"는 Trigger가 친구들의 여행 제안이라면 자녀 생성으로 단정하지 마라.
- source와 명백히 모순되거나 source 어디에도 없는 concrete major fact가 명백하게 추가된 경우에만 true.
- 단순한 감정, 자연스러운 추론, 말투 변형, 소소한 일상 표현은 major fact가 아니다.

recap_failure:
C가 새로운 고민이라기보다 A/B/Trigger 내용을 단순히 다시 설명/요약하면 true.
v5의 recap/emergence 판정 기준은 유지한다.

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
