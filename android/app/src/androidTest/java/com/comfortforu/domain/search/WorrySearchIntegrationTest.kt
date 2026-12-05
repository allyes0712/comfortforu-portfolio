package com.comfortforu.domain.search

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.LargeTest
import com.comfortforu.data.llama.LlamaEmbeddingEngine
import com.comfortforu.data.llama.ModelFileManager
import com.comfortforu.data.loader.JsonLoader
import com.comfortforu.domain.embedding.EmbeddingSimilarityScorer
import com.comfortforu.domain.embedding.WorryEmbeddingBuilder
import com.comfortforu.domain.labelScoring.LabelSimilarityScorer
import com.comfortforu.domain.model.worry.WorryMetadata
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@LargeTest
class WorrySearchIntegrationTest {
    @Test
    fun retrieveAndRerankReturnsTopMatches() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val worries = JsonLoader(context).loadWorries()
        assertTrue("검색할 고민 데이터가 필요합니다", worries.isNotEmpty())
        val modelFile = ModelFileManager.copyModelToInternal(
            context, "embeddinggemma-300m-Q4_0.gguf"
        )

        LlamaEmbeddingEngine(modelFile).use { engine ->
            val embeddedWorries = WorryEmbeddingBuilder(engine).build(worries)
            val retriever = DefaultWorryRetriever(engine, EmbeddingSimilarityScorer())
            val reranker = DefaultWorryReranker(LabelSimilarityScorer())
            val source = worries.first()
            val candidates = retriever.retrieve(
                source.text, source.caseSentence, embeddedWorries, topK = 30
            )
            val results = reranker.rerank(
                candidates,
                WorryMetadata(source.emotions, source.situations, source.solution),
                topK = 5
            )

            assertEquals(minOf(30, worries.size), candidates.size)
            assertEquals(minOf(5, candidates.size), results.size)
            assertTrue(results.all { it.totalScore.isFinite() })
            assertTrue(results.zipWithNext().all { (a, b) -> a.totalScore >= b.totalScore })
            assertTrue(results.any { it.worry == source })
        }
    }
}
