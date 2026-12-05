package com.comfortforu.domain.usecase

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.embedding.EmbeddingEngine
import com.comfortforu.domain.retrieval.QueryLabels
import com.comfortforu.domain.retrieval.QuoteRecommender
import com.comfortforu.domain.retrieval.Recommendation
import com.comfortforu.domain.retrieval.ComfortRecommendation
import com.comfortforu.domain.retrieval.QuoteComfortSelector

// 기록에 함께 저장할 요약과 라벨, 해당 요약의 벡터를 한 번에 전달한다.
data class RecommendationAnalysis(
    val summary: String,
    val labels: QueryLabels,
    val summaryVector: List<Float>,
)

data class QuoteRecommendationResult(
    val summary: String,
    val labels: QueryLabels,
    val recommendations: List<Recommendation>,
    val selected: ComfortRecommendation? = null,
)

class RecommendQuotesUseCase(
    private val recommender: QuoteRecommender,
    private val embedder: EmbeddingEngine,
    private val analyzer: WorryAnalyzer,
    private val queryPrefix: String,
    private val dimension: Int,
    private val comfortSelector: QuoteComfortSelector,
    // false로 설정하면 라벨 가산점만 제외합니다.
    private val enableLabelBonus: Boolean = true,
) {
    fun analyze(input: String): RecommendationAnalysis {
        val text = input.trim()
        require(text.isNotEmpty()) { "고민을 입력해 주세요." }
        val summary = analyzer.extractCase(text).trim()
        require(summary.isNotEmpty()) { "고민을 요약하지 못했습니다. 다시 시도해 주세요." }
        val metadata = analyzer.extractMetadata(text)
        val labels = QueryLabels(
            situations = metadata.situations,
            emotions = metadata.emotions,
            solution = metadata.solution,
        )
        return RecommendationAnalysis(summary, labels, query(summary).toList())
    }

    fun query(value: String): FloatArray {
        val vector = embedder.embed(queryPrefix + value)
        require(vector.isNotEmpty()) { "고민을 처리하지 못했습니다. 내용을 줄여 다시 시도해 주세요." }
        require(vector.size == dimension) { "임베딩 모델과 추천 데이터의 차원이 다릅니다." }
        return vector
    }

    fun recommend(input: String, onAnalyzed: (RecommendationAnalysis) -> Unit = {}): QuoteRecommendationResult =
        recommendAnalyzed(input, analyze(input), onAnalyzed)

    // 사진 해석 때 확정된 본문 분석이 있으면 답장에서 같은 라벨과 요약 벡터를 사용한다.
    fun recommendAnalyzed(input: String, analysis: RecommendationAnalysis,
                          onAnalyzed: (RecommendationAnalysis) -> Unit): QuoteRecommendationResult {
        val text = input.trim()
        val (summary, labels, vector) = analysis
        val inputVector = query(text)
        val summaryVector = vector.toFloatArray()
        onAnalyzed(analysis)
        val candidates = recommender.recommend(inputVector, summaryVector, labels,
            enableLabelBonus = enableLabelBonus)
        val selected = if (candidates.isEmpty()) null else comfortSelector.select(text, candidates)
        return QuoteRecommendationResult(summary, labels, candidates, selected)
    }
}
