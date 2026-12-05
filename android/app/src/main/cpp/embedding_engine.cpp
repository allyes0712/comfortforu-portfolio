//
// Created by daydong on 2026. 9. 22..
//String
//↓
//tokenize
//↓
//decode
//↓
//embedding
//↓
//vector<float>

#include "embedding_engine.h"

#include <cmath>
#include <stdexcept>
#include <vector>

#include "common.h"


EmbeddingEngine::EmbeddingEngine(
        const std::string &modelPath
) {
    // 수정: llama model 기본 설정
    llama_model_params modelParams =
            llama_model_default_params();

    // 수정: GGUF 모델 로드
    model =
            llama_model_load_from_file(
                    modelPath.c_str(),
                    modelParams
            );

    if (model == nullptr) {
        return;
    }

    // 수정: 임베딩용 context 설정
    llama_context_params contextParams =
            llama_context_default_params();

    contextParams.embeddings = true;
    contextParams.pooling_type =
            LLAMA_POOLING_TYPE_MEAN;

    contextParams.n_ctx = 512;
    contextParams.n_batch = contextParams.n_ctx;

    context =
            llama_init_from_model(
                    model,
                    contextParams
            );

    // 수정: context 생성 실패 시 이미 로드한 model 정리
    if (context == nullptr) {
        llama_model_free(model);
        model = nullptr;
    }
}


EmbeddingEngine::~EmbeddingEngine() {
    // 수정: context 먼저 해제
    if (context != nullptr) {
        llama_free(context);
        context = nullptr;
    }

    // 수정: model 해제
    if (model != nullptr) {
        llama_model_free(model);
        model = nullptr;
    }
}


bool EmbeddingEngine::isValid() const {
    return model != nullptr &&
           context != nullptr;
}


std::vector<float> EmbeddingEngine::embed(
        const std::string &text
) {
    if (!isValid()) {
        return {};
    }

    // 수정: 모델의 tokenizer/vocab 획득
    const llama_vocab *vocab =
            llama_model_get_vocab(model);

    // 수정: 입력 문자열 -> token id 배열
    std::vector<llama_token> tokens =
            common_tokenize(
                    vocab,
                    text,
                    true,
                    true
            );

    if (tokens.empty()) {
        return {};
    }

    if (tokens.size() > llama_n_ctx(context)) {
        return {};
    }

    // 수정: llama.cpp에 전달할 batch 생성
    llama_batch batch =
            llama_batch_init(
                    static_cast<int32_t>(tokens.size()),
                    0,
                    1
            );

    // 수정: 각 token을 sequence 0에 추가
    for (size_t i = 0; i < tokens.size(); i++) {
        common_batch_add(
                batch,
                tokens[i],
                static_cast<llama_pos>(i),
                {0},
                true
        );
    }

    // 독립적인 문장마다 이전 sequence의 KV 상태를 비워 배치가 누적되지 않도록 한다.
    llama_memory_clear(llama_get_memory(context), true);

    // 수정: 실제 forward inference
    const int decodeResult =
            llama_decode(
                    context,
                    batch
            );

    if (decodeResult != 0) {
        llama_batch_free(batch);
        return {};
    }

    // 수정: pooling된 문장 임베딩 획득
    const float *embedding =
            llama_get_embeddings_seq(
                    context,
                    0
            );

    if (embedding == nullptr) {
        llama_batch_free(batch);
        return {};
    }

    // 수정: 모델 임베딩 차원
    const int dimension =
            llama_model_n_embd_out(model);

    // 수정: L2 normalization
    double squaredSum = 0.0;

    for (int i = 0; i < dimension; i++) {
        squaredSum +=
                embedding[i] * embedding[i];
    }

    const double magnitude =
            std::sqrt(squaredSum);

    std::vector<float> result(dimension);

    for (int i = 0; i < dimension; i++) {
        result[i] =
                magnitude > 0.0
                ? static_cast<float>(
                        embedding[i] / magnitude
                )
                : embedding[i];
    }

    // 수정: batch는 이 호출에서만 쓰므로 바로 해제
    llama_batch_free(batch);

    return result;
}