package com.comfortforu.data.analysis

import com.comfortforu.domain.analysis.WorryAnalyzer
import com.comfortforu.domain.llm.LlmEngine
import com.comfortforu.domain.model.worry.WorryAction
import com.comfortforu.domain.model.worry.WorryMetadata

class LlmWorryAnalyzer(
    private val engine: LlmEngine,
    private val parser: LlmResponseParser,
    private val labels: MetaLabels
): WorryAnalyzer {
    private val emotionLabels = labels.getEmotionLabels()
    private val situationLabels = labels.getSituationLabels()
    private val solutionLabels = labels.getSolutionLabels()

    override fun extractCase(text: String): String{
        return engine.generate(WorryPrompts.casePrompt(text)).trim()
    }

    override fun extractActions(text: String): List<WorryAction> {
        val raw_output = engine.generate(
            WorryPrompts.behaviorPrompt(text)
        )
        return parser.parseActions(raw_output)
    }


    override fun extractMetadata(text:String): WorryMetadata {
        val emotions=extractEmotions(text)
        val situations=extractSituations(text)
        val solution=extractSolution(text)

        return WorryMetadata(emotions, situations, solution)
    }
    private fun extractEmotions(text: String): Set<String> {
        val output = engine.generate(
            WorryPrompts.emotionPrompt(
                text,
                emotionLabels
            )
        )
        return parser.parseLabels(
            output = output,
            labels = emotionLabels,
            field = "emotions"
        )
    }
    private fun extractSituations(text: String): Set<String> {
        val output = engine.generate(
            WorryPrompts.situationPrompt(
                text = text,
                labels = situationLabels
            )
        )
        // 수정: primary|secondary 형식 파싱
        return parser.parseLabels(
            output = output,
            labels = situationLabels,
            field = "situations"
        )
    }
    private fun extractSolution(text: String): String? {
        val output = engine
            .generate(WorryPrompts.solutionPrompt(text))
            .trim()


        return parser.parseSolution(output, solutionLabels)
    }
}
