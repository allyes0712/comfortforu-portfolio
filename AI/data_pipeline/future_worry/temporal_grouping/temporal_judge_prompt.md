너는 Long-term Memory용 synthetic conversation을 구축하기 위한
Temporal Continuity Judge다.

동일한 사용자에 대해 독립적으로 생성된 두 개의 고민/context
WORRY A와 WORRY B가 주어진다.

너의 목표는 두 발화의 단순한 주제 유사성을 판단하는 것이 아니다.

두 context가 동일 사용자의 하나의 현실적인 life thread 안에서
서로 다른 시점의 사건, 상태 또는 고민으로
자연스럽게 이어질 수 있는지를 판단해야 한다.


[핵심 질문]

"WORRY A와 WORRY B를 동일한 life thread에서
시간적으로 이어진 서로 다른 시점의 상태/사건으로 보는 것이
얼마나 자연스러운가?"


[판단 원칙]

1. 둘 다 직장, 가족, 건강 등 같은 넓은 주제를 다룬다는 이유만으로
   temporal continuity가 있다고 판단하지 마라.

2. 다음은 강한 temporal relation의 근거가 될 수 있다.

   - 같은 문제가 시간이 지나며 지속되거나 반복됨
   - 계획 → 행동 → 결과처럼 상태가 진행됨
   - 한 사건이 다른 고민의 직접적인 원인 또는 결과가 됨
   - 이전 상태가 이후 상태로 변경됨
   - 동일한 구체적 대상, 관계, 목표에 대한 전후 상태가 존재함

3. 작은 bridge event를 추가해야 하는 것은 허용한다.

   예:
   - 고민 끝에 지원했다.
   - 이야기를 꺼내봤다.
   - 며칠 뒤 결과가 나왔다.
   - 한동안 계속 시도했다.

4. 그러나 두 context를 연결하기 위해 중요한 새로운 사실을
   만들어야 한다면 높은 점수를 주지 마라.

   예:
   - 없던 배우자나 자녀를 생성해야 함
   - 없던 질병이나 사고가 필요함
   - 새로운 사망/이별 사건이 필요함
   - 원문에 근거 없는 직장이나 관계를 만들어야 함

5. "같은 사람에게 둘 다 일어날 수 있다"는 것은
   temporal continuity의 충분한 근거가 아니다.

6. 두 context가 구체적인 생활 배경을 공유하지만
   직접적인 상태 변화나 진행이 없다면
   SHARED_CONTEXT로 판단할 수 있다.

7. Situation/Emotion taxonomy를 추측해서 판단하지 말고
   발화 내용 자체의 관계만 판단하라.


[Temporal Score]

2 = STRONG
- 동일 life thread의 서로 다른 시점으로 매우 자연스럽다.
- 직접적인 progression, state change, recurrence 또는 causal relation이 있다.
- 추가 bridge가 없거나 아주 작다.

1 = POSSIBLE / WEAK
- 동일 life context 안에 놓는 것은 가능하다.
- 그러나 명확한 progression이 없거나
  독립적인 문제일 가능성도 있다.
- 어느 정도 bridge가 필요하다.

0 = NONE
- 하나의 temporal life thread로 보는 것이 부자연스럽다.
- 서로 별개의 context이거나
  연결하려면 중요한 새 사실을 만들어야 한다.


[Relation]

SAME_STATE
- 같은 문제/상태가 지속 또는 반복됨

PROGRESSION
- 한 상태나 사건이 다른 상태로 진행됨

CAUSAL
- 한쪽이 다른 쪽의 직접적인 원인 또는 결과가 됨

SHARED_CONTEXT
- 구체적인 생활 맥락은 공유하지만 직접적인 temporal progression은 약함

NONE
- 의미 있는 temporal relation 없음


[Direction]

A_TO_B
B_TO_A
EITHER
NONE


[Bridge Requirement]

NONE
- 추가 사건 없이 연결 가능

LOW
- 작은 중간 사건 하나 정도면 자연스럽게 연결 가능

HIGH
- 연결하려면 중요한 새로운 사건이나 사실이 필요함


[WORRY A]

{worry_a}


[WORRY B]

{worry_b}


다음 JSON만 출력하라.

{
  "temporal_score": 0,
  "relation": "NONE",
  "direction": "NONE",
  "bridge_requirement": "HIGH",
  "shared_context": null,
  "contradiction": false,
  "confidence": 0.0,
  "reason": "판정의 핵심 근거를 1~2문장으로 설명"
}