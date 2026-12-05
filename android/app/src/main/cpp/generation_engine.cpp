//
// generation_engine.cpp
//
// 역할
// - GGUF 생성 모델 로드
// - llama.cpp context 생성
// - sampler 생성
// - 입력 prompt tokenize
// - prompt prefill
// - token을 하나씩 생성
// - 최종 문자열 반환
//

#include "generation_engine.h"

#include <string>
#include <vector>
#include <exception>
#include <android/log.h>

#include "common.h"
#include "mtmd-helper.h"


// ----------------------------------------------------------
// 생성자
//
// 1. GGUF 모델 로드
// 2. generation용 context 생성
// 3. sampler 생성
// ------------------------------------------------------------
GenerationEngine::GenerationEngine(
        const std::string &modelPath,
        int contextSize
) {
    // 모델 로딩 기본 설정
    llama_model_params modelParams =
            llama_model_default_params();

    // GGUF 모델 로드
    model =
            llama_model_load_from_file(
                    modelPath.c_str(),
                    modelParams
            );

    // 모델 로드 실패
    if (model == nullptr) {
        return;
    }

    try {
        chatTemplates = common_chat_templates_init(model, "");
    } catch (const std::exception &error) {
        __android_log_print(ANDROID_LOG_ERROR, "GenerationEngine",
                            "Chat template initialization failed: %s", error.what());
        llama_model_free(model);
        model = nullptr;
        return;
    }


    // --------------------------------------------------------
    // Generation용 context 생성
    // --------------------------------------------------------

    llama_context_params contextParams =
            llama_context_default_params();

    // embedding이 아니라 text generation 용도
    contextParams.embeddings = false;

    // 모델이 한 번에 볼 수 있는 최대 token 수
    contextParams.n_ctx = contextSize;

    // 한 번의 decode에서 처리 가능한 batch 크기
    contextParams.n_batch = contextSize;

    context =
            llama_init_from_model(
                    model,
                    contextParams
            );

    // context 생성 실패 시 모델도 해제
    if (context == nullptr) {
        llama_model_free(model);
        model = nullptr;
        return;
    }


    // --------------------------------------------------------
    // Sampler 생성
    //
    // sampler:
    // 모델이 계산한 logits를 보고
    // 실제 다음 token을 선택하는 역할
    // --------------------------------------------------------

    llama_sampler_chain_params samplerParams =
            llama_sampler_chain_default_params();

    sampler =
            llama_sampler_chain_init(
                    samplerParams
            );

    // temperature를 0으로 두어
    // 구조화 추출 결과를 최대한 안정적으로 만듦
    llama_sampler_chain_add(
            sampler,
            llama_sampler_init_temp(0.0f)
    );

    // logits 분포에서 실제 token 선택
    llama_sampler_chain_add(
            sampler,
            llama_sampler_init_dist(
                    LLAMA_DEFAULT_SEED
            )
    );
}


// ------------------------------------------------------------
// 소멸자
//
// native에서 생성한 자원들을 정리
// ------------------------------------------------------------
GenerationEngine::~GenerationEngine() {
    if (projector) mtmd_free(projector);

    if (sampler != nullptr) {
        llama_sampler_free(sampler);
        sampler = nullptr;
    }

    if (context != nullptr) {
        llama_free(context);
        context = nullptr;
    }

    if (model != nullptr) {
        llama_model_free(model);
        model = nullptr;
    }
}


// ------------------------------------------------------------
// Engine이 정상적으로 초기화되어 있는지 확인
// ------------------------------------------------------------
bool GenerationEngine::isValid() const {
    return model != nullptr &&
           context != nullptr &&
           sampler != nullptr &&
           chatTemplates != nullptr;
}


