package com.comfortforu.data.llama

import com.comfortforu.domain.embedding.EmbeddingEngine
import org.junit.Assert.assertEquals
import org.junit.Test

class EmbeddingCacheTest {
    @Test fun recentlyUsedVectorsSurviveEvictionAndCallerEdits() {
        val inputs = mutableListOf<String>()
        val engine = object : EmbeddingEngine {
            override val modelId = "test"
            override fun embed(text: String): FloatArray {
                inputs += text
                return floatArrayOf(1f)
            }
        }
        val cache = EmbeddingCache(engine, maxEntries = 2)
        cache.embed("a")[0] = 9f
        cache.embed("b")
        assertEquals(1f, cache.embed("a").single(), 0f)
        cache.embed("c")
        cache.embed("a")
        cache.embed("b")
        assertEquals(listOf("a", "b", "c", "b"), inputs)
    }
}
