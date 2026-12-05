package com.comfortforu.data.llama

internal object LlamaNative {
    init {
        System.loadLibrary("comfort_llama")
    }

    external fun init()

    // 모델 토크나이저는 표준 UTF-8을 사용한다. 이모지와 NUL도 원래 바이트 그대로 전달한다.
    fun loadEmbeddingModel(modelPath: String): Long = loadEmbeddingModelUtf8(modelPath.encodeToByteArray())
    private external fun loadEmbeddingModelUtf8(path: ByteArray): Long

    fun embed(handle: Long, text: String): FloatArray =
        checkNotNull(embedUtf8(handle, text.encodeToByteArray())) {
            "임베딩을 계산하지 못했습니다. 내용을 줄여 다시 시도해 주세요."
        }
    private external fun embedUtf8(handle: Long, text: ByteArray): FloatArray?

    fun loadGenerationModel(modelPath: String, contextSize: Int = 2048): Long =
        loadGenerationModelUtf8(modelPath.encodeToByteArray(), contextSize)
    private external fun loadGenerationModelUtf8(path: ByteArray, contextSize: Int): Long

    fun generate(handle: Long, prompt: String, maxToken: Int, image: ByteArray? = null): String =
        checkNotNull(generateUtf8(handle, prompt.encodeToByteArray(), maxToken, image)).decodeToString()
    private external fun generateUtf8(handle: Long, prompt: ByteArray, maxToken: Int, image: ByteArray?): ByteArray?
    external fun loadProjector(handle: Long, path: ByteArray): Boolean

    external fun freeEmbeddingModel(handle: Long)
    external fun freeGenerationModel(handle: Long)
}
