package com.comfortforu.data.llama

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.filters.LargeTest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertThrows
import org.junit.Test

@LargeTest
class LlamaEmbeddingEngineIntegrationTest {
    @Test fun repeatedRequestsAndOversizedTextLeaveTheEngineReusable() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val file = ModelFileManager.copyModelToInternal(context, "embeddinggemma-300m-Q4_0.gguf")
        LlamaEmbeddingEngine(file).use { engine ->
            val text = "다시 시작하는 마음 🌱"
            val expected = engine.embed(text)
            // 서로 다른 문장들이 한 컨텍스트 용량을 넘은 뒤에도 첫 문장의 벡터는 같아야 한다.
            repeat(8) { engine.embed("마음 ".repeat(90) + it) }
            assertThrows(IllegalStateException::class.java) { engine.embed("고민 ".repeat(2048)) }
            assertArrayEquals(expected, engine.embed(text), 0.00001f)
        }
    }
}
