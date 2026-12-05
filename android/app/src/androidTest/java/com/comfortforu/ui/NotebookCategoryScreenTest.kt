package com.comfortforu.ui

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.retrieval.NotebookCategory
import com.comfortforu.ui.notebook.NotebookScreen
import com.comfortforu.ui.notebook.NotebookUiState
import com.comfortforu.ui.theme.ComfortforUTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class NotebookCategoryScreenTest {
    @get:Rule val compose = createComposeRule()
    @Test fun readErrorOffersRetryInPlaceOfLoading() {
        var retries = 0
        compose.setContent { ComfortforUTheme {
            NotebookScreen(NotebookUiState(notebookError = "공책을 읽지 못했습니다."), {}, {},
                onRetryLoad = { retries++ })
        } }
        compose.onNodeWithText("공책을 읽지 못했습니다.").assertIsDisplayed()
        compose.onNodeWithText("공책을 불러오고 있어요").assertDoesNotExist()
        compose.onNodeWithText("다시 불러오기").performClick()
        compose.runOnIdle { assertEquals(1, retries) }
    }

    @Test fun expandsGroupAndAllowsNameEditing() {
        val ticket = WorryTicket("t", "", "다시 시작할 수 있어", comfort="",keyword="",createdAt=1)
        val group = NotebookCategory("g",setOf("q"),setOf("t"),emptyList(),listOf("다시 시도"),"다시 시작")
        var renamed: Pair<String,String>? = null
        compose.setContent { ComfortforUTheme {
            NotebookScreen(NotebookUiState(savedTickets=listOf(ticket),notebookBusy=false,notebookCategories=listOf(group)), {}, {},
                onRenameCategory={id,name -> renamed=id to name})
        } }
        compose.onNodeWithText(ticket.quote, substring = true).assertDoesNotExist()
        compose.onNodeWithTag("category-g").performClick()
        compose.onNodeWithText(ticket.quote, substring = true).assertExists()
        compose.onNodeWithTag("category-g").performClick()
        compose.onNodeWithText(ticket.quote, substring = true).assertDoesNotExist()
        compose.onNodeWithTag("category-rename-g").performClick()
        compose.onNodeWithTag("category-name-input").performTextReplacement("내 용기")
        compose.onNodeWithText("저장",useUnmergedTree=true).performClick()
        compose.runOnIdle { assertEquals("g" to "내 용기",renamed) }
    }
}
