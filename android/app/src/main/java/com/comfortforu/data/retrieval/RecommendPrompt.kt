package com.comfortforu.data.retrieval

import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.put

object RecommendPrompt {
    fun quoteRecommendPrompt(userMessage: String, quotes: List<String>): String {
        require(userMessage.isNotBlank() && quotes.size in 1..5 && quotes.all { it.isNotBlank() })
        val input = buildJsonObject {
            put("user_message", userMessage)
            put("quotes", buildJsonArray { quotes.forEach { add(it) } })
        }
        return """
            사용자의 발화와 여러 개의 명언이 주어집니다.

            당신의 역할은:
            1. 사용자의 현재 상황, 감정, 고민의 핵심을 파악합니다.
            2. 주어진 명언들 중 사용자에게 실제로 위로가 될 수 있는 명언만 선택합니다.
            3. 선택된 명언들을 적합한 순서대로 정렬합니다.
            4. 가장 적합한 명언 1개만 사용하여 사용자에게 위로의 말을 작성합니다.

            입력:
            $input

            선택 기준:
            - 명언의 개수는 고정되어 있지 않습니다.
            - 모든 명언을 반드시 선택할 필요는 없습니다.
            - 사용자의 상황과 관련성이 낮거나 위로에 적절하지 않은 명언은 제외합니다.
            - 선택되는 명언의 개수도 고정하지 않습니다.
            - 단어가 비슷한 명언보다 사용자 상황과 의미적으로 잘 맞는 명언을 우선합니다.
            - 사용자의 감정을 가볍게 여기거나 지나친 긍정을 강요하는 명언은 제외합니다.
            - 훈계, 비난, 해결책 강요에 가까운 명언은 제외합니다.
            - 명언의 의미를 억지로 사용자 상황에 연결하지 않습니다.
            - 최소 1개의 명언은 선택합니다.

            순위 기준:
            - 선택된 명언 중 가장 적합한 것을 rank 1로 둡니다.
            - 그다음으로 적합한 명언들을 rank 2, rank 3 ... 순서로 정렬합니다.
            - 선택할 가치가 없는 명언까지 억지로 순위에 포함하지 않습니다.

            위로 작성 기준:
            - comfort는 반드시 rank 1 명언만을 기반으로 작성합니다.
            - 다른 선택 명언의 내용은 comfort에 섞지 않습니다.
            - 먼저 사용자의 상황이나 감정을 짧게 받아줍니다.
            - 그다음 rank 1 명언의 의미를 사용자의 상황과 자연스럽게 연결합니다.
            - 명언을 단순히 다시 설명하지 말고 사용자에게 맞게 풀어 전달합니다.
            - 사용자가 말하지 않은 상황이나 감정을 추측해 단정하지 않습니다.
            - 지나친 낙관, 훈계, 평가, 해결책 강요를 피합니다.
            - 자연스럽고 따뜻한 대화체로 2~4문장 정도 작성합니다.

            출력:
            ```json
            {
              "selected_quotes": [
                {
                  "quote_index": 0,
                  "rank": 1
                }
              ],
              "comfort": ""
            }
            ```

            출력 규칙:
            - selected_quotes에는 적합하다고 판단한 명언만 포함합니다.
            - 선택 개수는 고정하지 않습니다.
            - quote_index는 입력 quotes 배열의 0~${quotes.lastIndex} 정수 인덱스이며 중복되지 않습니다.
            - rank는 1부터 시작하는 연속된 정수이며 중복되지 않습니다.
            - selected_quotes는 rank 오름차순으로 반환합니다.
            - comfort는 rank 1 명언만을 기반으로 작성합니다.
            - 설명 없이 JSON 객체 하나만 반환합니다.
    """.trimIndent()
    }
}
