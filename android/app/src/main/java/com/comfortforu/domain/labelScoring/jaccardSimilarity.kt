package com.comfortforu.domain.labelScoring

fun jaccardSimilarity(
    source: Set<String>,
    target: Set<String>
): Double {
    if (source.isEmpty() && target.isEmpty()){
        return 0.0
    }

    else{
        val intersection=source intersect target
        val union= source union target

        return intersection.size.toDouble() / union.size.toDouble()
    }
}