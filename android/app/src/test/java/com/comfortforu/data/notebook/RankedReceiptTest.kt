package com.comfortforu.data.notebook

import com.comfortforu.domain.model.notebook.RankedQuote
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.notebook.receiptPages
import com.comfortforu.domain.model.history.WorryHistoryEntry
import kotlinx.serialization.json.Json
import kotlinx.serialization.encodeToString
import org.junit.Assert.*
import org.junit.Test

class RankedReceiptTest {
    @Test fun pagesHaveStableIdsAndOnlyBestOneHasComfort() {
        val ticket = WorryTicket("request", "고민", "첫 명언", comfort = "첫 명언의 위로", keyword = "불안", createdAt = 1,
            alternatives = listOf(RankedQuote("q2", 2, "다른 명언", "저자", "출처")))
        val pages = ticket.receiptPages()
        assertEquals(listOf("request", "request:rank:2"), pages.map { it.id })
        assertEquals(listOf(1, 2), pages.map { it.rank })
        assertEquals("첫 명언의 위로", pages[0].comfort)
        assertEquals("", pages[1].comfort)
        assertEquals("출처", pages[1].source)
        assertTrue(pages.all { it.alternatives.isEmpty() })
        assertEquals(pages, ticket.receiptPages())
        assertEquals(pages[1], Json.decodeFromString<WorryTicket>(Json.encodeToString(pages[1])))
    }

    @Test fun historyPersistsRanksAndOldRecordsRemainReadable() {
        val entry = WorryHistoryEntry("id", "고민", 1, rankedQuotes = listOf(
            RankedQuote("q1", 1, "첫 명언"), RankedQuote("q2", 2, "두 번째 명언")))
        assertEquals(entry, Json.decodeFromString<WorryHistoryEntry>(Json.encodeToString(entry)))
        val old = Json.decodeFromString<WorryHistoryEntry>("""{"id":"old","input":"고민","createdAt":1,"quote":"기존 명언"}""")
        assertTrue(old.rankedQuotes.isEmpty())
        val oldTicket = Json.decodeFromString<WorryTicket>("""{"id":"old","worry":"고민","quote":"명언","comfort":"위로","keyword":"마음","createdAt":1}""")
        assertEquals(listOf(oldTicket), oldTicket.receiptPages())
    }
}
