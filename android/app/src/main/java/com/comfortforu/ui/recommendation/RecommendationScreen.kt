package com.comfortforu.ui.recommendation

import com.comfortforu.ui.notebook.NotebookUiState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.tween
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.GenericShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import com.comfortforu.ui.components.ScreenTopBar
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.model.notebook.receiptPages
import com.comfortforu.ui.theme.*
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val Desk = CreamBackground
private val Ink = WarmInk
private val Muted = WarmMuted
private val Accent = LeafInk
private val PaperShape = GenericShape { size, _ ->
    val teeth = 24
    val step = size.width / teeth
    moveTo(0f, 8f)
    repeat(teeth) { i -> lineTo((i + .5f) * step, 0f); lineTo((i + 1) * step, 8f) }
    lineTo(size.width, size.height - 8f)
    repeat(teeth) { i -> lineTo(size.width - (i + .5f) * step, size.height); lineTo(size.width - (i + 1) * step, size.height - 8f) }
    close()
}

@Composable
fun RecommendationScreen(
    state: RecommendationUiState,
    onInputChange: (String) -> Unit,
    onRecommend: () -> Unit,
    onOpenSettings: () -> Unit,
    onToggleSaved: (WorryTicket) -> Unit,
    onRemoveTicket: (String) -> Unit,
    onClearTickets: () -> Unit,
    onExportTicket: (WorryTicket) -> Unit,
    modifier: Modifier = Modifier,
    onSendToDesert: () -> Unit = {},
    notebook: NotebookUiState = NotebookUiState(),
) {
    var confirmClear by rememberSaveable { mutableStateOf(false) }
    val listState = rememberLazyListState()
    LaunchedEffect(state.tickets.firstOrNull()?.id) {
        if (state.tickets.isNotEmpty()) listState.animateScrollToItem(0)
    }
    Box(modifier.fillMaxSize().background(Desk).imePadding()) {
        Column(Modifier.fillMaxSize()) {
            ScreenTopBar("고민 티켓 발급기")
            LazyColumn(state = listState, modifier = Modifier.weight(1f).fillMaxWidth().testTag("receipt-list"),
                contentPadding = PaddingValues(start = 24.dp, end = 24.dp, top = 8.dp, bottom = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(24.dp)) {
                item {
                    Text("고민을 넣으면 위로가 나옵니다.", style = MaterialTheme.typography.bodyMedium, color = Muted)
                }
                state.error?.let { error -> item {
                    Surface(color = Color(0xFFFEE2E2), shape = RoundedCornerShape(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Text(error, Modifier.padding(16.dp).semantics { liveRegion = LiveRegionMode.Polite }, color = Color(0xFF991B1B))
                    }
                } }
                state.historyError?.let { error -> item {
                    Text("$error\nHistory 탭에서 기록을 다시 불러와 주세요.", color = MaterialTheme.colorScheme.error)
                } }
                if (!state.modelReady) item {
                    Column(Modifier.fillMaxWidth().background(Color.White, RoundedCornerShape(12.dp)).padding(16.dp)) {
                        Text("처음 한 번, 추천 모델을 준비해 주세요.", color = Ink)
                        TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onOpenSettings) { Text("모델 설정 열기 →") }
                    }
                }
                if (state.tickets.isEmpty()) item {
                    Column(Modifier.fillMaxWidth().padding(vertical = 28.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Text("♡", fontSize = 44.sp, color = WarmMuted)
                        Text("오늘 마음에 걸리는 일이 있나요?", color = Muted, textAlign = TextAlign.Center)
                        Spacer(Modifier.height(8.dp))
                        Text("아래 발급기에 고민을 넣어 주세요.\n마음에 드는 영수증은 공책에 모아둘 수 있어요.",
                            style = MaterialTheme.typography.bodyMedium, color = Muted, textAlign = TextAlign.Center)
                    }
                }
                items(state.tickets, key = { it.id }) { ticket ->
                    ReceiptPages(ticket, notebook.savedTickets, !notebook.notebookBusy, onToggleSaved,
                        onExportTicket, onDelete = { onRemoveTicket(ticket.id) })
                }
                if (state.tickets.isNotEmpty()) item {
                    TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { confirmClear = true }) { Text("화면 영수증 전체 정리", color = Muted) }
                }
            }
            PrinterPanel(state, onInputChange, onRecommend)
            OutlinedButton(onClick = onSendToDesert, enabled = !state.loading && state.modelReady &&
                state.input.isNotBlank() && !state.historyLoading && state.historyError == null,
                modifier = Modifier.fillMaxWidth()) { Text("사막으로 보내기") }
        }
    }
    if (confirmClear) AlertDialog(onDismissRequest = { confirmClear = false },
        title = { Text("영수증을 정리할까요?") }, text = { Text("화면의 영수증만 정리합니다. 공책에 스크랩한 내용은 유지됩니다.") },
        confirmButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { onClearTickets(); confirmClear = false }) { Text("정리하기") } },
        dismissButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { confirmClear = false }) { Text("취소") } })
}

