package com.comfortforu.domain.model.quote

import com.comfortforu.domain.model.worry.Behavior
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Quote (
    @SerialName("quote_id")
    val id: Int,
    @SerialName("quote")
    val text: String,
    @SerialName("case")
    val caseSentence:String,
    @SerialName("emotion")
    val emotions:Set<String>,
    @SerialName("situation")
    val situations: Set<String>,
    val solution: String?,
    val behavior: Behavior? = null
)
