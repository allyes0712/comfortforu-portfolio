# Context Composition Pipeline 개편 계획

## 1. 배경

기존 Composition pipeline은 atomic worry pair A/B를 입력으로 받아
두 context가 새로운 고민을 만들 수 있는지 LLM Judge가 먼저 예측했다.

기존 구조:

A + B
→ Pair-level Composition Judge
→ score 2 pair만 accepted
→ graph grouping
→ multi-context worry generation

Pilot annotation 결과 다음 문제가 확인되었다.

### 1.1 Composition Judge의 낮은 strong recall

Human Composition strong과 Judge strong 사이의 recall이 충분히 높지 않았다.

특히 다음 유형에서 false negative가 발생했다.

- 동일 대상이지만 서로 다른 제약을 가진 context
- 동일 사건에 대한 서로 다른 평가/사회적 반응
- 동일 목표에서 시간·체력 등 서로 다른 resource constraint
- 구체적인 실패 경험과 해당 실패를 해석하는 구조적/사회적 context

Judge가 같은 주제나 사건을 공유한다는 이유로
이들을 redundancy로 과도하게 판단하는 경향이 있었다.

### 1.2 Pair-level composability는 추상적인 판단

Human annotation에서도

"이 두 context에서 새로운 고민이 만들어질 수 있는가?"

를 실제 생성 결과 없이 판단해야 하기 때문에
판정 자체가 추상적이다.

### 1.3 실제 연구 목적과 간접적임

최종 관심 대상은

"이 pair가 composable할 것으로 예상되는가?"

가 아니라

"실제로 A+B를 바탕으로 유용한 새로운 worry C를 만들 수 있는가?"

이다.

따라서 Composition을 pair-level prediction 문제가 아니라
generation realizability 문제로 재정의한다.

---

# 2. 개편 핵심

## Temporal과 Composition pipeline을 분리한다

### Temporal

기존 pair-level Judge 방식을 유지한다.

Atomic pair
→ Temporal Judge
→ Temporal Graph
→ Group
→ Temporal sequence generation

### Composition

Generate-and-filter 방식으로 변경한다.

Atomic pair
→ Broad candidate retrieval
→ Multi-context C generation
→ Generated-C Judge
→ Accepted composition pair
→ 필요 시 bundle/group 확장

두 pipeline은 같은 구조를 강제하지 않는다.

---

# 3. 새로운 Composition 정의

Composition은 다음 질문으로 정의한다.

> A와 B가 각각 서로 대체할 수 없는 정보를 제공하고,
> 실제로 생성된 새로운 worry C가
> 두 정보를 함께 사용해야 성립하는가?

핵심은 "새로운 고민이 생겼는가" 자체가 아니다.

Temporal progression에서도 새로운 고민은 자연스럽게 생길 수 있다.

Composition의 핵심은:

joint contextual dependency

이다.

즉:

A only → C의 핵심 tension 불충분
B only → C의 핵심 tension 불충분
A + B → C의 핵심 tension 충분

인 경우를 strong composition으로 본다.

---

# 4. Stage 1 — Candidate Pair Retrieval

초기 pilot에서는 10 persona × 13 worries의
전체 780 pair를 그대로 사용할 수 있다.

현재 규모에서는 embedding threshold를 강제할 필요가 없다.

향후 규모 확대 시 embedding은
명백하게 무관한 pair를 제거하기 위한 retrieval signal로 사용한다.

Embedding similarity는 최종 composition 판정 기준으로 사용하지 않는다.

---

# 5. Stage 2 — Candidate Generation

각 pair A/B마다 stochastic generation을 수행한다.

권장 초기 설정:

n_candidates = 3
temperature = 0.8 ~ 1.0

각 generation은 독립적으로 수행한다.

출력:

- trigger
- current_worry C
- generation trace

예:

A + B

→ C_1
→ C_2
→ C_3

---

# 6. Generator의 역할

Generator는 A+B를 단순 concat하지 않는다.

구조:

Past Context A
Past Context B
↓
새로운 현실적 Trigger
↓
A/B가 현재 선택에 함께 작용
↓
Emergent Current Worry C

A와 B 사이의 직접적인 인과를 억지로 생성하지 않는다.

A/B에 없는 중요한 persona fact는 생성하지 않는다.

---

# 7. Stage 3 — Generated-C Evaluation

각 C에 별도 Generation Quality Judge를 적용한다.

평가 dimension:

