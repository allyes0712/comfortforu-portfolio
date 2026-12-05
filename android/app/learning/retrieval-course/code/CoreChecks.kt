package com.comfortforu.learning.retrieval

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs

private fun matrix(vararg rows: FloatArray): FloatMatrix {
    val bytes = ByteBuffer.allocate(rows.size * rows[0].size * 4).order(ByteOrder.LITTLE_ENDIAN)
    rows.forEach { row -> row.forEach { bytes.putFloat(it) } }
    return FloatMatrix(rows.size, rows[0].size, bytes)
}

fun runCoreChecks() {
    val worries = listOf(
        DbWorry("w-rest", 0, "피곤해요", setOf("q-rest")),
        DbWorry("w-fail", 1, "실패했어요", setOf("q-retry")),
    )
    val quotes = listOf(
        DbQuote("q-rest", 0, "잠시 쉬어도 괜찮다", "과로로 지침"),
        DbQuote("q-retry", 1, "다시 시작하자", "실패 후 낙담", solution = "Hope Induction"),
    )
    val vectors = matrix(floatArrayOf(1f, 0f), floatArrayOf(0f, 1f))
    val engine = QuoteRecommender(worries.reversed(), quotes.reversed(), vectors, vectors)
    val rest = engine.recommend(floatArrayOf(1f, 0f), floatArrayOf(1f, 0f), candidateCount = 1)
    check(rest.single().quote.id == "q-rest")
    check(abs(rest.single().score - 1f) < 0.00001f)
    // A strong case score cannot admit a Quote outside the safe-link candidate pool.
    val restricted = engine.recommend(floatArrayOf(1f, 0f), floatArrayOf(0f, 1f), candidateCount = 1)
    check(restricted.single().quote.id == "q-rest")
    val retry = engine.recommend(floatArrayOf(0f, 1f), floatArrayOf(0f, 1f),
        QueryLabels(solution = "HOPE_MOTIVATION"), candidateCount = 1)
    check(abs(retry.single().score - 1.1f) < 0.00001f)
    check(runCatching { unitVector(floatArrayOf(0f, 0f)) }.isFailure)
    check(runCatching { matrix(floatArrayOf(Float.NaN, 0f)) }.isFailure)
    check(runCatching { engine.recommend(floatArrayOf(1f), floatArrayOf(1f)) }.isFailure)
    check(runCatching {
        QuoteRecommender(listOf(worries[0].copy(quoteIds = setOf("missing")), worries[1]), quotes, vectors, vectors)
    }.isFailure)
    println("PASS: identity, rows, score, safe links, labels, invalid vectors")
}

fun main() = runCoreChecks()
