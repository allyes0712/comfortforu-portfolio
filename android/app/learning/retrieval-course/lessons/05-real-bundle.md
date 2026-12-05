# 05. 실제 검색 번들과 기존 모델 연결하기

목표: 이미 계산한 11,972개 Worry 벡터를 읽고 실제 명언을 출력한다. 예상 시간: 90분.

## 개념 강의

assets는 APK에 포함되는 읽기 전용 파일입니다. assets의 상대 경로를 Context로 엽니다.
파일명을 하드코딩하기보다 manifest가 선언한 파일과 차원을 읽으면 데이터 버전이
바뀌었을 때 오류를 조기에 찾을 수 있습니다. SHA-256은 파일이 번들 생성 시점과 같은지
확인하는 값입니다. 해시 일치만으로 신뢰할 수 없는 파일의 출처까지 증명하지는 않습니다.

## 실습 A: 데이터 가져오기

Python 저장소의 최신 번들 폴더:

```text
C:\Users\c\Documents\GitHub\comfortforu\AI\data\retrieved\android_index\embeddinggemma_android_q4_v1
```

Android 프로젝트 루트에서 다음을 실행합니다. 대상이 이미 있으면 자동 덮어쓰기 대신
현재 버전을 먼저 확인합니다.

```powershell
$bundleSource = 'C:\Users\c\Documents\GitHub\comfortforu\AI\data\retrieved\android_index\embeddinggemma_android_q4_v1'
$bundleTarget = Join-Path (Get-Location) 'app\src\main\assets\retrieval\embeddinggemma_android_q4_v1'
if (Test-Path -LiteralPath $bundleTarget) { throw '대상 번들이 이미 있습니다. 버전을 확인하세요.' }
New-Item -ItemType Directory -Path $bundleTarget -Force
Get-ChildItem -LiteralPath $bundleSource -File | Copy-Item -Destination $bundleTarget
```

파일은 7개입니다. `.npy`나 Python의 53MB 원본 worries.jsonl을 가져오지 않습니다.
원본과 slim JSONL의 ID 필드명이 다르므로 올바른 번들을 사용해야 합니다.

## 실습 B: 로딩과 검증

`code/BundleLoader.kt`를 main source set에 작성합니다. 여기서는 Android 기본
org.json을 사용하므로 serialization 플러그인을 추가할 필요가 없습니다.

1. manifest format, dtype, byte order를 검사합니다.
2. JSONL을 줄마다 JSONObject로 읽습니다.
3. SHA-256을 비교하고 ID와 row_to_id를 맞춥니다.
4. FloatMatrix로 벡터 크기와 norm을 검증합니다.
5. QuoteRecommender가 중복 ID, 잘못된 row, 끊긴 연결을 검사합니다.

이 로더는 init에서 파일 전체를 확인하므로 첫 실행에 한 번만 호출합니다.
한 글자를 입력할 때마다 또는 추천 버튼을 누를 때마다 corpus를 다시 읽지 않습니다.

## 실습 C: 기존 AppContainer에 연결

`code/LessonPipeline.kt`는 이미 만든 WorryAnalyzer와 EmbeddingEngine을 사용합니다.
먼저 main source set에 추가한 뒤 기존 AppContainer 안에 다음을 추가합니다.

```kotlin
private val retrievalBundle by lazy {
    com.comfortforu.learning.retrieval.BundleLoader(appContext).load()
}
private val quoteLessonPipeline by lazy {
    com.comfortforu.learning.retrieval.LessonPipeline(
        retrievalBundle, embeddingCache, worryAnalyzer
    )
}
fun recommendQuotes(input: String): List<com.comfortforu.learning.retrieval.Recommendation> =
    quoteLessonPipeline.recommend(input)
```

새 메서드는 기존 WorryEmbeddingStore를 읽지 않습니다. 저장된 벡터를 쓰므로 corpus
전체를 기기에서 다시 임베딩할 필요가 없습니다. 위 lazy 속성은 반드시 백그라운드에서
처음 접근하도록 06차시에서 연결합니다.

Query에는 manifest의 `task: search result | query: `를 한 번만 붙입니다.
embeddingCache에는 prefix가 포함된 문자열이 들어갑니다. 엔진 자체에 prefix 처리를
나중에 추가한다면 LessonPipeline에서 중복해서 붙이지 않도록 책임을 한 곳으로 모으세요.

현재 LessonPipeline은 extractActions를 호출하지 않습니다. 따라서 Behavior 보너스는
0입니다. summary와 emotion/situation/solution으로 완주하는 실습입니다. Behavior까지
비교하려면 기존 WorryAction의 direction을 QueryLabels.behaviors로 변환하는 과제를
추가하세요. Python의 모든 라벨 추출 동작까지 완전히 같다고 가정하면 안 됩니다.

## 실습 D: 기기 통합 테스트

다음을 `app/src/androidTest/java/com/comfortforu/learning/retrieval/BundleLessonTest.kt`에 작성합니다.

```kotlin
package com.comfortforu.learning.retrieval

import androidx.test.core.app.ApplicationProvider
import android.content.Context
import com.comfortforu.app.AppContainer
import org.junit.Test

class BundleLessonTest {
    @Test fun recommendRealQuotes() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val container = AppContainer(context)
        try {
            val results = container.recommendQuotes("계속 야근해서 지치고 집중이 안 돼요.")
            check(results.isNotEmpty() && results.size <= 5)
            check(results.map { it.quote.id }.toSet().size == results.size)
            results.forEach { println("${it.quote.id}: ${it.quote.text} / ${it.score}") }
        } finally {
            container.close()
        }
    }
}
```

```powershell
.\gradlew.bat :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.comfortforu.learning.retrieval.BundleLessonTest
```

기대 결과는 중복 ID 없는 최대 5개 명언입니다. 특정 명언 ID나 고정 점수를 hardcode하지
않습니다. 기기 LLM의 라벨과 native 임베딩은 아직 독립 검증 전입니다.
GGUF나 생성 모델 파일이 없으면 먼저 모델 준비 단계에서 실패합니다.

## 모델 검증 체크포인트

앱 Q4 파일 해시는 다음 값과 같아야 합니다.

```text
edc6015cb15694c27be7d1d33f1bc015db9a358ff51ed524628c027504907ba9
```

```powershell
Get-FileHash app\src\main\assets\models\embeddinggemma-300m-Q4_0.gguf -Algorithm SHA256
```

같은 모델 파일이어도 Android JNI의 실행 설정 차이는 남을 수 있습니다. 현재 native
구현은 MEAN pooling, n_ctx 512이고 corpus 생성은 Ollama context 2048이었습니다.
긴 입력과 반복 호출을 포함한 실험을 다음 차시에서 진행합니다.
