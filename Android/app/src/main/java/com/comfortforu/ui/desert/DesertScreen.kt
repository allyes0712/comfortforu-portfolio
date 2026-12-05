package com.comfortforu.ui.desert

import android.annotation.SuppressLint
import android.webkit.*
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.comfortforu.domain.model.history.*
import com.comfortforu.ui.recommendation.RecommendationUiState
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.sqrt

private const val HOST = "desert.invalid"
private val files = mapOf("index.html" to "text/html", "app.js" to "text/javascript",
    "style.css" to "text/css", "cliff.json" to "application/json")

// Emotion selects a hillside. Inside it, summary similarity ranks neighbors; situation breaks ties.
private val hills = listOf(setOf("슬픔","외로움","허무"), setOf("자책","죄책감","후회","수치심"),
    setOf("불안","압박감","혼란"), setOf("무기력","권태","좌절"), setOf("분노","억울함","열등감/비교"))
private fun hill(entry: WorryHistoryEntry): Int {
    val matches = hills.map { it.intersect(entry.emotions).size }
    return if (matches.max() == 0) hills.size / 2 else matches.indexOf(matches.max())
}
private fun affinity(a: WorryHistoryEntry, b: WorryHistoryEntry): Double {
    val x = a.summaryVector
    val y = b.summaryVector
    val norm = sqrt(x.sumOf { it.toDouble()*it } * y.sumOf { it.toDouble()*it })
    val meaning = if (x.size == y.size && norm > 0) x.indices.sumOf { x[it].toDouble()*y[it] } / norm else 0.0
    val situations = a.situations union b.situations
    return meaning + .08 * (a.situations intersect b.situations).size / situations.size.coerceAtLeast(1)
}
private fun sceneState(history: List<WorryHistoryEntry>, active: WorryHistoryEntry?): String {
    val roots = history.filter { it.desertSlot != null }
    val neighbor = active?.let { a -> roots.filter { it.id != a.id && hill(it) == hill(a) }.maxByOrNull { affinity(a,it) } }
    // Only coordinates, record IDs and status cross into WebGL. Compose owns the letter and quote.
    return JSONObject().apply {
        put("plants", JSONArray(roots.map { JSONObject().put("id",it.id).put("slot",it.desertSlot) }))
        put("id",active?.id ?: "")
        put("ready", active?.desertSlot == null && active?.status in setOf(HistoryStatus.ANALYZED,HistoryStatus.COMPLETED))
        put("angle",active?.let { (hill(it) - (hills.size-1)/2.0) * (140.0/(hills.size-1)) } ?: 0)
        put("neighbor",neighbor?.desertSlot ?: -1)
    }.toString()
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun DesertScreen(state: RecommendationUiState, id: String?, plant: (String,Int)->Unit, onInputChange: (String)->Unit,
                 send: ()->Boolean, openSettings: ()->Unit) {
    var composing by rememberSaveable { mutableStateOf(false) }
    val active = state.history.find { it.id == id }
    var selected by rememberSaveable { mutableStateOf<String?>(null) }
    val message = remember(state.history,id) { sceneState(state.history,active) }
    val onEvent by rememberUpdatedState<(String,String?,Int?) -> Unit> { event, key, slot ->
        when (event) {
            "plant" -> if (active != null && active.id == key && active.desertSlot == null && slot != null && slot >= 0 &&
                active.status in setOf(HistoryStatus.ANALYZED,HistoryStatus.COMPLETED)) plant(active.id,slot)
            "open" -> if (state.history.any { it.id == key && it.desertSlot != null }) selected = key
        }
    }
    var web by remember { mutableStateOf<WebView?>(null) }
    var ready by remember { mutableStateOf(false) }
    DisposableEffect(Unit) { onDispose { web?.destroy() } }
    LaunchedEffect(ready,message) { if (ready) web?.evaluateJavascript("window.desertSync($message)",null) }
    Box(Modifier.fillMaxSize()) {
        AndroidView(modifier=Modifier.fillMaxSize(),factory={ context ->
            WebView(context).apply {
                settings.javaScriptEnabled=true
                settings.allowFileAccess=false
                settings.allowContentAccess=false
                webViewClient=object : WebViewClient() {
                    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
                        val uri=request.url
                        val name=uri.path.orEmpty().removePrefix("/")
                        val type=files[name]
                        return if (uri.scheme=="https" && uri.host==HOST && type!=null)
                            WebResourceResponse(type,"UTF-8",context.assets.open("desert/$name"))
                        else WebResourceResponse("text/plain","UTF-8",403,"Forbidden",emptyMap(),null)
                    }
                    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                        val uri=request.url
                        if(request.isForMainFrame && uri.scheme=="sprout" && view.url=="https://$HOST/index.html") {
                            if(uri.host=="ready") ready=true
                            else onEvent(uri.host.orEmpty(),uri.getQueryParameter("id"),uri.getQueryParameter("slot")?.toIntOrNull())
                        }
                        return true
                    }
                }
                web=this
                loadUrl("https://$HOST/index.html")
            }
        })
        // Keep the terrain visible while writing; reuse the same draft and analysis pipeline.
        val waitingToThrow = active != null && active.desertSlot == null &&
            active.status in setOf(HistoryStatus.PROCESSING, HistoryStatus.ANALYZED, HistoryStatus.COMPLETED)
        if (!waitingToThrow && !state.loading) {
            FilledTonalButton(onClick = { composing = true },
                modifier = Modifier.align(Alignment.TopEnd).padding(12.dp)) { Text("편지 쓰기") }
        }
        val note = when {
            state.historyError != null -> state.historyError
            id != null && ((active == null && state.loading) || active?.status==HistoryStatus.PROCESSING) -> "편지의 마음을 읽고 있어요."
            active?.status in setOf(HistoryStatus.FAILED,HistoryStatus.INTERRUPTED) -> active?.error ?: "분석이 중단됐어요. 기록을 확인해 주세요."
            else -> null
        }
        note?.let { Surface(modifier=Modifier.align(Alignment.TopCenter).padding(top=52.dp)) { Text(it,Modifier.padding(8.dp)) } }
    }
    if (composing) AlertDialog(
        onDismissRequest = { composing = false },
        title = { Text("편지 쓰기") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(value = state.input, onValueChange = onInputChange,
                    label = { Text("전하고 싶은 말") }, minLines = 3, maxLines = 6,
                    modifier = Modifier.fillMaxWidth())
                if (!state.modelReady) {
                    Text("편지를 보내려면 설정에서 추천 모델을 먼저 가져와 주세요.")
                    TextButton(onClick = { composing = false; openSettings() }) { Text("모델 설정 열기") }
                }
            }
        },
        confirmButton = {
            TextButton(enabled = state.input.isNotBlank() && state.modelReady && !state.loading &&
                !state.historyLoading && state.historyError == null,
                onClick = { if (send()) composing = false }) { Text("사막으로 보내기") }
        },
        dismissButton = { TextButton(onClick = { composing = false }) { Text("접어두기") } }
    )
    val entry=state.history.find { it.id==selected }
    if(entry!=null) AlertDialog(onDismissRequest={selected=null},title={Text("새싹이 간직한 한마디")},
        text={Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Text(entry.quote ?: entry.error ?: if(entry.status==HistoryStatus.INTERRUPTED) "추천이 중단되었어요." else "이 편지에 어울리는 명언을 찾고 있어요.")
            entry.author?.let { Text(it) }
            entry.comfort?.let { Text(it) }
        }},confirmButton={TextButton(onClick={selected=null}) { Text("닫기") }})
}
