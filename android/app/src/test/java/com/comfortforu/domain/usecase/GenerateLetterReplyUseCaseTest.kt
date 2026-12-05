package com.comfortforu.domain.usecase

import com.comfortforu.data.history.WorryHistoryStore
import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import com.comfortforu.domain.retrieval.ComfortRecommendation
import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.QueryLabels
import com.comfortforu.domain.retrieval.Recommendation
import java.io.IOException
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class GenerateLetterReplyUseCaseTest {
    @get:Rule val folder = TemporaryFolder()
    private val store by lazy { WorryHistoryStore(folder.root.resolve("history.json")) }
    private val entry = WorryHistoryEntry("letter", "걱정", 10L, bottleSent = true)
    private val analysis = RecommendationAnalysis("요약", QueryLabels(emotions = setOf("불안")), listOf(1f, 0f))
    private val ranked = listOf("q2", "q1").mapIndexed { index, id ->
        Recommendation(DbQuote(id, index, "명언 $id", "상황", author = "저자", source = "책"), 1f, 1f, 1f, 1, 0f)
    }
    private val result = QuoteRecommendationResult(analysis.summary, analysis.labels, ranked,
        ComfortRecommendation(ranked.first(), "위로", ranked))

    @Test fun savesAnalysisBeforeSelectionAndUsesTheSameRankingForHistoryAndTicket() = runBlocking {
        store.put(entry)
        val generate = GenerateLetterReplyUseCase({ input, analyzed ->
            assertEquals(entry, input)
            analyzed(analysis)
            val midway = store.read().single()
            assertEquals(HistoryStatus.ANALYZED, midway.status)
            assertEquals(analysis.summaryVector, midway.summaryVector)
            store.plant(entry.id, 3)
            result
        }, store::update)

        val ticket = generate(entry).getOrThrow()
        val saved = store.read().single()
        assertEquals(HistoryStatus.COMPLETED, saved.status)
        assertEquals(3, saved.desertSlot)
        assertEquals(listOf("q2", "q1"), saved.rankedQuotes.map { it.quoteId })
        assertEquals(listOf(1, 2), saved.rankedQuotes.map { it.rank })
        assertEquals(saved.quote, ticket.quote)
        assertEquals(saved.comfort, ticket.comfort)
        assertEquals(saved.rankedQuotes.drop(1), ticket.alternatives)
        assertEquals(analysis.labels.emotions, ticket.worryContext?.emotions)
    }

    @Test fun failedSelectionKeepsTheCheckpointAndCanBeRetried() = runBlocking {
        store.put(entry)
        val generate = GenerateLetterReplyUseCase({ _, analyzed ->
            analyzed(analysis)
            result.copy(selected = null)
        }, store::update)

        assertTrue(generate(entry).isFailure)
        val failed = store.read().single()
        assertEquals(HistoryStatus.FAILED, failed.status)
        assertEquals(analysis.summary, failed.summary)
        assertEquals(analysis.labels.emotions, failed.emotions)
        assertFalse(failed.error.isNullOrBlank())
        store.retryBottle(entry.id)
        assertEquals(entry.id, store.claimNextBottle()?.id)
    }

    @Test fun cancelledInferenceLeavesTheAnalyzedLetterRecoverable() = runBlocking {
        store.put(entry)
        val job = launch {
            val generate = GenerateLetterReplyUseCase({ _, analyzed ->
                analyzed(analysis)
                // 네이티브 호출은 취소된 뒤에도 결과를 반환할 수 있다.
                cancel()
                result
            }, store::update)
            generate(entry)
        }
        job.join()
        assertTrue(job.isCancelled)
        assertEquals(HistoryStatus.ANALYZED, store.read().single().status)
        assertEquals(HistoryStatus.QUEUED, store.recoverInterrupted().single().status)
    }

    @Test fun failedHistoryWriteReachesTheQueueConsumer() {
        val generate = GenerateLetterReplyUseCase({ _, _ -> error("추천 실패") }, { _, _ -> throw IOException("기록 실패") })
        assertThrows(IOException::class.java) { runBlocking { generate(entry) } }
    }
}
