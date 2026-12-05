package com.comfortforu.data.embedding

import com.comfortforu.domain.embedding.EmbeddingEngine
import com.comfortforu.domain.embedding.WorryEmbeddingBuilder
import com.comfortforu.domain.model.embedding.EmbeddedWorry
import com.comfortforu.domain.repository.WorryRepository

class WorryEmbeddingStore(repository: WorryRepository, engine: EmbeddingEngine) {
    // 검색과 일괄 준비가 동일한 원문·사례 임베딩 규칙을 사용한다.
    private val embeddedWorries by lazy {
        WorryEmbeddingBuilder(engine).build(repository.getWorries())
    }

    fun getAll(): List<EmbeddedWorry> = embeddedWorries
}
