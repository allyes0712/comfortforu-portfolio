package com.comfortforu.data.llama

import com.comfortforu.domain.llm.LlmEngine
import java.io.File

class LlamaLlmEngine (modelPath: String, contextSize: Int=2048, private val maxTokens:Int): LlmEngine, AutoCloseable {
    private var handle: Long

    init {
        LlamaNative.init()
        handle= LlamaNative.loadGenerationModel(
            modelPath=modelPath, contextSize=contextSize
        )

        check(handle != 0L) {
            val modelFile = File(modelPath)
            "Failed to load generation model: path=$modelPath, " +
                "exists=${modelFile.isFile}, size=${modelFile.length()} bytes"
        }
    }

    @Synchronized
    override fun generate(prompt: String): String {
        check(handle != 0L) { "LlamaLlmEngine is closed" }
        return LlamaNative.generate(
            handle=handle,
            prompt=prompt,
            maxToken=maxTokens
        )
    }

    private var projectorPath: String? = null

    @Synchronized
    fun loadProjector(path: String) {
        if (projectorPath == path) return
        check(handle != 0L && LlamaNative.loadProjector(handle, path.encodeToByteArray())) {
            "선택한 GGUF 본체와 호환되는 비전 mmproj 파일을 확인해 주세요."
        }
        projectorPath = path
    }

    @Synchronized
    fun generateImage(prompt: String, image: ByteArray): String =
        LlamaNative.generate(handle, prompt, maxTokens, image).trim().also {
            check(it.isNotEmpty()) { "사진 해석에 실패했습니다. 편지를 줄이거나 다른 사진으로 시도해 주세요." }
        }

    @Synchronized
    override fun close() {
        if (handle == 0L) return
        val handleToFree = handle
        handle = 0L
        LlamaNative.freeGenerationModel(handleToFree)
    }

}
