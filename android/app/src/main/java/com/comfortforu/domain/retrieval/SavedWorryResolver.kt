package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.SavedWorryContext
import com.comfortforu.domain.model.notebook.WorryTicket

/** Legacy receipts use the history request ID, including the :rank:N page suffix. */
fun WorryTicket.resolveWorryContext(history: Map<String, WorryHistoryEntry>): SavedWorryContext? {
    if (worry.isBlank()) return null
    worryContext?.let { return it }
    val entry = history[id.substringBefore(":rank:")] ?: return null
    if (entry.input.trim() != worry.trim()) return null
    return SavedWorryContext(entry.id, entry.emotions, entry.situations)
}
