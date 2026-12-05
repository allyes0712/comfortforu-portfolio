package com.comfortforu.domain.embedding

interface EmbeddingEngine {
    val modelId: String
    //규칙.
    fun embed(text:String): FloatArray
}