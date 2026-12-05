````md
# Temporal Continuity × Context Composability 평가·분석 계획

## 1. 목적

동일 persona에 대해 생성된 여러 atomic worry pair가 다음 두 관점에서 얼마나 유의미하게 연결될 수 있는지 평가한다.

1. **Temporal Continuity**
   - 두 context가 동일한 life thread의 서로 다른 시점으로 자연스럽게 이어질 수 있는가?

2. **Context Composability**
   - 두 context가 함께 축적된 상태에서 새로운 trigger가 발생했을 때,
     두 context의 상호작용으로 새로운 worry / conflict / decision이 발생할 수 있는가?

두 축은 독립적으로 평가한다.

최종 목적은 각각을 다음 데이터 생성에 활용하는 것이다.

```text
Temporal Continuity
→ sequential / longitudinal thread 생성

Context Composability
→ multi-context emergent worry 생성
````

---

# 2. 핵심 가설

## H1. Temporal Continuity

semantic similarity가 높은 pair일수록 temporal continuity도 높아지는 경향이 있을 것이다.

단, 높은 similarity가 단순 paraphrase일 수도 있으므로 similarity만으로 temporal relation을 결정하지 않는다.

---

## H2. Context Composability

Composability는 단순 similarity와 선형 관계가 아닐 수 있다.

예상:

```text
Similarity 너무 낮음
→ 공통 맥락이 없어 composition 어려움

Similarity 중간
→ 서로 다른 정보 + 연결 가능한 anchor
→ composition 가능성이 높을 수 있음

Similarity 너무 높음
→ 같은 고민 반복 / redundancy
→ 새로운 emergent worry 생성 가치 감소
```

실제 관계는 pilot 결과로 확인한다.

---

## H3. 두 축은 서로 다른 정보를 제공한다

예:

```text
이직 고민
→ 면접 준비
```

Temporal Continuity: 높음
Context Composability: 상대적으로 낮을 수 있음

반면:

```text
수국 관리 고민
+
남편과 수국 이야기를 제외하면 대화가 줄어든 관계 고민
```

Temporal Continuity: 낮거나 중간
Context Composability: 높음

따라서 두 score를 하나로 합치지 않고 별도로 유지한다.

---

# 3. Pilot Dataset

## 3.1 Persona

10명의 persona를 고정한다.

가능하면 다음 특성이 다양하도록 한다.

* age
* sex
* occupation
* family type
* region

---

## 3.2 Atomic worries

각 persona에 대해 13개 Situation별 atomic worry를 생성한다.

```text
10 personas
× 13 worries
= 130 atomic worries
```

각 persona 내부에서 모든 pair를 만든다.

```text
13 × 12 / 2
= 78 pairs / persona
```

전체:

```text
78 × 10
= 780 pairs
```

---

# 4. Stage 1 — Embedding Similarity

모든 pair에 대해 worry 원문 embedding cosine similarity를 계산한다.

Grouping/Judge 입력에는 다음 metadata를 사용하지 않는다.

* target Situation
* predicted Situation
* Emotion
* demographic label

입력은 기본적으로:

```text
WORRY A
WORRY B
```

만 사용한다.

---

## 4.1 저장 항목

```json
{
  "persona_id": "...",
  "pair_id": "...",
  "worry_a": "...",
  "worry_b": "...",
  "similarity": 0.0
}
```

---

## 4.2 분포 확인

전체 similarity distribution:

```text
min
p10
p25
median
p75
p90
max
```

persona별 분포도 함께 확인한다.

이 단계에서는 threshold를 확정하지 않는다.

---

# 5. Stage 2 — Temporal Continuity Judge

모든 pilot pair 또는 충분히 넓은 candidate pair에 Temporal Judge를 적용한다.

핵심 질문:

> 두 context가 동일 사용자의 하나의 life thread에서 서로 다른 시점의 사건/상태로 자연스럽게 이어질 수 있는가?

---

## 5.1 출력

```json
{
  "temporal_score": 0,
  "relation": "NONE",
  "direction": "NONE",
  "bridge_requirement": "HIGH",
  "shared_context": null,
  "contradiction": false,
  "confidence": 0.0,
  "reason": "..."
}
```

---

## 5.2 Score

```text
2 = STRONG
1 = POSSIBLE / WEAK
0 = NONE
```

---

## 5.3 Relation

```text
SAME_STATE
PROGRESSION
CAUSAL
SHARED_CONTEXT
NONE
```

Temporal dataset 생성에서는 주로:

```text
SAME_STATE
PROGRESSION
CAUSAL
```

을 strong edge 후보로 본다.

---

# 6. Stage 3 — Context Composability Judge

동일한 pair에 별도의 Composition Judge를 적용한다.

Temporal Judge 결과를 Composition Judge에게 제공하지 않는다.

핵심 질문:

> A와 B라는 context가 사용자에게 축적되어 있을 때,
> 이후 현실적인 trigger가 발생하면
> 두 context가 함께 영향을 미쳐
> A 또는 B 하나만으로는 충분히 만들어지기 어려운
> 새로운 worry / conflict / decision을 만들 수 있는가?

---

## 6.1 출력

```json
{
  "composition_score": 0,
  "interaction_type": "NONE",
  "shared_anchor": null,
  "redundancy": "LOW",
  "bridge_requirement": "HIGH",
  "contradiction": false,
  "emergent_worry_possible": false,
  "proposed_trigger": null,
  "example_emergent_worry": null,
  "ablation": {
    "a_only_sufficient": false,
    "b_only_sufficient": false,
    "both_needed": false
  },
  "confidence": 0.0,
  "reason": "..."
}
```

---

## 6.2 Score

```text
2 = STRONG COMPOSITION
1 = POSSIBLE / WEAK
0 = NONE
```

---

## 6.3 핵심 조건

강한 composition은 다음을 만족해야 한다.

```text
A와 B가 서로 다른 정보 제공
+
현실적인 trigger로 상호작용 가능
+
A only로는 부족
+
B only로도 부족
+
A+B가 있어야 새로운 tension이 성립
```

즉 단순 concat:

```text
"A도 힘들고 B도 힘들다"
```

는 strong composition으로 보지 않는다.

---

# 7. Stage 4 — Joint Analysis

두 Judge 결과를 pair 단위로 결합한다.

예:

| Pair | Temporal | Composition |
| ---- | -------: | ----------: |
| A-B  |        2 |           0 |
| A-C  |        2 |           2 |
| A-D  |        0 |           2 |
| A-E  |        0 |           0 |

---

## 7.1 4개 주요 영역

```text
                     Composition
                  Low          High

