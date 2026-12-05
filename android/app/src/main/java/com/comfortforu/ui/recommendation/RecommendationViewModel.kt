package com.comfortforu.ui.recommendation

import com.comfortforu.domain.usecase.RecommendationAnalysis
import android.app.Application
import com.comfortforu.data.history.LetterPhoto
import android.net.Uri
import android.util.Log
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.comfortforu.app.AppContainer
import com.comfortforu.data.llama.ModelFileManager
import com.comfortforu.data.settings.AppFonts
import com.comfortforu.data.settings.FontPreferences
import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.ui.notebook.NamingModelState
import com.comfortforu.ui.notebook.NotebookController
import java.util.UUID
import java.util.concurrent.Executors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.filterNot
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class RecommendationUiState(
    val input: String = "",
    val loading: Boolean = false,
    val error: String? = null,
    val modelReady: Boolean = false,
    val projectorName: String? = null,
    val photo: ByteArray? = null,
    val photoBusy: Boolean = false,
    val letterAnalysis: RecommendationAnalysis? = null,
    val photoProfile: String? = null,
    val photoError: String? = null,
    val importingModel: Boolean = false,
    val modelName: String? = null,
    val tickets: List<WorryTicket> = emptyList(),
    val notice: String? = null,
    val history: List<WorryHistoryEntry> = emptyList(),
    val historyLoading: Boolean = true,
    val historyError: String? = null,
    val selectedFont: String = AppFonts.DEFAULT,
    val availableFonts: List<String> = emptyList(),
    val fontSaving: Boolean = false,
)

class RecommendationViewModel(application: Application) : AndroidViewModel(application) {
    private val container = AppContainer(application)
    private val worker = Executors.newSingleThreadExecutor()
    private val dispatcher = worker.asCoroutineDispatcher()
    private val initialModel = ModelFileManager.recommendationModel(application)
    private val fontPreferences = FontPreferences(application)
    private val mutableState = MutableStateFlow(RecommendationUiState(
        projectorName = ModelFileManager.projector(application)?.displayName,
        modelReady = initialModel != null, modelName = initialModel?.displayName,
        selectedFont = fontPreferences.read(), availableFonts = AppFonts.available(application)))
    val state = mutableState.asStateFlow()
    private val historyStore = container.historyStore
    private val queueWake = Channel<Unit>(Channel.CONFLATED)
    private var historyRead: Job? = null
    private var savingLetter = false
    internal val notebook = NotebookController(
        container.notebook, viewModelScope, dispatcher,
        history = state.filterNot { it.historyLoading }.map { it.history }
            .stateIn(viewModelScope, SharingStarted.Eagerly, null),
        model = state.map { NamingModelState(it.loading, it.modelReady) }
            .stateIn(viewModelScope, SharingStarted.Eagerly, NamingModelState(false, initialModel != null)),
        notify = { mutableState.value = mutableState.value.copy(notice = it) },
    )

