#include <jni.h>
#include <string>
#include <mutex>
#include <android/log.h>

#include "llama.h"
#include "embedding_engine.h"
#include "generation_engine.h"


// llama.cpp 로그를 Android Logcat으로 보내기 위한 callback
static void llama_log_callback(
        enum ggml_log_level level,
        const char *text,
        void *user_data
) {
    (void) user_data;

    android_LogPriority priority =
            ANDROID_LOG_INFO;

    if (level == GGML_LOG_LEVEL_ERROR) {
        priority = ANDROID_LOG_ERROR;
    } else if (level == GGML_LOG_LEVEL_WARN) {
        priority = ANDROID_LOG_WARN;
    } else if (level == GGML_LOG_LEVEL_DEBUG) {
        priority = ANDROID_LOG_DEBUG;
    }

    __android_log_print(
            priority,
            "LLAMA_CPP",
            "%s",
            text
    );
}


// ------------------------------------------------------------
// JNI의 역할:
// Kotlin 타입 ↔ C++ 타입 변환
// 그리고 실제 Engine 호출만 담당한다.
// ------------------------------------------------------------


// ------------------------------------------------------------
//1. 임베딩 코드
// ------------------------------------------------------------

// 수정: llama.cpp backend 초기화
extern "C"
JNIEXPORT void JNICALL
Java_com_comfortforu_data_llama_LlamaNative_init(
        JNIEnv *,
        jobject
) {
    // 임베딩과 생성 엔진이 여러 번 열려도 프로세스의 backend는 한 번만 초기화한다.
    static std::once_flag initialized;
    std::call_once(initialized, [] {
        llama_log_set(llama_log_callback, nullptr);
        llama_backend_init();
    });
}


// 길이를 기준으로 복사해 문자열 내부의 NUL과 보조 평면 문자를 보존한다.
static std::string read_utf8(JNIEnv *env, jbyteArray bytes) {
    const jsize length = env->GetArrayLength(bytes);
    std::string value(static_cast<size_t>(length), '\0');
    if (length > 0) {
        env->GetByteArrayRegion(bytes, 0, length, reinterpret_cast<jbyte *>(value.data()));
    }
    return value;
}

// 수정: Kotlin modelPath를 C++ string으로 바꾸고
// EmbeddingEngine을 생성해서 pointer를 Long으로 반환
extern "C"
JNIEXPORT jlong JNICALL
Java_com_comfortforu_data_llama_LlamaNative_loadEmbeddingModelUtf8(
        JNIEnv *env,
        jobject,
        jbyteArray jModelPath
) {
    const std::string modelPath = read_utf8(env, jModelPath);
    if (env->ExceptionCheck()) return 0L;

    // 수정: 실제 모델/context 생성은 EmbeddingEngine에게 위임
    auto *engine =
            new EmbeddingEngine(modelPath);

    if (!engine->isValid()) {
        delete engine;
        return 0L;
    }

    // 수정: C++ pointer -> Kotlin Long(handle)
    return reinterpret_cast<jlong>(engine);
}


// 수정: Kotlin String -> std::string 변환,
// EmbeddingEngine 호출,
// vector<float> -> FloatArray 변환만 담당
extern "C"
JNIEXPORT jfloatArray JNICALL
Java_com_comfortforu_data_llama_LlamaNative_embedUtf8(
        JNIEnv *env,
        jobject,
        jlong handle,
        jbyteArray jText
) {
    // 수정: Kotlin handle -> C++ pointer 복원
    auto *engine =
            reinterpret_cast<EmbeddingEngine *>(
                    handle
            );

    if (engine == nullptr) {
        return nullptr;
    }

    // 수정: Kotlin String -> C++ string
    const std::string text = read_utf8(env, jText);
    if (env->ExceptionCheck()) return nullptr;

    // 수정: 실제 임베딩 계산은 Engine에 위임
    std::vector<float> embedding =
            engine->embed(text);

    if (embedding.empty()) {
        return nullptr;
    }

    // 수정: C++ vector<float> -> Kotlin FloatArray
    jfloatArray result =
            env->NewFloatArray(
                    static_cast<jsize>(
                            embedding.size()
                    )
            );

    if (result == nullptr) {
        return nullptr;
    }

    env->SetFloatArrayRegion(
            result,
            0,
            static_cast<jsize>(
                    embedding.size()
            ),
            embedding.data()
    );

    return result;
}


// 수정: handle이 가리키는 C++ 객체 삭제.
// EmbeddingEngine destructor가 model/context까지 정리한다.
extern "C"
JNIEXPORT void JNICALL
Java_com_comfortforu_data_llama_LlamaNative_freeEmbeddingModel(
        JNIEnv *,
        jobject,
        jlong handle
) {
    auto *engine =
            reinterpret_cast<EmbeddingEngine *>(
                    handle
            );

    if (engine == nullptr) {
        return;
    }

    delete engine;
}

// ------------------------------------------------------------
// 2. Generation model 로드
// ------------------------------------------------------------
extern "C"
JNIEXPORT jlong JNICALL
Java_com_comfortforu_data_llama_LlamaNative_loadGenerationModelUtf8(
        JNIEnv *env,
        jobject,
        jbyteArray jModelPath,
        jint contextSize
) {
    const std::string modelPath = read_utf8(env, jModelPath);
    if (env->ExceptionCheck()) return 0L;

    // 수정: generation engine 생성
    auto *engine =
            new GenerationEngine(
                    modelPath,
                    contextSize
            );

    if (!engine->isValid()) {
        delete engine;
        return 0L;
    }

    return reinterpret_cast<jlong>(engine);
}


// ------------------------------------------------------------
// Prompt -> generated String
// ------------------------------------------------------------
extern "C"
JNIEXPORT jbyteArray JNICALL
Java_com_comfortforu_data_llama_LlamaNative_generateUtf8(
        JNIEnv *env,
        jobject,
        jlong handle,
        jbyteArray jPrompt,
        jint maxTokens, jbyteArray image
) {
    auto *engine =
            reinterpret_cast<GenerationEngine *>(
                    handle
            );

    if (engine == nullptr) {
        return nullptr;
    }

    const std::string prompt = read_utf8(env, jPrompt);
    if (env->ExceptionCheck()) return nullptr;

    // 수정: 실제 generation은 engine에 위임
    const auto jpeg = image ? read_utf8(env, image) : std::string();
    if (env->ExceptionCheck()) return nullptr;
    std::string result = image ? engine->generateImage(prompt, jpeg, maxTokens)
                               : engine->generate(prompt, maxTokens);

    const auto size = static_cast<jsize>(result.size());
    jbyteArray bytes = env->NewByteArray(size);
    if (bytes != nullptr && size > 0) {
        env->SetByteArrayRegion(bytes, 0, size, reinterpret_cast<const jbyte *>(result.data()));
    }
    return bytes;
}


// ------------------------------------------------------------
// GenerationEngine 해제
// ------------------------------------------------------------
extern "C"
JNIEXPORT void JNICALL
Java_com_comfortforu_data_llama_LlamaNative_freeGenerationModel(
        JNIEnv *,
        jobject,
        jlong handle
) {
    auto *engine =
            reinterpret_cast<GenerationEngine *>(
                    handle
            );

    delete engine;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_comfortforu_data_llama_LlamaNative_loadProjector(JNIEnv *env, jobject, jlong handle, jbyteArray path) {
    auto *engine = reinterpret_cast<GenerationEngine *>(handle);
    const auto filename = read_utf8(env, path);
    return !env->ExceptionCheck() && engine && engine->loadProjector(filename);
}
