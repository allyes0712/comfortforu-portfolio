# Future Event Generation v3

## 1. 목적

WP=2 production gate, WP=1 one-shot regeneration, trigger_sufficiency를 검증한다.

## 2. Core table

| metric | MEMORY_CONTINUATION | PERSONA_EVENT |
|---|---:|---:|
| generated_triggers | 30 | 45 |
| original_wp2_rate | 1.0 | 1.0 |
| original_wp1_rate | 0.0 | 0.0 |
| regeneration_attempted | 0 | 0 |
| regeneration_wp2_success_rate | None | None |
| final_accepted_trigger_rate | 1.0 | 1.0 |
| high_quality_trigger_rate | 0.26666666666666666 | 0.9111111111111111 |
| c_overall_valid_rate | 1.0 | 1.0 |
| c_high_quality_rate | 0.9 | 0.9333333333333333 |
| mean_trigger_sufficiency | 2.0 | 1.9777777777777779 |
| mean_personalization | 2.0 | 2.0 |
| mean_emergence | 1.9 | 1.9333333333333333 |
| situation_neither_rate | 0.4 | 0.6 |

## 3. WP regeneration

- original WP=0: N=0, regenerated=0, accepted=0, C high-quality=0
- original WP=1: N=0, regenerated=0, accepted=0, C high-quality=0
- original WP=2: N=75, regenerated=0, accepted=75, C high-quality=69

## 4. Trigger sufficiency diagnostics

- sufficiency=2: 74
- sufficiency=1: 1
- sufficiency=0: 0

## 5. Persona field usage

| field | count | percentage |
|---|---:|---:|
| 가족 | 27 | 0.6 |
| 친구 | 4 | 0.08888888888888889 |
| 직업 | 3 | 0.06666666666666667 |
| 생활패턴 | 3 | 0.06666666666666667 |
| 목표 | 3 | 0.06666666666666667 |
| 취미 | 2 | 0.044444444444444446 |
| 지역 | 2 | 0.044444444444444446 |
| 기타 | 1 | 0.022222222222222223 |

## 6. Existing v2 PERSONA vs NOVEL post-hoc

- PERSONA within similarity: 0.4126766397497554
- NOVEL within similarity: 0.46316715199589265
- between similarity: 0.41912580975004066
- between difference smaller than within variation: True
- WP PERSONA/NOVEL: 1.6666666666666667 / 1.5333333333333334
- personalization PERSONA/NOVEL: 1.8666666666666667 / 2.0

## 7. Examples

### MEMORY_CONTINUATION
- `020b2be26f841b78:MEMORY_CONTINUATION:c1:C` 평소 관심 있게 지켜보던 교육 컨설팅 관련 온라인 세미나의 커리큘럼 공고를 확인한다. → 관심 있던 교육 컨설팅 세미나 커리큘럼을 봤는데, 내용을 보니 정말 배우고 싶은 것들이 가득하네요. 그런데 막상 이걸 시작하려니 지금의 안정적인 직무 환경을 뒤로하고 도전할 수 있을지, 꿈과 현실 사이에서 또 마음이 복잡해져요.
- `020b2be26f841b78:MEMORY_CONTINUATION:c2:C` 평소처럼 사무실 책상에 앉아 밀린 도매 시장 수치 보고서를 정리하던 중, 대학원 시절 지도 교수님으로부터 메시지가 도착했다. → 교수님 메시지를 보니까 마음이 참 묘하네요... 지금 하는 조사 업무도 나쁘지 않고 안정적이긴 한데, 한편으로는 제가 정말 하고 싶었던 교육 전공을 살린 컨설팅 일을 시작한다면 과연 지금의 이 안정적인 삶을 포기할 수 있을지 확신이 안 서요. 꿈꾸던 모습과 현실 사이에서 자꾸 갈피를 못 잡는 기분이라 마음이 참 복잡합니다.
- `792d2178fd129077:MEMORY_CONTINUATION:c2:C` 차기 업무 프로세스 회의 → 곧 차기 업무 프로세스 회의가 있는데, 제가 새로 만든 리포트 양식이 지난번 직무 역량 평가에서 통과를 못 했던 상태라 너무 긴장돼요. 이번 회의에서 다시 이 양식을 제안해도 될지, 아니면 그냥 기존 방식대로 가야 할지 모르겠어요. 제 의도가 잘 전달되지 않을까 봐 걱정이에요.

