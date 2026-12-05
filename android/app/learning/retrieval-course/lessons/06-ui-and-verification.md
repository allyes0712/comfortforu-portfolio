# 06. 화면에서 호출하고 기기에서 검증하기

목표: 입력, 로딩, 오류, 결과 상태를 표시하고 모델 수명을 이해한다. 예상 시간: 90분 이상.

## 개념 강의

Compose는 상태를 읽어 화면을 그립니다. `remember`는 recomposition 사이의 값을
보존하지만 화면 회전으로 Activity가 다시 만들어질 때까지 보존하지는 않습니다.
ViewModel은 화면 회전을 넘어 요청과 상태를 유지하는 소유자가 될 수 있습니다.

`withContext(Dispatchers.Default)`는 계산을 메인 스레드 밖으로 보냅니다. IO는 파일
읽기에, Default는 계산에 사용합니다. 참고 화면에서는 로딩+추론이 하나의 동기 함수이므로
학습 편의상 전체를 Default에서 실행합니다. 확장 과제에서 파일 로딩을 IO로 분리합니다.

코루틴을 취소했다고 JNI의 llama_decode까지 즉시 멈추지는 않습니다. 취소 중인 모델을
close하면 native 자원을 사용 중에 해제할 수 있습니다. 모델 소유자는 실행 중 요청이
끝나는 것을 기다린 뒤 close해야 합니다. synchronized는 모델 동시 접근을 직렬화하지만
메모리 수명과 화면 수명을 자동으로 연결해주지는 않습니다.

## 실습 A: 가짜 결과를 화면에 표시

`code/RecommendationScreen.kt`를 main source set으로 가져옵니다. 기존 Scaffold의
Greeting 호출을 다음으로 바꿔 UI부터 확인합니다.

```kotlin
RecommendationScreen(
    recommend = {
        listOf(Recommendation(
            DbQuote("demo", 0, "잠시 쉬어도 괜찮아요.", "피로"),
            1f, 1f, 1f, 1, 0f
        ))
    },
    modifier = Modifier.padding(innerPadding)
)
```

위 심볼은 `com.comfortforu.learning.retrieval.*`에서 import합니다.
공백 입력은 버튼이 비활성화되고 결과가 표시되어야 합니다. 예외를 던지는 가짜 함수를
넣어 오류 메시지와 버튼 복구도 확인하세요. score는 디버깅 로그로 보고 일반 화면은
명언 본문을 표시합니다.

## 실습 B: 실제 기능 연결

AppContainer를 화면 밖에서 한 번 생성해 소유한 상태에서 다음처럼 연결합니다.

```kotlin
RecommendationScreen(
    recommend = container::recommendQuotes,
    modifier = Modifier.padding(innerPadding)
)
```

학습용 최소 소유 방법: MainActivity의 멤버로 `private val container by lazy {
AppContainer(applicationContext) }`를 두어 단일 화면 실습을 합니다. 이 방식은 회전 시
요청과 모델 소유권을 보존하지 못하므로 종료와 회전 실험 전 아래 확장 과제를 수행합니다.
Composable 본문에서 AppContainer를 계속 생성하면 recomposition마다 모델이 중복될 수 있습니다.

## 수명 관리 확장 과제

1. Activity에서 ViewModel을 소유하고 ViewModel이 AppContainer와 현재 Job을 소유하게 합니다.
2. ViewModel scope에서 요청을 실행하고 StateFlow로 입력/로딩/결과/오류를 노출합니다.
3. 요청이 실행 중이면 새 요청을 막거나 하나의 작업 큐로 순서대로 처리합니다.
4. 화면 회전 중 같은 모델과 요청이 유지되는지 확인합니다.
5. 최종 종료 시 진행 중 native 호출이 끝난 뒤 모델을 해제하도록 설계합니다.
6. 취소된 요청의 결과를 새 입력의 결과 화면에 덮어쓰지 않도록 요청 ID를 확인합니다.

참고 화면은 UI 기초 실습용이며 이 수명 관리 확장까지 구현된 production 화면은 아닙니다.
Lifecycle/ViewModel 의존성은 현재 프로젝트 version catalog에 맞춰 추가합니다.

## Android와 Ollama 비교 실습

동일한 corpus와 고정 summary/라벨을 사용해야 임베딩 차이만 비교할 수 있습니다.
기기 LLM이 매번 다른 summary를 생성한 결과를 비교하면 원인을 분리할 수 없습니다.

| 순서 | 비교 | 기대/판단 |
|---|---|---|
| 1 | 모델 SHA-256 | 동일 파일 |
| 2 | 같은 query/document prefix 문자열 | prefix 한 번만 포함 |
| 3 | 같은 문장을 두 번, A-B-A 순서로 실행 | 결과가 호출 이력에 의존하지 않음 |
| 4 | 출력 크기와 norm | 768, 약 1, NaN 없음 |
| 5 | 동일 문장 벡터 cosine | 실행 엔진 차이 측정 |
| 6 | 고정 100개 Query Top-50/Top-5 | 실제 검색 변화 측정 |
| 7 | 긴 입력 | 512토큰 제한에서 오류/분할 정책 확인 |

Android가 MEAN을 강제하고 Ollama와 처리 방식이 다르면 pooling 설정을 조사합니다.
반복 호출 결과가 달라지면 native context 상태 초기화와 thread 접근을 확인합니다.
토큰 초과로 빈 배열이 오면 이를 0벡터로 바꾸지 말고 입력 처리 오류로 표시합니다.

이전 대화의 cosine 0.98 / Top-50 0.90 / Top-5 0.80은 내부 탐색용 기준입니다.
공식 품질 기준이 아니며 실패 사례와 실제 추천 적절성을 함께 검토해야 합니다.
같은 Ollama Q4를 두 번 돌려 100%가 나온 결과는 자기 일치 검사입니다.

## 최종 점검표

- [ ] 모델 없이 CoreChecks 통과
- [ ] 순서를 뒤집어도 row와 ID 연결 정상
- [ ] 파일 해시 오류와 누락 Quote ID를 로딩 단계에서 확인
- [ ] 승인 후보만 사용하고 중복 Quote ID 없음
- [ ] 검색 중 UI 입력과 뒤로 가기 반응 유지
- [ ] 연속 탭, 회전, 종료 중 native 모델 동시 해제 없음
- [ ] query prefix 중복 없음
- [ ] 실제 기기와 Ollama 벡터 비교 완료
- [ ] 첫 로딩 시간, 재검색 지연, 최대 메모리 기록
- [ ] 정답률과 이전 결과 겹침을 구분하여 기록

## 자주 만나는 오류

| 증상 | 우선 확인 |
|---|---|
| JSON 배열 파싱 오류 | JSONL을 줄별로 읽었는가 |
| Float 값이 NaN/매우 큼 | LITTLE_ENDIAN, 파일 종류, byte offset |
| 정상 실행인데 추천이 엉뚱함 | 모델 해시, prefix, row 매핑, pooling |
| 첫 검색에서 앱이 멈춤 | lazy 초기화가 메인 스레드인가 |
| similarity가 맞는데 특정 명언이 독점 | voteBonus 및 중복된 의미권 |
| 앱에 모델 파일이 없다는 오류 | AppContainer의 생성/임베딩 모델명 각각 확인 |
| 화면을 나갈 때 native crash | 호출 종료 전 close했는가 |

후속 과제: source의 author 표시, Quote 중복 제거, voteBonus 비교,
Quote-Quote 확장 그래프, 모델과 번들의 원자적 버전 교체.
