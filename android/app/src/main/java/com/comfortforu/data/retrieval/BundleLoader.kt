package com.comfortforu.data.retrieval

import android.content.Context
import com.comfortforu.domain.retrieval.DbWorry
import com.comfortforu.domain.retrieval.QuoteRecommender
import org.json.JSONObject

data class RetrievalBundle(
    val recommender: QuoteRecommender, val dimension: Int, val queryPrefix: String,
    val documentPrefix: String, val modelSha256: String, val compatibility: String,
)

class BundleLoader internal constructor(private val assets: RetrievalAssets) {
    constructor(context: Context) : this(RetrievalAssets(context))

    fun load(): RetrievalBundle {
        val worries = assets.records("worries") {
            DbWorry(it.getString("id"), it.getInt("embedding_row"), it.getString("worry"), it.strings("safe_quote_ids"))
        }
        val quotes = QuoteCatalogLoader(assets).load()
        val worryMatrix = assets.worryMatrix(worries)
        val caseMatrix = assets.quoteCaseMatrix(quotes)
        return RetrievalBundle(
            recommender = QuoteRecommender(worries, quotes, worryMatrix, caseMatrix),
            dimension = assets.dimension,
            queryPrefix = assets.queryPrefix,
            documentPrefix = assets.documentPrefix,
            modelSha256 = assets.modelSha256,
            compatibility = assets.compatibility,
        )
    }

    private fun JSONObject.strings(key: String): Set<String> {
        val values = optJSONArray(key) ?: return emptySet()
        return (0 until values.length()).map { values.getString(it) }.toSet()
    }
}
