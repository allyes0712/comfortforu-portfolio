package com.comfortforu.data.loader

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.SmallTest
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@SmallTest
class JsonLoaderTest {
    private val loader = JsonLoader(ApplicationProvider.getApplicationContext<Context>())

    @Test
    fun loadWorriesReturnsNonEmptyTexts() {
        val worries = loader.loadWorries()

        assertTrue("고민 데이터가 비어 있습니다", worries.isNotEmpty())
        assertTrue(worries.all { it.text.isNotBlank() && it.caseSentence.isNotBlank() })
    }

    @Test
    fun loadQuotesReturnsNonEmptyTexts() {
        val quotes = loader.loadQuotes()

        assertTrue("명언 데이터가 비어 있습니다", quotes.isNotEmpty())
        assertTrue(quotes.all { it.text.isNotBlank() })
    }
}
