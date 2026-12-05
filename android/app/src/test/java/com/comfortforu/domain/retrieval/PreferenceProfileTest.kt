package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import org.junit.Assert.*
import org.junit.Test

class PreferenceProfileTest {
    private val config = TasteRecommendationConfig()
    private val scorer = TasteScorer(config)
    private val quotes = (0..3).map { DbQuote("q$it", it, "명언 $it", "상황",
        situations = setOf(if (it < 2) "가족" else "도전"), solution = if (it < 2) "Hope" else "Acceptance",
        behavior = "KEEP") }
    private val vectors = mapOf("q0" to floatArrayOf(1f, 0f), "q1" to unitVector(floatArrayOf(.99f, .01f)),
        "q2" to floatArrayOf(0f, 1f), "q3" to unitVector(floatArrayOf(.01f, .99f)))
    private val builder = PreferenceProfileBuilder(config)
    private fun saved(index: Int, id: String = "s$index") = WorryTicket(id, "", quotes[index].text,
        comfort = "", keyword = "", createdAt = 1)

    @Test fun emptyProfileHasNoCentroidsOrLabels() {
        val profile = builder.build(emptyList(), vectors)
        assertTrue(profile.centroids.isEmpty())
        assertTrue(profile.labels.situations.isEmpty())
        assertEquals(0f, scorer.semantic(vectors.getValue("q0"), profile), 0f)
    }
    @Test fun singleSaveUsesUnitCentroidAndOriginalLabelFormula() {
        val profile = builder.build(quotes.take(1), vectors)
        assertEquals(1, profile.centroids.size)
        assertEquals(1f, scorer.semantic(vectors.getValue("q0"), profile), .00001f)
        val candidate = quotes[0].copy(situations = setOf("가족", "도전"))
        assertEquals(.6f * .5f + .3f + .1f, scorer.label(candidate, profile.labels), .00001f)
    }
    @Test fun distinctTopicsRetainSeparateCentroids() {
        val profile = builder.build(quotes, vectors)
        assertEquals(2, profile.centroids.size)
        assertTrue(scorer.semantic(floatArrayOf(1f, 0f), profile) > .99f)
        assertTrue(scorer.semantic(floatArrayOf(0f, 1f), profile) > .99f)
        assertEquals(.5f, profile.labels.situations.getValue("가족"), 0f)
        assertEquals(.5f, profile.labels.solutions.getValue("Hope"), 0f)
        assertEquals(1f, profile.labels.actions.getValue("KEEP"), 0f)
    }
    @Test fun sameTopicNeedsOnlyOneCentroid() {
        val same = vectors.mapValues { floatArrayOf(1f, 0f) }
        val profile = builder.build(quotes, same)
        assertEquals(1, profile.centroids.size)
        assertEquals(1f, scorer.semantic(floatArrayOf(1f, 0f), profile), .00001f)
    }
    @Test fun smallSampleMeanIsRenormalizedAndCancellationIsSafe() {
        val profile = builder.build(listOf(quotes[0], quotes[2]), vectors)
        assertEquals(1, profile.centroids.size)
        assertEquals(1f, scorer.semantic(unitVector(floatArrayOf(1f, 1f)), profile), .00001f)
        val opposite = vectors + ("q2" to floatArrayOf(-1f, 0f))
        val cancelled = builder.build(listOf(quotes[0], quotes[2]), opposite)
        assertTrue(scorer.semantic(floatArrayOf(1f, 0f), cancelled).isFinite())
        assertEquals(1f, scorer.semantic(floatArrayOf(1f, 0f), cancelled), .00001f)
    }
    @Test fun duplicateAndReorderedSavesReuseProfileButMembershipChangesInvalidateIt() {
        val cache = PreferenceProfileCache(quotes, vectors, builder)
        val first = cache.get(listOf(saved(0), saved(2)))
        assertSame(first, cache.get(listOf(saved(2), saved(0), saved(0, "duplicate"))))
        assertEquals(2, first.savedQuoteIds.size)
        val added = cache.get(listOf(saved(0), saved(2), saved(3)))
        assertNotSame(first, added)
        val removed = cache.get(listOf(saved(0)))
        assertNotSame(added, removed)
        assertEquals(setOf("q0"), removed.savedQuoteIds)
        assertEquals(1f, removed.labels.situations.getValue("가족"), 0f)
    }
    @Test fun aggregatedLabelsUseWholeProfile() {
        val profile = builder.build(quotes, vectors)
        // situation: 0.5 / (1 + 1 - 0.5), solution: 0.5, action: 1.0
        assertEquals(.6f / 3f + .3f * .5f + .1f, scorer.label(quotes[0], profile.labels), .00001f)
        assertEquals(0f, scorer.label(quotes[0].copy(situations = emptySet(), solution = null, behavior = null), profile.labels), 0f)
    }
    @Test fun profileDoesNotDependOnSaveOrder() {
        val first = builder.build(quotes, vectors)
        val reversed = builder.build(quotes.reversed(), vectors)
        assertEquals(first.centroids.size, reversed.centroids.size)
        vectors.values.forEach { assertEquals(scorer.semantic(it, first), scorer.semantic(it, reversed), 0f) }
    }
}
