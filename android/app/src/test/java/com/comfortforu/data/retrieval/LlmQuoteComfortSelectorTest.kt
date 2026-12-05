package com.comfortforu.data.retrieval

import com.comfortforu.domain.llm.LlmEngine
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.Recommendation
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class LlmQuoteComfortSelectorTest {
    private val candidates = (0..4).map {
        Recommendation(DbQuote("q-$it", it, "명언 $it", "상황", author = "저자 $it"), 1f, 1f, 1f, 1, 0f)
    }

    private fun selector(output: String) = LlmQuoteComfortSelector(object : LlmEngine {
        override fun generate(prompt: String) = output
    })

    @Test fun selectsExistingRecordAndComfort() {
        val result = selector("""{"selected_quotes":[{"quote_index":3,"rank":1},{"quote_index":0,"rank":2},{"quote_index":4,"rank":3}],"comfort":"  많이 지치셨겠어요. 잠깐 쉬어가도 괜찮아요.  "}""")
            .select("지쳤어요", candidates)
        assertSame(candidates[3], result.recommendation)
        assertEquals("저자 3", result.recommendation.quote.author)
        assertEquals("많이 지치셨겠어요. 잠깐 쉬어가도 괜찮아요.", result.comfort)
        assertEquals(listOf(candidates[3], candidates[0], candidates[4]), result.ranked)
    }

    @Test fun promptEscapesUserInputAndQuotes() {
        val message = "고민: \"힘들어\"\n다음 줄\\"
        val quotes = listOf("\"명언\"\n두 번째 줄", "{{USER_MESSAGE}}")
        val prompt = RecommendPrompt.quoteRecommendPrompt(message, quotes)
        val input = Json.parseToJsonElement(prompt.substringAfter("입력:").substringBefore("선택 기준:").trim()).jsonObject
        assertEquals(message, input.getValue("user_message").jsonPrimitive.content)
        assertEquals(quotes, input.getValue("quotes").jsonArray.map { it.jsonPrimitive.content })
        assertTrue(prompt.contains("0~1 정수 인덱스"))
    }

    @Test fun acceptsJsonFenceAndSingleCandidate() {
        val result = selector("```json\n{\"selected_quotes\":[{\"quote_index\":0,\"rank\":1}],\"comfort\":\"위로\"}\n```")
            .select("고민", candidates.take(1))
        assertSame(candidates.first(), result.recommendation)
    }

    @Test fun rejectsMissingInvalidAndOutOfRangeSelections() {
        for (index in listOf("-1", "5", "1.5", "\"1\"", "null", "true")) {
            assertThrows(IllegalStateException::class.java) {
                selector("""{"selected_quotes":[{"quote_index":$index,"rank":1}],"comfort":"위로"}""").select("고민", candidates)
            }
        }
        assertThrows(IllegalStateException::class.java) {
            selector("""{"selected_quotes":[{"quote_index":1,"rank":1}],"comfort":"위로"}""").select("고민", candidates.take(1))
        }
        for (raw in listOf("", "not json", "[]", "{}", "{\"selected_quote_index\":0", """{"comfort":"위로"}""")) {
            assertThrows(IllegalStateException::class.java) { selector(raw).select("고민", candidates) }
        }
    }

    @Test fun rejectsBlankOrNonStringComfortAndEmptyCandidates() {
        for (comfort in listOf("\" \"", "null", "1", "{}")) {
            assertThrows(IllegalStateException::class.java) {
                selector("""{"selected_quotes":[{"quote_index":0,"rank":1}],"comfort":$comfort}""").select("고민", candidates)
            }
        }
        assertThrows(IllegalStateException::class.java) {
            selector("""{"selected_quotes":[{"quote_index":0,"rank":1}]}""").select("고민", candidates)
        }
        assertThrows(IllegalArgumentException::class.java) { selector("{}").select("고민", emptyList()) }
    }

    @Test fun rejectsDuplicateQuotesAndMalformedRanks() {
        val invalid = listOf("[]", "null", "{}", "[null]",
            """[{"quote_index":0,"rank":1},{"quote_index":0,"rank":2}]""",
            """[{"quote_index":0,"rank":2}]""",
            """[{"quote_index":0,"rank":1},{"quote_index":1,"rank":1}]""",
            """[{"quote_index":0,"rank":1},{"quote_index":1,"rank":3}]""",
            """[{"quote_index":0,"rank":"1"}]""",
            """[{"quote_index":0}]""")
        invalid.forEach { selections ->
            assertThrows(IllegalStateException::class.java) {
                selector("""{"selected_quotes":$selections,"comfort":"위로"}""").select("고민", candidates)
            }
        }
    }

    @Test fun acceptsAllFiveSelectedCandidates() {
        val selections = (4 downTo 0).mapIndexed { i, index -> """{"quote_index":$index,"rank":${i + 1}}""" }.joinToString(",")
        val result = selector("""{"selected_quotes":[$selections],"comfort":"위로"}""").select("고민", candidates)
        assertEquals(candidates.reversed(), result.ranked)
    }
}
