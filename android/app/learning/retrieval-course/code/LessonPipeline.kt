package com.comfortforu.learning.retrieval

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.embedding.EmbeddingEngine

class LessonPipeline(
    private val bundle: RetrievalBundle,
    private val embedder: EmbeddingEngine,
    private val analyzer: WorryAnalyzer,
) {
    // A complete request owns the model while it is running.
    @Synchronized
    fun recommend(input: String): List<Recommendation> {
        require(input.isNotBlank()) { "걱정을 입력해 주세요." }
        val summary = analyzer.extractCase(input)
        require(summary.isNotBlank()) { "걱정 요약을 생성하지 못했습니다." }
        val meta = analyzer.extractMetadata(input)
        fun query(text: String): FloatArray {
            val vector = embedder.embed(bundle.queryPrefix + text.trim())
            require(vector.size == bundle.dimension) { "모델 출력 차원이 다릅니다." }
            return unitVector(vector)
        }
        return bundle.recommender.recommend(query(input), query(summary),
            QueryLabels(situations = meta.situations, emotions = meta.emotions, solution = meta.solution))
    }
}
