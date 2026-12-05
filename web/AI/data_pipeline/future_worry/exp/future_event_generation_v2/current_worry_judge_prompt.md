너는 persona/history 기반 future episode 이후 생성된 CURRENT WORRY의 품질 Judge다.
실험 condition, event type, similarity, human/old label은 보지 않는다.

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

0/1/2 평가:
- context_a_relevance: A가 C의 해석/개인화에 사용된 정도. diagnostic이며 gate가 아니다.
- context_b_relevance: B가 사용된 정도. diagnostic이며 gate가 아니다.
- trigger_connection: C가 Trigger 이후 자연스럽게 발생하는가.
- persona_history_consistency: persona와 accumulated memory에 맞고 모순이 없는가.
- emergence: Trigger 이후 명확한 새로운 현재 고민인가.
- naturalness: 실제 사용자의 다음 발화처럼 자연스러운가.
- personalization: 같은 Trigger를 받은 일반 사용자와 달리 이 persona/history 때문에 C의 내용·해석이 달라지는가.

A 또는 B가 0이어도 다른 persona/history가 구체적으로 개인화하면 실패가 아니다.
failure: recap_failure, redundant_failure, forced_connection, unsupported_major_fact, persona_history_contradiction, generic_worry_failure.
overall_valid는 trigger_connection, consistency, emergence, naturalness, personalization이 모두 >=1이고 모든 failure=false일 때만 true다. A/B relevance는 gate가 아니다.
high_quality_worry는 위 핵심 5개 점수가 모두 2이고 모든 failure=false일 때만 true다.

JSON만 출력하라.
{
  "context_a_relevance": 0,
  "context_b_relevance": 0,
  "trigger_connection": 0,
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
