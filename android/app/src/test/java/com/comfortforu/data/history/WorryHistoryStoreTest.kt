package com.comfortforu.data.history

import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class WorryHistoryStoreTest {
    @get:Rule val directory = TemporaryFolder()
    private val entry = WorryHistoryEntry("id", "불안해요\n괜찮을까요?", 10L)

    @Test fun unreadableHistoryIsNotReportedAsAnEmptyQueue() {
        val store = WorryHistoryStore(directory.newFolder("history.json"))
        assertThrows(java.io.IOException::class.java) { store.recoverInterrupted() }
        assertThrows(java.io.IOException::class.java) { store.claimNextBottle() }
    }

    @Test fun originalInputAndAllLabelsSurviveRestart() {
        val file = directory.root.resolve("history.json")
        val saved = entry.copy(summary = "불안을 느낌", emotions = setOf("불안"), situations = setOf("자아"),
            solution = "EMOTIONAL_VALIDATION", behaviors = setOf("KEEP"), status = HistoryStatus.COMPLETED)
        WorryHistoryStore(file).put(saved)
        assertEquals(listOf(saved), WorryHistoryStore(file).read())
    }

    @Test fun failureKeepsExtractedLabelsAndRecoveryMarksInterruptedOnly() {
        val store = WorryHistoryStore(directory.root.resolve("history.json"))
        store.put(entry.copy(status = HistoryStatus.ANALYZED, summary = "불안", emotions = setOf("불안")))
        store.update(entry.id) { it.copy(status = HistoryStatus.FAILED, error = "추천 실패") }
        store.put(entry.copy(id = "other", createdAt = 11L))
        val recovered = store.recoverInterrupted()
        assertEquals(HistoryStatus.INTERRUPTED, recovered.first().status)
        assertEquals(HistoryStatus.FAILED, recovered.last().status)
        assertEquals(setOf("불안"), recovered.last().emotions)
    }

    @Test fun updatesDoNotDuplicateAndDeletedEntriesAreNotResurrected() {
        val store = WorryHistoryStore(directory.root.resolve("history.json"))
        store.put(entry); store.put(entry.copy(summary = "요약"))
        assertEquals(1, store.read().size)
        store.delete(entry.id)
        store.update(entry.id) { it.copy(status = HistoryStatus.COMPLETED) }
        assertTrue(store.read().isEmpty())
    }

    @Test fun aSproutKeepsItsSlotThroughRetryRecommendationAndReopen() {
        val file = directory.root.resolve("garden.json")
        val store = WorryHistoryStore(file)
        store.put(entry.copy(status = HistoryStatus.ANALYZED))
        assertThrows(IllegalArgumentException::class.java) { store.plant(entry.id, -1) }
        store.plant(entry.id, 5)
        store.plant(entry.id, 5)
        store.update(entry.id) { it.copy(status = HistoryStatus.COMPLETED, quote = "한마디") }
        store.put(entry.copy(id = "another", status = HistoryStatus.COMPLETED))
        assertThrows(IllegalStateException::class.java) { store.plant("another", 5) }
        val restored = WorryHistoryStore(file).read().single { it.id == entry.id }
        assertEquals(5, restored.desertSlot)
        assertEquals("한마디", restored.quote)
    }

    @Test fun bottleQueueResumesInOrderAndRetriesOnlyTheFailedLetter() {
        val file = directory.root.resolve("queue.json")
        val store = WorryHistoryStore(file)
        val first = entry.copy(bottleSent = true, status = HistoryStatus.QUEUED)
        store.enqueueBottle(first)
        assertEquals(first.id, store.claimNextBottle()?.id)
        store.enqueueBottle(first.copy(id = "second", createdAt = 12))
        store.enqueueBottle(first.copy(id = "third", createdAt = 8))
        store.enqueueBottle(first)
        store.update(first.id) { it.copy(status = HistoryStatus.ANALYZED) }

        val resumed = WorryHistoryStore(file)
        resumed.recoverInterrupted()
        assertEquals(first.id, resumed.claimNextBottle()?.id)
        resumed.update(first.id) { it.copy(status = HistoryStatus.FAILED) }
        assertEquals("second", resumed.claimNextBottle()?.id)
        resumed.update("second") { it.copy(status = HistoryStatus.COMPLETED, quote = "답장") }
        assertEquals("third", resumed.claimNextBottle()?.id)
        resumed.update("third") { it.copy(status = HistoryStatus.COMPLETED) }
        assertNull(resumed.claimNextBottle())
        resumed.retryBottle(first.id)
        resumed.retryBottle("second")
        assertEquals(first.id, resumed.claimNextBottle()?.id)
        assertNull(resumed.claimNextBottle())
        assertEquals("답장", resumed.snapshots.value.single { it.id == "second" }.quote)
    }

    @Test fun invalidExistingFileIsPreserved() {
        val file = directory.newFile("history.json").apply { writeText("broken") }
        assertThrows(IllegalArgumentException::class.java) { WorryHistoryStore(file).put(entry) }
        assertEquals("broken", file.readText())
    }
}
