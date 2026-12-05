package com.comfortforu.ui.quotes

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.comfortforu.ui.components.ScreenTopBar
import androidx.compose.ui.unit.dp
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.QuoteFilter
import com.comfortforu.domain.retrieval.TasteFeed
import com.comfortforu.domain.retrieval.matchesQuote
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.ui.labelName

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun QuotesScreen(quotes: List<DbQuote>, loading: Boolean, error: String?, onRetry: () -> Unit, modifier: Modifier = Modifier,
    savedTickets: List<WorryTicket> = emptyList(), canSave: Boolean = false, tasteFeed: TasteFeed = TasteFeed(),
    tasteLoading: Boolean = false, tasteError: String? = null, onSave: (DbQuote) -> Unit = {}) {
    var personalized by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var situations by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var emotions by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var behaviors by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var solutions by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var filterOpen by rememberSaveable { mutableStateOf(false) }
    val filtered = remember(quotes, query, situations, emotions, behaviors, solutions) {
        val filter = QuoteFilter(query, situations.toSet(), emotions.toSet(), behaviors.toSet(), solutions.toSet())
        quotes.filter(filter::matches)
    }
    val count = situations.size + emotions.size + behaviors.size + solutions.size
    fun reset() { situations = emptyList(); emotions = emptyList(); behaviors = emptyList(); solutions = emptyList() }
    Column(modifier.fillMaxSize()) {
        ScreenTopBar("명언")
        Column(Modifier.weight(1f).padding(horizontal = 16.dp)) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = !personalized, onClick = { personalized = false }, label = { Text("전체 명언") }, modifier = Modifier.heightIn(min = 48.dp).testTag("quotes-all"))
                FilterChip(selected = personalized, onClick = { personalized = true }, label = { Text("취향 추천") }, modifier = Modifier.heightIn(min = 48.dp).testTag("quotes-taste"))
            }
            if (personalized) {
                Text(if (tasteFeed.matchedSavedCount > 0) "저장한 명언 ${tasteFeed.matchedSavedCount}개를 바탕으로 골랐어요. 새로운 주제도 함께 만나보세요."
                    else "다양한 명언부터 만나보세요. 마음에 드는 명언을 스크랩하면 취향을 반영해요.", style = MaterialTheme.typography.bodyMedium)
                if (tasteLoading) Text("취향 추천을 준비하고 있어요…", Modifier.padding(vertical = 12.dp))
                if (tasteError != null) {
                    Text(tasteError, color = MaterialTheme.colorScheme.error)
                    TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onRetry, enabled = !tasteLoading) { Text("다시 불러오기") }
                }
                LazyColumn(Modifier.weight(1f).testTag("taste-list"), contentPadding = PaddingValues(vertical = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    if (!tasteLoading && tasteError == null && tasteFeed.picks.isEmpty()) item {
                        Text("새롭게 추천할 명언이 없어요. 공책에서 저장한 명언을 다시 만나보세요.")
                    }
                    items(tasteFeed.picks, key = { it.quote.id }) { pick ->
                        val reason = if (pick.discovery) "새로운 주제도 만나보세요" else pick.sharedSituation?.let { "저장한 명언과 ‘$it’ 주제가 비슷해요" }
                            ?: "저장한 명언과 어울리는 상황이 비슷해요"
                        QuoteCard(pick.quote, savedTickets.any { it.matchesQuote(pick.quote) }, canSave, onSave, reason)
                    }
                }
            } else {
                Text("모든 명언을 라벨별로 살펴보세요.", style = MaterialTheme.typography.bodyMedium)
                OutlinedTextField(query, { query = it }, placeholder = { Text("명언 · 저자 · 상황 검색") },
                    singleLine = true, modifier = Modifier.fillMaxWidth().padding(top = 12.dp).testTag("quote-search"))
                FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { filterOpen = true }) { Text(if (count == 0) "라벨 필터" else "라벨 필터 ($count)") }
                    TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { reset(); query = "" }, enabled = count > 0 || query.isNotEmpty()) { Text("초기화") }
                }
                Text("${filtered.size} / ${quotes.size}개", style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier.testTag("quote-count"))
                if (loading) LinearProgressIndicator(Modifier.fillMaxWidth().padding(vertical = 12.dp))
                if (error != null) {
                    Text(error, color = MaterialTheme.colorScheme.error)
                    TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = onRetry, enabled = !loading) { Text("다시 불러오기") }
                }
                LazyColumn(Modifier.weight(1f).testTag("quote-list"), contentPadding = PaddingValues(vertical = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    if (!loading && error == null && filtered.isEmpty()) item {
                        Text("조건에 맞는 명언이 없어요. 라벨이나 검색어를 바꿔 보세요.")
                    }
                    items(filtered, key = { it.id }) { quote ->
                        QuoteCard(quote, savedTickets.any { it.matchesQuote(quote) }, canSave, onSave)
                    }
                }
            }
        }
    }
    if (filterOpen) AlertDialog(onDismissRequest = { filterOpen = false }, title = { Text("라벨 필터") },
        text = {
            Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("같은 종류의 라벨은 하나라도, 서로 다른 종류는 모두 일치하는 명언을 보여줍니다.", style = MaterialTheme.typography.bodyMedium)
                FilterGroup("상황", quotes.flatMap { it.situations }.distinct().sorted(), situations) { situations = toggle(situations, it) }
                FilterGroup("감정", quotes.flatMap { it.emotions }.distinct().sorted(), emotions) { emotions = toggle(emotions, it) }
                FilterGroup("행동", quotes.mapNotNull { it.behavior }.distinct().sorted(), behaviors) { behaviors = toggle(behaviors, it) }
                FilterGroup("해결 방향", quotes.mapNotNull { it.solution }.distinct().sorted(), solutions) { solutions = toggle(solutions, it) }
            }
        }, confirmButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { filterOpen = false }) { Text("${filtered.size}개 보기") } },
        dismissButton = { TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { reset() }) { Text("필터 초기화") } })
}

