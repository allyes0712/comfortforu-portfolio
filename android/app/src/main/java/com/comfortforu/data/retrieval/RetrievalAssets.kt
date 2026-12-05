package com.comfortforu.data.retrieval

import android.content.Context
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.DbWorry
import com.comfortforu.domain.retrieval.FloatMatrix
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.security.MessageDigest

internal class RetrievalAssets(private val open: (String) -> InputStream) {
    constructor(context: Context) : this({ path -> context.assets.open(path) })

    private companion object {
        const val FOLDER = "retrieval/embeddinggemma_android_q4_v1"
    }

    // 목록만 열 때는 manifest와 명언만 읽고, 행렬 검증은 벡터를 쓰는 기능에서 수행한다.
    private val manifest by lazy {
        JSONObject(read("manifest.json").toString(Charsets.UTF_8)).also {
            // 목록과 취향 추천도 동일한 형식의 manifest에서만 필드를 해석한다.
            require(it.getString("format") == "comfortforu.android.retrieval.v1") { "지원하지 않는 추천 번들 형식입니다." }
        }
    }
    val dimension get() = manifest.getInt("dimension")
    val queryPrefix get() = manifest.getString("query_prefix")
    val documentPrefix get() = manifest.getString("document_prefix")
    val modelSha256 get() = manifest.getJSONObject("model_artifact").getString("sha256")
    val quoteCount get() = manifest.getInt("quote_count")
    val compatibility get() = manifest.getString("target_runtime_compatibility")

    fun verifyEmbeddingModel(file: File) {
        val expected = modelSha256
        val hash = file.inputStream().use { it.sha256() }
        check(hash == expected) { "임베딩 모델이 추천 데이터와 일치하지 않습니다." }
    }

    fun <T> records(key: String, parse: (JSONObject) -> T): List<T> =
        verified(key).toString(Charsets.UTF_8).lineSequence()
            .filter { it.isNotBlank() }.map { parse(JSONObject(it)) }.toList()

    fun worryMatrix(worries: List<DbWorry>): FloatMatrix {
        require(worries.size == manifest.getInt("worry_count"))
        require(worries.sumOf { it.quoteIds.size } == manifest.getInt("approved_link_count"))
        checkIds("worry_ids", worries.associate { it.row to it.id })
        return matrix("worry_embeddings", worries.size)
    }

    fun quoteCaseMatrix(quotes: List<DbQuote>): FloatMatrix {
        require(quotes.size == quoteCount)
        checkIds("quote_ids", quotes.associate { it.row to it.id })
        return matrix("quote_case_embeddings", quotes.size)
    }

    private fun checkIds(key: String, expected: Map<Int, String>) {
        val ids = JSONObject(verified(key).toString(Charsets.UTF_8)).getJSONArray("row_to_id")
        require(ids.length() == expected.size)
        for (row in 0 until ids.length()) require(ids.getString(row) == expected[row])
    }

    private fun matrix(key: String, rows: Int): FloatMatrix {
        require(manifest.getString("dtype") == "float32")
        require(manifest.getString("byte_order") == "little-endian")
        require(manifest.getBoolean("l2_normalized"))
        return FloatMatrix(rows, dimension, ByteBuffer.wrap(verified(key)))
    }

    private fun verified(key: String): ByteArray {
        val name = manifest.getJSONObject("files").getString(key)
        require('/' !in name && '\\' !in name && name != "..")
        val bytes = read(name)
        require(bytes.inputStream().sha256() == manifest.getJSONObject("sha256").getString(name)) {
            "Hash mismatch: $name"
        }
        return bytes
    }

    private fun read(name: String): ByteArray = try {
        open("$FOLDER/$name").use { it.readBytes() }
    } catch (failure: IOException) {
        throw IOException("추천 데이터를 읽을 수 없습니다: $name", failure)
    }

    private fun InputStream.sha256(): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(64 * 1024)
        while (true) {
            val count = read(buffer)
            if (count < 0) break
            digest.update(buffer, 0, count)
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }
}
