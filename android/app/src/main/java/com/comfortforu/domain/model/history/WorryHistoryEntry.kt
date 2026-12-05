package com.comfortforu.domain.model.history

import kotlinx.serialization.Serializable
import com.comfortforu.domain.model.notebook.RankedQuote

@Serializable
enum class HistoryStatus { QUEUED, PROCESSING, ANALYZED, COMPLETED, FAILED, INTERRUPTED }

@Serializable
data class WorryHistoryEntry(
    val id: String,
    val input: String,
    val createdAt: Long,
    val summary: String? = null,
    val emotions: Set<String> = emptySet(),
    val situations: Set<String> = emptySet(),
    val solution: String? = null,
    val behaviors: Set<String> = emptySet(),
    val status: HistoryStatus = HistoryStatus.PROCESSING,
    val quote: String? = null,
    val author: String? = null,
    val comfort: String? = null,
    val error: String? = null,
    // A planted letter keeps its mesh slot across restarts and later arrivals.
    val desertSlot: Int? = null,
    // Optional defaults keep earlier desert letters readable from history.
    val bottleSent: Boolean = false,
    val replyRead: Boolean = false,
    val summaryVector: List<Float> = emptyList(),
    val rankedQuotes: List<RankedQuote> = emptyList(),
    // Older saved letters use their send time until they are explicitly queued again.
    val queueOrder: Long? = null,
    // 사진과 함께 작성자가 확인한 해석을 편지별로 보존한다.
    val photoProfile: String? = null,
)
