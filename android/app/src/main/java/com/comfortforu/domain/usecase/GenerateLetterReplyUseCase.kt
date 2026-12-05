package com.comfortforu.domain.usecase

import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.model.notebook.RankedQuote
import com.comfortforu.domain.model.notebook.SavedWorryContext
import com.comfortforu.domain.model.notebook.WorryTicket
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

internal class GenerateLetterReplyUseCase(
    private val recommend: (WorryHistoryEntry, (RecommendationAnalysis) -> Unit) -> QuoteRecommendationResult,
    private val updateHistory: (String, (WorryHistoryEntry) -> WorryHistoryEntry) -> Unit,
) {
    suspend operator fun invoke(entry: WorryHistoryEntry): Result<WorryTicket> {
        val context = currentCoroutineContext()
        // 추론 중 읽음 표시나 심기 위치가 바뀔 수 있어 매 단계는 저장소의 최신 기록에 반영한다.
        fun update(transform: (WorryHistoryEntry) -> WorryHistoryEntry) {
            context.ensureActive()
            updateHistory(entry.id, transform)
        }
        fun failed(cause: Throwable): Result<WorryTicket> {
            update { it.copy(status = HistoryStatus.FAILED, error = cause.message ?: "답장을 만들지 못했어요.") }
            return Result.failure(cause)
        }

        return try {
            val result = recommend(entry) { analysis ->
                update { it.copy(
                    status = HistoryStatus.ANALYZED,
                    summary = analysis.summary, summaryVector = analysis.summaryVector,
                    emotions = analysis.labels.emotions, situations = analysis.labels.situations,
                    solution = analysis.labels.solution, behaviors = analysis.labels.behaviors,
                ) }
            }
            val selected = checkNotNull(result.selected) { "추천할 명언을 찾지 못했습니다. 고민을 조금 더 자세히 적어 주세요." }
            val ranked = selected.ranked.mapIndexed { index, candidate ->
                val quote = candidate.quote
                RankedQuote(quote.id, index + 1, quote.text, quote.author, quote.source)
            }
            val quote = selected.recommendation.quote
            val labels = result.labels
            val ticket = WorryTicket(
                id = entry.id, worry = entry.input, quote = quote.text,
                author = quote.author, source = quote.source, comfort = selected.comfort,
                keyword = (labels.emotions + labels.situations).firstOrNull() ?: "마음",
                createdAt = entry.createdAt, alternatives = ranked.drop(1),
                worryContext = SavedWorryContext(entry.id, labels.emotions, labels.situations),
            )
            update { it.copy(status = HistoryStatus.COMPLETED, quote = quote.text,
                author = quote.author, comfort = selected.comfort, rankedQuotes = ranked) }
            Result.success(ticket)
        } catch (cancelled: CancellationException) {
            // 중단된 편지는 복구 시 대기열로 돌아갈 수 있도록 마지막 처리 상태를 유지한다.
            throw cancelled
        } catch (failure: Exception) {
            failed(failure)
        } catch (failure: LinkageError) {
            failed(failure)
        }
    }
}
