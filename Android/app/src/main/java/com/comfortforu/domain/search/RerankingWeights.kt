package com.comfortforu.domain.search

import kotlin.math.abs

data class RerankingWeights(
    val embedding: Double = 0.8,
    val label: Double = 0.2
) {
    init {
        require(embedding.isFinite() && label.isFinite()) {
            "Reranking weights must be finite"
        }
        require(embedding >= 0.0 && label >= 0.0) {
            "Reranking weights must be non-negative"
        }
        require(abs(embedding + label - 1.0) < 1e-9) {
            "Reranking weights must sum to 1.0"
        }
    }
}
