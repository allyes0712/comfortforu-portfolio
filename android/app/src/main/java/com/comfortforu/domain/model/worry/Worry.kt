package com.comfortforu.domain.model.worry

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Worry (
    @SerialName("worry")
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
