# Android 실습 교안: 내 걱정에서 명언 Top 5까지

이 교안은 현재 comfortforu_kotlin 앱을 읽고 기능을 직접 붙이기 위한 자료입니다.
Kotlin 클래스와 함수는 작성해봤지만 데이터 로딩, 임베딩 검색, 앱 수명 관리가 아직
익숙하지 않은 학습자를 기준으로 구성했습니다. 한 차시를 끝낼 때마다 확인 결과를
기록하세요. 전체 권장 시간은 6~9시간이며 실제 기기 모델 검증 시간은 별도입니다.

## 학습 순서

| 차시 | 개념 | 만들 것 | 완료 확인 |
|---|---|---|---|
| [01 현재 구조](lessons/01-architecture.md) | 계층, interface, DI, lazy | 현재 코드 흐름도 | 입력과 결과의 소유자를 설명 |
| [02 데이터 계약](lessons/02-data-contract.md) | ID, row, JSONL, 스키마 | 작은 DB 모델 | 정렬해도 ID로 식별 |
| [03 벡터 읽기](lessons/03-binary-vectors.md) | Float32, endian, 정규화 | FloatMatrix | 2차원 내적 계산 |
| [04 추천 로직](lessons/04-recommendation.md) | 후보 검색, 연결, rerank | QuoteRecommender | 가짜 벡터 테스트 통과 |
| [05 실제 데이터와 모델](lessons/05-real-bundle.md) | assets, 해시, adapter | BundleLoader, LessonPipeline | 기기에서 실제 Top 5 출력 |
| [06 화면과 운영](lessons/06-ui-and-verification.md) | 코루틴, 상태, 수명, 검증 | 로딩/오류/결과 UI | 회전·중복 클릭 검증 |

각 차시는 목표 → 개념 → 기존 코드 읽기 → 실습 → 예상 결과 → 확인 질문 순서입니다.
`code/`는 완성 참고 코드입니다. 먼저 실습 요구사항으로 작성하고 막힐 때 비교하세요.
코드는 `com.comfortforu.learning.retrieval` 패키지로 분리되어 기존 클래스와 이름이
충돌하지 않습니다. 이 자료 폴더 자체는 Android source set이 아니므로 자동 빌드되지 않습니다.

## 준비물

- 기존 Android Studio 프로젝트와 SDK. 프로젝트가 요구하는 Gradle JDK를 사용합니다.
- 기본 Kotlin 문법: data class, List/Set/Map, nullable, lambda, require.
- 초반 실습에는 모델, Ollama, Android 기기가 필요하지 않습니다.
- 실제 실습에는 Android Q4 GGUF, 검색 번들, 기기 또는 사용 가능한 에뮬레이터가 필요합니다.
- 현재 AppContainer가 요구하는 생성 모델 파일도 필요합니다. 임베딩 모델만으로
  summary나 라벨을 생성할 수는 없습니다.

## 코드 배치 안내

교안 안의 파일은 참고 자료입니다. 직접 따라 구현할 위치는 다음입니다.

```text
app/src/main/java/com/comfortforu/learning/retrieval/
  RetrievalCore.kt      # 02~04차시
  BundleLoader.kt       # 05차시
  LessonPipeline.kt     # 05차시
app/src/test/java/com/comfortforu/learning/retrieval/
  CoreChecks.kt         # code/CoreChecks.kt를 가져와 로컬 테스트에서 호출
  RetrievalLessonTest.kt
app/src/main/assets/retrieval/embeddinggemma_android_q4_v1/
  manifest.json + JSONL 2개 + ID JSON 2개 + f32 2개
```

`CoreChecks.kt`는 모델 없이 실행되는 Kotlin 함수와 main을 포함합니다.
Android Studio에서는 04차시의 JUnit wrapper로 실행할 수 있습니다.

## 지금 확정된 것과 남은 것

- Worry 11,972개, Quote 262개, 승인 연결 160,140개.
- 앱에 있는 Q4 GGUF 파일을 Ollama에 등록하여 corpus 벡터를 생성했습니다.
- 예전 BF16 벡터에 Q4 Query를 섞었을 때 Top-50 겹침은 0.46%였습니다. 혼용하지 않습니다.
- Q4를 Ollama에서 두 번 실행한 동일성 검사는 통과했습니다. Android 네이티브 실행과의
  일치를 확인한 검사는 아닙니다. 검색 품질 평가나 독립적인 정확도 100%를 뜻하지 않습니다.
- Android 네이티브 실행의 prefix, pooling, 토큰 처리, 512토큰 제한은 06차시에서 검증합니다.
- 기존 Python 점수에는 `(votes - 1) * 0.05`가 남아 있습니다. 중복 Worry의 표가
  누적되는 효과도 그대로 존재합니다. max 집계만 쓰도록 이미 변경됐다고 오해하지 마세요.

## 학습 기록

각 차시 종료 후 날짜, 테스트 결과, 모르겠는 개념, 변경 파일을 한 줄씩 기록하세요.
앱 소스를 바꾸기 전에 현재 작업 상태를 확인하고 차시 단위로 작은 커밋을 남기면
어떤 실습이 동작을 바꿨는지 추적하기 쉽습니다.

실제 데이터 변환은 Python 저장소의 `AI/retrieve_emb/export_android_index.py`가 담당합니다.
이 교안에는 모델과 46MB 번들을 복제하지 않았습니다. [05차시](lessons/05-real-bundle.md)의
명령으로 지정된 위치에 가져옵니다.

## 참고 코드 검증 범위

자료 작성 시 Kotlin 2.3.20 컴파일러로 `RetrievalCore.kt`와 `CoreChecks.kt`를 컴파일하고
JVM에서 실행해 모든 check 통과를 확인했습니다. BundleLoader, LessonPipeline 및
Compose 화면은 앱에 붙여 실행하는 실습 자료이며 전체 앱 빌드와 기기 실행은 이 자료
작성 과정에서 수행하지 않았습니다. 05~06차시에서 직접 실행 결과를 확인하세요.

## 자주 쓰는 Kotlin 문법

| 표현 | 이 실습에서의 의미 |
|---|---|
| `data class` | 데이터와 필드를 묶는 값 객체 |
| `Set<String>` | 중복 없는 명언 ID 모음 |
| `Map<String, List<Float>>` | 명언마다 연결된 걱정 유사도 목록 |
| `map` / `mapNotNull` | 각 항목 변환 / null 결과 제외 |
| `associateBy { it.id }` | ID를 키로 한 사전 구성 |
| `getOrPut` | 키가 없으면 목록을 만들고 반환 |
| `?: return@mapNotNull null` | 후보 없는 명언을 이번 변환에서 제외 |
| `require` | 함수 입력·데이터 계약 위반을 빠르게 알림 |
| `use` | 파일 스트림을 예외 상황에서도 닫음 |
| `by lazy` | 최초 접근할 때 한 번 생성 |
| `@Synchronized` | 동일 객체의 해당 메서드 동시 실행 제한 |
| `withContext` | 실행 context를 전환하고 결과를 기다림 |

헷갈리면 해당 표현을 제거했을 때 생길 오류를 먼저 예상하고, 작은 가짜 데이터로 시험하세요.
