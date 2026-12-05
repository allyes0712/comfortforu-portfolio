# 03. 숫자 파일을 FloatArray처럼 읽기

목표: f32 파일을 올바른 순서로 읽고 cosine similarity를 계산한다. 예상 시간: 60분.

## 개념 강의

임베딩은 문장을 숫자 배열로 바꾼 것입니다. 현재 벡터 한 개는 768차원입니다.
Float32는 숫자 한 개당 4바이트이므로 벡터 한 행은 3,072바이트입니다.

```text
byteOffset = row * dimension * 4
Worry 전체 = 11,972 * 768 * 4 = 36,777,984 bytes
Quote 전체 = 262 * 768 * 4 = 804,864 bytes
```

Little-endian은 숫자의 작은 자리 바이트가 먼저 저장되는 순서입니다.
Java ByteBuffer의 기본 순서를 가정하지 말고 `ByteOrder.LITTLE_ENDIAN`을 지정합니다.
틀리면 파일 크기는 정상인데 값이 아주 크거나 NaN으로 보일 수 있습니다.

cosine = dot(a, b) / (norm(a) * norm(b)). 저장 벡터가 단위 길이고 Query도 정규화하면
분모가 1이라 dot만 계산해도 됩니다. 768차원이 같아도 다른 모델의 좌표를 섞으면
의미가 없습니다. 현재 사용 모델의 GGUF와 prefix를 맞추는 이유입니다.

## 실습 A: 2차원 손계산

```text
a = [1, 0], b = [0, 1], c = [0.6, 0.8]
dot(a, a) = 1
dot(a, b) = 0
dot(a, c) = 0.6
```

모든 행의 길이는 1입니다. Kotlin으로 sum을 계산한 뒤 예상 값과 비교하세요.
`[0, 0]`은 정규화할 수 없으므로 오류 처리해야 합니다.

## 실습 B: ByteBuffer

```kotlin
val bytes = java.nio.ByteBuffer.allocate(8)
    .order(java.nio.ByteOrder.LITTLE_ENDIAN)
bytes.putFloat(0.6f)
bytes.putFloat(0.8f)
check(kotlin.math.abs(bytes.getFloat(0) - 0.6f) < 0.00001f)
check(kotlin.math.abs(bytes.getFloat(4) - 0.8f) < 0.00001f)
```

`getFloat(4)`는 4번째 숫자가 아니라 4바이트 위치입니다. 위치를 지정하는 absolute
read는 buffer position을 바꾸지 않으므로 행 검색 중 위치 상태를 관리하기 쉽습니다.

## 실습 C: FloatMatrix

`code/RetrievalCore.kt`의 unitVector와 FloatMatrix를 작성합니다.
생성할 때 크기, 유한한 수, 정규화 상태를 검증하고 dot에서는 행 번호와 차원을 검증합니다.
벡터 유효성 검사는 로딩 때 한 번 하고, 검색 때 DB 전체를 재정규화하지 않습니다.

## 메모리 설명

교안의 BundleLoader는 `assets.open().readBytes()`와 ByteBuffer.wrap을 사용합니다.
구현이 단순하며 압축된 assets도 읽을 수 있습니다. 벡터 약 38MB 외에 JSON 객체와
모델 메모리도 필요하므로 기기에서 측정해야 합니다. 로딩 중 임시 객체로 사용량이 더 늘어납니다.

후속 최적화 과제는 assets를 앱 내부 파일로 한 번 복사하고 FileChannel.map으로
메모리 매핑하는 것입니다. 이때 버전과 해시를 확인하고 partial copy를 원자적으로
교체해야 합니다. APK assets를 직접 매핑하려면 압축 여부와 파일 offset도 고려해야 합니다.
이번 기본 실습에는 mmap과 Gradle noCompress 설정이 필수는 아닙니다.

완료 확인: NaN, 잘못된 차원, 길이가 다른 바이너리, 0벡터를 각각 넣었을 때
오류가 검색 결과로 조용히 전파되지 않고 확인 가능한 실패가 되는지 시험하세요.