// ------------------------------------------------------------
// 텍스트 생성
//
// 전체 흐름
//
// prompt
// ↓
// tokenize
// ↓
// prompt prefill
// ↓
// logits 생성
// ↓
// next token 선택
// ↓
// token -> text 변환
// ↓
// 생성한 token을 다시 모델에 입력
// ↓
// 반복
// ↓
// result 반환
// ------------------------------------------------------------
std::string GenerationEngine::generate(
        const std::string &prompt,
        int maxTokens
) {
    if (!isValid()) {
        return "";
    }


    // --------------------------------------------------------
    // 1. 이전 generation 상태 초기화
    //
    // 같은 GenerationEngine을 여러 번 재사용하므로
    // 이전 요청의 context 상태를 제거해야 함
    // --------------------------------------------------------

    llama_memory_clear(
            llama_get_memory(context),
            true
    );

    // sampler 내부 상태도 초기화
    llama_sampler_reset(sampler);


    // --------------------------------------------------------
    // 2. 모델 vocab 가져오기
    //
    // vocab에는 token 정보가 들어 있음
    // --------------------------------------------------------

    const llama_vocab *vocab =
            llama_model_get_vocab(model);


    // --------------------------------------------------------
    // 3. Prompt tokenize
    //
    // 문자열을 모델이 이해할 수 있는 token ID 배열로 변환
    //
    // 예:
    //
    // "불안해"
    //
    // ↓
    //
    // [123, 456, ...]
    // --------------------------------------------------------

    const auto formattedPrompt = formatPrompt(prompt);
    if (formattedPrompt.empty()) return "";
    std::vector<llama_token> tokens =
            common_tokenize(
                    vocab,
                    formattedPrompt,

                    // 템플릿 렌더러가 제외한 자동 BOS/EOS 토큰을 추가
                    true,

                    // special token 인식
                    true
            );


    // tokenization 실패
    if (tokens.empty()) {
        return "";
    }


    // prompt가 context 크기보다 크면 처리 불가능
    if (tokens.size() >= llama_n_ctx(context)) {
        return "";
    }


    // --------------------------------------------------------
    // 4. Prompt prefill용 batch 생성
    //
    // prompt 전체 token을 한 번에 모델에 넣기 위한 batch
    // --------------------------------------------------------

    llama_batch batch =
            llama_batch_init(
                    static_cast<int32_t>(
                            tokens.size()
                    ),

                    // embedding 입력 없음
                    0,

                    // sequence 개수
                    1
            );


    // --------------------------------------------------------
    // 5. Prompt token을 batch에 추가
    // --------------------------------------------------------

    for (size_t i = 0; i < tokens.size(); i++) {

        common_batch_add(
                batch,

                // token ID
                tokens[i],

                // token 위치
                static_cast<llama_pos>(i),

                // sequence ID
                {0},

                // 마지막 token에서만 logits 필요
                i == tokens.size() - 1
        );
    }


    // --------------------------------------------------------
    // 6. Prompt prefill
    //
    // prompt 전체를 모델에 넣어
    // 마지막 위치의 logits를 계산
    //
    // 이 logits를 보고 첫 번째 생성 token을 선택하게 됨
    // --------------------------------------------------------

    if (llama_decode(
            context,
            batch
    ) != 0) {

        llama_batch_free(batch);

        return "";
    }


    // prefill batch는 더 이상 필요 없음
    llama_batch_free(batch);


    // --------------------------------------------------------
    // 7. 생성 결과 문자열
    // --------------------------------------------------------

    return sample(static_cast<llama_pos>(tokens.size()), maxTokens);
}

std::string GenerationEngine::formatPrompt(const std::string &prompt) {
    try {
        common_chat_msg message;
        message.role = "user";
        message.content = prompt;

        common_chat_templates_inputs inputs;
        inputs.messages.push_back(message);
        inputs.use_jinja = true;
        inputs.add_generation_prompt = true;
        // 분류 결과에 추론 과정이 섞이지 않도록 설정한다.
        inputs.enable_thinking = false;
        return common_chat_templates_apply(chatTemplates.get(), inputs).prompt;
    } catch (const std::exception &error) {
        __android_log_print(ANDROID_LOG_ERROR, "GenerationEngine",
                            "Chat template application failed: %s", error.what());
        return "";
    }

}

