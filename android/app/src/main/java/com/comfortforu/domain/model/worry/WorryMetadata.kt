package com.comfortforu.domain.model.worry

data class WorryMetadata(
    val emotions: Set<String>,
    val situations: Set<String>,
    val solution: String?
)