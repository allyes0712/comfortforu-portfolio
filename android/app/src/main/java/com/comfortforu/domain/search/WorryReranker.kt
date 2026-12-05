package com.comfortforu.domain.search

import com.comfortforu.domain.model.search.MatchedWorry
import com.comfortforu.domain.model.search.RetrievedWorry
import com.comfortforu.domain.model.worry.WorryMetadata

interface WorryReranker {

    fun rerank(
        candidates: List<RetrievedWorry>,
        metadata: WorryMetadata,
        topK: Int = 5
    ): List<MatchedWorry>
}