// 같은 언어 모델에 선택한 비전 인코더를 연결하고 로드 성공 후에만 교체한다.
bool GenerationEngine::loadProjector(const std::string &path) {
    auto params = mtmd_context_params_default();
    params.use_gpu = false;
    mtmd::context_ptr candidate(mtmd_init_from_file(path.c_str(), model, params));
    if (!candidate || !mtmd_support_vision(candidate.get())) return false;
    if (projector) mtmd_free(projector);
    projector = candidate.release();
    return true;
}

std::string GenerationEngine::generateImage(const std::string &prompt, const std::string &jpeg, int maxTokens) {
    if (!projector || jpeg.empty()) return "";
    const auto formatted = formatPrompt(std::string(mtmd_default_marker()) + "\n" + prompt);
    if (formatted.empty()) return "";
    mtmd::bitmap_ptr bitmap(mtmd_helper_bitmap_init_from_buf(projector,
        reinterpret_cast<const unsigned char *>(jpeg.data()), jpeg.size(), false,
        mtmd_helper_init_opt_default()).bitmap);
    if (!bitmap) return "";
    const mtmd_bitmap *images[] = {bitmap.get()};
    mtmd_input_text input{formatted.c_str(), formatted.size(), true, true};
    mtmd::input_chunks_ptr chunks(mtmd_input_chunks_init());
    if (mtmd_tokenize(projector, chunks.get(), &input, images, 1) ||
        mtmd_helper_get_n_tokens(chunks.get()) >= llama_n_ctx(context)) return "";
    llama_memory_clear(llama_get_memory(context), true);
    llama_sampler_reset(sampler);
    llama_pos next = 0;
    if (mtmd_helper_eval_chunks(projector, context, chunks.get(), 0, 0,
            llama_n_batch(context), true, &next)) return "";
    return sample(next, maxTokens);
}

std::string GenerationEngine::sample(llama_pos currentPos, int maxTokens) {
    const auto *vocab = llama_model_get_vocab(model);
    std::string result;
    for (int i = 0; i < maxTokens && currentPos < static_cast<llama_pos>(llama_n_ctx(context)); i++) {


        // ----------------------------------------------------
        // 현재 logits에서 다음 token 선택
        // ----------------------------------------------------

        llama_token nextToken =
                llama_sampler_sample(
                        sampler,
                        context,
                        -1
                );


        // ----------------------------------------------------
        // 모델이 종료 token을 생성하면 종료
        // ----------------------------------------------------

        if (llama_vocab_is_eog(
                vocab,
                nextToken
        )) {
            break;
        }


        // ----------------------------------------------------
        // token ID -> 문자열 조각
        //
        // 예:
        //
        // token 123
        // ↓
        // "불"
        //
        // token 456
        // ↓
        // "안"
        // ----------------------------------------------------

        std::string piece =
                common_token_to_piece(
                        context,
                        nextToken
                );


        // 최종 결과 문자열에 추가
        result += piece;


        // ----------------------------------------------------
        // 9. 방금 생성한 token을 다시 모델에 입력
        //
        // 다음 token을 생성하려면
        // 모델이 자신이 직전에 생성한 token도 알아야 함
        // ----------------------------------------------------

        llama_batch nextBatch =
                llama_batch_init(
                        1,
                        0,
                        1
                );


        common_batch_add(
                nextBatch,

                // 방금 생성한 token
                nextToken,

                // 현재 token 위치
                currentPos,

                // sequence ID
                {0},

                // 다음 token 생성을 위해 logits 계산
                true
        );


        // ----------------------------------------------------
        // 10. 생성 token을 context에 반영
        // ----------------------------------------------------

        if (llama_decode(
                context,
                nextBatch
        ) != 0) {

            llama_batch_free(
                    nextBatch
            );

            break;
        }


        llama_batch_free(
                nextBatch
        );


        // 다음 token 위치로 이동
        currentPos++;
    }


    // --------------------------------------------------------
    // 11. 생성 완료
    //
    // JNI를 통해 Kotlin으로 반환될 문자열
    // --------------------------------------------------------

    return result;
}
