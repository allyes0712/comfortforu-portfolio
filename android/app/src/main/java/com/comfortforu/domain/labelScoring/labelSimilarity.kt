package com.comfortforu.domain.labelScoring

data class LabelSimilarity(
    val emotion: Double,
    val situation: Double,
    val solution: Double,
    val total: Double
)