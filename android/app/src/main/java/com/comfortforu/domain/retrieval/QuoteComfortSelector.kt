package com.comfortforu.domain.retrieval

data class ComfortRecommendation(
    val recommendation: Recommendation,
    val comfort: String,
    val ranked: List<Recommendation> = listOf(recommendation),
)

interface QuoteComfortSelector {
    fun select(input: String, candidates: List<Recommendation>): ComfortRecommendation
}
