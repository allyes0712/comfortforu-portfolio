package com.comfortforu.ui

import androidx.compose.runtime.*
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.data.retrieval.QuoteCatalogLoader
import com.comfortforu.data.retrieval.TasteRecommenderLoader
import com.comfortforu.data.notebook.TicketNotebook
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.ui.quotes.QuotesScreen
import com.comfortforu.ui.theme.ComfortforUTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import java.io.File

class TasteScreenTest {
    @get:Rule val compose = createComposeRule()

    @Test fun realCorpusSupportsColdStartAndScrapDrivenRecommendationsWithoutLlm() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val quotes = QuoteCatalogLoader(context).load()
        val engine = TasteRecommenderLoader(context).load(quotes) { error("Direct saves must not load the embedding model") }
        var saved by mutableStateOf(emptyList<WorryTicket>())
        var feed by mutableStateOf(engine.recommend(saved))
        val first = feed.picks.first().quote
        assertEquals(12, feed.picks.size)
        compose.setContent { ComfortforUTheme {
            QuotesScreen(quotes, false, null, {}, savedTickets = saved, canSave = true,
                tasteFeed = feed, onSave = { quote ->
                    saved = saved + WorryTicket("quote:${quote.id}", "", quote.text, quote.author, quote.source,
                        "", "취향", System.currentTimeMillis())
                    feed = engine.recommend(saved)
                })
        } }
        compose.onNodeWithTag("quotes-taste").performClick()
        compose.onNodeWithText("다양한 명언부터 만나보세요. 마음에 드는 명언을 스크랩하면 취향을 반영해요.").assertIsDisplayed()
        compose.onNodeWithTag("taste-list").performScrollToNode(hasTestTag("quote-save-${first.id}"))
        compose.onNodeWithTag("quote-save-${first.id}").performScrollTo().performClick()
        compose.runOnIdle {
            assertEquals(1, feed.matchedSavedCount)
            assertFalse(feed.picks.any { it.quote.id == first.id })
            assertEquals(1, saved.size)
            val file = File.createTempFile("taste-test-", ".json", context.cacheDir)
            try {
                val notebook = TicketNotebook(file)
                notebook.write(saved)
                assertEquals(feed, engine.recommend(TicketNotebook(file).read()))
            } finally { file.delete() }
        }
        compose.onNodeWithTag("taste-list").performScrollToIndex(0)
        compose.saveScreenshot("taste-recommendations.png")
        compose.onNodeWithTag("quotes-all").performClick()
        compose.onNodeWithTag("quote-list").performScrollToNode(hasTestTag("quote-save-${first.id}"))
        compose.onNodeWithTag("quote-save-${first.id}").assertIsNotEnabled()
    }
}
