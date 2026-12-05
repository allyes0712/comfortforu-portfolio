# 고민 분석과 명언 추천 실험

## 실험에서 구현까지

| 질문 | 비교와 판단 | 실험 코드와 기록 |
| --- | --- | --- |
| 고민 데이터를 어떻게 만들고 라벨을 붙일까? | 페르소나와 상황을 조합해 고민을 생성하고, 상황 맥락과 사건 단서를 바꾸며 입력 품질을 검토했습니다. 이해·개입 라벨 스키마와 LoRA 학습 설정을 분리했습니다. | [데이터 생성](data_pipeline/worry_generation/) · [맥락 조합 실험](data_pipeline/future_worry/context_composition_generation/run_context_generation_ablation.py) · [라벨 스키마](finetuning/src/worry_model/schema_v2.py) · [학습 설정](finetuning/configs/) |
| **라벨 설계의 타당성** · 라벨은 적합한 명언을 찾는 데 도움이 될까? | 합성 고민 100개에서 같은 명언 262개를 검색했습니다. 원문 유사도에 라벨 일치 점수를 더하자 상위 5개 중 Gemma 4 31B가 적합하다고 판정한 비율이 30.4%에서 40.4%로 올랐습니다. 별도 후보 쌍 483개에서는 수치 특성에 개별 라벨과 라벨 조합을 추가하자 평가 모델의 선호와 일치한 비율이 70.2%에서 79.5%로 올랐습니다. | [라벨 정의](finetuning/src/worry_model/schema_v2.py) · [검색 실험 설계](retrieve_ML/ARCHITECTURE_EVALUATION.md) · [A/B 비교 코드](retrieve_ML/compare_retrieval_architectures.py) · [라벨 조합 비교 코드](retrieve_ML/train_label_cross.py) |
| **소형 모델 지식 증류** · E2B는 교사의 주 상황·주 감정 라벨을 얼마나 재현할까? | Gemma 4 26B의 라벨로 E2B를 LoRA 학습한 뒤, 학습에 등장하지 않은 페르소나의 고민 52개로 비교했습니다. 교사와의 일치율은 주 상황에서 55.8% → 84.6%, 주 감정에서 63.5% → 73.1%였습니다. 주 감정은 개선 폭의 95% 구간에 0이 포함됐습니다. | [학습 전후 결과](#e2b-라벨-증류-결과) · [표본 선정·학습·평가 코드](finetuning/distill_label_pilot.py) · [기본 모델·LoRA 설정](finetuning/configs/base.json) |
| 어떤 명언을 검색 후보에 넣을까? | 명언 직접 검색(A), 라벨 점수 추가(B), 유사 고민의 승인 연결을 이용한 검색(C)을 같은 100개 합성 고민에서 비교했습니다. C의 NDCG@5는 0.5366, B는 0.3759였습니다. 후보 집합과 점수식이 함께 바뀐 비교이며, 상위 5개의 전체 명언 커버리지는 C가 낮았습니다. | [실험 설계](retrieve_ML/ARCHITECTURE_EVALUATION.md) · [비교 코드](retrieve_ML/compare_retrieval_architectures.py) |
| 학습 리랭커가 최종 위로까지 개선할까? | 순서를 바꿔 평가한 비교쌍 1,000개에서 판정 불일치·모순을 걸러 483쌍을 구성하고 페르소나 단위로 교차검증했습니다. 휴리스틱·교차 특성 선형·LambdaMART의 후보로 만든 응답 90개를 사람이 검토한 결과, 학습 모델로 교체할 근거가 충분하지 않아 휴리스틱을 유지했습니다. | [선형 모델](retrieve_ML/train_label_cross.py) · [RankNet](retrieve_ML/train_ranknet.py) · [LambdaMART](retrieve_ML/train_lambdamart.py) · [응답 비교](generate_final_answer/run_comparison.py) · [사람 평가 분석](generate_final_answer/analyze_human_review.py) |
| 기기에서 같은 후보를 어떻게 읽을까? | 임베딩 인덱스를 ID 목록과 Float32 벡터로 내보냅니다. 매니페스트에는 차원·프롬프트·모델 해시가 기록됩니다. | [인덱스 생성](retrieve_emb/build_embeddinggemma_index.py) · [Android 번들 변환](retrieve_emb/export_android_index.py) |

## E2B 라벨 증류 결과

Gemma 4 26B가 합성 고민 208개에 붙인 라벨로 Gemma 4 E2B를 LoRA 학습했습니다. 13개 상황 유형에서 학습에 등장하지 않은 페르소나의 고민을 4개씩 뽑아, 같은 52개 고민에서 E2B의 주 상황·주 감정 라벨이 교사와 얼마나 자주 일치하는지 비교했습니다.

| 교사 라벨과의 일치율 | 학습 전 E2B | 학습 후 E2B | 변화 | 변화의 95% 부트스트랩 구간 |
| --- | ---: | ---: | ---: | ---: |
| 주 상황 | 29/52 (55.8%) | 44/52 (84.6%) | +28.8%p | +15.4 ~ +42.3%p |
| 주 감정 | 33/52 (63.5%) | 38/52 (73.1%) | +9.6%p | −1.9 ~ +21.2%p |

주 상황은 교사와 일치한 고민이 15개 늘었습니다. 주 감정도 5개 늘었지만, 변화의 95% 구간에 0이 포함돼 이 표본만으로는 개선 여부를 확정하기 어렵습니다.

## 최종 선택 경로

- **입력 분석.** Python의 `FinalWorryQuotePipeline.recommend`는 원문에서 요약·라벨을 얻습니다. `search_labeled`는 원문으로 유사 고민을 찾고, 요약으로 명언의 적용 상황과 유사도를 계산합니다. [파이프라인](retrieve/final_pipeline.py)
- **후보 순위.** `rank_safe_candidates`는 가까운 고민 50개의 승인 명언 ID를 합칩니다. 원문 유사도, 적용 상황 유사도, 같은 명언을 지지하는 고민 수, 라벨 일치 점수를 합산해 상위 5개를 반환합니다. 각 후보의 `components`에서 점수 기여도를 확인할 수 있습니다. [점수식](retrieve/rerank.py)
- **응답 선택.** Android의 `RecommendQuotesUseCase`가 검색 후보와 사용자 원문을 선택기에 넘깁니다. 모델이 적합한 후보를 다시 정렬하면 선택기가 중복·범위·연속 순위를 검사하고 첫 번째 후보의 저장된 명언을 위로 응답과 함께 반환합니다. 후보가 비면 선택기를 호출하지 않습니다. [호출부](../Android/app/src/main/java/com/comfortforu/domain/usecase/RecommendQuotesUseCase.kt) · [프롬프트](../Android/app/src/main/java/com/comfortforu/data/retrieval/RecommendPrompt.kt) · [검증 코드](../Android/app/src/main/java/com/comfortforu/data/retrieval/LlmQuoteComfortSelector.kt)

## 모델 없이 선택 과정 실행하기

저장소 루트에서 NumPy가 설치된 Python으로 실행합니다.

```sh
python -X utf8 AI/selection_example.py
```

예제는 합성 후보와 고정 유사도를 실제 점수 함수에 넣고, 예시 모델 응답을 실험에서 사용한 검증 함수에 전달합니다. 출력에서 검색 순위와 최종 선택을 비교할 수 있습니다. 실제 모델 호출과 응답 평가는 [생성 비교 실험](generate_final_answer/README.md)에 설명되어 있습니다.