@Composable
private fun QuoteCard(quote: DbQuote, saved: Boolean, canSave: Boolean, onSave: (DbQuote) -> Unit, reason: String? = null) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            reason?.let { Text(it, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onPrimaryContainer) }
            Text("“${quote.text}”", style = MaterialTheme.typography.bodyLarge)
            val attribution = listOfNotNull(quote.author, quote.source).joinToString(" · ")
            if (attribution.isNotEmpty()) Text(attribution, style = MaterialTheme.typography.bodyMedium)
            if (quote.situations.isNotEmpty()) Text("상황 · ${quote.situations.sorted().joinToString(" · ")}",
                style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onPrimaryContainer)
            if (quote.emotions.isNotEmpty()) Text("감정 · ${quote.emotions.sorted().joinToString(" · ")}", style = MaterialTheme.typography.labelMedium)
            val labels = listOfNotNull(quote.behavior?.let { "행동: ${labelName(it)}" },
                quote.solution?.let { "해결 방향: ${labelName(it)}" })
            if (labels.isNotEmpty()) Text(labels.joinToString(" / "), style = MaterialTheme.typography.bodyMedium)
            var expanded by rememberSaveable(quote.id) { mutableStateOf(false) }
            TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onPrimaryContainer), onClick = { expanded = !expanded }, contentPadding = PaddingValues(0.dp)) {
                Text(if (expanded) "상황 설명 접기" else "이 명언이 어울리는 상황")
            }
            if (expanded) Text(quote.caseText, style = MaterialTheme.typography.bodyMedium)
            OutlinedButton(onClick = { onSave(quote) }, enabled = canSave && !saved,
                modifier = Modifier.heightIn(min = 48.dp).testTag("quote-save-${quote.id}")) { Text(if (saved) "공책에 저장됨" else "♡ 스크랩") }
        }
    }
}

private fun toggle(values: List<String>, value: String) = if (value in values) values - value else values + value

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun FilterGroup(title: String, options: List<String>, selected: List<String>, onToggle: (String) -> Unit) {
    Text(title, style = MaterialTheme.typography.titleSmall)
    if (options.isEmpty()) Text("현재 명언 데이터에는 $title 라벨이 없습니다.", style = MaterialTheme.typography.bodyMedium)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { label -> FilterChip(modifier = Modifier.heightIn(min = 48.dp), selected = label in selected, onClick = { onToggle(label) }, label = { Text(labelName(label)) }) }
    }
}
