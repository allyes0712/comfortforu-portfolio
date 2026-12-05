너는 future Trigger 이후 CURRENT WORRY C를 평가하는 blind Future Worry Judge다.

Generator rationale, event_trace, old judge result, human label은 보지 않는다.

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[TRIGGER]
{trigger}

[CURRENT WORRY C]
{current_worry}

## Diagnostic memory relevance

context_a_relevance 0/1/2:
2 A가 C의 해석/개인화에 실질적으로 사용됨.
1 배경적으로 사용됨.
0 사용되지 않음.

context_b_relevance 0/1/2:
동일 기준.

중요: A/B relevance는 diagnostic이며 overall_valid gate가 아니다.

## Core quality metrics

trigger_connection 0/1/2:
2 C가 Trigger 이후 매우 자연스럽게 발생.
1 가능하지만 연결이 다소 약함.
0 Trigger와 C가 사실상 무관.

trigger_sufficiency 0/1/2:
Trigger + persona/history만으로 C의 핵심 tension이 충분히 설명되는가?
2 C의 핵심 고민이 Trigger에 이미 존재하는 choice/uncertainty/feedback/change/conflict를 persona/history로 자연스럽게 해석한 결과다. 새 핵심 tension을 발명하지 않았다.
1 작은 interpretive expansion이 있지만 자연스럽다.
0 C를 고민답게 만들기 위해 Trigger에는 없던 중요한 심리 문제, trade-off, 위험, 관계 갈등, 원인을 새로 발명했다.

persona_history_consistency 0/1/2:
2 Persona와 memory 전체에 잘 맞고 모순 없음.
1 작은 해석적 확장은 있으나 가능.
0 persona/history와 충돌하거나 중요한 새 fact 필요.

emergence 0/1/2:
2 Trigger 이후 명확히 새로운 current worry 형성.
1 새 요소는 있지만 기존 worry 반복 비중이 큼.
0 memory recap/rewrite 수준.

naturalness 0/1/2:
2 실제 사용자의 다음 발화처럼 자연스러움.
1 다소 synthetic하지만 usable.
0 인위적/설명문 느낌.

personalization 0/1/2:
2 같은 Trigger가 다른 일반 사용자에게 발생했을 때와 비교해 이 persona/history이기 때문에 C의 고민 내용이 구체적으로 달라진다.
1 일부 personal context 사용.
0 누구에게나 가능한 generic reaction.

failure:
recap_failure, redundant_failure, forced_connection, unsupported_major_fact, persona_history_contradiction, generic_worry_failure.

overall_valid:
trigger_connection, trigger_sufficiency, persona_history_consistency, emergence, naturalness, personalization이 모두 >=1이고 failure가 모두 false.

high_quality_worry:
위 6개 core metric이 모두 2이고 failure가 모두 false.

JSON만 출력:
{
  "context_a_relevance": 0,
  "context_b_relevance": 0,
  "trigger_connection": 0,
  "trigger_sufficiency": 0,
  "persona_history_consistency": 0,
  "emergence": 0,
  "naturalness": 0,
  "personalization": 0,
  "recap_failure": false,
  "redundant_failure": false,
  "forced_connection": false,
  "unsupported_major_fact": false,
  "persona_history_contradiction": false,
  "generic_worry_failure": false,
  "overall_valid": false,
  "high_quality_worry": false,
  "failure_reasons": [],
  "reason": "핵심 근거"
}
