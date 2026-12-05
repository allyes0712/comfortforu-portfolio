package com.comfortforu.domain.search

import com.comfortforu.domain.labelScoring.LabelSimilarityScorer
import com.comfortforu.domain.model.search.MatchedWorry
import com.comfortforu.domain.model.search.RetrievedWorry
import com.comfortforu.domain.model.worry.WorryMetadata

class DefaultWorryReranker(
    private val labelScorer: LabelSimilarityScorer,
    private val weights: RerankingWeights = RerankingWeights()
): WorryReranker {
    override fun rerank(
        candidates: List<RetrievedWorry>,
        metadata: WorryMetadata,
        topK: Int
    ): List<MatchedWorry> {
        return candidates.map{ c->
            val labelScore=labelScorer.score(metadata, c.worry)
            val totalScore =
                c.embeddingScore.totalSimilarity * weights.embedding +
                    labelScore.total * weights.label
            MatchedWorry(c.worry, c.embeddingScore, labelScore, totalScore)
        }.sortedByDescending { it.totalScore
        }.take(topK)
    }
}
