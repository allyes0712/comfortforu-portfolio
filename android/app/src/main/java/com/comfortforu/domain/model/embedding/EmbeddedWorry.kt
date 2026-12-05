package com.comfortforu.domain.model.embedding

import com.comfortforu.domain.model.worry.Worry

data class EmbeddedWorry(
    val worry: Worry,
    val embeddings: WorryEmbeddings
)
