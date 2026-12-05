package com.comfortforu.domain.llm

interface LlmEngine {
    fun generate(prompt:String):String
}