package com.comfortforu.domain.labelScoring

data class LabelScoreWeights(
        val emotion: Double = 0.45,
        val situation: Double = 0.45,
        val solution: Double = 0.1
)