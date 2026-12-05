package com.comfortforu.domain.model.search

import com.comfortforu.domain.model.worry.WorryAnalysis

data class WorrySearchResult(
    val analysis: WorryAnalysis,
    val retrievedWorries: List<RetrievedWorry>,
    val matchedWorries: List<MatchedWorry>,
)
