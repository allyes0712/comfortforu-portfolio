package com.comfortforu.domain.embedding

import kotlin.math.sqrt

fun CosineSimilarity(left: FloatArray, right: FloatArray): Double {
    require(left.size == right.size) { "두 벡터의 크기는 같아야 합니다." }
    var dot = 0.0
    var leftSquared = 0.0
    var rightSquared = 0.0
    for (i in left.indices) {
        // Float의 최댓값과 최솟값도 제곱할 수 있도록 곱셈 전에 Double로 변환한다.
        val a = left[i].toDouble()
        val b = right[i].toDouble()
        require(a.isFinite() && b.isFinite()) { "벡터에는 유한한 값만 사용할 수 있습니다." }
        dot += a * b
        leftSquared += a * a
        rightSquared += b * b
    }
    if (leftSquared == 0.0 || rightSquared == 0.0) return 0.0
    return (dot / (sqrt(leftSquared) * sqrt(rightSquared))).coerceIn(-1.0, 1.0)
}
