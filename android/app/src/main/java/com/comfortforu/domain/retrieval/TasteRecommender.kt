package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.history.WorryHistoryEntry

data class TastePick(val quote: DbQuote, val discovery: Boolean, val sharedSituation: String? = null)
data class TasteFeed(val picks: List<TastePick> = emptyList(), val matchedSavedCount: Int = 0)

fun WorryTicket.matchesQuote(quote: DbQuote) =
    this.quote.trim() == quote.text.trim() && author?.trim().orEmpty() == quote.author?.trim().orEmpty()

/** Uses the bundled quote-situation embeddings, never loads a generation model. */
class TasteRecommender(private val quotes: List<DbQuote>, private val matrix: FloatMatrix,
    val config: TasteRecommendationConfig = TasteRecommendationConfig(),
    embedWorry: (String) -> FloatArray = { error("Worry embedding provider required") }) {
    init {
        require(quotes.size == matrix.rows && quotes.map { it.row }.toSet() == quotes.indices.toSet())
        require(quotes.map { it.id }.toSet().size == quotes.size)
    }
    private val vectors = quotes.associate { it.id to matrix.vector(it.row) }
    private val profileCache = PreferenceProfileCache(quotes, vectors, PreferenceProfileBuilder(config), embedWorry)
    private val scorer = TasteScorer(config)
    private val exploration = TasteExplorationSelector(config)

    fun categories(saved: List<WorryTicket>, history: List<WorryHistoryEntry> = emptyList()): List<NotebookCategory> =
        notebookCategories(profileCache.get(saved, history), quotes, vectors, saved)

    fun recommend(saved: List<WorryTicket>, limit: Int = 12, recentQuoteIds: List<String> = emptyList(),
        history: List<WorryHistoryEntry> = emptyList()): TasteFeed {
        require(limit > 0)
        val profile = profileCache.get(saved, history)
        val recent = recentQuoteIds.distinct().mapNotNull(vectors::get).take(config.recentHistoryLimit)
        val remaining = quotes.filterNot { it.id in profile.savedQuoteIds }.map { quote ->
            val vector = vectors.getValue(quote.id)
            val semantic = scorer.semantic(vector, profile)
            TasteCandidate(quote, semantic, scorer.preference(semantic, scorer.label(quote, profile.labels)),
                scorer.novelty(vector, recent))
        }.toMutableList()
        val picked = mutableListOf<TastePick>()
        while (remaining.isNotEmpty() && picked.size < limit) {
            val discovery = profile.savedQuoteIds.isEmpty() || (picked.size + 1) % config.explorationInterval == 0
            val explored = if (discovery && profile.savedQuoteIds.isNotEmpty()) exploration.select(remaining) else null
            // No related exploration candidate: fall back to ordinary ranking, not farthest/random selection.
            val next = explored ?: remaining.maxWithOrNull(compareBy<TasteCandidate> {
                scorer.finalScore(it.preference, it.novelty)
            }.thenByDescending { it.quote.row })!!
            val shared = next.quote.situations.intersect(profile.labels.situations.keys).sorted().firstOrNull()
            picked += TastePick(next.quote, discovery, shared)
            remaining.remove(next)
            // Incremental max: each chosen quote is compared once per remaining candidate.
            val selectedVector = vectors.getValue(next.quote.id)
            remaining.indices.forEach { i ->
                val candidate = remaining[i]
                remaining[i] = candidate.copy(novelty = maxOf(candidate.novelty,
                    cosine(vectors.getValue(candidate.quote.id), selectedVector).coerceAtLeast(0f)))
            }
        }
        return TasteFeed(picked, profile.savedQuoteIds.size)
    }
}
