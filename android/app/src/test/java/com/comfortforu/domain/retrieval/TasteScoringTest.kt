package com.comfortforu.domain.retrieval

import org.junit.Assert.*
import org.junit.Test

class TasteScoringTest {
    private val config = TasteRecommendationConfig()
    private val scorer = TasteScorer(config)
    private fun candidate(row: Int, semantic: Float, novelty: Float = 0f) =
        TasteCandidate(DbQuote("$row", row, "명언", "상황"), semantic, semantic * .8f, novelty)

    @Test fun noRecentQuotesMeansNoPenalty() {
        assertEquals(0f, scorer.novelty(floatArrayOf(1f, 0f), emptyList()), 0f)
        assertEquals(.85f, scorer.finalScore(1f, 0f), .00001f)
    }
    @Test fun identicalRecentQuoteIsPenalizedAndOppositeCannotEarnBonus() {
        val vector = floatArrayOf(1f, 0f)
        assertEquals(1f, scorer.novelty(vector, listOf(vector)), 0f)
        assertEquals(0f, scorer.novelty(vector, listOf(floatArrayOf(-1f, 0f))), 0f)
        assertTrue(scorer.finalScore(.8f, 1f) < scorer.finalScore(.8f, 0f))
    }
    @Test fun explorationChoosesRelatedModerateNovelCandidate() {
        val good = candidate(1, .55f)
        val result = TasteExplorationSelector(config).select(listOf(candidate(0, .99f), good,
            candidate(2, -.8f), candidate(3, .5f, 1f)))
        assertSame(good, result)
    }
    @Test fun explorationDoesNotForceUnrelatedOutlierWhenPoolIsEmpty() {
        assertNull(TasteExplorationSelector(config).select(listOf(candidate(0, -.8f), candidate(1, .1f))))
        assertNotNull(TasteExplorationSelector(config).select(listOf(candidate(0, .95f))))
    }
    @Test fun defaultWeightsPreservePreferenceAndRankingFormula() {
        assertEquals(.8f * .7f + .2f * .4f, scorer.preference(.7f, .4f), .00001f)
        assertEquals(.85f * .6f - .15f * .9f, scorer.finalScore(.6f, .9f), .00001f)
        assertThrows(IllegalArgumentException::class.java) { TasteRecommendationConfig(semanticWeight = 2f) }
    }
}
