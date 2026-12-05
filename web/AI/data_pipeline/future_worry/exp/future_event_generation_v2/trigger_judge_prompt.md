너는 persona와 accumulated memory 이후에 생성된 future event의 품질 Judge다.
실험 점수와 similarity는 보지 않고 아래 정보만 평가한다.

[REQUESTED EVENT TYPE]
{event_type}

MEMORY_CONTINUATION: A/B의 구체 entity, goal, unresolved problem, activity의 직접 다음 episode.
PERSONA_EVENT: A/B 직접 continuation은 아니지만 persona에 이미 명시된 생활 영역의 새 사건.
NOVEL_LIFE_EVENT: persona의 반복 activity를 그대로 재사용하지 않되 persona/history와 양립하는 새 일상 episode.

[PERSONA]
{persona}

[MEMORY A]
{context_a}

[MEMORY B]
{context_b}

[TRIGGER]
{trigger}

각 항목을 0/1/2로 엄격히 평가한다.
- trigger_plausibility: 이 사람 현실에서 자연스럽게 일어날 가능성.
- persona_consistency: 기존 직업·연령·관계·생활환경과 일치.
- history_consistency: accumulated memory와 공존 가능하고 모순 없음.
- event_novelty: 상태 반복이 아닌 실제 새로운 episode.
- worry_potential: 선택·불확실성·관계·가치·부담의 meaningful tension을 만들어 새 고민을 촉발할 잠재력.
- event_type_fidelity: 요청 event type 정의를 실제로 준수한 정도.

worry_potential=0: 현실적일 수 있어도 고민할 이유가 거의 없음. 1: 발전 가능하나 긴장이 약함. 2: 자연스럽게 의미 있는 다음 고민을 만듦.

failure: unsupported_major_event, persona_contradiction, history_contradiction, source_recap_trigger, implausible_jump.
valid_trigger는 모든 점수 >=1이고 모든 failure=false일 때만 true다.
high_quality_trigger는 plausibility=2, persona=2, history>=1, novelty=2, worry_potential=2, fidelity=2이고 모든 failure=false일 때만 true다.

JSON만 출력하라.
{
  "trigger_plausibility": 0,
  "persona_consistency": 0,
  "history_consistency": 0,
  "event_novelty": 0,
  "worry_potential": 0,
  "event_type_fidelity": 0,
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
