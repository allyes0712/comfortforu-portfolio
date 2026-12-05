package com.comfortforu.ui.history

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.comfortforu.ui.components.ScreenTopBar
import androidx.compose.ui.unit.dp
import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.ui.labelName
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun HistoryScreen(entries: List<WorryHistoryEntry>, loading: Boolean, error: String?, processing: Boolean,
    onDelete: (String) -> Unit, onRetry: () -> Unit, modifier: Modifier = Modifier,
    onOpenReply: ((String) -> Unit)? = null, onRetryLetter: ((String) -> Unit)? = null) {
    var query by rememberSaveable { mutableStateOf("") }
    var deleteId by rememberSaveable { mutableStateOf<String?>(null) }
    val filtered = remember(entries, query) {
        entries.filter { entry ->
            query.isBlank() || (listOfNotNull(entry.input, entry.summary, entry.solution?.let(::labelName)) +
                entry.emotions + entry.situations).any { it.contains(query.trim(), ignoreCase = true) }
        }.sortedByDescending { it.createdAt }
    }
    Column(modifier.fillMaxSize()) {
        ScreenTopBar("기록")
        Column(Modifier.weight(1f).padding(horizontal = 16.dp)) {
            Text("고민 원문과 추출한 라벨을 모아두었어요.", style = MaterialTheme.typography.bodyMedium)
            OutlinedTextField(query, { query = it }, placeholder = { Text("고민 · 요약 · 라벨 검색") }, singleLine = true,
                modifier = Modifier.fillMaxWidth().padding(vertical = 12.dp).testTag("history-search"))
            Text("${filtered.size}개의 기록", style = MaterialTheme.typography.labelMedium)
            if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
            error?.let {
                Text(it, color = MaterialTheme.colorScheme.error)
                TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onRetry, enabled = !loading && !processing) { Text("다시 불러오기") }
            }
            LazyColumn(Modifier.weight(1f).testTag("history-list"), contentPadding = PaddingValues(vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                if (!loading && error == null && filtered.isEmpty()) item {
                    Text(if (query.isBlank()) "아직 걱정 기록이 없어요. 물가에서 편지를 보내면 여기에 남아요."
                        else "검색어에 맞는 기록이 없습니다.")
                }
                items(filtered, key = { it.id }) { entry ->
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(SimpleDateFormat("yyyy.MM.dd HH:mm", Locale.KOREA).format(Date(entry.createdAt)),
                                style = MaterialTheme.typography.labelMedium)
                            Text(statusName(entry.status), color = MaterialTheme.colorScheme.onPrimaryContainer, style = MaterialTheme.typography.labelMedium)
                            Text(entry.input, style = MaterialTheme.typography.bodyLarge)
                            entry.summary?.let { Text("요약 · $it", style = MaterialTheme.typography.bodyMedium) }
                            if (entry.summary != null) {
                                Text("감정 · ${entry.emotions.sorted().joinToString(" · ").ifEmpty { "추출 결과 없음" }}", style = MaterialTheme.typography.bodyMedium)
                                Text("상황 · ${entry.situations.sorted().joinToString(" · ").ifEmpty { "추출 결과 없음" }}", style = MaterialTheme.typography.bodyMedium)
                                Text("해결 방향 · ${entry.solution?.let(::labelName) ?: "추출 결과 없음"}", style = MaterialTheme.typography.bodyMedium)
                                entry.solution?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                                if (entry.behaviors.isNotEmpty()) Text("행동 · ${entry.behaviors.map(::labelName).joinToString(" · ")}", style = MaterialTheme.typography.bodyMedium)
                            } else Text("아직 추출된 라벨이 없습니다.", style = MaterialTheme.typography.bodyMedium)
                            entry.error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
                            if (onOpenReply != null && entry.status == HistoryStatus.COMPLETED) {
                                TextButton(onClick = { onOpenReply(entry.id) }) {
                                    Text("물가에서 답장 열기")
                                }
                            }
                            if (entry.bottleSent && entry.status in setOf(HistoryStatus.FAILED, HistoryStatus.INTERRUPTED) && onRetryLetter != null) {
                                TextButton(onClick = { onRetryLetter(entry.id) }) { Text("답장 다시 요청하기") }
                            }
                            var showResult by rememberSaveable(entry.id) { mutableStateOf(false) }
                            if (entry.quote != null) {
                                TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { showResult = !showResult }) { Text(if (showResult) "추천 결과 접기" else "추천 결과 보기") }
                                if (showResult) {
                                    if (entry.rankedQuotes.isEmpty()) {
                                        Text("“${entry.quote}”", style = MaterialTheme.typography.titleSmall)
                                        entry.author?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
                                        entry.comfort?.let { Text(it) }
                                    } else entry.rankedQuotes.forEach { ranked ->
                                        Text("BEST ${ranked.rank}", color = MaterialTheme.colorScheme.onPrimaryContainer)
                                        Text("“${ranked.quote}”", style = MaterialTheme.typography.titleSmall)
                                        val attribution = listOfNotNull(ranked.author, ranked.source).joinToString(" · ")
                                        if (attribution.isNotBlank()) Text(attribution, style = MaterialTheme.typography.bodyMedium)
                                        if (ranked.rank == 1) entry.comfort?.let { Text(it) }
                                    }
                                }
                            }
                            TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { deleteId = entry.id }, enabled = !loading && !processing) { Text("기록 삭제") }
                        }
                    }
                }
            }
        }
    }
    if (deleteId != null) AlertDialog(onDismissRequest = { deleteId = null }, title = { Text("기록을 삭제할까요?") },
        text = { Text("선택한 고민과 추출 라벨을 삭제합니다. 공책에 스크랩한 영수증은 유지됩니다.") },
        confirmButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { deleteId?.let(onDelete); deleteId = null }, enabled = !processing && !loading) { Text("삭제") } },
        dismissButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { deleteId = null }) { Text("취소") } })
}

private fun statusName(status: HistoryStatus): String = when (status) {
    HistoryStatus.QUEUED -> "답장 대기"
    HistoryStatus.PROCESSING -> "분석 중"
    HistoryStatus.ANALYZED -> "라벨 추출 완료 · 명언 추천 중"
    HistoryStatus.COMPLETED -> "추천 완료"
    HistoryStatus.FAILED -> "추천 실패 · 저장된 분석 결과 유지"
    HistoryStatus.INTERRUPTED -> "처리 중단 · 저장된 분석 결과 유지"
}
