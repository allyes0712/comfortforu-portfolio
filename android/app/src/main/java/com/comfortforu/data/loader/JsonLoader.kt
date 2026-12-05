package com.comfortforu.data.loader

import android.content.Context
import com.comfortforu.domain.model.worry.Worry
import com.comfortforu.domain.model.quote.Quote
import kotlinx.serialization.json.Json

class JsonLoader (
    private val context: Context
    ){
    fun loadWorries():List<Worry>{
        val jsonText=context.assets.open("data/worry.json")
            .bufferedReader()
            .use{it.readText()}

        return Json.decodeFromString<List<Worry>>(jsonText)
    }

    fun loadQuotes():List<Quote> {
        val jsonText = context.assets.open("data/quote.json")
            .bufferedReader()
            .use{it.readText()}
        return Json.decodeFromString<List<Quote>>(jsonText)
    }
}