package com.comfortforu.domain.retrieval

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.embedding.EmbeddingEngine
import com.comfortforu.domain.model.worry.WorryAction
import com.comfortforu.domain.model.worry.WorryMetadata
import com.comfortforu.domain.usecase.RecommendationAnalysis
import com.comfortforu.domain.usecase.RecommendQuotesUseCase
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.*
import org.junit.Test

class RecommendationTest {
    private fun matrix(vararg rows: FloatArray): FloatMatrix {
        val bytes = ByteBuffer.allocate(rows.size * rows.first().size * 4).order(ByteOrder.LITTLE_ENDIAN)
        rows.forEach { row -> row.forEach { bytes.putFloat(it) } }
        return FloatMatrix(rows.size, rows.first().size, bytes)
    }

    @Test fun lessonContractChecks() = runCoreChecks()

    @Test fun voteBonusAndTiesAreDeterministic() {
        val vector = floatArrayOf(1f, 0f)
        val worries = listOf(DbWorry("w1", 0, "a", setOf("q1", "q2")),
            DbWorry("w2", 1, "b", setOf("q2")))
        val quotes = listOf(DbQuote("q2", 1, "two", "b"), DbQuote("q1", 0, "one", "a"))
        val matrix = matrix(vector, vector)
        val recommender = QuoteRecommender(worries, quotes, matrix, matrix)
        val voted = recommender.recommend(vector, vector)
        assertEquals(listOf("q2", "q1"), voted.map { it.quote.id })
        assertEquals(1.05f, voted.first().score, 0.00001f)
        assertEquals(2, voted.first().votes)
        assertEquals(listOf("q1", "q2"), recommender.recommend(vector, vector, voteBonus = 0f).map { it.quote.id })
        assertEquals(1, recommender.recommend(vector, vector, topK = 1).size)
    }

    @Test fun labelAliasesMatchWithoutInventingEmotions() {
        val vector = floatArrayOf(1f, 0f)
        val matrix = matrix(vector)
        val recommender = QuoteRecommender(listOf(DbWorry("w", 0, "a", setOf("q"))),
            listOf(DbQuote("q", 0, "one", "a", situations = setOf("실패/미달"), solution = "Hope Induction")),
            matrix, matrix)
        val result = recommender.recommend(vector, vector,
            QueryLabels(situations = setOf("실패/좌절"), emotions = setOf("슬픔"), solution = "HOPE_MOTIVATION"))
        assertEquals(0.2f, result.single().labelBonus, 0.00001f)
        val withoutBonus = recommender.recommend(vector, vector,
            QueryLabels(situations = setOf("실패/좌절"), solution = "HOPE_MOTIVATION"),
            enableLabelBonus = false).single()
        assertEquals(0f, withoutBonus.labelBonus, 0f)
        assertEquals(1f, withoutBonus.score, 0.00001f)
    }

    private fun useCase(
        embedded: MutableList<String> = mutableListOf(),
        summary: String = "피로한 상태",
        vector: FloatArray = floatArrayOf(1f, 0f),
        failSelection: Boolean = false,
    ): RecommendQuotesUseCase {
        val matrix = matrix(floatArrayOf(1f, 0f))
        val recommender = QuoteRecommender(listOf(DbWorry("w", 0, "a", setOf("q"))),
            listOf(DbQuote("q", 0, "쉬어도 괜찮아요", "피로", situations = setOf("직장"),
                emotions = setOf("피로"), author = "저자")), matrix, matrix)
        val analyzer = object : WorryAnalyzer {
            override fun extractCase(text: String) = summary
            override fun extractMetadata(text: String) = WorryMetadata(setOf("피로"), setOf("직장"), null)
            override fun extractActions(text: String): List<WorryAction> = error("Actions are not used")
        }
        val embedder = object : EmbeddingEngine {
            override val modelId = "fake"
            override fun embed(text: String): FloatArray { embedded.add(text); return vector }
        }
        val selector = object : QuoteComfortSelector {
            override fun select(input: String, candidates: List<Recommendation>): ComfortRecommendation {
                assertEquals("지쳤어요", input)
                check(!failSelection) { "Selection failed" }
                return ComfortRecommendation(candidates.single(), "잠시 쉬어가도 괜찮아요.")
            }
        }
        return RecommendQuotesUseCase(recommender, embedder, analyzer, "task: search result | query: ", 2, selector)
    }

