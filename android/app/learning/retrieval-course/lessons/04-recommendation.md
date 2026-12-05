# 04. 걱정 후보를 명언 후보로 바꾸기

목표: 모델 없이 입력 벡터에서 명언 추천까지 완주한다. 예상 시간: 75분.

## 개념 강의

retrieval은 후보를 좁히는 단계이고 reranking은 후보의 순서를 다시 정하는 단계입니다.
Worry 원문 Top 50에서 safe_quote_ids를 합친 뒤, 그 안에서 Quote case와 입력 summary의
유사도를 계산합니다. safe는 과거 DB Worry와의 Judge 승인이라는 뜻이지 임의의 새 입력에
무조건 적절하다는 보장은 아닙니다.

이번 참고 구현은 기존 Python 기본 점수를 재현합니다.

```text
0.5 * 연결 Worry 중 최대 원문 유사도
+ 0.5 * 입력 summary와 Quote case 유사도
+ 0.05 * (연결된 검색 Worry 수 - 1)
+ 0.1 * 공통 situation 개수
+ 0.1 * 공통 emotion 개수
+ 0.1 * behavior 일치 여부
+ 0.1 * solution 일치 여부
```

점수는 확률이 아니어서 1을 넘을 수 있습니다. `voteBonus=0`을 주면 유사한 Worry들이
반복 등장해 같은 Quote에 표를 누적하는 효과를 끌 수 있습니다. 이것은 학습용 실험이며
현재 기본값은 Python과 같은 0.05입니다.

## 실습

1. 모든 Worry에 dot 점수를 계산해 내림차순 정렬합니다.
2. candidateCount만큼 선택합니다.
3. Map<QuoteId, List<Similarity>>에 Worry 점수를 모읍니다.
4. Quote마다 max, case score, 라벨 보너스를 계산합니다.
5. 점수 내림차순, 동점은 문자열 ID 오름차순으로 정렬해 topK개 반환합니다.
6. `code/RetrievalCore.kt`의 QuoteRecommender와 비교합니다.

소규모 실습에서는 전체 정렬로 이해합니다. 11,972행 × 768차원 검색의 기기 지연을
측정한 다음 top-K heap이나 native 연산을 검토하세요. 처음부터 빠르다고 가정하지 않습니다.

## 실행 가능한 연습

`code/CoreChecks.kt`를 test source set으로 가져오고 같은 패키지에 다음 wrapper를 작성합니다.

```kotlin
package com.comfortforu.learning.retrieval

import org.junit.Test

class RetrievalLessonTest {
    @Test fun fakeVectorsRecommendExpectedQuotes() = runCoreChecks()
}
```

Android 프로젝트 루트에서 실행하거나 Android Studio의 테스트 실행 버튼을 사용합니다.

```powershell
.\gradlew.bat :app:testDebugUnitTest --tests "com.comfortforu.learning.retrieval.RetrievalLessonTest"
```

예상 출력:

```text
PASS: identity, rows, score, safe links, labels, invalid vectors
```

이 테스트는 corpus의 순서를 뒤집어도 embedding_row를 따라 올바른 벡터를 읽는지,
후보 밖 명언의 case 점수가 높아도 추천하지 않는지, 0벡터와 잘못된 링크를 거부하는지
확인합니다. 기존 앱의 다른 컴파일 오류가 있으면 Gradle은 이 테스트 이전에 실패할 수 있습니다.

## 라벨 경계 실습

앱 solution은 `HOPE_MOTIVATION`처럼 v2 값이지만 Quote에는 `Hope Induction` 같은
legacy 값이 있습니다. 문자열을 그대로 비교하면 의미가 같아도 불일치합니다.
참고 코드의 supportMap이 양쪽을 연결합니다. 두 값 모두 legacy이면 원래 구분을 유지합니다.
Situation `실패/좌절`은 `실패/미달`로 정규화합니다.

확장 과제:

- 같은 Quote에 연결된 유사 Worry를 10개 복제하고 voteBonus 0과 0.05 결과를 비교하세요.
- 서로 비슷한 명언 둘이 Top 5를 차지하는 문제는 Worry 중복과 별개의 문제임을 설명하세요.
- Quote-Quote 레이어는 나중 단계입니다. 우선 현재 고정 연결로 결과를 재현하세요.
