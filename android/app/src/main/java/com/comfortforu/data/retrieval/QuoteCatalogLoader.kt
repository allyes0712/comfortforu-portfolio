package com.comfortforu.data.retrieval

import android.content.Context
import com.comfortforu.domain.retrieval.DbQuote
import org.json.JSONObject

class QuoteCatalogLoader internal constructor(private val assets: RetrievalAssets) {
    constructor(context: Context) : this(RetrievalAssets(context))

    fun load(): List<DbQuote> {
        val quotes = assets.records("quotes", ::quoteFromJson)
        check(quotes.size == assets.quoteCount)
        check(quotes.map { it.id }.toSet().size == quotes.size)
        return quotes
    }
}

private fun quoteFromJson(record: JSONObject): DbQuote {
    fun JSONObject.strings(key: String): Set<String> {
        val values = optJSONArray(key) ?: return emptySet()
        return (0 until values.length()).map { values.getString(it) }.filter { it.isNotBlank() }.toSet()
    }
    fun JSONObject.optional(key: String): String? = if (isNull(key)) null else getString(key).takeIf { it.isNotBlank() }
    return with(record) {
        DbQuote(getString("id"), getInt("embedding_row"), getString("quote"), getString("case"),
            strings("situation"), strings("emotion"), optional("behavior"), optional("solution"),
            optJSONObject("source")?.optional("author"), optJSONObject("source")?.optional("source"))
    }
}