Temporal High     Q1           Q2

Temporal Low      Q3           Q4
```

### Q1 — Temporal High / Composition Low

전형적인 sequential thread.

예:

```text
이직 고민
→ 지원
→ 면접
```

활용:

```text
Temporal sequence generation
```

---

### Q2 — Temporal High / Composition High

시간적으로 연결되면서 context interaction도 풍부함.

가장 풍부한 Long-term Memory seed 후보.

활용:

```text
Temporal progression
+
Emergent multi-context worry
```

---

### Q3 — Temporal Low / Composition Low

연결 가치가 낮음.

기본적으로 사용하지 않는다.

---

### Q4 — Temporal Low / Composition High

중요한 composition 후보.

같은 사건 흐름은 아니지만,
context가 축적되었을 때 새로운 worry를 만들 수 있다.

예:

```text
돌봄 책임
+
자기 삶을 놓쳤다는 고민
+
새로운 만남 trigger

→ 이제라도 관계를 시작해도 되는가?
```

활용:

```text
Emergent multi-context worry generation
```

---

# 8. Stage 5 — Human Calibration

Judge 결과를 바로 신뢰하지 않고 소규모 human annotation을 수행한다.

초기 목표:

```text
30 pairs
```

필요한 경우 문제 유형 중심으로 20개 추가.

최대:

```text
약 50 pairs
```

정도로 제한한다.

---

## 8.1 Sampling

완전 random sampling만 사용하지 않는다.

Embedding similarity 기준으로 나눈다.

예:

```text
Very Low
Low
Mid
High
Very High
```

각 구간에서 일정 수를 샘플링한다.

또한 다음 challenging pair가 포함되도록 한다.

```text
high similarity + low Judge score
low similarity + high Judge score

Temporal high + Composition low
Temporal low + Composition high
```

---

# 9. Human Annotation

Annotator에게 다음 정보만 제공한다.

```text
WORRY A
WORRY B
```

숨기는 정보:

```text
embedding similarity
Temporal Judge result
Composition Judge result
Situation
Emotion
```

---

## 9.1 Human Temporal

질문:

> 두 고민이 같은 사용자의 하나의 life thread에서
> 서로 다른 시점으로 자연스럽게 이어질 수 있는가?

```text
2 = 자연스럽게 연결 가능
1 = 가능하지만 약함
0 = 별개의 thread
```

---

## 9.2 Human Composition

질문:

> 두 context가 함께 축적된 상태에서
> 현실적인 새로운 사건이 발생하면,
> 두 context를 모두 사용해야 성립하는 새로운 고민이나 갈등을
> 자연스럽게 만들 수 있는가?

```text
2 = 강하게 가능
1 = 어느 정도 가능
0 = 결합 가치 없음
```

---

# 10. Judge Reliability

두 Judge를 각각 human annotation과 비교한다.

```text
Temporal Judge
↔ Human Temporal

