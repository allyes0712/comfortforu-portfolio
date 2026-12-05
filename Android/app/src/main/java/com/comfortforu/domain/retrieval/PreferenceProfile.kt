package com.comfortforu.domain.retrieval

import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.notebook.SavedWorryContext
import com.comfortforu.domain.model.history.WorryHistoryEntry
import kotlin.math.ceil
import kotlin.math.sqrt

class PreferenceCentroid internal constructor(vector: FloatArray) {
    private val coordinates = vector.copyOf()
    fun similarity(normalizedVector: FloatArray): Float = cosine(coordinates, normalizedVector)
}

data class LabelPreferenceProfile(
    val situations: Map<String, Float>, val solutions: Map<String, Float>, val actions: Map<String, Float>,
)

data class PreferenceProfile(
    val savedQuoteIds: Set<String>, val centroids: List<PreferenceCentroid>, val labels: LabelPreferenceProfile,
    val groups: List<PreferenceGroup> = emptyList(),
)

/** Groups are semantic; extracted worry labels are not clustering inputs. */
data class PreferenceGroup(
    val centroid: PreferenceCentroid,
    val worryIds: Set<String> = emptySet(),
    val emotions: Set<String> = emptySet(),
    val situations: Set<String> = emptySet(),
    val anchorQuoteIds: Set<String> = emptySet(),
    val attachedQuoteIds: Set<String> = emptySet(),
)

data class SavedQuoteLink(val quoteId: String, val context: SavedWorryContext?, val worryText: String = "")

class PreferenceProfileBuilder(private val config: TasteRecommendationConfig) {
    fun buildWithContext(quotes: List<DbQuote>, vectors: Map<String, FloatArray>, links: Set<SavedQuoteLink>,
        worryVectors: Map<String, FloatArray> = emptyMap()): PreferenceProfile {
        val base = build(quotes, vectors)
        val anchored = links.filter { it.worryText.isNotBlank() }
        if (anchored.isEmpty()) return base
        // Identical original text contributes once, regardless of receipt count or extracted labels.
        val worries = anchored.groupBy { it.worryText }.toSortedMap().values.toList()
        val caseMeans = worries.map { members -> mean(members.map { it.quoteId }.distinct().sorted().map(vectors::getValue)) }
        val samples = worries.mapIndexed { index, members ->
            val original = unitVector(worryVectors.getValue(members.first().worryText))
            val case = caseMeans[index]
            require(original.size == case.size)
            // Concatenation keeps the two similarities separate (no cross terms).
            FloatArray(original.size * 2) { i ->
                if (i < original.size) original[i] * sqrt(config.worryTextWeight)
                else case[i - original.size] * sqrt(1f - config.worryTextWeight)
            }
        }
        // Even two worries may describe unrelated topics; do not force the small-N CASE fallback here.
        val centers = cluster(samples)
        val memberships = samples.indices.groupBy { i -> centers.indices.maxBy { cosine(samples[i], centers[it]) } }
            .toSortedMap().values.toList()
        val worryGroups = memberships.map { indices -> indices.flatMap { worries[it] } }
        val seedVectors = memberships.map { indices -> indices.map { caseMeans[it] } }
        val seeds = seedVectors.map { PreferenceCentroid(mean(it)) }
        val anchoredIds = anchored.map { it.quoteId }.toSet()
        val attachments = mutableMapOf<Int, MutableList<String>>()
        val unmatched = mutableListOf<DbQuote>()
        quotes.distinctBy { it.id }.sortedBy { it.id }.filterNot { it.id in anchoredIds }.forEach { quote ->
            val vector = vectors.getValue(quote.id)
            val nearest = seeds.indices.maxBy { seeds[it].similarity(vector) }
            if (seeds[nearest].similarity(vector) >= config.directSaveAttachmentSimilarity) {
                attachments.getOrPut(nearest) { mutableListOf() }.add(quote.id)
            } else unmatched += quote
        }
        val groups = worryGroups.mapIndexed { index, members ->
            val attached = attachments[index].orEmpty()
            PreferenceGroup(PreferenceCentroid(mean(seedVectors[index] + attached.map(vectors::getValue))),
                worryIds = members.mapNotNull { it.context?.worryId }.toSet(),
                anchorQuoteIds = members.map { it.quoteId }.toSet(), attachedQuoteIds = attached.toSet())
        }.toMutableList()
        if (unmatched.isNotEmpty()) {
            val orphan = build(unmatched, vectors)
            val memberships = unmatched.groupBy { quote -> orphan.centroids.indices.maxBy { orphan.centroids[it].similarity(vectors.getValue(quote.id)) } }
            orphan.centroids.forEachIndexed { index, centroid ->
                groups += PreferenceGroup(centroid, attachedQuoteIds = memberships[index].orEmpty().map { it.id }.toSet())
            }
        }
        return base.copy(centroids = groups.map { it.centroid }, groups = groups)
    }

