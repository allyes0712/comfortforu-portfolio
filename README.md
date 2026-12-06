# ComfortforU · 고민에 맞는 명언과 위로

ComfortforU는 고민을 적으면 그 상황에 어울리는 명언 한 편과 짧은 위로를 건네는 Android 앱입니다. 같은 명언이라도 누구에게는 격려가 되고 누구에게는 부담이 됩니다. 그래서 먼저 비슷한 고민을 찾고, 그 고민에 적합하다고 평가한 명언 중에서 한 편을 고릅니다.
| 보낸 메시지 | 추천받은 명언 |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/817daafb-16db-4d2b-b080-3783d099ce18" width="400"/> | <img src="https://github.com/user-attachments/assets/5ddaa128-03bb-4072-bb2d-fdde1e7bac74" width="400"/> |


## 앱에서 위로 문구를 고르는 과정

```mermaid
flowchart TD
    input["사용자가 고민 입력"]
    input --> raw["원문 임베딩"]
    input --> analysis["언어 모델이 요약과 라벨 추출"]
    raw --> near["기기 내 검색 번들에서 유사 고민 최대 50개 검색"]
    near --> pool["각 고민에 적합했던 명언을 모아 중복 제거"]
    analysis --> features["요약 임베딩과 상황·감정 등 라벨"]
    pool --> rank["고민·상황 유사도, 연결된 고민 수, 라벨 일치도로 정렬"]
    features --> rank
    rank -->|후보 1~5개| select["언어 모델이 원래 고민을 읽고 명언을 다시 선택"]
    rank -->|후보 0개| empty["선택 결과 없음"]
    select --> check["선택한 인덱스·순위와 위로 문장 검증"]
    check -->|검증 통과| output["저장된 명언 원문·출처와 생성한 위로 문장 반환"]
```

어떤 고민에 어떤 명언이 적합한지는 미리 평가해 검색 인덱스로 묶습니다. 앱은 이 인덱스에서 후보를 최대 5개까지 추립니다. 마지막에는 언어 모델이 사용자의 원문과 후보를 함께 읽고, 선택한 명언으로 위로 문장을 씁니다. [검색 번들을 만드는 데이터 파이프라인](AI/retrieve_emb/DATASET_PIPELINE.md)

## 최종 파이프라인 결과

**최종 검색 방식(C)**은 비슷한 고민 50개를 거쳐 명언을 찾습니다. 원문으로 명언을 바로 검색하는 방식(A)과 비교하기 위해, Gemma 4 31B로 합성 고민 100개와 명언 262개의 모든 조합을 평가했습니다.

| 검색 방식 | NDCG@5 | Recall@10 | 100개 고민의 상위 5개에 등장한 명언 수(중복 제외) |
| --- | ---: | ---: | ---: |
| A · 고민 원문으로 명언 직접 검색 | 0.3259 | 10.25% | 107 |
| **C · 최종 채택** · 유사 고민의 승인 명언을 모아 재정렬 | **0.5366** | **20.90%** | 95 |

상위 10개에서 찾아낸 적합 명언의 비율(Recall@10)은 10.25%에서 20.90%로 약 두 배가 됐습니다. 반면 상위 5개 목록에 한 번이라도 등장한 명언은 107종에서 95종으로 줄었습니다. [검색 평가 방법과 지표](AI/retrieve_ML/ARCHITECTURE_EVALUATION.md)

## 고민편지 전달

사용자가 공유에 동의한 편지는 서버에서 유해성을 검사해 전달·보류·차단을 결정합니다. 전달 가능한 편지는 다른 사용자의 최근 고민 최대 5건과 각각 비교합니다. 가장 가까운 고민과의 코사인 유사도가 0.61 이상이면 그 고민을 쓴 한 사람에게 전달합니다. [수신자 매칭과 유해성 평가](Android/server/README.md#구현-결과와-결정-사항)

## 코드를 따라가기

1. 고민 원문과 요약을 각각 임베딩하고 유사 고민의 승인 명언을 점수순으로 반환합니다. [Python 추천 파이프라인](AI/retrieve/final_pipeline.py)
2. 앱의 `recommendAnalyzed`가 검색 후보를 선택기에 전달합니다. 선택기는 모델이 반환한 순위와 인덱스를 검증한 뒤 저장된 명언과 생성된 위로 문장을 묶습니다. [앱 진입점](Android/app/src/main/java/com/comfortforu/domain/usecase/RecommendQuotesUseCase.kt) · [선택기](Android/app/src/main/java/com/comfortforu/data/retrieval/LlmQuoteComfortSelector.kt)
3. 합성 입력으로 검색 2위 후보가 최종 1위로 선택되는 과정을 실행할 수 있습니다. [실행 예제](AI/selection_example.py)

## 저장소 구성

| 폴더 | 내용 |
| --- | --- |
| [AI](AI/) | 데이터 생성·라벨링, LoRA 학습, 검색·리랭킹 실험, 최종 응답 평가 |
| [Android](Android/) | Kotlin·Compose 앱, JNI 추론, Python 편지 서버. [네이티브 의존성 준비](Android/third_party/README.md) · [서버 실행](Android/server/README.md) |
| [Web](Web/) | React/Vite 프런트엔드, Python 백엔드 프로토타입, 초기 하드웨어 글꼴 도구. 웹 화면은 `Web/FE`에서 `npm ci` 후 `npm run dev`로 실행합니다. |

기기에서 추천을 실행하려면 호환되는 모델과 검색 번들을 준비해야 합니다.
