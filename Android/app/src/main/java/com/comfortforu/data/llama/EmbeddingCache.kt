package com.comfortforu.data.llama

import com.comfortforu.domain.embedding.EmbeddingEngine

class EmbeddingCache(
    private val engine: EmbeddingEngine,
    private val maxEntries: Int = 256,
) : EmbeddingEngine {
    init { require(maxEntries > 0) }

    // 편지를 계속 작성해도 원문과 벡터가 앱 수명 동안 무제한으로 쌓이지 않게 한다.
    private val cache = object : LinkedHashMap<EmbeddingCachekey, FloatArray>(16, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<EmbeddingCachekey, FloatArray>): Boolean =
            size > maxEntries
    }

    override val modelId get() = engine.modelId

    @Synchronized
    override fun embed(text: String): FloatArray {
        val key = EmbeddingCachekey(modelId, text)
        // 호출자가 벡터를 변경해도 다음 추천의 입력 벡터는 그대로 유지한다.
        return cache.getOrPut(key) { engine.embed(text).copyOf() }.copyOf()
    }

    @Synchronized
    fun clear() = cache.clear()
}