    fun build(quotes: List<DbQuote>, vectors: Map<String, FloatArray>): PreferenceProfile {
        val unique = quotes.distinctBy { it.id }.sortedBy { it.id }
        fun frequencies(labels: (DbQuote) -> Iterable<String>): Map<String, Float> = unique
            .flatMap { labels(it).filter(String::isNotBlank).toSet() }.groupingBy { it }.eachCount()
            .mapValues { it.value.toFloat() / unique.size }
        val labels = LabelPreferenceProfile(frequencies { it.situations }, frequencies { listOfNotNull(it.solution) },
            frequencies { listOfNotNull(it.behavior) })
        val samples = unique.map { vectors.getValue(it.id) }
        val centers = when {
            samples.isEmpty() -> emptyList()
            samples.size < config.minimumClusterSamples -> listOf(mean(samples))
            else -> cluster(samples)
        }
        return PreferenceProfile(unique.map { it.id }.toSet(), centers.map(::PreferenceCentroid), labels)
    }

    private fun mean(samples: List<FloatArray>): FloatArray {
        val sum = FloatArray(samples.first().size)
        samples.forEach { vector -> for (i in sum.indices) sum[i] += vector[i] }
        // Antipodal samples can cancel exactly: a deterministic representative avoids NaN/zero centroids.
        return if (sum.sumOf { it.toDouble() * it } < 1e-12) samples.first().copyOf() else unitVector(sum)
    }

    private fun cluster(samples: List<FloatArray>): List<FloatArray> {
        // K grows only for uncovered topics, capped by ceil(sqrt(N)); it is not a fixed cluster count.
        val maxClusters = ceil(sqrt(samples.size.toDouble())).toInt()
        val seeds = mutableListOf(samples.first())
        while (seeds.size < maxClusters) {
            val farthest = samples.minBy { sample -> seeds.maxOf { cosine(sample, it) } }
            if (seeds.maxOf { cosine(farthest, it) } >= config.clusterSimilarityThreshold) break
            seeds += farthest
        }
        var centers: List<FloatArray> = seeds
        var previous: List<Int>? = null
        repeat(config.clusterIterations) {
            val assignments = samples.map { sample -> centers.indices.maxBy { cosine(sample, centers[it]) } }
            if (assignments == previous) return centers
            previous = assignments
            centers = centers.indices.mapNotNull { index ->
                val members = samples.filterIndexed { i, _ -> assignments[i] == index }
                members.takeIf { it.isNotEmpty() }?.let(::mean)
            }
        }
        return centers
    }
}

/** Single-entry runtime cache. Identity depends on unique corpus IDs, not scrap order or timestamps. */
class PreferenceProfileCache(
    private val quotes: List<DbQuote>, private val vectors: Map<String, FloatArray>,
    private val builder: PreferenceProfileBuilder,
    private val embedWorry: (String) -> FloatArray = { error("Worry embedding provider required") },
) {
    private val idsByIdentity = quotes.groupBy { it.text.trim() to it.author?.trim().orEmpty() }
    private var cached: PreferenceProfile? = null
    private var cachedLinks: Set<SavedQuoteLink>? = null
    private val worryVectors = mutableMapOf<String, FloatArray>()

    @Synchronized
    fun get(saved: List<WorryTicket>, history: List<WorryHistoryEntry> = emptyList()): PreferenceProfile {
        val byId = history.associateBy { it.id }
        val links = saved.flatMap { ticket ->
            val text = ticket.worry.trim()
            val context = if (text.isEmpty()) null else SavedWorryContext(
                ticket.resolveWorryContext(byId)?.worryId ?: ticket.id.substringBefore(":rank:"))
            idsByIdentity[ticket.quote.trim() to ticket.author?.trim().orEmpty()].orEmpty().map { SavedQuoteLink(it.id, context, text) }
        }.toSet()
        cached?.takeIf { cachedLinks == links }?.let { return it }
        val ids = links.map { it.quoteId }.toSet()
        val texts = links.map { it.worryText }.filter(String::isNotBlank).toSet()
        worryVectors.keys.retainAll(texts)
        texts.forEach { text -> worryVectors.getOrPut(text) { unitVector(embedWorry(text)) } }
        return builder.buildWithContext(quotes.filter { it.id in ids }, vectors, links, worryVectors)
            .also { cached = it; cachedLinks = links }
    }
}
