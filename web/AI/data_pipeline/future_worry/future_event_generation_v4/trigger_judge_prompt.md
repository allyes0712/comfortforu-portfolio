너는 CURRENT WORRY를 보지 않고 Trigger 자체만 평가하는 blind Trigger Judge다.

Judge 입력에는 generator rationale/event_trace가 제공되지 않는다.
실제로 생성된 Trigger 문장 자체만 보고 판단한다.

[REQUESTED EVENT TYPE]
{event_type}

MEMORY_CONTINUATION:
Memory A/B에 존재하는 unresolved goal, ongoing attempt, existing relationship, concrete problem, decision, activity, pending result 중 하나가 직접 다음 episode로 이어지는 사건.

PERSONA_EVENT:
Memory A/B의 직접 continuation이 아니며, persona의 기존 life domain에서 생긴 새 request/opportunity/feedback/interruption/uncertainty/small conflict/schedule or resource change/new decision.

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[TRIGGER TEXT]
{trigger}

## Metrics: 0/1/2

trigger_plausibility:
2 이 persona의 삶에서 자연스럽게 발생 가능.
1 가능하지만 다소 편의적/작위적.
0 큰 가정이나 비현실적 전개 필요.

persona_consistency:
2 persona fact와 자연스럽게 일치.
1 모순은 없으나 grounding 약함.
0 persona와 충돌하거나 새로운 핵심 persona fact 필요.

history_consistency:
2 기존 memory와 자연스럽게 공존.
1 관련은 적지만 모순 없음.
0 history와 충돌.

event_novelty:
2 명확한 새로운 episode/event.
1 새 episode이지만 existing state의 직접 진행에 가까움.
0 상태 재서술.

주의: MEMORY_CONTINUATION은 event_novelty=1도 정상적인 직접 next episode일 수 있다.

worry_potential:
질문: 이 사건 자체에 사람이 실제로 고민할 만한 choice / uncertainty / conflict / responsibility / feedback / consequence가 존재하는가?

2 Trigger text 자체에 의미 있는 고민의 씨앗이 명확함.
1 현실적인 사건이지만 worry가 되려면 추가적인 심리적 해석이 상당히 필요.
0 사건 자체에는 고민을 만들 만한 tension이 거의 없음.

event_type_fidelity:
2 requested event type 정의에 명확히 해당.
1 경계적이지만 requested type으로 볼 수 있음.
0 다른 type에 더 가까움.

best_matching_event_type:
Trigger가 실제로 가장 잘 맞는 event type을 고른다.
MEMORY_CONTINUATION | PERSONA_EVENT | OTHER 중 하나.

중요:
requested type이 MEMORY_CONTINUATION인데 reason에서 "PERSONA_EVENT에 가깝다"고 판단했다면 best_matching_event_type은 PERSONA_EVENT여야 한다.
requested type과 best_matching_event_type이 다르면 event_type_fidelity=2를 주지 마라.

memory_progression_quality:
MEMORY_CONTINUATION일 때만 평가한다.
2 기존 unresolved state가 구체적인 다음 사건/결정/피드백 단계로 진행됨.
1 진행은 있으나 source와 매우 유사.
0 실질적인 진행 없이 반복.
PERSONA_EVENT이면 null을 출력한다.

failure:
unsupported_major_event, persona_contradiction, history_contradiction, source_recap_trigger, implausible_jump.

valid_trigger:
trigger_plausibility/persona_consistency/history_consistency/event_novelty/worry_potential/event_type_fidelity가 모두 >=1이고 failure가 모두 false.

high_quality_trigger:
MEMORY_CONTINUATION은 event_novelty=2를 필수로 하지 않는다.
PERSONA_EVENT는 event_novelty=2를 기대한다.

JSON만 출력:
{
  "trigger_plausibility": 0,
  "persona_consistency": 0,
  "history_consistency": 0,
  "event_novelty": 0,
  "worry_potential": 0,
  "event_type_fidelity": 0,
  "best_matching_event_type": "MEMORY_CONTINUATION",
  "memory_progression_quality": 0,
  "unsupported_major_event": false,
  "persona_contradiction": false,
  "history_contradiction": false,
  "source_recap_trigger": false,
  "implausible_jump": false,
  "valid_trigger": false,
  "high_quality_trigger": false,
  "failure_reasons": [],
  "reason": "핵심 근거"
}
