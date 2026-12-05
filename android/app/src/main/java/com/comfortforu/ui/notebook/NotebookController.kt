package com.comfortforu.ui.notebook

import com.comfortforu.data.notebook.CategoryNamePrompt
import com.comfortforu.data.notebook.NotebookRepository
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.NotebookCategory
import com.comfortforu.domain.retrieval.TasteFeed
import com.comfortforu.domain.retrieval.TasteRecommender
import com.comfortforu.domain.retrieval.resolveWorryContext
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

data class NotebookUiState(
    val savedTickets: List<WorryTicket> = emptyList(),
    val notebookBusy: Boolean = true,
    val quotes: List<DbQuote> = emptyList(),
    val quotesLoading: Boolean = true,
    val quotesError: String? = null,
    val tasteFeed: TasteFeed = TasteFeed(),
    val tasteLoading: Boolean = true,
    val tasteError: String? = null,
    val notebookCategories: List<NotebookCategory> = emptyList(),
    val categoryNaming: Boolean = false,
    val categoryError: String? = null,
    val notebookError: String? = null,
)

internal data class NamingModelState(val busy: Boolean, val ready: Boolean)

internal class NotebookController(
    private val repository: NotebookRepository,
    private val scope: CoroutineScope,
    private val worker: CoroutineDispatcher,
    private val history: StateFlow<List<WorryHistoryEntry>?>,
    private val model: StateFlow<NamingModelState>,
    private val notify: (String) -> Unit,
    private val io: CoroutineDispatcher = Dispatchers.IO,
) {
    private val mutableState = MutableStateFlow(NotebookUiState())
    val state = mutableState.asStateFlow()
    private val engine = MutableStateFlow<TasteRecommender?>(null)
    private var catalogJob: Job? = null
    private var namingJob: Job? = null
    private var opened = false
    private var recentIds = emptyList<String>()

    init {
        readNotebook()
        scope.launch {
            // 저장이 끝난 영수증과 그 영수증이 참조하는 기록만 피드의 입력으로 사용한다.
            val saved = state.filterNot { it.notebookBusy }.map { it.savedTickets }.distinctUntilChanged()
            combine(saved, history.filterNotNull(), engine) { tickets, records, recommender ->
                if (recommender == null) return@combine null
                val byId = records.associateBy { it.id }
                recommender to tickets.map { ticket ->
                    if (ticket.worryContext != null) ticket else ticket.copy(worryContext = ticket.resolveWorryContext(byId))
                }
            }.distinctUntilChanged().collectLatest { input ->
                if (input != null) refreshTaste(input.first, input.second)
            }
        }
        scope.launch {
            model.collect { if (it.busy) cancelNaming() else if (opened) generateNames() }
        }
        loadQuotes()
    }

    private fun readNotebook() {
        mutableState.value = state.value.copy(notebookError = null)
        scope.launch {
            try {
                val saved = withContext(io) { repository.tickets.read() }
                mutableState.value = state.value.copy(savedTickets = saved, notebookBusy = false)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                // 원본을 읽을 수 없을 때 빈 목록을 저장하지 않게 쓰기를 잠그고 읽기 재시도를 제공한다.
                mutableState.value = state.value.copy(notebookError = READ_ERROR, tasteLoading = false, tasteError = READ_ERROR)
            }
        }
    }

    fun loadQuotes() {
        if (state.value.notebookError != null) readNotebook()
        catalogJob?.cancel()
        cancelNaming()
        engine.value = null
        mutableState.value = state.value.copy(quotesLoading = true, quotesError = null,
            tasteLoading = state.value.notebookError == null, tasteError = state.value.notebookError)
        catalogJob = scope.launch {
            try {
                val quotes = withContext(io) { repository.loadQuotes() }
                mutableState.value = state.value.copy(quotes = quotes, quotesLoading = false)
                engine.value = withContext(io) { repository.loadTasteEngine(quotes) }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                val message = if (state.value.quotesLoading) "명언을 불러오지 못했습니다." else "취향 추천 데이터를 불러오지 못했습니다."
                mutableState.value = state.value.copy(quotesLoading = false,
                    quotesError = message.takeIf { state.value.quotesLoading }, tasteLoading = false, tasteError = message)
            }
        }
    }

    fun toggleSaved(ticket: WorryTicket) {
        val current = state.value
        if (current.notebookBusy) return
        val saved = if (current.savedTickets.any { it.id == ticket.id }) current.savedTickets.filterNot { it.id == ticket.id }
        else current.savedTickets + ticket.copy(worryContext = ticket.resolveWorryContext(history.value.orEmpty().associateBy { it.id }))
        mutableState.value = current.copy(notebookBusy = true)
        scope.launch {
            try {
                withContext(io) { repository.tickets.write(saved) }
                mutableState.value = state.value.copy(savedTickets = saved, notebookBusy = false)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                mutableState.value = state.value.copy(notebookBusy = false)
                notify("공책을 저장하지 못했습니다.")
            }
        }
    }

    private suspend fun refreshTaste(recommender: TasteRecommender, tickets: List<WorryTicket>) {
        cancelNaming()
        mutableState.value = state.value.copy(tasteLoading = true, tasteError = null)
        val recent = recentIds
        try {
            val (feed, categories) = withModelWorker {
                recommender.recommend(tickets, recentQuoteIds = recent) to recommender.categories(tickets)
            }
            if (engine.value !== recommender) return
            recentIds = (feed.picks.map { it.quote.id } + recent).distinct().take(recommender.config.recentHistoryLimit)
            mutableState.value = state.value.copy(tasteFeed = feed, tasteLoading = false, notebookCategories = categories, categoryError = null)
            if (opened) generateNames()
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            if (engine.value === recommender) {
                mutableState.value = state.value.copy(tasteLoading = false, tasteError = "취향 추천을 불러오지 못했습니다.")
            }
        }
    }

    fun prepareNames() {
        opened = true
        generateNames()
    }

    fun regenerateNames() = generateNames(force = true)

    private fun generateNames(force: Boolean = false) {
        val current = state.value
        if (current.tasteLoading || current.notebookBusy || model.value.busy || namingJob?.isActive == true ||
            current.notebookCategories.isEmpty()) return
        mutableState.value = current.copy(categoryNaming = true, categoryError = null)
        namingJob = scope.launch {
            try {
                for (category in current.notebookCategories) {
                    val name = withModelWorker { repository.categoryName(category, force) }
                    setName(category.id, name)
                }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                val message = if (model.value.ready) "이름을 만들지 못했어요. 모음은 그대로 볼 수 있어요."
                    else "설정에서 GGUF 모델을 먼저 가져와 주세요. 불러온 모델로 모음 이름을 만들어요."
                mutableState.value = state.value.copy(categoryError = message)
            } finally {
                if (isActive) mutableState.value = state.value.copy(categoryNaming = false)
            }
        }
    }

    fun rename(id: String, raw: String) {
        val name = raw.trim()
        if (!CategoryNamePrompt.valid(name)) return
        val category = state.value.notebookCategories.find { it.id == id } ?: return
        cancelNaming()
        scope.launch {
            try {
                // 자동 생성과 같은 직렬 작업자에 기록해 수동 편집이 마지막에 반영되게 한다.
                withContext(worker) { repository.rename(category, name) }
                setName(id, name)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                notify("모음 이름을 저장하지 못했습니다.")
            }
        }
    }

    private suspend fun <T> withModelWorker(block: () -> T): T = withContext(worker) {
        // 네이티브 라이브러리를 불러올 수 없는 기기에서도 저장한 영수증과 명언 목록은 열 수 있다.
        try { block() } catch (e: LinkageError) {
            throw IllegalStateException("이 기기에서 모델을 불러올 수 없습니다.", e)
        }
    }

    private fun setName(id: String, name: String) {
        mutableState.value = state.value.copy(notebookCategories = state.value.notebookCategories.map {
            if (it.id == id) it.copy(name = name) else it
        })
    }

    private fun cancelNaming() {
        namingJob?.cancel()
        mutableState.value = state.value.copy(categoryNaming = false)
    }

    private companion object {
        const val READ_ERROR = "공책을 읽지 못했습니다. 다시 불러와 주세요."
    }
}
