package com.comfortforu.learning.retrieval

import android.content.Context
import java.nio.ByteBuffer
import java.security.MessageDigest
import org.json.JSONObject

data class RetrievalBundle(
    val recommender: QuoteRecommender, val dimension: Int, val queryPrefix: String,
    val documentPrefix: String, val modelSha256: String, val compatibility: String,
)

class BundleLoader(private val context: Context) {
    private val folder = "retrieval/embeddinggemma_android_q4_v1"

    fun load(): RetrievalBundle {
        val manifest = JSONObject(read("manifest.json").toString(Charsets.UTF_8))
        require(manifest.getString("format") == "comfortforu.android.retrieval.v1")
        require(manifest.getString("dtype") == "float32")
        require(manifest.getString("byte_order") == "little-endian")
        require(manifest.getBoolean("l2_normalized"))
        val dimension = manifest.getInt("dimension")
        val files = manifest.getJSONObject("files")
        val hashes = manifest.getJSONObject("sha256")
        fun verified(key: String): ByteArray {
            val file = files.getString(key)
            require('/' !in file && '\\' !in file && file != "..")
            val bytes = read(file)
            val hash = MessageDigest.getInstance("SHA-256").digest(bytes)
                .joinToString("") { "%02x".format(it.toInt() and 255) }
            require(hash == hashes.getString(file)) { "Hash mismatch: $file" }
            return bytes
        }
        fun records(key: String) = verified(key).toString(Charsets.UTF_8)
            .lineSequence().filter { it.isNotBlank() }.map { JSONObject(it) }.toList()
        val worries = records("worries").map {
            DbWorry(it.getString("id"), it.getInt("embedding_row"), it.getString("worry"), it.strings("safe_quote_ids"))
        }
        val quotes = records("quotes").map {
            DbQuote(it.getString("id"), it.getInt("embedding_row"), it.getString("quote"),
                it.getString("case"), it.strings("situation"), it.strings("emotion"),
                it.optional("behavior"), it.optional("solution"))
        }
        fun checkIds(key: String, expected: Map<Int, String>) {
            val ids = JSONObject(verified(key).toString(Charsets.UTF_8)).getJSONArray("row_to_id")
            require(ids.length() == expected.size)
            for (row in 0 until ids.length()) require(ids.getString(row) == expected[row])
        }
        checkIds("worry_ids", worries.associate { it.row to it.id })
        checkIds("quote_ids", quotes.associate { it.row to it.id })
        require(worries.size == manifest.getInt("worry_count"))
        require(quotes.size == manifest.getInt("quote_count"))
        require(worries.sumOf { it.quoteIds.size } == manifest.getInt("approved_link_count"))
        val worryMatrix = FloatMatrix(worries.size, dimension, ByteBuffer.wrap(verified("worry_embeddings")))
        val caseMatrix = FloatMatrix(quotes.size, dimension, ByteBuffer.wrap(verified("quote_case_embeddings")))
        return RetrievalBundle(QuoteRecommender(worries, quotes, worryMatrix, caseMatrix), dimension,
            manifest.getString("query_prefix"), manifest.getString("document_prefix"),
            manifest.getJSONObject("model_artifact").getString("sha256"),
            manifest.getString("target_runtime_compatibility"))
    }

    private fun read(name: String) = context.assets.open("$folder/$name").use { it.readBytes() }
    private fun JSONObject.strings(key: String): Set<String> {
        val values = optJSONArray(key) ?: return emptySet()
        return (0 until values.length()).map { values.getString(it) }.toSet()
    }
    private fun JSONObject.optional(key: String): String? =
        if (isNull(key)) null else getString(key).takeIf { it.isNotBlank() }
}
