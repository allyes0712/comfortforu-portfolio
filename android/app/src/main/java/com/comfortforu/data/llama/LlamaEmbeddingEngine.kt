package com.comfortforu.data.llama

import com.comfortforu.domain.embedding.EmbeddingEngine
import java.io.File

class LlamaEmbeddingEngine(
    private val modelFile: File
) : EmbeddingEngine, AutoCloseable {

    override val modelId: String =
        modelFile.nameWithoutExtension

    private var handle: Long = 0L

    init {
        // llama.cpp 공통 초기화
        LlamaNative.init()

        // modelFile에서 실제 모델 경로를 가져와 로드
        handle =
            LlamaNative.loadEmbeddingModel(
                modelFile.absolutePath
            )

        require(handle != 0L) {
            "Failed to load embedding model"
        }
    }

    @Synchronized
    override fun embed(
        text: String
    ): FloatArray {
        check(handle != 0L) {
            "LlamaEmbeddingEngine is closed"
        }

        return LlamaNative.embed(
            handle,
            text
        )
    }

    @Synchronized
    override fun close() {
        if (handle == 0L) return

        val handleToFree = handle

        // 먼저 0으로 바꿔 재사용/중복 해제 방지
        handle = 0L

        LlamaNative.freeEmbeddingModel(
            handleToFree
        )
    }
}