@Composable
private fun PrinterPanel(state: RecommendationUiState, onInputChange: (String) -> Unit, onRecommend: () -> Unit) {
    val keyboard = LocalSoftwareKeyboardController.current
    val statusAlpha = if (state.loading) {
        val transition = rememberInfiniteTransition(label = "searchStatus")
        val alpha by transition.animateFloat(initialValue = 1f, targetValue = .3f,
            animationSpec = infiniteRepeatable(tween(650), RepeatMode.Reverse), label = "searchBlink")
        alpha
    } else 1f
    Column(Modifier.fillMaxWidth().heightIn(max = 320.dp).verticalScroll(rememberScrollState()).background(Ink, RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
        .padding(horizontal = 16.dp, vertical = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.fillMaxWidth(.8f).height(10.dp).background(Color(0xFF20251A), CircleShape)
            .border(1.dp, LeafInk, CircleShape))
        Spacer(Modifier.height(8.dp))
        Column(Modifier.fillMaxWidth().background(LeafContainer, RoundedCornerShape(12.dp))
            .border(3.dp, LeafInk, RoundedCornerShape(12.dp)).padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("고민 입력 (INPUT)", style = MaterialTheme.typography.bodySmall, color = Muted)
                Row(Modifier.graphicsLayer { alpha = statusAlpha }
                    .semantics { liveRegion = LiveRegionMode.Polite }, verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(8.dp).background(if (state.loading) SubPoint else MainPoint, CircleShape))
                    Text(if (state.importingModel) "  LOADING" else if (state.loading) "  SEARCHING" else "  READY", style = MaterialTheme.typography.bodySmall, color = Muted)
                }
            }
            OutlinedTextField(value = state.input, onValueChange = onInputChange, enabled = !state.loading,
                placeholder = { Text("당신의 고민을 여기에…", style = MaterialTheme.typography.bodyLarge) }, minLines = 2, maxLines = 3,
                modifier = Modifier.fillMaxWidth(), textStyle = MaterialTheme.typography.bodyLarge,
                colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = CreamBackground,
                    unfocusedContainerColor = CreamBackground, disabledContainerColor = CreamBackground))
            Button(onClick = { keyboard?.hide(); onRecommend() },
                enabled = !state.loading && state.modelReady && state.input.isNotBlank() && !state.historyLoading && state.historyError == null,
                shape = RoundedCornerShape(12.dp), colors = ButtonDefaults.buttonColors(containerColor = MainPoint, contentColor = WarmInk),
                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                Text(if (state.importingModel) "모델 준비 중…" else if (state.loading) "마음을 위한 한마디 찾는 중…" else "▤  발급하기")
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("HEART-PRINTER v3.0", style = MaterialTheme.typography.bodySmall, color = MainPoint)
            Text("▥ ▥ ▥ ▥", fontSize = 12.sp, color = Color(0xFF20251A))
        }
    }
}

