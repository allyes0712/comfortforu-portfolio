package com.comfortforu.data.retrieval

import android.content.Context
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.TasteRecommender

class TasteRecommenderLoader internal constructor(private val assets: RetrievalAssets) {
    constructor(context: Context) : this(RetrievalAssets(context))

    fun load(quotes: List<DbQuote>, embedWorry: (String) -> FloatArray): TasteRecommender =
        TasteRecommender(quotes, assets.quoteCaseMatrix(quotes), embedWorry = embedWorry)
}
