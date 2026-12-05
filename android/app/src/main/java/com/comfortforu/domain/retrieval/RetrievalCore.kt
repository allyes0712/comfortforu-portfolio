package com.comfortforu.domain.retrieval

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.sqrt

data class DbWorry(val id: String, val row: Int, val text: String, val quoteIds: Set<String>)
data class DbQuote(
    val id: String, val row: Int, val text: String, val caseText: String,
    val situations: Set<String> = emptySet(),
    val emotions: Set<String> = emptySet(),
    val behavior: String? = null, val solution: String? = null,
    val author: String? = null, val source: String? = null,
)
data class QueryLabels(
    val situations: Set<String> = emptySet(), val emotions: Set<String> = emptySet(),
    val behaviors: Set<String> = emptySet(), val solution: String? = null,
)
data class Recommendation(
    val quote: DbQuote, val score: Float, val worryScore: Float,
    val caseScore: Float, val votes: Int, val labelBonus: Float,
)

fun unitVector(values: FloatArray): FloatArray {
    require(values.isNotEmpty() && values.all { it.isFinite() }) { "Invalid vector" }
    val norm = sqrt(values.sumOf { it.toDouble() * it })
    require(norm > 0.0) { "Zero vector" }
    return FloatArray(values.size) { (values[it] / norm).toFloat() }
}

// Absolute reads do not change the ByteBuffer position during a search.
class FloatMatrix(val rows: Int, val dimension: Int, private val bytes: ByteBuffer) {
    init {
        require(rows > 0 && dimension > 0)
        require(bytes.capacity().toLong() == rows.toLong() * dimension * 4)
        bytes.order(ByteOrder.LITTLE_ENDIAN)
        for (row in 0 until rows) {
            var normSquared = 0.0
            for (column in 0 until dimension) {
                val value = bytes.getFloat((row * dimension + column) * 4)
                require(value.isFinite()) { "Non-finite vector at row $row" }
                normSquared += value.toDouble() * value
            }
            require(abs(sqrt(normSquared) - 1.0) < 0.001) { "Unnormalized row $row" }
        }
    }

    fun dot(row: Int, unitQuery: FloatArray): Float {
        require(row in 0 until rows && unitQuery.size == dimension)
        var sum = 0.0
        for (column in unitQuery.indices) {
            sum += bytes.getFloat((row * dimension + column) * 4).toDouble() * unitQuery[column]
        }
        return sum.toFloat().coerceIn(-1f, 1f)
    }

    fun vector(row: Int): FloatArray {
        require(row in 0 until rows)
        return FloatArray(dimension) { bytes.getFloat((row * dimension + it) * 4) }
    }
}

private val supportMap = mapOf(
    "Motivation" to "HOPE_MOTIVATION", "Hope Induction" to "HOPE_MOTIVATION",
    "Normative Guidance" to "GROUNDING_GUIDANCE", "Reality Check" to "GROUNDING_GUIDANCE",
    "Isolation Relief" to "SOCIAL_CONNECTION", "Perspective Shift" to "PERSPECTIVE_SHIFT",
    "Psychological Relief" to "PSYCHOLOGICAL_RELIEF", "Self-Acceptance" to "SELF_ACCEPTANCE",
    "Emotional Validation" to "EMOTIONAL_VALIDATION",
)
private fun solutionMatches(a: String?, b: String?): Boolean {
    if (a.isNullOrBlank() || b.isNullOrBlank()) return false
    return if (a in supportMap.values || b in supportMap.values) {
        (supportMap[a] ?: a) == (supportMap[b] ?: b)
    } else a == b
}
private fun Set<String>.normalizedSituations() = map {
    if (it == "실패/좌절") "실패/미달" else it
}.filter { it.isNotBlank() }.toSet()

class QuoteRecommender(
    private val worries: List<DbWorry>, private val quotes: List<DbQuote>,
    private val worryMatrix: FloatMatrix, private val caseMatrix: FloatMatrix,
) {
    init {
        require(worryMatrix.dimension == caseMatrix.dimension)
        require(worries.size == worryMatrix.rows && quotes.size == caseMatrix.rows)
        require(worries.map { it.id }.toSet().size == worries.size)
        require(quotes.map { it.id }.toSet().size == quotes.size)
        require(quotes.all { it.id.isNotBlank() && it.text.isNotBlank() })
        require(worries.map { it.row }.toSet() == worries.indices.toSet())
        require(quotes.map { it.row }.toSet() == quotes.indices.toSet())
        val quoteIds = quotes.map { it.id }.toSet()
        require(worries.all { it.id.isNotBlank() && it.quoteIds.isNotEmpty() && quoteIds.containsAll(it.quoteIds) })
    }

    fun recommend(
        rawVector: FloatArray, summaryVector: FloatArray, labels: QueryLabels = QueryLabels(),
        candidateCount: Int = 50, topK: Int = 5, voteBonus: Float = 0.05f,
        enableLabelBonus: Boolean = true,
    ): List<Recommendation> {
        require(candidateCount > 0 && topK > 0 && voteBonus.isFinite() && voteBonus >= 0f)
        val raw = unitVector(rawVector)
        val summary = unitVector(summaryVector)
        val nearest = worries.map { it to worryMatrix.dot(it.row, raw) }
            .sortedWith(compareByDescending<Pair<DbWorry, Float>> { it.second }.thenBy { it.first.row })
            .take(candidateCount)
        val sources = mutableMapOf<String, MutableList<Float>>()
        nearest.forEach { (worry, similarity) ->
            worry.quoteIds.forEach { id -> sources.getOrPut(id) { mutableListOf() }.add(similarity) }
        }
        return quotes.mapNotNull { quote ->
            val similarities = sources[quote.id] ?: return@mapNotNull null
            val worryScore = similarities.max()
            val caseScore = caseMatrix.dot(quote.row, summary)
            val situationCount = (labels.situations.normalizedSituations() intersect quote.situations.normalizedSituations()).size
            val emotionCount = (labels.emotions.filter { it.isNotBlank() }.toSet() intersect quote.emotions).size
            val bonus = if (enableLabelBonus) 0.1f * situationCount + 0.1f * emotionCount +
                (if (!quote.behavior.isNullOrBlank() && quote.behavior in labels.behaviors) 0.1f else 0f) +
                (if (solutionMatches(labels.solution, quote.solution)) 0.1f else 0f) else 0f
            Recommendation(quote,
                0.5f * worryScore + 0.5f * caseScore + (similarities.size - 1) * voteBonus + bonus,
                worryScore, caseScore, similarities.size, bonus)
        }.sortedWith(compareByDescending<Recommendation> { it.score }.thenBy { it.quote.id }).take(topK)
    }
}