@Composable
private fun ReceiptPages(ticket: WorryTicket, savedTickets: List<WorryTicket>, canSave: Boolean,
    onStamp: (WorryTicket) -> Unit, onExport: (WorryTicket) -> Unit, onDelete: () -> Unit) {
    val pages = remember(ticket) { ticket.receiptPages() }
    val pager = rememberPagerState(pageCount = { pages.size })
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Text("BEST ${pager.currentPage + 1} · ${pager.currentPage + 1} / ${pages.size}",
            color = Accent, modifier = Modifier.testTag("receipt-rank-${ticket.id}"))
        if (pages.size > 1) {
            Text("좌우로 넘겨 다른 명언도 만나보세요", style = MaterialTheme.typography.bodySmall, color = Muted)
            Text(pages.indices.joinToString(" ") { if (it == pager.currentPage) "●" else "○" },
                color = Accent, modifier = Modifier.padding(vertical = 8.dp))
        } else {
            Text("선택된 명언이 1개라 추가 추천이 없어요.", style = MaterialTheme.typography.bodySmall, color = Muted,
                modifier = Modifier.padding(vertical = 8.dp))
        }
        HorizontalPager(state = pager, key = { pages[it].id }, verticalAlignment = Alignment.Top,
            pageSpacing = 12.dp, modifier = Modifier.fillMaxWidth().testTag("receipt-pager-${ticket.id}")) { page ->
            val current = pages[page]
            Box(Modifier.fillMaxWidth().padding(vertical = 8.dp), contentAlignment = Alignment.TopCenter) {
                Receipt(current, savedTickets.any { it.id == current.id }, canSave,
                    { onStamp(current) }, { onExport(current) })
            }
        }
        TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onDelete) { Text("이 고민의 영수증 정리", style = MaterialTheme.typography.bodySmall, color = Muted) }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun Receipt(ticket: WorryTicket, saved: Boolean, canSave: Boolean,
    onStamp: () -> Unit, onExport: () -> Unit) {
    var entered by remember(ticket.id) { mutableStateOf(false) }
    LaunchedEffect(ticket.id) { entered = true }
    val reveal by animateFloatAsState(if (entered) 1f else 0f, tween(450), label = "receiptPrint")
    val date = remember(ticket.createdAt) { SimpleDateFormat("yy-MM-dd HH:mm", Locale.KOREA).format(Date(ticket.createdAt)) }
    Column(Modifier.widthIn(max = 360.dp).fillMaxWidth().graphicsLayer {
        alpha = reveal; translationY = (1f - reveal) * 45f
    }.shadow(1.dp, PaperShape).clip(PaperShape).background(Color.White).padding(horizontal = 16.dp, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Worry #${ticket.keyword}", style = MaterialTheme.typography.bodySmall, color = Accent)
            Text(date, style = MaterialTheme.typography.bodySmall, color = Muted)
        }
        if (ticket.worry.isNotBlank()) {
            DashedRule()
            Text(ticket.worry, style = MaterialTheme.typography.bodySmall, color = Muted)
        }
        DashedRule()
        Text(if (ticket.worry.isBlank()) "::: 마음에 담은 명언 :::" else "::: For You · BEST ${ticket.rank} :::",
            Modifier.fillMaxWidth(), style = MaterialTheme.typography.bodySmall, color = Muted, textAlign = TextAlign.Center)
        Text("“${ticket.quote}”", Modifier.fillMaxWidth(), style = MaterialTheme.typography.bodyLarge,
            color = Ink, textAlign = TextAlign.Center)
        val source = listOfNotNull(ticket.author, ticket.source).joinToString(" · ")
        if (source.isNotBlank()) Text("— $source", Modifier.fillMaxWidth(), color = Muted, style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.End)
        if (ticket.comfort.isNotBlank()) Text(ticket.comfort, style = MaterialTheme.typography.bodyLarge, color = Ink)
        if (saved) Text("♡  SAVED · 공책에 담았어요", Modifier.fillMaxWidth().background(HoneyContainer, RoundedCornerShape(12.dp))
            .border(2.dp, SubPoint, RoundedCornerShape(12.dp)).padding(12.dp), color = WarmInk, fontSize = 12.sp, textAlign = TextAlign.Center)
        MoodBarcode(ticket)
        FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = onStamp, enabled = canSave, contentPadding = PaddingValues(horizontal = 10.dp),
                modifier = Modifier.heightIn(min = 48.dp).testTag("receipt-save-${ticket.id}")) {
                Text(if (saved) "스크랩 취소" else "♡ 스크랩", style = MaterialTheme.typography.bodySmall, color = if (saved) LeafInk else Muted)
            }
            TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onExport, modifier = Modifier.testTag("receipt-export-${ticket.id}")) { Text("이미지 저장", style = MaterialTheme.typography.bodySmall) }
        }
    }
}

@Composable
private fun DashedRule() {
    Canvas(Modifier.fillMaxWidth().height(1.dp)) {
        drawLine(LeafContainer, Offset.Zero, Offset(size.width, 0f), 2f,
            pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 6f)))
    }
}

@Composable
private fun MoodBarcode(ticket: WorryTicket) {
    val colors = listOf(MainPoint, SubPoint, LeafContainer, LeafInk, HoneyContainer)
    Column {
        Canvas(Modifier.fillMaxWidth().height(42.dp).padding(horizontal = 16.dp)) {
            val step = size.width / 36
            repeat(36) { index ->
                val value = Math.floorMod(ticket.id.hashCode().toLong() + index * 1234L, 100L).toInt()
                val height = size.height * (.4f + value % 60 / 100f)
                drawRect(colors[value % colors.size], Offset(index * step, size.height - height), Size(step * .65f, height))
            }
        }
        Text("MOOD: ${ticket.keyword}  /  ${ticket.id.take(8)}", Modifier.fillMaxWidth().padding(top = 8.dp),
            style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center, color = Muted)
    }
}
