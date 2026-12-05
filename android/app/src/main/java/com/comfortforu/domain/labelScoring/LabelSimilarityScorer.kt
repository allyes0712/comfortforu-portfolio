package com.comfortforu.domain.labelScoring
import com.comfortforu.domain.model.worry.Worry
import com.comfortforu.domain.model.worry.WorryMetadata

class LabelSimilarityScorer (
    private val weights: LabelScoreWeights= LabelScoreWeights()
    ){
    fun score(
        source: WorryMetadata,
        target: Worry
    ): LabelSimilarity{
        val emotion =
            jaccardSimilarity(source.emotions, target.emotions)

        val situation =
            jaccardSimilarity(source.situations, target.situations)

        val solution =
            // 해결 방향이 양쪽 모두 누락된 경우는 일치 근거에서 제외한다.
                if (!source.solution.isNullOrBlank() && source.solution == target.solution) 1.0 else 0.0

        val total =
            emotion * weights.emotion +
                    situation * weights.situation +
                    solution* weights.solution

        return LabelSimilarity(
            emotion = emotion,
            situation = situation,
            solution = solution,
            total = total
        )
    }
}
