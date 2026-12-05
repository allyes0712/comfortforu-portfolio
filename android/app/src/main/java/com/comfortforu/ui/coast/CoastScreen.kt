package com.comfortforu.ui.coast

import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import kotlinx.coroutines.launch
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.ui.recommendation.RecommendationUiState

@Composable
fun CoastScreen(state: RecommendationUiState, letterId: String?, onInputChange: (String) -> Unit,
    send: suspend () -> String?, read: (String) -> Unit, clearSelection: () -> Unit, openSettings: () -> Unit,
    onPickPhoto: () -> Unit = {},
    onRemovePhoto: () -> Unit = {},
    onInterpretPhoto: () -> Unit = {},
    onEditProfile: (String) -> Unit = {},
    webMailbox: @Composable () -> Unit = {}) {
    var composing by rememberSaveable { mutableStateOf(false) }
    var sealed by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(state.input) { if (state.input.isBlank()) sealed = false }
    var departures by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    var expected by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    val scope = rememberCoroutineScope()
    var accepting by remember { mutableStateOf(false) }
    // Each completed unread record contributes exactly one bottle. Selecting a historical
    // letter can display it again without making it unread or moving its neighbors.
    val active = state.history.find { it.id == letterId }
    val id = letterId

    var openingId by rememberSaveable { mutableStateOf<String?>(null) }
    var noteId by rememberSaveable { mutableStateOf<String?>(null) }
    val unread = state.history.filter { it.bottleSent && !it.replyRead && it.status == HistoryStatus.COMPLETED }
    // Rereading from history opens the saved note without returning a consumed bottle to the water.
    LaunchedEffect(id, active?.replyRead) {
        if (active?.replyRead == true) {
            noteId = active.id
            clearSelection()
        }
    }
    val bottles = if (active?.status == HistoryStatus.COMPLETED && !active.replyRead && unread.none { it.id == active.id } && noteId != active.id)
        unread + active else unread
    // 복원 중에는 기록을 기다리고, 열던 병이 실제로 사라졌으면 다음 병을 선택할 수 있게 한다.
    val openingAvailable = bottles.any { it.id == openingId }
    LaunchedEffect(openingId, openingAvailable, state.historyLoading) {
        if (!state.historyLoading && !openingAvailable) openingId = null
    }
    val failed = active?.status in setOf(HistoryStatus.FAILED, HistoryStatus.INTERRUPTED) ||
        (id != null && active == null && !state.loading && !state.historyLoading)
    val pending = state.history.filter { (it.bottleSent || it.id == id) &&
        it.status in setOf(HistoryStatus.QUEUED, HistoryStatus.PROCESSING, HistoryStatus.ANALYZED) }
    // Track pending IDs independently so earlier replies can arrive while composing the next letter.
    LaunchedEffect(pending.map { it.id }, state.historyLoading) {
        if (!state.historyLoading) expected = ArrayList((expected + pending.map { it.id }).distinct().filter { key ->
            state.history.any { it.id == key && it.status !in setOf(HistoryStatus.FAILED, HistoryStatus.INTERRUPTED) }
        })
    }
    var settled by rememberSaveable(id) { mutableStateOf(false) }
    val arrivals = bottles.map { it.id }.filter { it !in departures && (it in expected || it == id && !settled) }
    fun launch() {
        if (!sealed || accepting) return
        accepting = true
        scope.launch {
            try {
                send()?.let {
                    departures = ArrayList(departures + it)
                    expected = ArrayList((expected + it).distinct())
                    sealed = false
                }
            } finally { accepting = false }
        }
    }
    Box(Modifier.fillMaxSize()) {
        CoveObjects(bottles.map { it.id }, sealed, departures, arrivals, openingId,
            open = { openingId = it }, launch = ::launch, sent = { departures = ArrayList(departures - it) },
            arrived = { expected = ArrayList(expected - it); if (it == id) settled = true },
            opened = { opened ->
                // Mark only this note read once its own bottle finishes opening.
                noteId = opened
                openingId = null
                read(opened)
                if (opened == id) clearSelection()
            })
        if (!sealed && !accepting && openingId == null) {
            Box(Modifier.align(Alignment.TopStart).padding(12.dp)) { webMailbox() }
            FilledTonalButton(onClick = { composing = true }, modifier = Modifier.align(Alignment.TopEnd).padding(12.dp)) {
                Text("편지 쓰기")
            }
        }
        Column(Modifier.align(Alignment.BottomCenter).padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            when {
                failed -> {
                    Surface(shape = MaterialTheme.shapes.medium) { Text(active?.error ?: state.error ?: "편지를 불러오지 못했어요.", Modifier.padding(12.dp)) }
                    TextButton(onClick = clearSelection) { Text("물가로 돌아가기") }
                }
                sealed -> {
                    Surface(shape = MaterialTheme.shapes.medium) {
                        Text("물 위를 가볍게 위로 쓸어 보내세요.", Modifier.padding(horizontal = 12.dp, vertical = 6.dp))
                    }
                    TextButton(enabled = !accepting, onClick = { sealed = false; composing = true }) { Text("편지 다시 쓰기") }
                }
                bottles.size == 1 && bottles.single().id !in arrivals && bottles.single().id !in departures && openingId == null -> FilledTonalButton(onClick = { openingId = bottles.single().id }) { Text("답장 병 열기") }
                state.historyError != null -> Surface { Text(state.historyError, Modifier.padding(12.dp)) }
            }
            if (pending.isNotEmpty() && !sealed) {
                Surface(shape = MaterialTheme.shapes.medium) { Text("답장 기다리는 중 · ${pending.size}통", Modifier.padding(12.dp)) }
            }
        }
    }
    if (composing) AlertDialog(onDismissRequest = { composing = false }, title = { Text("편지 쓰기") },
        text = { Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedTextField(state.input, onInputChange, label = { Text("전하고 싶은 말") },
                minLines = 3, maxLines = 6, modifier = Modifier.fillMaxWidth())
            if (state.projectorName != null || state.photo != null) {
                TextButton(onClick = onPickPhoto, enabled = !state.photoBusy && !state.importingModel) {
                    Text(if (state.photo == null) "사진 첨부" else "사진 변경")
                }
                state.photo?.let { bytes ->
                    PhotoPreview(bytes)
                    TextButton(onClick = onRemovePhoto, enabled = !state.photoBusy) { Text("사진 빼기") }
                    if (state.projectorName != null) {
                        OutlinedButton(onClick = onInterpretPhoto, enabled = state.input.isNotBlank() && !state.loading && !state.photoBusy) {
                            Text("편지와 사진 함께 해석")
                        }
                    }
                }
                if (state.photoBusy) LinearProgressIndicator()
                state.photoProfile?.let { profile ->
                    OutlinedTextField(profile, onEditProfile, label = { Text("함께 저장할 프로필 초안") })
                }
            }
            state.photoError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (state.modelReady && state.projectorName == null) {
                TextButton(onClick = { composing = false; openSettings() }) { Text("사진 첨부용 mmproj 설정") }
            }
            if (!state.modelReady) {
                Text("편지를 보내려면 설정에서 추천 모델을 먼저 가져와 주세요.")
                TextButton(onClick = { composing = false; openSettings() }) { Text("모델 설정 열기") }
            }
        } },
        confirmButton = { TextButton(enabled = !state.photoBusy && (state.photo == null || !state.photoProfile.isNullOrBlank()) && state.input.isNotBlank() && state.modelReady && !state.importingModel &&
            !state.historyLoading && state.historyError == null, onClick = { sealed = true; composing = false }) { Text("병에 넣기") } },
        dismissButton = { TextButton(onClick = { composing = false }) { Text("접어두기") } })
    state.history.find { it.id == noteId }?.let { entry -> ReplyNote(entry) { noteId = null } }
}

