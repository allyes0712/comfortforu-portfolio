package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import org.junit.Assert.*
import org.junit.Test

class NotebookCategoryTest {
    private val quotes = (0..4).map { DbQuote("q$it", it, "quote $it", "case $it") }
    private val vectors = quotes.associate { it.id to floatArrayOf(1f,0f) }
    private fun ticket(i: Int) = WorryTicket("t$i", "", quotes[i].text, comfort="",keyword="",createdAt=1)
    @Test fun directOnlySavesAreCategorizedWithRepresentativeCasesAndStableId() {
        val profile = PreferenceProfileBuilder(TasteRecommendationConfig()).build(quotes,vectors)
        val saved = quotes.indices.map(::ticket)
        val first = notebookCategories(profile,quotes,vectors,saved).single()
        assertEquals(3,first.cases.size)
        assertEquals(saved.map { it.id }.toSet(), first.ticketIds)
        assertTrue(first.worries.isEmpty())
        assertEquals(first,notebookCategories(profile,quotes.reversed(),vectors,saved.reversed()).single())
    }
    @Test fun unmatchedReceiptsAreLeftForUncategorizedSection() {
        val profile = PreferenceProfileBuilder(TasteRecommendationConfig()).build(quotes.take(1),vectors)
        val categories = notebookCategories(profile,quotes,vectors,listOf(ticket(0),ticket(1).copy(quote="old unknown")))
        assertEquals(setOf("t0"),categories.single().ticketIds)
    }
}
