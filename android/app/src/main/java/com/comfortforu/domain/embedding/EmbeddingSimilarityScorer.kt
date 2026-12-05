package com.comfortforu.domain.embedding

import com.comfortforu.domain.model.embedding.EmbeddedQuery
import com.comfortforu.domain.model.embedding.EmbeddedWorry

class EmbeddingSimilarityScorer(
    private val weights: EmbeddingScoreWeights = EmbeddingScoreWeights()
) {
    fun score(
        inputEmb: EmbeddedQuery,
        targetEmb: EmbeddedWorry
    ): EmbeddingSimilarity {

        val worrySimilarity =
            CosineSimilarity(
                targetEmb.embeddings.text,
                inputEmb.embeddings.text
            )

        val caseSimilarity =
            CosineSimilarity(
                targetEmb.embeddings.case,
                inputEmb.embeddings.case
            )

        val totalSimilarity =
            weights.text * worrySimilarity +
                    weights.case * caseSimilarity

        return EmbeddingSimilarity(
            worrySimilarity = worrySimilarity,
            caseSimilarity = caseSimilarity,
            totalSimilarity = totalSimilarity
        )
    }
}