1. Context A utilization
2. Context B utilization
3. Joint dependency
4. Emergence
5. Non-recap
6. Groundedness
7. Unsupported causality
8. Trigger plausibility
9. Naturalness

---

# 8. Strong Composition 기준

권장 초기 strong 기준:

context_a_utilization = 2
context_b_utilization = 2
joint_dependency = 2
emergence = 2
recap_failure = false
unsupported_major_fact = false
unsupported_causality = false
trigger_plausibility >= 1
naturalness >= 1

단 threshold는 Human calibration 이후 조정한다.

---

# 9. Pair-level Realizability

Pair 자체의 최종 composition quality는
pre-generation Judge score가 아니라
실제 generation 결과를 기반으로 정의한다.

예:

3개 생성 중:

C1 PASS
C2 PASS
C3 FAIL

이면:

generated_count = 3
valid_count = 2
realizable = true
robustness = 0.667

주요 pair-level metric:

## Realizability

valid C가 최소 하나 이상 존재하는가?

## Robustness

valid_count / generated_count

## Best quality

해당 pair에서 생성된 C 중 최고 quality

---

# 10. Pair Quality 예시

### High realizability / High robustness

3/3 valid

→ 매우 좋은 composition seed

### High realizability / Low robustness

1/3 valid

→ composition 가능성은 있으나 generation이 불안정

### Not realizable

0/3 valid

→ 현재 generator 기준으로 유용한 composition을 만들기 어려움

---

# 11. Stage 4 — Human Calibration

Pair 자체가 아니라 실제 생성물 A/B/C를 사람이 평가한다.

초기 calibration:

약 30 generated C

예:

15 pairs × 2 candidates = 30 samples

샘플은 기존 pair-level Judge 기준:

- old Composition 0
- old Composition 1
- old Composition 2

및 embedding:

- low
- mid
- high

를 골고루 포함한다.

---

# 12. Human Annotation Rubric

사람에게 다음을 제공한다.

Context A
Context B
Trigger
Generated C

숨기는 정보:

- old Composition Judge
- Generated-C Judge
- embedding similarity

평가:

## A utilization

0 / 1 / 2

## B utilization

0 / 1 / 2

## Joint dependency

0 / 1 / 2

## Emergence

0 / 1 / 2

## Grounded / natural

0 / 1 / 2

## Overall usable

YES / NO

---

# 13. Judge Reliability

Generated-C Judge와 Human을 비교한다.

dimension별:

- Exact agreement
- Weighted Cohen's Kappa
- Spearman correlation

Overall usable:

- Precision
- Recall
- F1

특히 최종 synthetic data filtering에서는
precision을 중요하게 본다.

---

# 14. Old Pair Judge와 비교

기존 Pair-level Composition Judge가
실제 C generation 성공을 얼마나 예측했는지도 분석한다.

예:

P(valid C | old score=0)
P(valid C | old score=1)
P(valid C | old score=2)

이 결과가 중요하다.

### Case A

old score=0에서도 valid C가 많이 발생

→ 기존 Pair Judge가 discovery bottleneck

### Case B

old score=2인데 valid C가 잘 생성되지 않음

→ pair-level composability prediction이 실제 generation quality를 잘 설명하지 못함

### Case C

old score와 realizability가 강하게 연관

→ Pair Judge를 향후 cheap pre-filter로 재사용 가능

기존 Judge는 바로 폐기하지 않고
실제 generation 결과에 따라 역할을 재평가한다.

---

# 15. Embedding 분석

최종적으로 pair를 다음 두 집단으로 나눈다.

Realizable pair
vs
Non-realizable pair

그리고 embedding similarity 분포를 비교한다.

분석:

similarity
× realizability

similarity
× robustness

similarity
× best generation quality

목표는 composition을 similarity로 직접 판정하는 것이 아니다.

향후 대량 실행 시
LLM generation을 할 필요가 없는 명백한 negative pair를 제거하는
candidate retrieval policy를 찾는 것이다.

---

# 16. Embedding Threshold 결정

Human 및 generation 결과를 기반으로 결정한다.

중요 기준:

Realizable pair recall을 충분히 유지해야 한다.

예:

realizable pair의 95~98%를 유지하면서
가장 많은 negative pair를 제거하는 threshold

를 candidate로 검토한다.

Threshold뿐 아니라 다음을 비교한다.

- global threshold
- top-k
- threshold OR top-k

Composition은 중간 similarity에서 좋은 pair가 많을 가능성이 있으므로
단순 high-similarity retrieval을 가정하지 않는다.

