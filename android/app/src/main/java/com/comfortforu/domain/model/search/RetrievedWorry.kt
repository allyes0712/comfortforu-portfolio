package com.comfortforu.domain.model.search

import com.comfortforu.domain.embedding.EmbeddingSimilarity
import com.comfortforu.domain.model.worry.Worry

data class RetrievedWorry(
    val worry: Worry,
    val embeddingScore: EmbeddingSimilarity
)
