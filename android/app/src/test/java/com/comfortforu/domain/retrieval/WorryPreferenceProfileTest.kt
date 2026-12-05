package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.SavedWorryContext
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.notebook.RankedQuote
import com.comfortforu.domain.model.notebook.receiptPages
import kotlinx.serialization.json.Json
import kotlinx.serialization.encodeToString
import org.junit.Assert.*
import org.junit.Test

class WorryPreferenceProfileTest {
    private val quotes = (0..3).map { DbQuote("q$it", it, "quote $it", "CASE $it") }
    private val vectors = mapOf("q0" to floatArrayOf(1f, 0f), "q1" to floatArrayOf(0f, 1f),
        "q2" to unitVector(floatArrayOf(.99f, .1f)), "q3" to floatArrayOf(-1f, 0f))
    private fun ticket(i: Int, text: String = "", label: String = "wrong") = WorryTicket(
        "s$i", text, quotes[i].text, comfort = "", keyword = "", createdAt = 1,
        worryContext = if (text.isEmpty()) null else SavedWorryContext("w$i", setOf(label), setOf(label)))
    private fun cache(embed: (String) -> FloatArray = { if (it == "other") vectors.getValue("q1") else vectors.getValue("q0") }) =
        PreferenceProfileCache(quotes, vectors, PreferenceProfileBuilder(TasteRecommendationConfig()), embed)

    @Test fun sameLabelsCannotMergeUnrelatedWorriesAndCases() {
        val profile = cache().get(listOf(ticket(0, "first"), ticket(1, "other")))
        assertEquals(2, profile.groups.size)
        assertTrue(profile.groups.all { it.emotions.isEmpty() && it.situations.isEmpty() })
    }
    @Test fun differentLabelsCannotSplitSimilarOriginalsAndCases() {
        val profile = cache().get(listOf(ticket(0, "first", "anxiety"), ticket(2, "similar", "sadness")))
        assertEquals(1, profile.groups.size)
        assertEquals(setOf("q0", "q2"), profile.groups.single().anchorQuoteIds)
    }
    @Test fun originalTextMattersEvenWhenCasesAreIdentical() {
        val profile = cache().get(listOf(ticket(0, "first"), ticket(0, "other").copy(id = "second")))
        assertEquals(2, profile.groups.size)
    }
    @Test fun caseMattersEvenWhenOriginalEmbeddingsAreIdentical() {
        val profile = cache().get(listOf(ticket(0, "first"), ticket(1, "similar")))
        assertEquals(2, profile.groups.size)
    }
    @Test fun directSaveAttachesByCaseAndOutlierRemainsSeparate() {
        val profile = cache().get(listOf(ticket(0, "first"), ticket(2), ticket(3)))
        val anchor = profile.groups.single { it.worryIds.isNotEmpty() }
        assertEquals(setOf("q2"), anchor.attachedQuoteIds)
        assertEquals(setOf("q3"), profile.groups.single { it.worryIds.isEmpty() }.attachedQuoteIds)
    }
    @Test fun originalTextSurvivesMissingLabelsAndDeletedHistory() {
        val saved = listOf(ticket(0, "first").copy(worryContext = null))
        val profile = cache().get(saved)
        assertEquals(setOf("s0"), profile.groups.single().worryIds)
        assertEquals(setOf("q0"), profile.groups.single().anchorQuoteIds)
    }
    @Test fun cacheIgnoresLabelsOrderDuplicatesAndUnrelatedHistory() {
        var calls = 0
        val cache = cache { calls++; vectors.getValue("q0") }
        val saved = listOf(ticket(0, "first"), ticket(2))
        val first = cache.get(saved)
        assertSame(first, cache.get(saved.reversed() + saved.first().copy(id = "duplicate")))
        assertSame(first, cache.get(listOf(ticket(0, "first", "newLabel"), ticket(2)),
            listOf(WorryHistoryEntry("unrelated", "another", 1))))
        assertEquals(1, calls)
        cache.get(saved + ticket(3))
        assertEquals(1, calls)
        assertNotSame(first, cache.get(listOf(ticket(0, "edited"), ticket(2))))
        assertEquals(2, calls)
    }
    @Test fun oneOriginalContributesOnceForMultipleReceipts() {
        val saved = listOf(ticket(0, "first"), ticket(2, "first"))
        val first = cache().get(saved)
        val duplicated = cache().get(saved + saved.first().copy(id = "duplicate"))
        val expected = unitVector(FloatArray(2) { vectors.getValue("q0")[it] + vectors.getValue("q2")[it] })
        assertEquals(1f, first.groups.single().centroid.similarity(expected), .00001f)
        assertEquals(1f, duplicated.groups.single().centroid.similarity(expected), .00001f)
    }
    @Test fun noWorryRetainsSmallSampleCaseFallback() {
        val profile = cache().get(listOf(ticket(0), ticket(1)))
        assertTrue(profile.groups.isEmpty())
        assertEquals(1, profile.centroids.size)
        assertEquals(1f, profile.centroids.single().similarity(unitVector(floatArrayOf(1f, 1f))), .00001f)
    }
    @Test fun invalidOriginalEmbeddingFailsInsteadOfUsingLabels() {
        assertThrows(IllegalArgumentException::class.java) { cache { floatArrayOf(0f, 0f) }.get(listOf(ticket(0, "first"))) }
    }
    @Test fun snapshotSurvivesPersistenceHistoryDeletionAndReceiptPaging() {
        val original = ticket(0, "first").copy(alternatives = listOf(RankedQuote("q2", 2, quotes[2].text)))
        val restored = Json.decodeFromString<WorryTicket>(Json.encodeToString(original))
        assertEquals(original, restored)
        assertTrue(restored.receiptPages().all { it.worryContext == original.worryContext })
        val profile = cache().get(restored.receiptPages(), emptyList())
        assertEquals(setOf("w0"), profile.groups.single().worryIds)
        assertEquals(setOf("q0", "q2"), profile.groups.single().anchorQuoteIds)
    }
}
