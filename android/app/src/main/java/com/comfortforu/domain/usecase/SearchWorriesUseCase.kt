package com.comfortforu.domain.usecase

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.model.embedding.EmbeddedWorry
import com.comfortforu.domain.model.search.WorrySearchResult
import com.comfortforu.domain.model.worry.WorryAnalysis
import com.comfortforu.domain.search.WorryReranker
import com.comfortforu.domain.search.WorryRetriever

class SearchWorriesUseCase(
    private val analyzer: WorryAnalyzer,
    private val retriever: WorryRetriever,
    private val reranker: WorryReranker,
) {
    fun search(
        input: String,
        worries: List<EmbeddedWorry>,
        retrieveTopK: Int = 30,
        rerankTopK: Int = 5,
    ): WorrySearchResult {
        require(input.isNotBlank()) { "고민을 입력해 주세요." }
        require(retrieveTopK >= 0 && rerankTopK >= 0) { "검색 결과 개수는 음수일 수 없습니다." }
        val caseSentence = analyzer.extractCase(input)
        val candidates = retriever.retrieve(input, caseSentence, worries, retrieveTopK)
        val metadata = analyzer.extractMetadata(input)
        val matched = reranker.rerank(candidates, metadata, rerankTopK)
        val analysis = WorryAnalysis(caseSentence, metadata.emotions, metadata.situations,
            metadata.solution, analyzer.extractActions(input))

        // 재정렬에는 전체 후보를 사용하고 전후 순위 비교는 요청한 결과 개수로 맞춘다.
        return WorrySearchResult(analysis, candidates.take(rerankTopK), matched)
    }
}