Composition Judge
↔ Human Composition
```

둘을 합친 하나의 score는 만들지 않는다.

---

## 10.1 평가 지표

0/1/2 ordinal score이므로 다음을 본다.

```text
Exact agreement
Within-1 agreement
Weighted Cohen's Kappa
Spearman correlation
```

추가로 실제 사용 시 binary selection이 필요하면:

```text
score == 2
→ positive
```

로 두고:

```text
Precision
Recall
F1
```

도 계산한다.

---

## 10.2 중요 오류

### Temporal False Positive

Human은 temporal relation이 없다고 보는데 Judge가 strong edge라고 판단.

문제:

```text
서로 다른 life thread가 graph에서 연결됨
```

---

### Composition False Positive

Human은 emergent context interaction이 없다고 보는데 Judge가 strong composition이라고 판단.

문제:

```text
억지 trigger
단순 concat
hallucinated relationship
```

이런 synthetic sample이 만들어질 수 있다.

두 경우 모두 **precision을 중요하게 본다.**

---

# 11. Stage 6 — Embedding Threshold Calibration

Embedding threshold는 Judge 검증 이후 정한다.

순서:

```text
Human annotation
↓
Judge reliability 확인
↓
Positive pair 정의
↓
Positive / Negative similarity distribution 비교
↓
Candidate retrieval policy 결정
```

---

# 12. Temporal Embedding Analysis

다음을 확인한다.

```text
similarity
vs
Human Temporal score
```

예상:

```text
similarity 증가
→ temporal relation 증가 가능
```

하지만 paraphrase/SAME_STATE 효과를 별도로 확인한다.

---

## 12.1 Temporal candidate threshold

목표는 최종 classification이 아니라 candidate recall이다.

예:

```text
Human Temporal = 2 pair의
95~98% 이상을 유지하는 threshold
```

를 찾는다.

---

# 13. Composition Embedding Analysis

다음을 별도로 확인한다.

```text
similarity
vs
Human Composition score
```

특히 nonlinear pattern 여부를 본다.

가능한 패턴:

```text
low sim
→ unrelated

mid sim
→ high composability

very high sim
→ redundant
```

---

## 13.1 Redundancy와 함께 분석

```text
similarity
× redundancy
× composition_score
```

를 함께 본다.

예:

```text
high similarity
+ HIGH redundancy
+ low composition

mid similarity
+ LOW redundancy
+ high composition
```

같은 패턴이 존재하는지 확인한다.

---

# 14. Candidate Retrieval Policy 비교

각 축에서 다음 방식을 비교한다.

### Policy A

```text
similarity >= threshold
```

### Policy B

```text
node-wise top-k
```

### Policy C

```text
threshold OR top-k
```

Composition은 결과에 따라:

```text
lower_similarity <= similarity <= upper_similarity
```

같은 band-pass candidate 정책도 실험할 수 있다.

단 annotation 결과를 보기 전에 이를 가정하지 않는다.

---

## 14.1 비교 지표

```text
Positive candidate recall
Candidate reduction rate
LLM Judge call reduction
Persona coverage
```

Embedding stage에서는 recall을 우선한다.

Judge가 이후 precision을 확보한다.

---

# 15. Stage 7 — 두 Graph 생성

Judge validation과 retrieval calibration 이후 두 graph를 별도로 만든다.

---

## 15.1 Temporal Graph

```text
Node
= atomic worry

Edge
= strong Temporal relation
```

주요 edge:

```text
Temporal score = 2
```

필요하면 일부 score=1을 weak edge metadata로 보존한다.

활용:

```text
sequential temporal thread generation
```

---

## 15.2 Composition Graph

```text
Node
= atomic context

Edge
= strong Context Composability
```

주요 edge:

```text
Composition score = 2
redundancy != HIGH
contradiction = false
both_needed = true
```

활용:

```text
multi-context bundle generation
→ trigger generation
→ emergent worry generation
```

---

# 16. Stage 8 — Generation Pilot

Judge/Graph 품질을 먼저 확인한 후 generation을 수행한다.

처음부터 전체 데이터를 생성하지 않는다.

10 personas만 사용한다.

---

# 17. Temporal Generation Evaluation

Temporal Graph에서 3~5개의 compatible context를 선택한다.

생성 목표:

```text
T1 context
↓
T2 progression
↓
T3 state change
↓
T4 result
...
```

평가:

```text
Coherence
Temporal progression
Groundedness
Naturalness
State change
Memory usefulness
```

---

# 18. Composition Generation Evaluation

Composition Graph의 strong pair/group을 사용한다.

구조:

```text
Past Context A
Past Context B
↓
Realistic Trigger
↓
Emergent Worry
```

---

## 18.1 핵심 검증 — Ablation

최종 emergent worry C에 대해:

```text
A → C
B → C
A+B → C
```

를 비교한다.

좋은 multi-context sample은:

```text
A only
→ 충분하지 않음

