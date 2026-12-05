package com.comfortforu.domain.embedding
import com.comfortforu.domain.model.embedding.EmbeddedWorry
import com.comfortforu.domain.model.worry.Worry
import com.comfortforu.domain.model.embedding.WorryEmbeddings

class WorryEmbeddingBuilder(
    private val provider: EmbeddingEngine
) {
    fun build(
        worries: List<Worry>
    ): List<EmbeddedWorry> {
        return worries.map {
            EmbeddedWorry(
                worry = it,
                embeddings = WorryEmbeddings(
                    text = provider.embed(it.text),
                    case = provider.embed(it.caseSentence)
                )
            )
        }
    }
}
