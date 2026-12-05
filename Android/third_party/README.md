# Android JNI 빌드용 llama.cpp

저장소 루트에서 다음 명령으로 앱이 사용하는 리비전을 준비합니다.

```sh
git clone https://github.com/ggml-org/llama.cpp.git Android/third_party/llama.cpp
git -C Android/third_party/llama.cpp checkout 26394b4e6749a41c3633db040e0987500a5f7013
```

Android Studio에서 `Android/`를 열고 앱을 빌드합니다.