B only
→ 충분하지 않음

A + B
→ 자연스럽게 설명됨
```

이어야 한다.

즉:

```text
both_needed = true
```

가 핵심 조건이다.

---

# 19. Composition Generation Quality

다음 항목을 평가한다.

```text
Context utilization
Emergence
Trigger plausibility
Groundedness
Non-redundancy
Natural worry quality
```

특히 다음 실패를 찾는다.

```text
단순 A+B concat
A만 사용하고 B 무시
B만 사용하고 A 무시
trigger가 너무 작위적
새로운 핵심 persona fact hallucination
```

---

# 20. Pilot Review UI

10 persona 결과를 HTML에서 단계별로 확인한다.

persona 선택 후:

```text
1. Atomic worries

2. Pairwise embedding similarity

3. Temporal Judge
   - score
   - relation
   - direction
   - reason

4. Composition Judge
   - score
   - interaction type
   - trigger
   - emergent worry example
   - ablation

5. Human annotation

6. Judge ↔ Human comparison

7. Temporal Graph

8. Composition Graph

9. Generated temporal sequences

10. Generated emergent worries
```

---

# 21. 주요 분석표

## 21.1 Pair-level

| Pair | Sim | Temporal Human | Temporal Judge | Composition Human | Composition Judge |
| ---- | --: | -------------: | -------------: | ----------------: | ----------------: |

---

## 21.2 Quadrant distribution

| Temporal | Composition | Count | Ratio |
| -------- | ----------- | ----: | ----: |
| High     | High        |       |       |
| High     | Low         |       |       |
| Low      | High        |       |       |
| Low      | Low         |       |       |

---

## 21.3 Similarity relation

```text
Similarity bin
× Temporal positive rate

Similarity bin
× Composition positive rate

Similarity bin
× Redundancy
```

---

# 22. Scale-up 기준

## Temporal Judge

* Human agreement이 충분함
* Strong-edge precision이 충분함
* False positive edge가 적음

## Composition Judge

* Human agreement이 충분함
* `score=2` pair에서 실제 emergent worry 생성이 가능함
* both-needed 조건이 자주 만족됨
* 억지 trigger 비율이 낮음

## Embedding retrieval

* positive pair recall이 충분함
* 전체 Judge call 수를 의미 있게 줄일 수 있음

## Generation

* Temporal sequence 자연스러움
* Emergent worry가 단순 concat이 아님
* unsupported major fact 발생률 낮음

위 조건이 만족되면 전체 persona dataset으로 확장한다.

---

# 23. 최종 Pipeline

```text
Same-persona atomic worries
            ↓
     Embedding similarity
            ↓
   Candidate pair retrieval
        ↙           ↘
Temporal Judge   Composition Judge
      ↓                 ↓
Temporal Graph    Composition Graph
      ↓                 ↓
Sequential        Multi-context
Generation        Generation
      ↓                 ↓
Temporal events   Context A + B
                  + trigger
                      ↓
                 Emergent worry
```

---

# 24. 핵심 원칙

1. Temporal Continuity와 Context Composability를 하나의 개념으로 합치지 않는다.
2. 각 목적에 맞는 별도의 Judge prompt를 사용한다.
3. Judge score는 human annotation으로 먼저 calibration한다.
4. Embedding threshold는 annotation 결과 이후 결정한다.
5. Embedding은 최종 판정기가 아니라 candidate retrieval 용도다.
6. Temporal에서는 같은 life thread의 progression을 본다.
7. Composition에서는 서로 다른 context가 만들어내는 emergent conflict를 본다.
8. 높은 semantic similarity가 항상 좋은 composition을 의미하지 않는다.
9. Multi-context generation은 단순 context concat이 아니다.
10. 최종 emergent worry는 가능하면 A+B 모두가 있어야 성립해야 한다.
11. 10-persona pilot에서 pair → judge → graph → generation까지 단계별 품질을 확인한 후 대량화한다.

## 25. Composition 본문과 source trace 분리

Composition 결과의 `emergent_worry`는 A/B를 요약하거나 활용 관계를 해설하는
본문이 아니다. A/B는 과거 context이고, 본문은 새로운 trigger가 발생한 현재 시점의
사용자 발화 C만 포함한다.

Source 활용 근거는 `context_dependency.context_a_used`,
`context_dependency.context_b_used`, `context_dependency.both_needed`에만 기록한다.

Composition generation quality는 다음 축을 별도 metadata로 평가한다.

```text
emergence
both_needed
non_recap
groundedness
trigger_centrality
naturalness
recap_failure
```

`recap_failure=true`는 A/B 순차 재서술, 단순 병렬 결합, source 관계 해설 또는
source 활용을 증명하기 위한 과도한 본문 삽입을 뜻한다.

```
```
