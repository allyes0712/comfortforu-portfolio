package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import java.security.MessageDigest

data class NotebookCategory(
    val id: String, val quoteIds: Set<String>, val ticketIds: Set<String>,
    val worries: List<String>, val cases: List<String>, val name: String,
)

internal fun notebookCategories(profile: PreferenceProfile, quotes: List<DbQuote>, vectors: Map<String, FloatArray>,
    saved: List<WorryTicket>): List<NotebookCategory> {
    val savedQuotes = quotes.filter { it.id in profile.savedQuoteIds }
    val groups = profile.groups.ifEmpty {
        profile.centroids.mapIndexed { i, center ->
            PreferenceGroup(center, attachedQuoteIds = savedQuotes.filter { quote ->
                profile.centroids.indices.maxBy { profile.centroids[it].similarity(vectors.getValue(quote.id)) } == i
            }.map { it.id }.toSet())
        }
    }
    return groups.mapNotNull { group ->
        val ids = group.anchorQuoteIds + group.attachedQuoteIds
        if (ids.isEmpty()) return@mapNotNull null
        val members = savedQuotes.filter { it.id in ids }
        val tickets = saved.filter { t -> members.any(t::matchesQuote) }
        val worries = tickets.filter { t -> t.worry.isNotBlank() &&
            (t.worryContext?.worryId ?: t.id.substringBefore(":rank:")) in group.worryIds }
            .map { it.worry.trim() }.distinct().sorted()
        val cases = members.sortedWith(compareByDescending<DbQuote> { group.centroid.similarity(vectors.getValue(it.id)) }.thenBy { it.id })
            .map { it.caseText }.filter(String::isNotBlank).distinct().take(3)
        val id = MessageDigest.getInstance("SHA-256").digest(ids.sorted().joinToString("\u0000").toByteArray())
            .joinToString("") { "%02x".format(it.toInt() and 255) }
        NotebookCategory(id, ids, tickets.map { it.id }.toSet(), worries, cases, "")
    }.mapIndexed { i, category -> category.copy(name = "모음 ${i + 1}") }
}
