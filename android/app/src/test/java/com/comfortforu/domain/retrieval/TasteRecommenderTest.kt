package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.*
import org.junit.Test

class TasteRecommenderTest {
    private val quotes = (0..5).map { DbQuote("q$it", it, "명언 $it", "상황 $it",
        situations = setOf(if (it < 3) "가족" else "도전"), author = "저자") }
    private val raw = listOf(floatArrayOf(1f,0f), floatArrayOf(.99f,.1f), floatArrayOf(.9f,.2f),
        floatArrayOf(0f,1f), floatArrayOf(.1f,.99f), floatArrayOf(-1f,0f))
    private fun engine(): TasteRecommender {
        val buffer = ByteBuffer.allocate(6 * 2 * 4).order(ByteOrder.LITTLE_ENDIAN)
        raw.forEach { unitVector(it).forEach(buffer::putFloat) }
        return TasteRecommender(quotes, FloatMatrix(6, 2, buffer))
    }
    private fun saved(index: Int, id: String = "ticket$index") = WorryTicket(id, "", quotes[index].text,
        author = "저자", comfort = "", keyword = "", createdAt = 1)

    @Test fun savedQuoteIsExcludedAndSimilarQuoteRanksFirst() {
        val feed = engine().recommend(listOf(saved(0)))
        assertEquals(1, feed.matchedSavedCount)
        assertEquals("q1", feed.picks.first().quote.id)
        assertFalse(feed.picks.any { it.quote.id == "q0" })
        assertEquals("가족", feed.picks.first().sharedSituation)
        assertTrue(feed.picks[3].discovery)
    }
    @Test fun coldStartIsDiverseAndDoesNotInventPreference() {
        val feed = engine().recommend(emptyList(), 4)
        assertEquals(0, feed.matchedSavedCount)
        assertTrue(feed.picks.all { it.discovery })
        assertEquals(4, feed.picks.map { it.quote.id }.distinct().size)
        assertEquals(setOf("가족", "도전"), feed.picks.flatMap { it.quote.situations }.toSet())
    }
    @Test fun duplicateScrapsDoNotAmplifyPreference() {
        assertEquals(engine().recommend(listOf(saved(0))), engine().recommend(listOf(saved(0), saved(0, "other"))))
    }
    @Test fun addingAndRemovingLikesChangesRecommendations() {
        val engine = engine()
        val first = engine.recommend(listOf(saved(0)))
        assertEquals("q4", engine.recommend(listOf(saved(3))).picks.first().quote.id)
        assertEquals(first, engine.recommend(listOf(saved(0))))
        assertTrue(engine.recommend(quotes.indices.map(::saved)).picks.isEmpty())
    }
    @Test fun unknownSavedQuoteFallsBackToDiscovery() {
        val feed = engine().recommend(listOf(saved(0).copy(quote = "이전 데이터의 명언")))
        assertEquals(0, feed.matchedSavedCount)
        assertTrue(feed.picks.all { it.discovery })
    }

    @Test fun recentHistoryChangesRankingWithoutChangingSavedPreference() {
        val engine = engine()
        val saved = listOf(saved(0), saved(3))
        val first = engine.recommend(saved, limit = 1).picks.single().quote.id
        val next = engine.recommend(saved, limit = 1, recentQuoteIds = listOf(first)).picks.single().quote.id
        assertNotEquals(first, next)
        assertEquals(first, engine.recommend(saved, limit = 1).picks.single().quote.id)
    }

    @Test fun unknownRecentIdsAreIgnoredAndResultsAreUnique() {
        val engine = engine()
        assertEquals(engine.recommend(listOf(saved(0))), engine.recommend(listOf(saved(0)), recentQuoteIds = listOf("missing")))
        val feed = engine.recommend(listOf(saved(0)), limit = 100)
        assertEquals(5, feed.picks.size)
        assertEquals(5, feed.picks.map { it.quote.id }.distinct().size)
        assertEquals(listOf(false, false, false, true, false), feed.picks.map { it.discovery })
    }
}