    fun selectFont(name: String) {
        if (mutableState.value.fontSaving || name == mutableState.value.selectedFont) return
        mutableState.value = mutableState.value.copy(fontSaving = true)
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { fontPreferences.save(name) }
                mutableState.value = mutableState.value.copy(selectedFont = name, fontSaving = false)
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(fontSaving = false, notice = "글꼴을 적용하지 못했습니다. 기존 글꼴을 유지합니다.")
            }
        }
    }

    init {
        viewModelScope.launch { historyStore.snapshots.collect { mutableState.value = mutableState.value.copy(history = it) } }
        // One consumer owns inference; later swipes only persist work and signal this consumer.
        viewModelScope.launch {
            for (signal in queueWake) {
                val current = mutableState.value
                if (!current.modelReady || current.importingModel || current.historyLoading || current.historyError != null) continue
                try {
                    mutableState.value = mutableState.value.copy(loading = true)
                    while (true) {
                        val entry = withContext(Dispatchers.IO) { historyStore.claimNextBottle() } ?: break
                        generateReply(entry)
                    }
                } catch (failure: CancellationException) {
                    throw failure
                } catch (failure: Exception) {
                    mutableState.value = mutableState.value.copy(historyError = "답장 대기열을 저장하지 못했습니다. 기록에서 다시 불러와 주세요.")
                } finally {
                    mutableState.value = mutableState.value.copy(loading = false)
                }
            }
        }
        loadHistory(recover = true)
    }

    fun loadHistory(recover: Boolean = false) {
        if (mutableState.value.loading || historyRead?.isActive == true) return
        val repairQueue = recover || mutableState.value.historyError != null
        mutableState.value = mutableState.value.copy(historyLoading = true, historyError = null)
        historyRead = viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    if (repairQueue) historyStore.recoverInterrupted() else historyStore.read()
                }
                mutableState.value = mutableState.value.copy(historyLoading = false)
                queueWake.trySend(Unit)
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(historyLoading = false,
                    historyError = "걱정 기록을 읽지 못했습니다. 기존 파일은 유지됩니다.")
            }
        }
    }

    fun deleteHistory(id: String) {
        if (mutableState.value.loading || mutableState.value.historyLoading) return
        mutableState.value = mutableState.value.copy(historyLoading = true)
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { val hasPhoto = mutableState.value.history.any { it.id == id && it.photoProfile != null }
                    historyStore.delete(id)
                    if (hasPhoto) LetterPhoto.file(getApplication(), id).delete()
                }
                mutableState.value = mutableState.value.copy(historyLoading = false)
                queueWake.trySend(Unit)
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(historyLoading = false, historyError = "기록을 삭제하지 못했습니다.")
            }
        }
    }

    fun exportTicket(ticket: WorryTicket, uri: Uri) {
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { TicketImageExporter.save(getApplication(), ticket, uri) }
                mutableState.value = mutableState.value.copy(notice = "영수증 이미지를 저장했어요.")
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(notice = "이미지를 저장하지 못했습니다. 저장 위치를 확인해 주세요.")
            }
        }
    }

    fun dismissNotice() { mutableState.value = mutableState.value.copy(notice = null) }

    fun updateInput(input: String) {
        if (mutableState.value.input == input) return
        mutableState.value = mutableState.value.copy(input = input, letterAnalysis = null, error = null, photoProfile = null, photoError = null)
    }

    fun selectPhoto(uri: Uri?) {
        if (mutableState.value.photoBusy) return
        mutableState.value = mutableState.value.copy(photo = null, photoProfile = null, photoError = null, photoBusy = uri != null)
        if (uri == null) return
        viewModelScope.launch {
            try {
                val bytes = withContext(Dispatchers.IO) { LetterPhoto.decode(getApplication(), uri) }
                mutableState.value = mutableState.value.copy(photo = bytes)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                mutableState.value = mutableState.value.copy(photoError = "사진을 읽지 못했어요. 다른 사진을 선택해 주세요.")
            } finally { mutableState.value = mutableState.value.copy(photoBusy = false) }
        }
    }

    fun interpretPhoto() {
        val draft = mutableState.value
        val image = draft.photo ?: return
        if (draft.input.isBlank() || draft.photoBusy || draft.loading || draft.projectorName == null) return
        mutableState.value = draft.copy(photoBusy = true, photoError = null)
        viewModelScope.launch {
            try {
                // 사진만 바꾸거나 이미지 해석을 재시도할 때는 본문 분석을 재사용한다.
                val analysis = draft.letterAnalysis ?: withContext(dispatcher) { container.analyzeLetter(draft.input) }
                if (mutableState.value.input != draft.input) return@launch
                mutableState.value = mutableState.value.copy(letterAnalysis = analysis)
                val profile = withContext(dispatcher) { container.interpretPhoto(draft.input, image, analysis) }
                if (mutableState.value.input == draft.input && mutableState.value.photo === image)
                    mutableState.value = mutableState.value.copy(photoProfile = profile)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                mutableState.value = mutableState.value.copy(photoError = e.message ?: "사진을 해석하지 못했어요.")
            } finally { mutableState.value = mutableState.value.copy(photoBusy = false) }
        }
    }

    fun editPhotoProfile(value: String) {
        mutableState.value = mutableState.value.copy(photoProfile = value)
    }

    fun importModel(uri: Uri, projector: Boolean = false) {
        if (mutableState.value.loading || mutableState.value.photoBusy) return
        mutableState.value = mutableState.value.copy(loading = true, importingModel = true, error = null)
        viewModelScope.launch {
            try {
                val name = withContext(dispatcher) { if (projector) container.importProjector(uri) else container.importRecommendationModel(uri) }
                mutableState.value = mutableState.value.copy(loading = false, importingModel = false,
                    modelReady = true, modelName = if (projector) mutableState.value.modelName else name,
                    projectorName = if (projector) name else null, letterAnalysis = if (projector) mutableState.value.letterAnalysis else null, photoProfile = null)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                mutableState.value = mutableState.value.copy(loading = false, importingModel = false,
                    error = failure.message ?: "모델을 가져오지 못했습니다. 저장 공간과 파일을 확인해 주세요.")
            } catch (failure: LinkageError) {
                mutableState.value = mutableState.value.copy(loading = false, importingModel = false,
                    error = "이 기기에서 모델을 로드할 수 없습니다. 앱 설치 상태를 확인해 주세요.")
            } finally {
                // 교체에 실패해도 기존 모델로 처리 가능한 대기 편지가 있을 수 있다.
                if (mutableState.value.modelReady) queueWake.trySend(Unit)
            }
        }
    }

    fun markReplyRead(id: String) {
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { historyStore.update(id) { it.copy(replyRead = true) } }
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(notice = failure.message ?: "답장의 읽음 상태를 저장하지 못했습니다.")
            }
        }
    }

    fun retryLetter(id: String) {
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { historyStore.retryBottle(id) }
                queueWake.trySend(Unit)
            } catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                mutableState.value = mutableState.value.copy(notice = "편지를 다시 대기열에 넣지 못했어요.")
            }
        }
    }

    // A successful durable enqueue acknowledges the swipe and wakes inference immediately.
    suspend fun startLetter(): String? = viewModelScope.async {
        val current = mutableState.value
        if (current.photoBusy || (current.photo != null && current.photoProfile.isNullOrBlank())) return@async null
        if (savingLetter || current.importingModel || !current.modelReady || current.input.isBlank() ||
            current.historyLoading || current.historyError != null) return@async null
        savingLetter = true
        try {
            val analysis = current.letterAnalysis.takeIf { current.photo != null }
            val entry = WorryHistoryEntry(UUID.randomUUID().toString(), current.input.trim(), System.currentTimeMillis(),
                summary = analysis?.summary, summaryVector = analysis?.summaryVector.orEmpty(),
                situations = analysis?.labels?.situations.orEmpty(), emotions = analysis?.labels?.emotions.orEmpty(),
                behaviors = analysis?.labels?.behaviors.orEmpty(), solution = analysis?.labels?.solution,
                status = HistoryStatus.QUEUED, bottleSent = true, photoProfile = current.photoProfile)
            withContext(Dispatchers.IO) {
                val attachment = current.photo?.let { LetterPhoto.file(getApplication(), entry.id) }
                try {
                    if (attachment != null) attachment.writeBytes(checkNotNull(current.photo))
                    historyStore.enqueueBottle(entry)
                } catch (failure: Throwable) {
                    attachment?.delete()
                    throw failure
                }
            }
            // 디스크에 쓰는 동안 입력한 다음 편지의 초안은 보존한다.
            val latest = mutableState.value
            if (latest.input == current.input && latest.photo === current.photo) mutableState.value = latest.copy(
                input = "", error = null, letterAnalysis = null, photo = null, photoProfile = null, photoError = null)
            queueWake.trySend(Unit)
            entry.id
        } catch (failure: Exception) {
            if (failure is CancellationException) throw failure
            mutableState.value = mutableState.value.copy(notice = "편지를 저장하지 못했어요. 다시 보내 주세요.")
            null
        } finally { savingLetter = false }
    }.await()

    private suspend fun generateReply(entry: WorryHistoryEntry) {
        val outcome = withContext(dispatcher) { container.generateLetterReply(entry) }
        outcome.onSuccess { ticket ->
            mutableState.value = mutableState.value.copy(
                tickets = listOf(ticket) + mutableState.value.tickets,
            )
        }.onFailure { failure ->
            Log.e("Recommendation", "Reply generation failed", failure)
            mutableState.value = mutableState.value.copy(notice = "한 편지의 답장을 만들지 못했어요. 기록에서 다시 시도할 수 있어요.")
        }
    }

    override fun onCleared() {
        // JNI inference cannot be cancelled mid-call. Queue release behind it, off the UI thread.
        worker.execute { container.close() }
        worker.shutdown()
        super.onCleared()
    }
}
