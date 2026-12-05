package com.comfortforu.data.retrieval

import com.comfortforu.domain.llm.LlmEngine
import com.comfortforu.domain.retrieval.ComfortRecommendation
import com.comfortforu.domain.retrieval.QuoteComfortSelector
import com.comfortforu.domain.retrieval.Recommendation
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.intOrNull

class LlmQuoteComfortSelector(private val engine: LlmEngine) : QuoteComfortSelector {
    override fun select(input: String, candidates: List<Recommendation>): ComfortRecommendation {
        require(input.isNotBlank() && candidates.size in 1..5)
        val prompt = RecommendPrompt.quoteRecommendPrompt(input, candidates.map { it.quote.text })
        val raw = engine.generate(prompt).trim()
        // Accept a single JSON code fence, but never guess an index from free-form output.
        val jsonText = if (raw.startsWith("```json") && raw.endsWith("```")) {
            raw.removePrefix("```json").removeSuffix("```").trim()
        } else raw
        val response = try {
            Json.parseToJsonElement(jsonText) as? JsonObject
        } catch (failure: IllegalArgumentException) {
            throw IllegalStateException("명언 추천 응답을 읽지 못했습니다. 다시 시도해 주세요.", failure)
        }
        checkNotNull(response) { "명언 추천 응답이 올바르지 않습니다. 다시 시도해 주세요." }
        val selections = response["selected_quotes"] as? JsonArray
        check(selections != null && selections.size in 1..candidates.size) {
            "모델이 선택한 명언 목록이 올바르지 않습니다. 다시 시도해 주세요."
        }
        val indices = selections.mapIndexed { position, value ->
            val item = value as? JsonObject
            val index = (item?.get("quote_index") as? JsonPrimitive)?.takeUnless { it.isString }?.intOrNull
            val rank = (item?.get("rank") as? JsonPrimitive)?.takeUnless { it.isString }?.intOrNull
            check(index != null && index in candidates.indices && rank == position + 1) {
                "모델이 선택한 명언이나 순위가 올바르지 않습니다. 다시 시도해 주세요."
            }
            index
        }
        check(indices.distinct().size == indices.size) { "모델이 같은 명언을 중복 선택했습니다. 다시 시도해 주세요." }
        val comfort = (response["comfort"] as? JsonPrimitive)
            ?.takeIf { it.isString }?.content?.trim()
        check(!comfort.isNullOrBlank()) { "위로 문장을 생성하지 못했습니다. 다시 시도해 주세요." }
        // Quote text and attribution always come from the retrieved record, not generated text.
        val ranked = indices.map(candidates::get)
        return ComfortRecommendation(ranked.first(), comfort, ranked)
    }
}
