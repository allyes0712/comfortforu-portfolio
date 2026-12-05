# 테스트 실행

- `test/`: JVM에서 실행하는 단위 테스트. 운영 코드의 패키지 구조를 따른다.
- `androidTest/`: Android 기기 또는 에뮬레이터에서 실행하는 테스트.
  - `JsonLoaderTest`: assets JSON 로딩 검증 (`SmallTest`).
  - `*IntegrationTest`: 실제 GGUF 모델을 사용하는 검색·생성·분석 검증 (`LargeTest`). 모델 로딩에 메모리와 시간이 필요하다.
- Kotlin 연습 코드는 `examples/kotlin/Practice.kt`에 보관하며 Gradle 테스트에 포함하지 않는다.

단위 테스트 실행:

```sh
./gradlew :app:testDebugUnitTest
```

Android 테스트 코드 컴파일(기기 없이 가능):

```sh
./gradlew :app:compileDebugAndroidTestKotlin
```

기기에서 JSON 로딩 테스트만 실행:

```sh
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.comfortforu.data.loader.JsonLoaderTest
```

`SearchWorriesUseCase` 전체 검색 파이프라인 테스트:

```sh
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.comfortforu.SearchWorriesUseCaseTest
```

기기에서 전체 Android 테스트 실행:

```sh
./gradlew :app:connectedDebugAndroidTest
```

임베딩 테스트에는 `app/src/main/assets/models/embeddinggemma-300m-Q4_0.gguf`가 필요하다. 생성 모델은 APK에서 제외되므로 계측 테스트 대상인 디버그 앱을 설치한 다음 앱 설정에서 호환되는 추천용 GGUF를 가져온다. 생성 엔진·고민 분석 테스트는 이 모델을 사용한다. LLM 응답의 정확한 문구 대신 응답 유무와 출력 형식을 검증한다.
