package com.comfortforu.domain.search

import com.comfortforu.domain.embedding.EmbeddingEngine
import com.comfortforu.domain.embedding.EmbeddingSimilarityScorer
import com.comfortforu.domain.model.embedding.EmbeddedQuery
import com.comfortforu.domain.model.embedding.EmbeddedWorry
import com.comfortforu.domain.model.embedding.WorryEmbeddings
import com.comfortforu.domain.model.search.RetrievedWorry

class DefaultWorryRetriever(
    private val embeddingEngine: EmbeddingEngine,
    private val embeddingScorer: EmbeddingSimilarityScorer
): WorryRetriever {
    override fun retrieve(
        text: String,
        caseSentence: String,
        worries: List<EmbeddedWorry>,
        topK: Int
    ): List<RetrievedWorry> {
        val source = EmbeddedQuery(
            WorryEmbeddings(
                text = embeddingEngine.embed(text),
                case = embeddingEngine.embed(caseSentence)
            )
        )

        return worries.map{target->
            val embScore=embeddingScorer.score(source, target)

            RetrievedWorry(target.worry, embScore)
        }.sortedByDescending { it.embeddingScore.totalSimilarity
        }.take(topK)
    }
}
