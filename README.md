# comfortforu · 위로를 전하는 앱

고민을 분석해 위로 문구를 추천하고, 편지와 답장을 연결하는 프로젝트입니다. 이 저장소는 기존 [AI·웹 프로젝트](https://github.com/allyes0712/comfortforu)와 [Kotlin Android 프로젝트](https://github.com/allyes0712/comfortforu_kotlin)의 현재 소스를 한곳에 정리한 포트폴리오용 스냅샷입니다.

## 구성

| 경로 | 내용 |
| --- | --- |
| [`android/app`](android/app) | Jetpack Compose 앱, 온디바이스 추천·생성, JNI/llama.cpp 연동 |
| [`android/server`](android/server) | Python 편지 매칭·검사 API와 로컬/클라우드 릴레이 |
| [`web/AI`](web/AI) | 고민 데이터 생성·라벨링, LoRA 학습, 검색 인덱스와 추천 평가 코드 |
| [`web/FE`](web/FE) · [`web/BE`](web/BE) | React/Vite 웹 화면과 Python 서버 프로토타입 |
| [`web/docs`](web/docs) · [`android/docs`](android/docs) | 데이터 파이프라인 실험 및 앱 설계·검증 기록 |

## 주요 구현

- 고민 텍스트에서 감정·상황·행동을 분석하고 관련 위로 문구 후보를 검색합니다. [AI 작업 흐름](web/AI/README.md)
- 임베딩 인덱스를 Android용 번들로 변환하고 앱의 검색·추천 로직에서 사용합니다. [검색 데이터 계약](web/AI/retrieve_emb/README.md)
- 편지를 공개한 사용자를 유사 고민 기반으로 연결하고, 편지와 답장의 안전성을 검사합니다. [서버 설계와 평가](android/server/README.md)
- Compose UI, 오프라인 모델 관리, 편지함, 온디바이스 추론을 구현했습니다. [앱 검증 기록](android/docs/project-review.md)

## 시작하기

Android: `git clone --recurse-submodules`로 받은 뒤 Android Studio에서 `android/`를 엽니다. SDK/NDK와 GGUF 모델은 별도로 준비해야 합니다. 모델 파일과 실험 산출물은 이 저장소에 포함하지 않았습니다. [앱 테스트 안내](android/app/src/TESTING.md)

웹 프로토타입: `cd web/FE && npm ci && npm run dev`. AI 파이프라인은 [실행 안내](web/AI/README.md)를 참고하세요. 서버는 [로컬 실행 안내](android/server/README.md)를 참고하세요.

원본 프로젝트의 변경 이력은 각 저장소에 남아 있습니다. 이 저장소는 공개용으로 소스와 문서를 선별해 담았습니다.
