# Android JNI 빌드용 llama.cpp

Android 앱은 기기 안에서 모델을 실행할 때 JNI를 통해 llama.cpp를 호출합니다. 포트폴리오 저장소의 루트에서 아래 명령을 실행해 앱과 호환되는 버전을 받습니다.

```sh
git clone https://github.com/ggml-org/llama.cpp.git Android/third_party/llama.cpp
git -C Android/third_party/llama.cpp checkout 26394b4e6749a41c3633db040e0987500a5f7013
```

Android Studio에서 `Android/`를 열고 앱을 빌드합니다.
