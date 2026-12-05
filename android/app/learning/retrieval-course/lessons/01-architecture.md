# 01. 내가 만든 코드의 역할부터 이해하기

목표: 입력 문자열이 어느 클래스를 통과하는지, 새 기능을 어디에 붙일지 설명할 수 있다.
예상 시간: 40분.

## 개념 강의

Activity는 Android가 생성하는 화면 진입점입니다. 여기서 데이터를 읽고 모델을 직접
실행하면 화면 코드와 추론 코드가 한 덩어리가 됩니다. 화면은 결과를 요청하고 표시하고,
UseCase는 요청을 처리하는 순서를 결정하도록 나누면 각 부분을 따로 시험할 수 있습니다.

interface는 필요한 기능의 계약입니다. `EmbeddingEngine`은 문자열을 FloatArray로
바꾸겠다고 약속하고, `LlamaEmbeddingEngine`이 JNI를 통해 그 약속을 구현합니다.
생성자에 interface를 받으면 같은 검색기에 가짜 엔진이나 실제 엔진을 넣을 수 있습니다.
이것이 여기서 쓰는 의존성 주입(DI)입니다. DI 라이브러리는 필요하지 않습니다.

`by lazy`는 최초 접근 시 객체를 만듭니다. 비동기 실행 기능은 아닙니다.
메인 스레드에서 lazy 값을 처음 읽으면 그 초기화도 메인 스레드에서 실행됩니다.
따라서 파일 읽기나 GGUF 모델 로딩이 lazy 안에 있어도 화면이 멈출 수 있습니다.

## 기존 코드 읽기

Android Studio에서 다음 파일을 순서대로 엽니다.

1. `app/src/main/java/com/comfortforu/MainActivity.kt`: 현재 Greeting 화면.
2. `app/.../app/AppContainer.kt`: 모델과 analyzer, 검색기를 조립.
3. `app/.../domain/usecase/SearchWorriesUseCase.kt`: case → 후보 → 라벨 → 재정렬 → action.
4. `app/.../data/embedding/WorryEmbeddingStore.kt`: DB 원문과 case를 기기에서 임베딩.
5. `app/.../domain/usecase/RecommendQuotesUseCase.kt`: 명언 추천은 아직 구현 골격.

이후 문서의 `app/...`는 `app/src/main/java/com/comfortforu`를 뜻합니다.

## 실습: 두 흐름을 적어보기

현재 흐름:

```text
입력 → summary 추출 → Worry 원문/summary 혼합 검색 → 라벨 재정렬 → Worry 목록
DB 준비: JSON → 각 Worry 원문과 case를 앱에서 임베딩
```

이번 목표:

```text
DB 준비: assets JSONL + 이미 계산된 f32 → 메모리에 한 번 로딩
입력 원문 → Query 벡터 → 유사 Worry Top 50
그 Worry의 safe_quote_ids 합집합 → Quote 후보
입력 summary → Query 벡터 → Quote case와 비교
연결 Worry 유사도 + case 유사도 + 라벨 → Quote Top 5
```

노트에 `입력 원문`, `summary`, `Worry 벡터`, `Quote case 벡터`, `safe_quote_ids`를
적고 연결선을 그리세요. 새 흐름에는 DB Worry summary 벡터가 없습니다.
원문 Query는 DB Worry 원문 벡터와, summary Query는 Quote case 벡터와 비교합니다.

## 완료 확인

- Activity에서 11,972건을 매번 임베딩할 필요가 없다고 설명할 수 있다.
- `safe_quote_ids`가 텍스트 벡터가 아니라 승인된 연결 목록임을 설명할 수 있다.
- `AppContainer`는 객체를 조립하고, 추천기는 점수를 계산한다는 차이를 이해한다.

## 스스로 답하기

Q. lazy를 붙이면 파일 읽기가 백그라운드로 이동할까?
A. 아니다. 최초 접근한 스레드에서 실행된다.

Q. 걱정 50개를 검색했다면 명언도 반드시 50개일까?
A. 아니다. 연결 목록을 합치고 중복 ID를 제거하므로 개수가 달라진다.

확장 과제: 가짜 EmbeddingEngine이 언제나 `[1, 0]`을 반환하도록 작성하고,
이 엔진을 생성자에 넣을 수 있어야 테스트가 쉬운 이유를 설명하세요.
