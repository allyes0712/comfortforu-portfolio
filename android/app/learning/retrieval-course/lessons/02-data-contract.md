# 02. ID와 벡터 행 번호를 구분하기

목표: JSONL 한 행을 Kotlin 객체로 옮기고 ID와 row의 역할을 구분한다. 예상 시간: 45분.

## 개념 강의

`id`는 데이터의 정체성입니다. `embedding_row`는 이번 벡터 파일에서의 위치입니다.
명언 ID가 `101`이라고 해서 벡터 101번째 행을 읽으면 안 됩니다. ID는 문자열로
유지하고 row는 정수로 사용합니다. 데이터가 정렬되어도 row 필드를 이용해 벡터를 찾습니다.

JSON은 객체 하나나 배열 하나를 나타낼 수 있습니다. JSONL은 각 줄이 독립 JSON입니다.
기존 JsonLoader의 `decodeFromString<List<Worry>>(전체문자열)`은 JSON 배열용이므로
새 JSONL에는 그대로 적용할 수 없습니다.

```json
{"id":"w-a","embedding_row":1,"worry":"시험이 걱정돼요","safe_quote_ids":["q-a"]}
{"id":"w-b","embedding_row":0,"worry":"너무 피곤해요","safe_quote_ids":["q-b"]}
```

여기서 첫 줄은 벡터 1행에 대응합니다. 목록의 첫 줄이라고 벡터 0행을 사용하면 틀립니다.

## 실습

1. `code/RetrievalCore.kt`의 DbWorry, DbQuote, QueryLabels, Recommendation만 먼저 작성합니다.
2. Worry ID는 String, row는 Int, safe IDs는 Set<String>으로 둡니다.
3. Set을 쓰는 이유를 생각해 보세요. 같은 걱정이 동일 명언에 두 표를 주면 안 됩니다.
4. 다음 목록을 만들고 순서를 뒤집어도 ID로 찾을 수 있는지 확인합니다.

```kotlin
val worries = listOf(
    DbWorry("w-a", 1, "시험이 걱정돼요", setOf("q-a")),
    DbWorry("w-b", 0, "너무 피곤해요", setOf("q-b")),
)
val byId = worries.reversed().associateBy { it.id }
check(byId.getValue("w-a").row == 1)
```

`associateBy`는 중복 키가 있으면 마지막 값을 남깁니다. 그래서 변환하기 전에
`ids.toSet().size == records.size`를 검증해야 중복 ID를 놓치지 않습니다.

## 데이터 계약

| 데이터 | 핵심 필드 | 쓰임 |
|---|---|---|
| worries.jsonl | id, embedding_row, worry, safe_quote_ids | 검색 및 연결 |
| quotes.jsonl | id, embedding_row, quote, case, situation, solution | 명언 후보와 재정렬 |
| worry_ids.json / quote_ids.json | row_to_id | row 매핑 교차 확인 |
| manifest.json | dimension, 파일명, SHA-256, prefix, 모델 해시 | 같은 번들인지 검사 |

현재 Quote 데이터에는 emotion이 없을 수 있습니다. 빈 Set을 사용하고 감정 보너스는
0으로 처리하세요. 없는 감정을 임의로 만들어 넣지 않습니다.
source에는 author 등 출처가 있습니다. 참고 코어는 검색에 집중하므로 출처 표시는
확장 과제로 남깁니다. 실제 서비스 UI에서는 원본 source를 모델에 추가해 보존하세요.

## 예상 결과와 디버깅

- `w-a`의 row가 항상 1이어야 합니다.
- safe ID가 Quote 목록에 없다면 로딩 단계에서 오류가 나야 합니다.
- 262개 Quote를 `id.toInt()`로 배열 인덱싱하지 마세요.
- 원본 앱 Worry와 Quote의 serialization 필드와 새 번들 필드는 다릅니다.
  기존 클래스에 무리하게 끼우지 않고 실습용 DTO로 시작합니다.

확인 질문: ID 파일과 JSONL을 서로 다른 버전에서 가져오면? row_to_id 비교 및
manifest 파일 해시 검사로 오류를 내야 합니다.
