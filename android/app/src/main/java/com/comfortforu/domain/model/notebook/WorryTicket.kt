package com.comfortforu.domain.model.notebook

import kotlinx.serialization.Serializable

@Serializable
data class SavedWorryContext(
    val worryId: String,
    val emotions: Set<String> = emptySet(),
    val situations: Set<String> = emptySet(),
)

@Serializable
data class WorryTicket(
    val id: String,
    val worry: String,
    val quote: String,
    val author: String? = null,
    val source: String? = null,
    val comfort: String,
    val keyword: String,
    val createdAt: Long,
    val rank: Int = 1,
    val alternatives: List<RankedQuote> = emptyList(),
    val worryContext: SavedWorryContext? = null,
)

/** Every page is independently saveable; only the first receives the generated comfort. */
fun WorryTicket.receiptPages(): List<WorryTicket> = listOf(copy(alternatives = emptyList())) + alternatives.map {
    copy(id = "$id:rank:${it.rank}", quote = it.quote, author = it.author, source = it.source,
        comfort = "", rank = it.rank, alternatives = emptyList())
}
