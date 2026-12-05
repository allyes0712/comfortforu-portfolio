package com.comfortforu.ui.notebook

import com.comfortforu.data.notebook.NotebookRepository
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.FloatMatrix
import com.comfortforu.domain.retrieval.TasteRecommender
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class NotebookControllerTest {
    @get:Rule val folder = TemporaryFolder()
    private val quotes = listOf(
        DbQuote("a", 0, "첫 명언", "첫 상황"),
        DbQuote("b", 1, "다음 명언", "다음 상황"),
    )
    private val ticket = WorryTicket("request:rank:2", "고민", "첫 명언", comfort = "", keyword = "", createdAt = 1)
    private val history = MutableStateFlow<List<WorryHistoryEntry>?>(null)
    private val model = MutableStateFlow(NamingModelState(busy = false, ready = true))
    private val messages = mutableListOf<String>()
    private var failEngine = false
    private var generated = 0
    private var failNativeName = false

    private fun scenario(test: suspend (NotebookController, NotebookRepository) -> Unit) = runBlocking {
        val repository = NotebookRepository(folder.root, { quotes }, { catalog ->
            check(!failEngine)
            val bytes = ByteBuffer.allocate(16).order(ByteOrder.LITTLE_ENDIAN)
            listOf(1f, 0f, 0f, 1f).forEach { bytes.putFloat(it) }
            TasteRecommender(catalog, FloatMatrix(2, 2, bytes), embedWorry = { floatArrayOf(1f, 0f) })
        }, { "model" }, {
            if (failNativeName) throw UnsatisfiedLinkError("JNI")
            generated++
            "마음이 지칠 때"
        })
        val scope = CoroutineScope(coroutineContext + Job())
        try {
            val controller = NotebookController(repository, scope, Dispatchers.Unconfined, history, model,
                messages::add, io = Dispatchers.Unconfined)
            withTimeout(5_000) { test(controller, repository) }
        } finally {
            scope.cancel()
        }
    }

    @Test fun committedScrapRefreshesFeedAndDeferredNamingPreservesManualEdits() = scenario { controller, repository ->
        controller.state.first { !it.notebookBusy && !it.quotesLoading }
        assertTrue(controller.state.value.tasteLoading)
        history.value = listOf(WorryHistoryEntry("request", "고민", 1, emotions = setOf("불안")))
        controller.state.first { !it.tasteLoading }
        model.value = NamingModelState(busy = true, ready = true)
        controller.prepareNames()
        controller.toggleSaved(ticket)

        val saved = controller.state.first { it.tasteFeed.matchedSavedCount == 1 }
        assertEquals(setOf("불안"), repository.tickets.read().single().worryContext?.emotions)
        assertFalse(saved.tasteFeed.picks.any { it.quote.id == "a" })
        assertEquals(0, generated)
        model.value = NamingModelState(busy = false, ready = true)
        val category = controller.state.first { it.notebookCategories.singleOrNull()?.name == "마음이 지칠 때" }.notebookCategories.single()
        controller.rename(category.id, "내 마음 모음")
        controller.state.first { it.notebookCategories.singleOrNull()?.name == "내 마음 모음" }
        controller.regenerateNames()
        controller.state.first { !it.categoryNaming }
        assertEquals(1, generated)
        assertEquals("내 마음 모음", repository.categoryName(category, force = true))

        controller.toggleSaved(ticket)
        controller.state.first { it.savedTickets.isEmpty() && it.notebookCategories.isEmpty() && it.tasteFeed.matchedSavedCount == 0 }
        assertTrue(repository.tickets.read().isEmpty())
    }

    @Test fun saveFailureKeepsCommittedNotebookAndFeed() = scenario { controller, repository ->
        history.value = emptyList()
        val before = controller.state.first { !it.tasteLoading }
        // 임시 저장 경로의 충돌로 쓰기가 실패해도 이전 목록에서 계산한 피드를 유지한다.
        assertTrue(folder.root.resolve("ticket-notebook.json.tmp").mkdir())
        controller.toggleSaved(ticket)
        controller.state.first { !it.notebookBusy }
        assertTrue(repository.tickets.read().isEmpty())
        assertEquals(before.tasteFeed, controller.state.value.tasteFeed)
        assertEquals(listOf("공책을 저장하지 못했습니다."), messages)
    }

    @Test fun failedEngineLoadKeepsCatalogBrowsableAndRetryRebuildsFeed() {
        failEngine = true
        scenario { controller, _ ->
            history.value = emptyList()
            val failed = controller.state.first { it.tasteError != null }
            assertEquals(quotes, failed.quotes)
            assertNull(failed.quotesError)
            failEngine = false
            controller.loadQuotes()
            val recovered = controller.state.first { !it.tasteLoading && it.tasteError == null }
            assertEquals(quotes.size, recovered.tasteFeed.picks.size)
        }
    }

    @Test fun retryProtectsUnreadableNotebookAndReopensItOnceRepaired() {
        val file = folder.root.resolve("ticket-notebook.json")
        file.writeText("broken")
        scenario { controller, repository ->
            history.value = emptyList()
            controller.state.first { it.notebookError != null && !it.quotesLoading }
            controller.toggleSaved(ticket)
            controller.loadQuotes()
            controller.state.first { it.notebookError != null && !it.quotesLoading }
            assertTrue(controller.state.value.notebookBusy)
            assertNotNull(controller.state.value.tasteError)
            assertEquals("broken", file.readText())

            repository.tickets.write(listOf(ticket))
            controller.loadQuotes()
            val restored = controller.state.first { !it.notebookBusy && it.tasteFeed.matchedSavedCount == 1 }
            assertEquals(listOf(ticket), restored.savedTickets)
            assertNull(restored.notebookError)
            assertNull(restored.tasteError)
        }
    }

    @Test fun nativeNamingFailureKeepsNotebookUsableAndAllowsRetry() = scenario { controller, _ ->
        history.value = emptyList()
        controller.state.first { !it.tasteLoading }
        controller.toggleSaved(ticket)
        controller.state.first { it.notebookCategories.isNotEmpty() }
        failNativeName = true
        controller.prepareNames()
        val failed = controller.state.first { it.categoryError != null && !it.categoryNaming }
        assertEquals(listOf(ticket), failed.savedTickets)
        failNativeName = false
        controller.regenerateNames()
        val restored = controller.state.first { it.notebookCategories.single().name == "마음이 지칠 때" }
        assertNull(restored.categoryError)
    }
}
