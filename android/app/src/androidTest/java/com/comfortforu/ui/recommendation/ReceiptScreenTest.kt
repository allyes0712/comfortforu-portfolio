package com.comfortforu.ui.recommendation

import android.graphics.BitmapFactory
import android.net.Uri
import com.comfortforu.ui.notebook.NotebookUiState
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.notebook.RankedQuote
import androidx.compose.ui.geometry.Offset
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import com.comfortforu.ui.theme.ComfortforUTheme
import com.comfortforu.ui.ComfortApp
import com.comfortforu.ui.saveScreenshot
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class ReceiptScreenTest {
    @get:Rule val compose = createComposeRule()
    private val ticket = WorryTicket("test-ticket", "요즘 계속 야근해서 지치고 집중이 안 돼요.",
        "잠시 쉬어 가도 괜찮아요.", "테스트 저자", null,
        "계속 애쓰느라 많이 지치셨겠어요. 잠시 숨을 고르는 시간도 당신에게 필요해요.", "피로", 1790852400000L)

    private fun show(state: RecommendationUiState, notebook: NotebookUiState = NotebookUiState(notebookBusy = false), clear: () -> Unit = {}, save: (WorryTicket) -> Unit = {}) {
        compose.setContent { ComfortforUTheme {
            RecommendationScreen(state.copy(historyLoading = false), {}, {}, {}, save, {}, clear, {}, notebook = notebook)
        } }
        compose.waitForIdle()
    }

    @Test fun receiptRequiresModel() {
        show(RecommendationUiState())
        compose.onNodeWithText("▤  발급하기").assertIsNotEnabled()
        compose.saveScreenshot("receipt-empty.png")
        compose.onNodeWithText("모델 설정 열기 →").assertIsDisplayed()
    }

    @Test fun savedReceiptIsReadable() {
        show(RecommendationUiState(modelReady = true,
            tickets = listOf(ticket)), NotebookUiState(savedTickets = listOf(ticket), notebookBusy = false))
        compose.onNodeWithText("“${ticket.quote}”").assertIsDisplayed()
        compose.saveScreenshot("receipt-result.png")

    }

    @Test fun clearingRequiresConfirmation() {
        var cleared = false
        show(RecommendationUiState(modelReady = true, tickets = listOf(ticket)), clear = { cleared = true })
        compose.onNodeWithTag("receipt-list").performScrollToNode(hasText("화면 영수증 전체 정리"))
        compose.onNodeWithText("화면 영수증 전체 정리").performClick()
        assertFalse(cleared)
        compose.onNodeWithText("정리하기").performClick()
        assertTrue(cleared)
    }

    @Test fun largeFontReceiptActionsRemainReachable() {
        var exported: WorryTicket? = null
        compose.setContent {
            val density = LocalDensity.current
            CompositionLocalProvider(LocalDensity provides Density(density.density, fontScale = 2f)) {
                ComfortforUTheme {
                    ComfortApp(RecommendationUiState(modelReady = true,
                        historyLoading = false),
                        {}, {}, {}, { exported = it }, {}, {}, {}, {},
                        notebook = NotebookUiState(savedTickets = listOf(ticket), notebookBusy = false))
                }
            }
        }
        compose.onNodeWithTag("nav-NOTEBOOK").assertIsDisplayed().performClick()
        compose.onNodeWithTag("receipt-save-${ticket.id}").performScrollTo()
            .assertIsDisplayed().assertHeightIsAtLeast(48.dp)
        compose.onNodeWithTag("receipt-export-${ticket.id}").performScrollTo()
            .assertIsDisplayed().assertHeightIsAtLeast(48.dp).performClick()
        compose.runOnIdle { assertEquals(ticket, exported) }
        compose.saveScreenshot("receipt-large-font.png")
    }

    @Test fun exportsTicketAsPng() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val file = File(context.getExternalFilesDir(null), "receipt-export.png")
        TicketImageExporter.save(context, ticket, Uri.fromFile(file))
        val bitmap = BitmapFactory.decodeFile(file.absolutePath)
        assertEquals(720, bitmap.width)
        assertTrue(bitmap.height > 300)
        bitmap.recycle()
    }

    @Test fun swipeShowsRankedQuoteAndSavesExportsOnlyCurrentPage() {
        var saved: WorryTicket? = null
        var exported: WorryTicket? = null
        val ranked = ticket.copy(alternatives = listOf(RankedQuote("q2", 2, "두 번째 명언입니다.", "두 번째 저자"),
            RankedQuote("q3", 3, "세 번째 명언입니다.")))
        compose.setContent { ComfortforUTheme {
            RecommendationScreen(RecommendationUiState(modelReady = true, historyLoading = false,
                tickets = listOf(ranked)), {}, {}, {}, { saved = it }, {}, {}, { exported = it },
                notebook = NotebookUiState(notebookBusy = false))
        } }
        compose.onNodeWithTag("receipt-rank-${ticket.id}").assertTextEquals("BEST 1 · 1 / 3")
        compose.onNodeWithTag("receipt-pager-${ticket.id}").performTouchInput {
            swipe(Offset(width * .85f, 40f), Offset(width * .15f, 40f), 350)
        }
        compose.onNodeWithTag("receipt-rank-${ticket.id}").assertTextEquals("BEST 2 · 2 / 3")
        compose.onNodeWithText("“두 번째 명언입니다.”").assertIsDisplayed()
        compose.onNodeWithText(ticket.comfort).assertIsNotDisplayed()
        compose.saveScreenshot("receipt-ranked.png")
        val pageId = "${ticket.id}:rank:2"
        compose.onNodeWithTag("receipt-list").performTouchInput { swipeUp() }
        compose.onNodeWithTag("receipt-save-$pageId").assertIsDisplayed().assertIsEnabled().performClick()
        compose.onNodeWithTag("receipt-export-$pageId").assertIsDisplayed().performClick()
        compose.runOnIdle {
            assertEquals(pageId, saved?.id)
            assertEquals(2, saved?.rank)
            assertEquals("", saved?.comfort)
            assertEquals(saved, exported)
        }
        compose.onNodeWithTag("receipt-list").performScrollToIndex(0)
        compose.onNodeWithTag("receipt-rank-${ticket.id}").assertTextEquals("BEST 2 · 2 / 3")
    }
}
