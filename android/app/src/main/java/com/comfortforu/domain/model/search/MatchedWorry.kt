package com.comfortforu.domain.model.search
import com.comfortforu.domain.embedding.EmbeddingSimilarity
import com.comfortforu.domain.labelScoring.LabelSimilarity
import com.comfortforu.domain.model.worry.Worry

data class MatchedWorry(
    val worry: Worry,
    val embeddingScore: EmbeddingSimilarity,
    val labelScore: LabelSimilarity,
    val totalScore: Double
)
