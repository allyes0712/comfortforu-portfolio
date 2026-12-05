package com.comfortforu.domain.usecase

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.embedding.EmbeddingEngine
import com.comfortforu.domain.embedding.EmbeddingSimilarityScorer
import com.comfortforu.domain.embedding.WorryEmbeddingBuilder
import com.comfortforu.domain.labelScoring.LabelSimilarityScorer
import com.comfortforu.domain.model.worry.Worry
import com.comfortforu.domain.model.worry.WorryAction
import com.comfortforu.domain.model.worry.WorryMetadata
import com.comfortforu.domain.search.DefaultWorryReranker
import com.comfortforu.domain.search.DefaultWorryRetriever
import org.junit.Assert.*
import org.junit.Test

class SearchWorriesUseCaseTest {
    private val labels = WorryMetadata(emptySet(), emptySet(), null)
    private val analyzer = object : WorryAnalyzer {
        override fun extractCase(text: String) = text
        override fun extractMetadata(text: String) = labels
        override fun extractActions(text: String): List<WorryAction> = emptyList()
    }
    private val embedder = object : EmbeddingEngine {
        override val modelId = "test"
        override fun embed(text: String) = floatArrayOf(1f)
    }
    private val worries = WorryEmbeddingBuilder(embedder).build((1..12).map {
        Worry("걱정 $it", "고민", emptySet(), emptySet(), null)
    })
    private val search = SearchWorriesUseCase(analyzer, DefaultWorryRetriever(embedder, EmbeddingSimilarityScorer()),
        DefaultWorryReranker(LabelSimilarityScorer()))

    @Test fun previewsFollowRequestedSizeAndAvailableCandidates() {
        for ((pool, limit) in listOf(10 to 7, 2 to 8, 8 to 0, 8 to 2)) {
            val result = search.search("고민", worries, pool, limit)
            assertEquals(minOf(pool, limit), result.retrievedWorries.size)
            assertEquals(result.retrievedWorries.size, result.matchedWorries.size)
            assertTrue(result.matchedWorries.all { it.labelScore.solution == 0.0 })
        }
    }

    @Test fun rejectsBlankQueriesAndNegativeLimits() {
        assertThrows(IllegalArgumentException::class.java) { search.search(" ", worries) }
        assertThrows(IllegalArgumentException::class.java) { search.search("고민", worries, -1, 0) }
        assertThrows(IllegalArgumentException::class.java) { search.search("고민", worries, 1, -1) }
    }
}
