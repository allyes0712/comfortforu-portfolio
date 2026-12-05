//
// Created by daydong on 2026. 9. 22..
//

#ifndef COMFORTFORU_EMBEDDING_ENGINE_H
#define COMFORTFORU_EMBEDDING_ENGINE_H

#endif //COMFORTFORU_EMBEDDING_ENGINE_H

#pragma once

#include <string>
#include <vector>

#include "llama.h"

// 임베딩 계산 자체를 담당하는 클래스.
// JNI 타입(jstring, jfloatArray 등)은 여기서 사용하지 않는다.
class EmbeddingEngine {
public:
    // 수정: GGUF 모델 로딩 + context 생성
    explicit EmbeddingEngine(
            const std::string &modelPath
    );

    // 수정: model/context 메모리 해제
    ~EmbeddingEngine();

    // 수정: 문자열을 받아 실제 임베딩 계산
    std::vector<float> embed(
            const std::string &text
    );

    // 수정: 모델/context 로드 성공 여부 확인
    bool isValid() const;

private:
    // GGUF 모델 자체
    llama_model *model = nullptr;

    // 실제 추론 실행 상태
    llama_context *context = nullptr;
};