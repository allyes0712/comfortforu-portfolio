# ComfortforU | 고민에 맞는 위로 문구 추천

같은 명언도 고민에 따라 격려가 되거나 부담이 될 수 있습니다. ComfortforU는 입력과 비슷한 고민을 먼저 찾고, 그 고민에 적합하다고 평가한 명언만 후보로 모읍니다. Android 앱에서는 언어 모델이 최대 5개 후보 중 최종 명언을 고르고 위로 문장을 작성합니다.

## 앱에서 위로 문구를 고르는 과정

```mermaid
flowchart TD
    input["사용자가 고민 입력"]
    input --> raw["원문 임베딩"]
    input --> analysis["언어 모델이 요약과 라벨 추출"]
    raw --> near["기기 내 검색 번들에서 유사 고민 최대 50개 검색"]
    near --> pool["고민별 승인 명언을 모아 중복 제거"]
    analysis --> features["요약 임베딩과 상황·감정 등 라벨"]
    pool --> rank["두 유사도, 지지하는 고민 수, 라벨 일치도로 재정렬"]
    features --> rank
    rank -->|후보 1~5개| select["언어 모델이 원래 고민을 읽고 명언을 다시 선택"]
    rank -->|후보 0개| empty["선택 결과 없음"]
    select --> check["선택한 인덱스·순위와 위로 문장 검증"]
    check -->|검증 통과| output["저장된 명언 원문·출처와 생성한 위로 문장 반환"]
```

승인 연결과 임베딩은 미리 만들어 앱에 전달합니다. 앱은 이 번들에서 후보를 찾고, 마지막 선택 단계에서 사용자의 원래 고민을 다시 고려합니다. [검색 번들을 만드는 데이터 파이프라인](AI/retrieve_emb/DATASET_PIPELINE.md)

## 최종 파이프라인 결과

최종 파이프라인은 유사 고민 50개에 연결된 승인 명언을 모아 재정렬하는 **C 방식**을 사용합니다. 검색 성능을 비교하기 위해 합성 고민 100개 각각에 대해 Gemma 4 31B가 명언 262개 전체의 적합도를 평가했습니다.

| 검색 방식 | NDCG@5 | Recall@10 | 전체 고민의 상위 5개에 등장한 고유 명언 수 |
| --- | ---: | ---: | ---: |
| A · 기준선 · 고민 원문으로 명언 직접 검색 | 0.3259 | 10.25% | 107 |
| **C · 최종 채택** · 유사 고민의 승인 명언을 모아 재정렬 | **0.5366** | **20.90%** | 95 |

C는 적합도가 높은 명언을 상위에 더 잘 배치했고, 상위 10개에서 찾아낸 적합 명언의 비율은 A의 약 2배였습니다. 다만 상위 5개 후보로 한 번이라도 등장한 명언은 107종에서 95종으로 줄었습니다. [검색 평가 방법과 지표](AI/retrieve_ML/ARCHITECTURE_EVALUATION.md)

## 코드를 따라가기

1. **후보 검색** — 고민 원문과 요약을 각각 임베딩하고 유사 고민의 승인 명언을 점수순으로 반환합니다. [Python 추천 파이프라인](AI/retrieve/final_pipeline.py)
2. **최종 선택** — 앱의 `recommendAnalyzed`가 검색 후보를 선택기에 전달합니다. 선택기는 모델이 반환한 순위와 인덱스를 검증한 뒤 저장된 명언과 생성된 위로 문장을 묶습니다. [앱 진입점](Android/app/src/main/java/com/comfortforu/domain/usecase/RecommendQuotesUseCase.kt) · [선택기](Android/app/src/main/java/com/comfortforu/data/retrieval/LlmQuoteComfortSelector.kt)
3. **직접 확인** — 합성 입력으로 검색 2위 후보가 최종 1위로 선택되는 과정을 실행할 수 있습니다. [실행 예제](AI/selection_example.py)

## 저장소 구성

| 폴더 | 내용 |
| --- | --- |
| [AI](AI/) | 데이터 생성·라벨링, LoRA 학습, 검색·리랭킹 실험, 최종 응답 평가 |
| [Android](Android/) | Kotlin·Compose 앱, JNI 추론, Python 편지 서버. [네이티브 의존성 준비](Android/third_party/README.md) · [서버 실행](Android/server/README.md) |
| [Web](Web/) | React/Vite 프런트엔드, Python 백엔드 프로토타입, 초기 하드웨어 글꼴 도구. 웹 화면은 `Web/FE`에서 `npm ci` 후 `npm run dev`로 실행합니다. |

공개본에는 모델 가중치, 실제 검색 번들, 평가 원문을 제외했습니다. 기기에서 전체 추천을 실행하려면 호환되는 모델과 검색 번들을 별도로 준비해야 합니다.
