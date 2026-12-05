package com.comfortforu.domain.search

import com.comfortforu.domain.model.embedding.EmbeddedWorry
import com.comfortforu.domain.model.search.RetrievedWorry

interface WorryRetriever {
    fun retrieve(
        text:String,
        caseSentence: String,
        worries: List<EmbeddedWorry>,
        topK:Int=30
    ):List<RetrievedWorry>
}