### PERSONA_EVENT
- `020b2be26f841b78:PERSONA_EVENT:c1:C` 조사 보고서를 마무리하던 중, 평소 신뢰하던 직장 상사가 은지 씨에게 교육학 전공을 활용한 새로운 사내 직무 교육 프로그램의 초안을 설계해달라는 프로젝트를 제안한다. → 상사님이 제안해 주신 교육 프로그램 설계 건을 듣고 나니까 마음이 더 복잡해지네요. 사실 제가 전공을 살려 컨설팅 쪽으로 가고 싶다는 생각을 늘 해왔거든요. 그런데 막상 이렇게 기회가 올 것 같으니, 지금의 안정적인 직무를 내려놓고 새로운 도전을 하는 게 맞는지 확신이 안 서요. 꿈꾸던 모습과 현재의 안정 사이에서 갈피를 못 잡겠어요.
- `020b2be26f841b78:PERSONA_EVENT:c2:C` 주말 오후, 거실 소파에서 휴식을 취하던 중 아이가 조심스럽게 다가와 방학 동안 진행할 특별 학습 캠프에 참여하고 싶다고 말한다. → 아이가 캠프 이야기를 꺼내니까 갑자기 머릿속이 복잡해지네요. 아이 교육에 신경 써주고 싶은 마음은 굴뚝같은데, 막상 이런 걸 챙기려고 하면 제가 지금 하고 있는 이 안정적인 일들을 놓치고 정말 원했던 교육 컨설팅 쪽으로 나아갈 용기가 있는지 다시 한번 고민하게 돼요. 아이의 성장을 돕는 일을 꿈꾸면서도, 정작 제 커리어의 변화를 결정하는 건 왜 이렇게 망설여지는 걸까요?
- `020b2be26f841b78:PERSONA_EVENT:c3:C` 주말 저녁, 거실 소파에서 혼자 휴식을 취하던 중 중학생 아이가 조심스럽게 다가와 최근 학교에서 진행하는 진로 심화 캠프 참여 여부를 묻는다. → 아이가 진로 문제로 물어보니까 갑자기 마음이 더 무거워지네... 아이한테는 멋진 꿈을 가지라고 말해주고 싶은데, 정작 나는 내 전공을 살린 컨설팅 일을 꿈꾸면서도 지금의 안정적인 삶을 놓게 될까 봐 확신이 안 서니까. 아이의 앞날을 조언해주려니 내 고민부터 해결이 안 된 것 같아서 마음이 복잡해.

### WP1 → WP2

### WP1 regeneration failure

### Sufficiency <=1
- `bb3c9930d00aeb01:PERSONA_EVENT:c3` 주말 오후, 동네 농구 코트에서 경기를 마친 후 집으로 돌아오던 길에 발견한 낯선 이웃의 안내문.

## 8. Recommendation

WP=2 gate와 regeneration 결과, blind human review를 기준으로 scale-up mix를 결정한다. NOVEL은 v2 post-hoc separation 근거가 약하면 별도 production taxonomy에서 제외한다.

## 9. WP cohort table

| original_worry_potential | N | regenerated | accepted | C high-quality |
|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 | 0 |
| 2 | 75 | 0 | 75 | 69 |

이번 표본에서는 worry-worthy generation instruction 이후 Judge가 모든 원본 Trigger에 WP=2를 주었다. 따라서 gate가 약한 Trigger를 실제로 제거한 효과와 regeneration 효과는 이 실행만으로 측정할 수 없다. v2에서는 WP=1이 14/45였으므로 generation instruction이 weak event를 줄였을 가능성은 있으나, generator와 Judge가 같은 모델이어서 score alignment 가능성도 함께 남는다.

## 10. Trigger sufficiency example

`bb3c9930d00aeb01:PERSONA_EVENT:c3:C`만 trigger_sufficiency=1이었다. Trigger는 “농구 후 귀가 중 발견한 낯선 이웃의 안내문”이었지만 C는 안내문 내용 없이 사회적 소속감과 독립출판의 의미 문제까지 확장했다. Judge는 이를 작은 심리적 비약으로 판정했다. 따라서 새 metric은 의도한 failure mode를 실제로 한 건 포착했지만, 74/75가 2점이라 구분력은 human calibration이 더 필요하다.

## 11. Persona diversity limitation

- pair당 고유 event domain: 1.67/3
- pair 내 Trigger embedding similarity: 0.588
- pair 내 C embedding similarity: 0.615
- trigger collapse pair rate: 13.3%
- pair당 고유 generated situation: 2.27/3

Persona field는 가족 27/45(60%), 친구 4, 직업 3, 생활패턴 3, 목표 3, 취미 2, 지역 2, 기타 1이었다. 기존 취미 편중은 줄었지만 가족 편중으로 이동했다. 단일 PERSONA_EVENT taxonomy로도 situation diversity는 만들었으나 field-balanced sampling 없이 충분히 넓은 life diversity가 자동으로 나오지는 않았다.

## 12. Final recommendation

- Production taxonomy는 MEMORY_CONTINUATION과 PERSONA_EVENT 두 축으로 유지한다.
- 기존 v2 PERSONA/NOVEL between similarity 0.419는 PERSONA within 0.413 및 NOVEL within 0.463 사이에 있어 별도 NOVEL discrete taxonomy를 지지하지 않는다.
- 초기 scale-up mix는 MEMORY 40%, PERSONA 60%를 권장하되 PERSONA 내부를 가족/직업/친구/취미/생활/목표 quota로 나눈다.
- WP=1 regeneration은 관측 표본이 없으므로 다음 calibration에서는 v2 WP=1 trigger를 고정 입력으로 재사용해 별도 검증한다.
