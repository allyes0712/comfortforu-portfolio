package com.comfortforu.ui.notebook

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.comfortforu.data.notebook.CategoryNamePrompt
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.ui.components.ScreenTopBar
import com.comfortforu.ui.recommendation.Receipt
import com.comfortforu.ui.theme.CreamBackground
import com.comfortforu.ui.theme.HoneyContainer
import com.comfortforu.ui.theme.LeafInk

@Composable
fun NotebookScreen(state: NotebookUiState, onToggle: (WorryTicket) -> Unit,
    onExport: (WorryTicket) -> Unit, modifier: Modifier = Modifier,
    onRenameCategory: (String, String) -> Unit = { _, _ -> }, onRetryNames: () -> Unit = {}, modelBusy: Boolean = false,
    onRetryLoad: () -> Unit = {}) {
    var expanded by rememberSaveable { mutableStateOf(listOf<String>()) }
    var renameId by rememberSaveable { mutableStateOf<String?>(null) }
    var renameText by rememberSaveable { mutableStateOf("") }
    if (renameId != null) AlertDialog(onDismissRequest = { renameId = null },
        title = { Text("모음 이름 바꾸기") },
        text = { OutlinedTextField(value = renameText, onValueChange = { renameText = it.take(CategoryNamePrompt.MAX_LENGTH) },
            label = { Text("이름 (${CategoryNamePrompt.MIN_LENGTH}~${CategoryNamePrompt.MAX_LENGTH}자)") }, singleLine = true, modifier = Modifier.testTag("category-name-input")) },
        confirmButton = { TextButton(enabled = CategoryNamePrompt.valid(renameText.trim()),
            onClick = { onRenameCategory(renameId!!, renameText.trim()); renameId = null }) { Text("저장") } },
        dismissButton = { TextButton(onClick = { renameId = null }) { Text("취소") } })
    Column(modifier.fillMaxSize().background(CreamBackground)) {
        ScreenTopBar("걱정 공책")
        Column(Modifier.fillMaxWidth().background(HoneyContainer).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onRetryNames,
                    enabled = state.notebookCategories.isNotEmpty() && !state.categoryNaming &&
                        !state.tasteLoading && !modelBusy && !state.notebookBusy,
                    modifier = Modifier.testTag("notebook-regenerate-names")) {
                    Text(if (state.categoryNaming) "이름 짓는 중…" else "다시 이름 짓기")
                }
            }
            Text("마음에 담아둔 영수증 ${state.savedTickets.size}개", color = LeafInk, fontSize = 12.sp)
            if (state.categoryNaming) Text("모음 이름을 짓고 있어요…", color = LeafInk, fontSize = 12.sp)
            state.categoryError?.let {
                Text(it, color = LeafInk, fontSize = 12.sp)
            }
        }
        LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(24.dp)) {
            if (state.notebookError != null) item {
                Text(state.notebookError, color = MaterialTheme.colorScheme.error)
                TextButton(onClick = onRetryLoad) { Text("다시 불러오기") }
            } else if (state.savedTickets.isEmpty()) item {
                Text(if (state.notebookBusy) "공책을 불러오고 있어요" else "아직 스크랩한 영수증이 없어요.\n영수증의 스크랩 버튼을 눌러 저장해보세요.",
                    Modifier.padding(vertical = 40.dp), color = LeafInk, textAlign = TextAlign.Center)
            }
            state.notebookCategories.forEach { category ->
                val tickets = state.savedTickets.filter { it.id in category.ticketIds }
                if (tickets.isNotEmpty()) {
                    item(key = "category:${category.id}") {
                        Column(Modifier.fillMaxWidth()) {
                            OutlinedButton(onClick = { expanded = if (category.id in expanded) expanded - category.id else expanded + category.id },
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("category-${category.id}")) {
                                Text("${category.name} · ${category.quoteIds.size}개  ${if (category.id in expanded) "▴" else "▾"}")
                            }
                            TextButton(onClick = { renameId = category.id; renameText = category.name },
                                modifier = Modifier.testTag("category-rename-${category.id}")) { Text("이름 바꾸기") }
                        }
                    }
                    if (category.id in expanded) items(tickets, key = { "${category.id}:${it.id}" }) { ticket ->
                        Receipt(ticket, true, !state.notebookBusy, { onToggle(ticket) }, { onExport(ticket) })
                    }
                }
            }
            val grouped = state.notebookCategories.flatMap { it.ticketIds }.toSet()
            val other = state.savedTickets.filterNot { it.id in grouped }
            if (other.isNotEmpty() && state.notebookCategories.isNotEmpty()) item { Text("그 밖의 영수증", color = LeafInk) }
            items(other, key = { it.id }) { ticket ->
                Receipt(ticket, true, !state.notebookBusy, { onToggle(ticket) }, { onExport(ticket) })
            }
        }
    }
}
