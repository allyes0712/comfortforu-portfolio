package com.comfortforu.domain.embedding

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class CosineSimilarityTest {
    @Test
    fun finiteExtremesKeepTheirDirection() {
        for (magnitude in listOf(Float.MAX_VALUE, Float.MIN_VALUE)) {
            val left = floatArrayOf(magnitude, -magnitude)
            val right = floatArrayOf(-magnitude, magnitude)
            assertEquals(-1.0, CosineSimilarity(left, right), 1e-12)
        }
    }

    @Test
    fun nonFiniteValuesAreRejectedBeforeRanking() {
        for (value in listOf(Float.NaN, Float.POSITIVE_INFINITY)) {
            assertThrows(IllegalArgumentException::class.java) {
                CosineSimilarity(floatArrayOf(value), floatArrayOf(0f))
            }
        }
    }

    @Test
    fun sameDirectionReturnsOne() {
        assertEquals(1.0, CosineSimilarity(floatArrayOf(1f, 0f), floatArrayOf(1f, 0f)), 0.0001)
    }

    @Test
    fun perpendicularVectorsReturnZero() {
        assertEquals(0.0, CosineSimilarity(floatArrayOf(1f, 0f), floatArrayOf(0f, 1f)), 0.0001)
    }

    @Test
    fun oppositeDirectionsReturnNegativeOne() {
        assertEquals(-1.0, CosineSimilarity(floatArrayOf(1f, 0f), floatArrayOf(-1f, 0f)), 0.0001)
    }
}
