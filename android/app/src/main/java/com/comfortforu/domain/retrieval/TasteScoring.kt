package com.comfortforu.domain.retrieval

import kotlin.math.abs

/** All tunable preference, clustering, diversity and exploration policy lives here. */
data class TasteRecommendationConfig(
    val semanticWeight: Float = .8f,
    val labelWeight: Float = .2f,
    val situationWeight: Float = .6f,
    val solutionWeight: Float = .3f,
    val actionWeight: Float = .1f,
    val preferenceWeight: Float = .85f,
    val noveltyWeight: Float = .15f,
    val minimumClusterSamples: Int = 4,
    val clusterSimilarityThreshold: Float = .8f,
    val clusterIterations: Int = 10,
    val explorationInterval: Int = 4,
    val explorationMinSimilarity: Float = .2f,
    val explorationMaxSimilarity: Float = .85f,
    val explorationTargetSimilarity: Float = .55f,
    val explorationMaxNovelty: Float = .9f,
    val explorationRelevanceWeight: Float = .2f,
    val explorationNoveltyWeight: Float = .5f,
    val recentHistoryLimit: Int = 24,
    val directSaveAttachmentSimilarity: Float = .8f,
    val worryTextWeight: Float = .5f,
) {
    init {
        fun weights(vararg values: Float) {
            require(values.all { it.isFinite() && it >= 0f } && abs(values.sum() - 1f) < .0001f)
        }
        weights(semanticWeight, labelWeight)
        weights(situationWeight, solutionWeight, actionWeight)
        weights(preferenceWeight, noveltyWeight)
        require(minimumClusterSamples >= 2 && clusterIterations > 0 && explorationInterval > 0 && recentHistoryLimit >= 0)
        require(clusterSimilarityThreshold in 0f..1f)
        require(directSaveAttachmentSimilarity in 0f..1f)
        require(worryTextWeight in 0f..1f)
        require(explorationMinSimilarity in 0f..1f && explorationMaxSimilarity in explorationMinSimilarity..1f)
        require(explorationTargetSimilarity in explorationMinSimilarity..explorationMaxSimilarity)
        require(explorationMaxNovelty in 0f..1f)
        require(explorationRelevanceWeight.isFinite() && explorationRelevanceWeight >= 0f)
        require(explorationNoveltyWeight.isFinite() && explorationNoveltyWeight >= 0f)
    }
}

internal fun cosine(a: FloatArray, b: FloatArray): Float {
    require(a.size == b.size)
    var result = 0.0
    for (i in a.indices) result += a[i].toDouble() * b[i]
    return result.toFloat().coerceIn(-1f, 1f)
}

class TasteScorer(private val config: TasteRecommendationConfig) {
    fun semantic(vector: FloatArray, profile: PreferenceProfile): Float =
        profile.centroids.maxOfOrNull { it.similarity(vector) } ?: 0f

    fun label(quote: DbQuote, profile: LabelPreferenceProfile): Float {
        // Weighted Jaccard between candidate's binary labels and user's occurrence frequencies.
        // With one saved quote this is exactly the previous situation overlap formula.
        val intersection = quote.situations.sumOf { (profile.situations[it] ?: 0f).toDouble() }.toFloat()
        val union = quote.situations.size + profile.situations.values.sum() - intersection
        val situation = if (union > 0f) intersection / union else 0f
        return (config.situationWeight * situation + config.solutionWeight * (profile.solutions[quote.solution] ?: 0f) +
            config.actionWeight * (profile.actions[quote.behavior] ?: 0f)).coerceIn(0f, 1f)
    }

    fun preference(semantic: Float, label: Float) = config.semanticWeight * semantic + config.labelWeight * label

    fun novelty(vector: FloatArray, recent: Collection<FloatArray>): Float =
        (recent.maxOfOrNull { cosine(vector, it) } ?: 0f).coerceIn(0f, 1f)

    // Negative cosine must not become a positive "novelty bonus". Semantic cosine stays [-1, 1].
    fun finalScore(preference: Float, novelty: Float) = config.preferenceWeight * preference - config.noveltyWeight * novelty
}

internal data class TasteCandidate(val quote: DbQuote, val semantic: Float, val preference: Float, val novelty: Float)

internal class TasteExplorationSelector(private val config: TasteRecommendationConfig) {
    fun select(candidates: List<TasteCandidate>): TasteCandidate? {
        val related = candidates.filter { it.semantic >= config.explorationMinSimilarity }
        val moderate = related.filter { it.semantic <= config.explorationMaxSimilarity }
        val novel = moderate.filter { it.novelty < config.explorationMaxNovelty }
        // Relax repetition/upper-bound only when necessary, never force an unrelated outlier.
        val pool = novel.ifEmpty { moderate }.ifEmpty { related }
        return pool.maxWithOrNull(compareBy<TasteCandidate> {
            -abs(it.semantic - config.explorationTargetSimilarity) + config.explorationRelevanceWeight * it.preference -
                config.explorationNoveltyWeight * it.novelty
        }.thenByDescending { it.quote.row })
    }
}
