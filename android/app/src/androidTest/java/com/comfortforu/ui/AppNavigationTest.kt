package com.comfortforu.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.unit.dp
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.data.retrieval.QuoteCatalogLoader
import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.ui.notebook.NotebookUiState
import com.comfortforu.ui.recommendation.RecommendationUiState
import com.comfortforu.ui.theme.ComfortforUTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class AppNavigationTest {
    @get:Rule val compose = createComposeRule()
    private val quotes = listOf(DbQuote("q1", 0, "가족과 함께", "가족 고민", situations = setOf("가족"), solution = "Hope Induction"),
        DbQuote("q2", 1, "건강이 소중해요", "건강 고민", situations = setOf("건강/신체"), behavior = "KEEP"))
    private val entry = WorryHistoryEntry("history-test", "가족과 의견이 달라 불안해요.", 1790852400000L,
        summary = "가족과의 갈등으로 불안을 느낌", emotions = setOf("불안"), situations = setOf("가족"),
        solution = "EMOTIONAL_VALIDATION", status = HistoryStatus.COMPLETED, quote = "이 편지의 명언")
    private val state = RecommendationUiState(modelReady = true, modelName = "test.gguf", history = listOf(entry), historyLoading = false)

    private val notebook = NotebookUiState(quotes = quotes, quotesLoading = false, notebookBusy = false)

    private fun show(state: RecommendationUiState = this.state, notebook: NotebookUiState = this.notebook, onDelete: (String) -> Unit = {}) {
        compose.setContent { ComfortforUTheme { ComfortApp(state, {}, {}, {}, {}, {}, onDelete, {}, {}, notebook = notebook) } }
    }

    private fun capture(name: String, waitForWater: Boolean = false) {
        compose.saveScreenshot(name) { bitmap ->
            // 물가 화면은 Filament가 실제 첫 프레임을 그린 뒤의 색을 확인해 저장한다.
            if (!waitForWater) return@saveScreenshot true
            val pixel = bitmap.getPixel(bitmap.width / 8, bitmap.height * 3 / 4)
            android.graphics.Color.green(pixel) > android.graphics.Color.red(pixel) + 8
        }
    }

    @Test fun coastHomeKeepsDraftAndSendsTheSealedBottle() {
        var draft by androidx.compose.runtime.mutableStateOf("")
        var sent = ""
        var records by androidx.compose.runtime.mutableStateOf(emptyList<WorryHistoryEntry>())
        compose.setContent { ComfortforUTheme {
            ComfortApp(state.copy(input = draft, loading = records.any { it.status != HistoryStatus.COMPLETED }, history = records),
                { draft = it }, {}, {}, {}, {}, {}, {}, {},
                notebook = notebook, onSendBottle = {
                    sent = draft
                    val next = entry.copy(id = "send-${records.size}", input = draft, bottleSent = true,
                        status = if (records.isEmpty()) HistoryStatus.PROCESSING else HistoryStatus.QUEUED)
                    records = records + next
                    draft = ""
                    next.id
                })
        } }
        compose.onNodeWithText("편지 쓰기").performClick()
        compose.onNode(hasSetTextAction()).performTextInput("오늘은 많이 보고 싶어")
        compose.onNodeWithText("접어두기").performClick()
        compose.onNodeWithText("편지 쓰기").performClick()
        compose.onNode(hasSetTextAction()).assertTextContains("오늘은 많이 보고 싶어")
        compose.onNodeWithText("병에 넣기").performClick()
        compose.onNodeWithContentDescription("보낼 편지 병").assertIsDisplayed()
        capture("coast-sealed.png", waitForWater = true)
        compose.runOnIdle { assertEquals("", sent) }
        // Start on open water, away from the bottle. A tap or sideways swipe must keep the letter sealed.
        val water = compose.onNodeWithTag("cove-water")
        water.performTouchInput {
            val start = androidx.compose.ui.geometry.Offset(width * .2f, height * .4f)
            click(start)
            swipe(start, start.copy(x = start.x + 40.dp.toPx()), 160)
        }
        compose.runOnIdle { assertEquals("", sent) }
        water.performTouchInput {
            val start = androidx.compose.ui.geometry.Offset(width * .2f, height * .4f)
            swipe(start, start.copy(y = start.y - 38.dp.toPx()), 140)
        }
        compose.runOnIdle { assertEquals("오늘은 많이 보고 싶어", sent) }
        // The worker is busy with the first letter while the second swipe is accepted.
        compose.onNodeWithText("편지 쓰기").performClick()
        compose.onNode(hasSetTextAction()).performTextInput("두 번째 편지")
        compose.onNodeWithText("병에 넣기").performClick()
        water.performTouchInput { swipeUp() }
        compose.runOnIdle { assertEquals(listOf("오늘은 많이 보고 싶어", "두 번째 편지"), records.map { it.input }) }
        compose.onNodeWithText("답장 기다리는 중 · 2통").assertIsDisplayed()
        compose.waitUntil(25000) { compose.onAllNodesWithContentDescription("빈 유리병").fetchSemanticsNodes().isNotEmpty() }
        capture("coast-empty.png", waitForWater = true)
        compose.onNodeWithText("편지 쓰기").performClick()
        compose.onNode(hasSetTextAction()).performTextInput("작성 중인 편지")
        compose.runOnIdle { records = listOf(records.first().copy(status = HistoryStatus.COMPLETED), records.last()) }
        compose.onNode(hasSetTextAction()).assertTextContains("작성 중인 편지")
        compose.onNodeWithText("접어두기").performClick()
        compose.waitUntil(25000) { compose.onAllNodesWithText("답장 병 열기").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("답장 병 열기").performClick()
        compose.waitUntil(10000) { compose.onAllNodesWithText("물가에서 온 답장").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("“이 편지의 명언”").assertIsDisplayed()
        compose.onNodeWithText("물가로 돌아가기").performClick()
        compose.onNodeWithText("편지 쓰기").assertIsDisplayed()
    }

    @Test fun opensOnlyTheChosenBottleAndLeavesOneEmptyBottleAfterTheLastReply() {
        var records by androidx.compose.runtime.mutableStateOf((1..3).map {
            entry.copy(id = "b$it", quote = "답장 $it", bottleSent = true)
        })
        compose.setContent { ComfortforUTheme {
            ComfortApp(state.copy(history = records), {}, {}, {}, {}, {}, {}, {}, {},
                notebook = notebook, onReadReply = { id -> records = records.map { if (it.id == id) it.copy(replyRead = true) else it } })
        } }
        // Moving one reply must leave its pose intact when a neighbor is consumed.
        val survivor = compose.onNodeWithTag("reply-bottle-b3")
        val before = survivor.fetchSemanticsNode().boundsInRoot.center
        survivor.performTouchInput { swipe(center, center + androidx.compose.ui.geometry.Offset(-45f, 65f), 480) }
        val moved = survivor.fetchSemanticsNode().boundsInRoot.center
        org.junit.Assert.assertTrue(moved.y > before.y + 20f)
        // Open the middle bottle first; opening the note consumes that ID before dismissal.
        for ((i, index) in listOf(2, 1, 3).withIndex()) {
            if (i < 2) compose.onNodeWithTag("reply-bottle-b$index").performClick()
            else compose.onNodeWithText("답장 병 열기").performClick()
            compose.waitUntil(10000) { compose.onAllNodesWithText("물가에서 온 답장").fetchSemanticsNodes().isNotEmpty() }
            compose.onNodeWithText("“답장 $index”").assertIsDisplayed()
            compose.runOnIdle { assertEquals(i + 1, records.count { it.replyRead }) }
            if (i < 2) {
                val remaining = survivor.fetchSemanticsNode().boundsInRoot.center
                org.junit.Assert.assertEquals(moved.x, remaining.x, 3f)
                org.junit.Assert.assertEquals(moved.y, remaining.y, 25f)
            }
            compose.onNodeWithText("물가로 돌아가기").performClick()
        }
        compose.onNodeWithContentDescription("빈 유리병").assertIsDisplayed()
        compose.onNodeWithText("편지 쓰기").assertIsDisplayed()
        compose.onNodeWithText("답장 병 열기").assertDoesNotExist()
    }

    @Test fun removingAnOpeningBottleRestoresTheWriteAction() {
        var records by androidx.compose.runtime.mutableStateOf(listOf(entry.copy(bottleSent = true)))
        var readCount = 0
        compose.setContent { ComfortforUTheme {
            ComfortApp(state.copy(history = records), {}, {}, {}, {}, {}, {}, {}, {},
                onReadReply = { readCount++ })
        } }
        compose.onNodeWithText("편지 쓰기").assertIsDisplayed()
        compose.mainClock.autoAdvance = false
        try {
            compose.onNodeWithTag("reply-bottle-${entry.id}").performClick()
            compose.mainClock.advanceTimeByFrame()
            compose.onNodeWithText("편지 쓰기").assertDoesNotExist()
            // 열기 애니메이션이 완료되기 전에 기록이 사라지는 경우를 재현한다.
            compose.runOnIdle { records = emptyList() }
            compose.mainClock.advanceTimeBy(100)
        } finally {
            compose.mainClock.autoAdvance = true
        }
        compose.onNodeWithText("편지 쓰기").assertIsDisplayed()
        compose.onNodeWithContentDescription("빈 유리병").assertIsDisplayed()
        compose.runOnIdle { assertEquals(0, readCount) }
    }

    @Test fun rotatedBottleOpensOnTopOfAnotherBottle() {
        var records by androidx.compose.runtime.mutableStateOf(listOf("front", "back").map {
            entry.copy(id = it, quote = it, bottleSent = true)
        })
        compose.setContent { ComfortforUTheme {
            ComfortApp(state.copy(history = records), {}, {}, {}, {}, {}, {}, {}, {}, notebook = notebook, onReadReply = { id ->
                records = records.map { if (it.id == id) it.copy(replyRead = true) else it }
            })
        } }
        val front = compose.onNodeWithTag("reply-bottle-front")
        val back = compose.onNodeWithTag("reply-bottle-back")
        val start = front.fetchSemanticsNode().boundsInRoot
        // Rotate with actual pointer events, then stack the turned bottle above its neighbor.
        front.performTouchInput {
            val c = center
            val r = height * .35f
            down(0, c.copy(x = c.x - r))
            down(1, c.copy(x = c.x + r))
            for (step in 1..8) {
                val t = step * Math.PI / 16
                val axis = androidx.compose.ui.geometry.Offset((r * kotlin.math.cos(t)).toFloat(), (r * kotlin.math.sin(t)).toFloat())
                updatePointerTo(0, c - axis)
                updatePointerTo(1, c + axis)
                move()
            }
            up(1)
            up(0)
        }
        val turned = front.fetchSemanticsNode().boundsInRoot
        assertTrue(turned.height > start.height * 1.3f)
        val target = back.fetchSemanticsNode().boundsInRoot.center
        val shore = compose.onNodeWithTag("cove-water")
        val origin = shore.fetchSemanticsNode().boundsInRoot.topLeft
        shore.performTouchInput { swipe(turned.center - origin, target - origin, 550) }
        val stacked = front.fetchSemanticsNode().boundsInRoot
        assertTrue((stacked.center - target).getDistance() < start.height * .5f)
        assertEquals(turned.height, stacked.height, start.height * .2f)
        shore.performTouchInput { click(stacked.center - origin) }
        compose.waitUntil(5000) { compose.onAllNodesWithText("물가에서 온 답장").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("“front”").assertIsDisplayed()
        compose.onNodeWithText("물가로 돌아가기").performClick()
        back.assertIsDisplayed()
    }

    @Test fun tabsFiltersAndHistoryLabelsWorkTogether() {
        show()
        compose.onNodeWithText("편지 쓰기").assertIsDisplayed().performClick()
        compose.onNodeWithText("병에 넣기").assertIsNotEnabled()
        compose.onNodeWithText("접어두기").performClick()
        for (tab in listOf("COAST", "QUOTES", "HISTORY", "NOTEBOOK", "SETTINGS")) compose.onNodeWithTag("nav-$tab").assertIsDisplayed()
        compose.onNodeWithTag("nav-QUOTES").performClick()
        compose.onNodeWithTag("quote-count").assertTextEquals("2 / 2개")
        compose.onNodeWithText("라벨 필터").performClick()
        compose.onNodeWithText("가족").performClick()
        compose.onNodeWithText("1개 보기").performClick()
        compose.onNodeWithTag("quote-count").assertTextEquals("1 / 2개")
        compose.onNodeWithTag("nav-HISTORY").performClick()
        compose.onNodeWithText(entry.input).assertIsDisplayed()
        compose.onNodeWithText("감정 · 불안").assertIsDisplayed()
        compose.onNodeWithText("상황 · 가족").assertIsDisplayed()
        capture("navigation-history.png")
        compose.onNodeWithTag("nav-QUOTES").performClick()
        compose.onNodeWithTag("quote-count").assertTextEquals("1 / 2개")
        compose.onNodeWithTag("nav-NOTEBOOK").performClick()
        compose.onNodeWithText("걱정 공책").assertIsDisplayed()
        compose.onNodeWithTag("nav-SETTINGS").performClick()
        compose.onNodeWithText("test.gguf").assertIsDisplayed()
    }

    @Test fun selectedTabAndSearchSurviveStateRestoration() {
        val restoration = StateRestorationTester(compose)
        restoration.setContent { ComfortforUTheme { ComfortApp(state, {}, {}, {}, {}, {}, {}, {}, {}, notebook = notebook) } }
        compose.onNodeWithTag("nav-QUOTES").performClick()
        compose.onNodeWithTag("quote-search").performTextInput("건강")
        compose.onNodeWithTag("quote-count").assertTextEquals("1 / 2개")
        restoration.emulateSavedInstanceStateRestore()
        compose.onNodeWithTag("nav-QUOTES").assertIsSelected()
        compose.onNodeWithTag("quote-count").assertTextEquals("1 / 2개")
    }

    @Test fun realCatalogIsBrowsableWithoutModels() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val catalog = QuoteCatalogLoader(context).load()
        assertEquals(262, catalog.size)
        assertEquals(262, catalog.map { it.id }.toSet().size)
        assertTrue(catalog.all { it.text.isNotBlank() })
        show(state.copy(modelReady = false), notebook.copy(quotes = catalog))
        compose.onNodeWithTag("nav-QUOTES").performClick()
        compose.onNodeWithTag("quote-count").assertTextEquals("262 / 262개")
        capture("navigation-quotes.png")
    }

    @Test fun deletingHistoryRequiresConfirmation() {
        var deleted: String? = null
        show(onDelete = { deleted = it })
        compose.onNodeWithTag("nav-HISTORY").performClick()
        compose.onNodeWithTag("history-list").performScrollToNode(hasText("기록 삭제"))
        compose.onNodeWithText("기록 삭제").performClick()
        assertNull(deleted)
        compose.onNodeWithText("삭제").performClick()
        assertEquals(entry.id, deleted)
    }
}