    @Test fun pipelineEmbedsOnlyInputAndSummaryWithOnePrefix() {
        val embedded = mutableListOf<String>()
        val result = useCase(embedded).recommend("  지쳤어요  ")
        assertEquals(listOf("task: search result | query: 지쳤어요", "task: search result | query: 피로한 상태").sorted(), embedded.sorted())
        assertEquals("피로한 상태", result.summary)
        assertEquals(setOf("피로"), result.labels.emotions)
        assertEquals("저자", result.recommendations.single().quote.author)
        assertEquals(result.recommendations.single(), result.selected?.recommendation)
        assertEquals("잠시 쉬어가도 괜찮아요.", result.selected?.comfort)
        assertEquals(0.2f, result.recommendations.single().labelBonus, 0.00001f)
        assertEquals(1.2f, result.recommendations.single().score, 0.00001f)
    }

    @Test fun photoLetterReplyUsesPreparedAnalysisWithoutExtractingItAgain() {
        val prepared = useCase().analyze("지쳤어요")
        val embedded = mutableListOf<String>()
        // 재추출을 시도하면 빈 요약 때문에 실패해야 한다.
        val result = useCase(embedded, summary = "").recommendAnalyzed("지쳤어요", prepared) {
            assertEquals(prepared, it)
        }
        assertEquals(prepared.labels, result.labels)
        assertEquals(listOf("task: search result | query: 지쳤어요"), embedded)
    }

    @Test fun blankInputAndSummaryFailBeforeEmbedding() {
        val embedded = mutableListOf<String>()
        assertThrows(IllegalArgumentException::class.java) { useCase(embedded).recommend("  ") }
        assertThrows(IllegalArgumentException::class.java) { useCase(embedded, summary = " ").recommend("고민") }
        assertTrue(embedded.isEmpty())
    }

    @Test fun extractedLabelsArePublishedEvenIfFinalSelectionFails() {
        var captured: RecommendationAnalysis? = null
        assertThrows(IllegalStateException::class.java) {
            useCase(failSelection = true).recommend("지쳤어요") { captured = it }
        }
        assertEquals(listOf(1f, 0f), captured?.summaryVector)
        assertEquals("피로한 상태", captured?.summary)
        assertEquals(setOf("피로"), captured?.labels?.emotions)
        assertEquals(setOf("직장"), captured?.labels?.situations)
    }

    @Test fun invalidModelVectorsAreRejected() {
        for (vector in listOf(floatArrayOf(), floatArrayOf(1f), floatArrayOf(0f, 0f), floatArrayOf(Float.NaN, 0f))) {
            assertThrows(IllegalArgumentException::class.java) { useCase(vector = vector).recommend("고민") }
        }
    }

    @Test fun malformedMatricesAndDuplicateIdsAreRejected() {
        assertThrows(IllegalArgumentException::class.java) { matrix(floatArrayOf(2f, 0f)) }
        assertThrows(IllegalArgumentException::class.java) { FloatMatrix(2, 2, ByteBuffer.allocate(4)) }
        val vectors = matrix(floatArrayOf(1f, 0f), floatArrayOf(0f, 1f))
        assertThrows(IllegalArgumentException::class.java) {
            QuoteRecommender(listOf(DbWorry("same", 0, "a", setOf("q")), DbWorry("same", 1, "b", setOf("q"))),
                listOf(DbQuote("q", 0, "quote", "case"), DbQuote("q2", 1, "quote2", "case2")), vectors, vectors)
        }
    }
}
