# 고민 분석과 명언 추천 실험

고민에서 추출한 감정과 상황이 실제 명언 검색에 도움이 되는지, 작은 모델도 그 라벨을 재현할 수 있는지 실험했습니다. 검색 결과는 상위 후보의 적합도와 최종 위로 문장 두 단계에서 평가했습니다.

## 실험에서 구현까지

| 실험 주제 | 확인한 결과 | 보고서와 코드 |
| --- | --- | --- |
| 고민 생성과 라벨링 | 페르소나와 상황을 조합해 고민을 생성하고, 상황 맥락과 사건 단서를 바꾸며 입력 품질을 검토했습니다. 생성한 원문에서 요약·감정·상황을 별도로 추출했습니다. | [데이터 생성](data_pipeline/worry_generation/) · [맥락 조합 실험](data_pipeline/future_worry/context_composition_generation/run_context_generation_ablation.py) · [라벨 스키마](finetuning/src/worry_model/schema_v2.py) · [학습 설정](finetuning/configs/) |
| 라벨 설계의 타당성 | 합성 고민 100개에서 같은 명언 262개를 검색했습니다. 원문 유사도에 라벨 일치 점수를 더하자 상위 5개 중 Gemma 4 31B가 적합하다고 판정한 비율이 30.4%에서 40.4%로 올랐습니다. 후보 쌍 483개에서도 개별 라벨과 라벨 조합을 추가하자 평가 모델과 같은 명언을 고른 비율이 70.2%에서 79.5%로 높아졌습니다. | [라벨 정의](finetuning/src/worry_model/schema_v2.py) · [검색 실험 설계](retrieve_ML/ARCHITECTURE_EVALUATION.md) · [A/B 비교 코드](retrieve_ML/compare_retrieval_architectures.py) · [라벨 조합 비교 코드](retrieve_ML/train_label_cross.py) |
| 소형 모델 지식 증류 | Gemma 4 26B의 라벨로 E2B를 학습했습니다. 처음 보는 고민 52개에서 교사와의 일치율은 주 상황 55.8% → 84.6%, 주 감정 63.5% → 73.1%였습니다. 주 감정은 개선 폭의 95% 구간에 0이 포함됐습니다. | [증류 실험 보고서](finetuning/DISTILLATION_EVALUATION.md) · [학습·평가 코드](finetuning/distill_label_pilot.py) |
| 검색 방식 선택 | 명언 직접 검색(A), 라벨 점수 추가(B), 유사 고민의 승인 연결을 이용한 검색(C)을 같은 100개 합성 고민에서 비교했습니다. C의 NDCG@5는 0.5366, B는 0.3759였습니다. C는 후보와 점수식이 함께 바뀌었고, 상위 5개에 등장한 명언의 종류는 줄었습니다. | [실험 설계](retrieve_ML/ARCHITECTURE_EVALUATION.md) · [비교 코드](retrieve_ML/compare_retrieval_architectures.py) |
| 후보 재정렬과 위로 응답 | 명언 쌍 1,000개의 제시 순서를 바꿔 가며 평가하고, 판정이 일관된 483쌍으로 페르소나 단위 교차 검증을 했습니다. 세 방식이 추천한 후보로 위로 응답 90개를 만들어 사람이 읽어 본 결과, 학습 리랭커의 이점이 분명하지 않아 기존 점수식을 유지했습니다. | [선형 모델](retrieve_ML/train_label_cross.py) · [RankNet](retrieve_ML/train_ranknet.py) · [LambdaMART](retrieve_ML/train_lambdamart.py) · [응답 비교](generate_final_answer/run_comparison.py) · [사람 평가 분석](generate_final_answer/analyze_human_review.py) |
| Android 검색 인덱스 | 임베딩 인덱스를 ID 목록과 Float32 벡터로 내보냅니다. 매니페스트에는 차원·프롬프트·모델 해시가 기록됩니다. | [인덱스 생성](retrieve_emb/build_embeddinggemma_index.py) · [Android 번들 변환](retrieve_emb/export_android_index.py) |
| 고민편지 수신자 매칭 | 합성 편지 100통에서 코사인 유사도 기준을 0.61로 두자 기대 수신자에게 53통, 다른 수신자에게 3통이 연결됐고 44통은 미연결이었습니다. 기준을 0.60으로 낮추면 오연결만 3통 늘어 0.61을 채택했습니다. | [매칭 실험](../Android/server/README.md#구현-결과와-결정-사항) · [수신자 선택](../Android/server/mailbox.py) |
| 편지·답장 유해성 평가 | 합성 사례 118건에서 기대 판정과 일치한 건수는 E2B 86건, 31B 99건이었습니다. 31B도 보류가 필요했던 16건 모두에서 다른 판정을 내렸습니다. | [판정 기준](../Android/server/moderation/__init__.py) · [31B 평가 코드](../Android/server/moderation/evaluate_31b.py) |

## 최종 선택 경로

- Python의 `FinalWorryQuotePipeline.recommend`는 원문에서 요약·라벨을 얻습니다. `search_labeled`는 원문으로 유사 고민을 찾고, 요약으로 명언의 적용 상황과 유사도를 계산합니다. [파이프라인](retrieve/final_pipeline.py)
- `rank_safe_candidates`는 가까운 고민 50개의 승인 명언 ID를 합칩니다. 원문 유사도, 적용 상황 유사도, 같은 명언을 지지하는 고민 수, 라벨 일치 점수를 합산해 상위 5개를 반환합니다. 각 후보의 `components`에서 점수 기여도를 확인할 수 있습니다. [점수식](retrieve/rerank.py)
- Android의 `RecommendQuotesUseCase`가 검색 후보와 사용자 원문을 선택기에 넘깁니다. 모델이 적합한 후보를 다시 정렬하면 앱은 인덱스의 범위와 중복, 순위의 연속성을 확인한 뒤 1위 명언의 원문과 위로 문장을 함께 반환합니다. 후보가 비면 선택기를 호출하지 않습니다. [호출부](../Android/app/src/main/java/com/comfortforu/domain/usecase/RecommendQuotesUseCase.kt) · [프롬프트](../Android/app/src/main/java/com/comfortforu/data/retrieval/RecommendPrompt.kt) · [검증 코드](../Android/app/src/main/java/com/comfortforu/data/retrieval/LlmQuoteComfortSelector.kt)

## 모델 없이 선택 과정 실행하기

저장소 루트에서 NumPy가 설치된 Python으로 실행합니다.

```sh
python -X utf8 AI/selection_example.py
```

예제는 합성 후보와 고정 유사도를 실제 점수 함수에 넣고, 예시 모델 응답을 실험에서 사용한 검증 함수에 전달합니다. 출력에서 검색 순위와 최종 선택을 비교할 수 있습니다. 실제 모델 호출과 응답 평가는 [생성 비교 실험](generate_final_answer/README.md)에 설명되어 있습니다.
