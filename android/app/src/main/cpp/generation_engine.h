//
// Created by daydong on 2026. 9. 22..
//

#ifndef COMFORTFORU_LLM_ENGINE_H
#define COMFORTFORU_LLM_ENGINE_H

#endif //COMFORTFORU_LLM_ENGINE_H

#pragma once

#include <string>

#include "llama.h"
#include "chat.h"

// 텍스트 생성 전용 엔진.
// JNI 타입은 여기서 사용하지 않는다.
class GenerationEngine {
public:
    // 수정: 모델 로드 + context + sampler 생성
    GenerationEngine(
            const std::string &modelPath,
            int contextSize
    );

    // 수정: native 자원 해제
    ~GenerationEngine();

    // 수정: prompt -> generated text
    std::string generate(
            const std::string &prompt,
            int maxTokens
    );

    bool loadProjector(const std::string &path);
    std::string generateImage(const std::string &prompt, const std::string &jpeg, int maxTokens);
    bool isValid() const;

private:
    struct mtmd_context *projector = nullptr;
    std::string formatPrompt(const std::string &prompt);
    std::string sample(llama_pos currentPos, int maxTokens);
    llama_model *model = nullptr;
    llama_context *context = nullptr;
    llama_sampler *sampler = nullptr;
    common_chat_templates_ptr chatTemplates;
};