@Composable
private fun ReplyNote(entry: WorryHistoryEntry, close: () -> Unit) {
    AlertDialog(onDismissRequest = close, title = { Text("물가에서 온 답장") },
        text = { Column(modifier = Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            entry.photoProfile?.let {
                val context = androidx.compose.ui.platform.LocalContext.current
                val photo by produceState<ByteArray?>(null, entry.id) {
                    value = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                        runCatching { com.comfortforu.data.history.LetterPhoto.file(context, entry.id).readBytes() }.getOrNull()
                    }
                }
                photo?.let { bytes -> PhotoPreview(bytes) }
                Text(it)
            }
            entry.comfort?.takeIf { it.isNotBlank() }?.let { Text(it) }
            entry.quote?.let { Text("“$it”") }
            entry.author?.takeIf { it.isNotBlank() }?.let { Text(it, style = MaterialTheme.typography.labelLarge) }
        } }, confirmButton = { TextButton(onClick = close) { Text("물가로 돌아가기") } })
}

@Composable
private fun PhotoPreview(bytes: ByteArray) {
    val bitmap = remember(bytes) {
        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
    }
    bitmap?.let { androidx.compose.foundation.Image(it, "편지에 첨부한 사진", Modifier.fillMaxWidth().height(120.dp)) }
}