---

# 17. Composition Grouping 개편

기존:

strong pair graph
→ connected component
→ 최대 5개 group

방식은 Composition에는 기본값으로 사용하지 않는다.

Composition의 기본 단위는 먼저 2-context pair로 둔다.

A + B
→ valid C

가 실제로 확인된 뒤 확장한다.

---

# 18. Multi-context Bundle 확장

2-context composition이 안정적으로 동작한 이후
3-context 이상을 별도 실험한다.

가능한 방식:

A + B
→ valid emergent context C_AB

이후:

C_AB + Context C
→ new emergent worry

또는:

A/B/C 전체를 넣고
bundle-level generation 후 평가한다.

Graph transitivity:

A-B valid
B-C valid

라고 해서

A+B+C가 자동으로 valid composition이라고 가정하지 않는다.

---

# 19. Temporal Pipeline

Temporal은 Composition 개편과 별도로 유지한다.

현재 annotation에서 Temporal Judge는
score >= 1을 broad candidate로 사용할 경우
높은 candidate recall을 보였다.

따라서:

Atomic pair
→ Temporal Judge
→ score >= 1 candidate
→ Temporal graph
→ Group-level coherence
→ Temporal sequence generation

구조를 유지한다.

Strong/weak 관계는 grouping/calibration 결과에 따라 조정한다.

---

# 20. Temporal × Composition 관계

두 축은 mutually exclusive하지 않다.

Pair가:

Temporal high
Composition high

일 수도 있다.

하지만 두 축의 질문은 다르다.

Temporal:

A와 B가 시간적 상태/사건 progression으로 이어지는가?

Composition:

생성된 C가 A와 B 각각의 서로 대체할 수 없는 정보에
jointly 의존하는가?

Temporal progression 자체가 새로운 고민을 만들 수 있으므로
"새로운 고민이 생기는가"는 Composition 정의로 사용하지 않는다.

---

# 21. 최종 Pipeline

## Temporal

Atomic worries
↓
Embedding / pair candidates
↓
Temporal Judge
↓
Temporal Graph
↓
Temporal Group
↓
Sequential generation
↓
Temporal quality evaluation


## Composition

Atomic worries
↓
Broad pair candidates
↓
Generate C × K
↓
Generated-C Judge
↓
Human-calibrated filter
↓
Realizable Composition Pair
↓
필요하면 multi-context bundle 확장

---

# 22. 다음 Pilot

다음 실험은 기존 780 pair 전체를 바로 대량 생성하지 않는다.

우선 기존 annotation 결과를 이용해
정보량이 높은 pair를 선택한다.

권장:

- Human 2 / Old Judge 0
- Human 2 / Old Judge 1
- Human 0~1 / Old Judge 2
- similarity low / mid / high

약 15~20 pair.

각 pair당 3개의 C 생성.

총:

45~60 generated C

Generated-C Judge 적용 후
30개 정도를 Human annotation한다.

---

# 23. 판단 기준

Pilot 이후 다음 질문에 답한다.

1. Pair Judge 0에서도 valid C가 실제로 생성되는가?
2. Pair Judge 2가 실제 generation success를 잘 예측하는가?
3. Generated-C Judge는 Human과 충분히 일치하는가?
4. 높은 temperature가 diversity를 늘리면서 groundedness를 지나치게 해치지는 않는가?
5. valid C는 실제로 A/B joint dependency를 갖는가?
6. 생성 실패는 어떤 유형이 가장 많은가?

주요 failure type:

- simple recap
- one-context-only
- unsupported causality
- unsupported major fact
- artificial trigger
- no genuine new tension
- unnatural synthetic wording

---

# 24. Scale-up 조건

다음 조건이 만족되면 대량 생성으로 확장한다.

- Generated-C Judge precision 충분
- Human agreement 충분
- valid-C rate가 실용적인 수준
- one-context-only 비율 낮음
- recap failure 낮음
- unsupported fact 낮음
- trigger plausibility 양호

이후 전체 persona corpus에서
broad pair retrieval → generate-and-filter를 수행한다.

---

# 25. 핵심 개편 요약

기존 질문:

"이 두 context는 composable한가?"

개편 질문:

"이 두 context에서 실제로 joint-dependent한 좋은 worry C를 만들 수 있는가?"

따라서 Composition의 최종 ground truth는
pair-level prediction이 아니라
실제 생성된 C의 품질과 realizability로 정의한다.
