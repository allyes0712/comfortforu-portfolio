package com.comfortforu.domain.model.notebook

import kotlinx.serialization.Serializable

@Serializable
data class RankedQuote(
    val quoteId: String,
    val rank: Int,
    val quote: String,
    val author: String? = null,
    val source: String? = null,
)
