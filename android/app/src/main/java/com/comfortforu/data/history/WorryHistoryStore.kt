package com.comfortforu.data.history

import com.comfortforu.domain.model.history.HistoryStatus
import com.comfortforu.domain.model.history.WorryHistoryEntry
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.nio.file.AtomicMoveNotSupportedException
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

class WorryHistoryStore(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true }

    // Publish committed snapshots under the same lock as writes: late IO callbacks cannot undo a newer enqueue.
    private val committed = kotlinx.coroutines.flow.MutableStateFlow<List<WorryHistoryEntry>>(emptyList())
    val snapshots = committed.asStateFlow()

    @Synchronized
    fun read(): List<WorryHistoryEntry> = readFile().also { committed.value = it }

    private fun readFile(): List<WorryHistoryEntry> = if (file.exists()) json.decodeFromString(file.readText()) else emptyList()

    @Synchronized
    fun put(entry: WorryHistoryEntry): List<WorryHistoryEntry> = write(
        (readFile().filterNot { it.id == entry.id } + entry).sortedByDescending { it.createdAt })

    @Synchronized
    fun update(id: String, transform: (WorryHistoryEntry) -> WorryHistoryEntry): List<WorryHistoryEntry> =
        write(readFile().map { if (it.id == id) transform(it) else it })

    @Synchronized
    fun delete(id: String): List<WorryHistoryEntry> = write(readFile().filterNot { it.id == id })

    @Synchronized
    fun recoverInterrupted(): List<WorryHistoryEntry> {
        val entries = read()
        if (entries.none { it.status == HistoryStatus.PROCESSING || it.status == HistoryStatus.ANALYZED }) return entries
        return write(entries.map {
            if (it.status == HistoryStatus.PROCESSING || it.status == HistoryStatus.ANALYZED)
                it.copy(status = if (it.bottleSent) HistoryStatus.QUEUED else HistoryStatus.INTERRUPTED) else it
        })
    }

    private fun nextOrder(entries: List<WorryHistoryEntry>) =
        (entries.maxOfOrNull { it.queueOrder ?: it.createdAt } ?: 0L) + 1L

    // Assign FIFO order in the same transaction as persistence, independently of wall-clock changes.
    @Synchronized
    fun enqueueBottle(entry: WorryHistoryEntry) {
        val entries = readFile()
        if (entries.any { it.id == entry.id }) return
        val queued = entry.copy(bottleSent = true, status = HistoryStatus.QUEUED, queueOrder = nextOrder(entries))
        write((entries + queued).sortedByDescending { it.createdAt })
    }

    @Synchronized
    fun claimNextBottle(): WorryHistoryEntry? {
        val entries = readFile()
        val next = entries.filter { it.bottleSent && it.status == HistoryStatus.QUEUED }.minByOrNull { it.queueOrder ?: it.createdAt } ?: return null
        val claimed = next.copy(status = HistoryStatus.PROCESSING, error = null)
        write(entries.map { if (it.id == claimed.id) claimed else it })
        return claimed
    }

    @Synchronized
    fun retryBottle(id: String) {
        val entries = readFile()
        val target = entries.find { it.id == id && it.bottleSent } ?: return
        if (target.status !in setOf(HistoryStatus.FAILED, HistoryStatus.INTERRUPTED)) return
        val retry = target.copy(status = HistoryStatus.QUEUED, error = null, queueOrder = nextOrder(entries))
        write(entries.map { if (it.id == id) retry else it })
    }

    // A retried WebView event must never plant the same letter twice or replace a neighbor.
    @Synchronized
    fun plant(id: String, slot: Int): List<WorryHistoryEntry> {
        val entries = read()
        require(slot >= 0) { "심을 위치가 올바르지 않습니다." }
        val target = entries.find { it.id == id } ?: error("편지 기록이 없습니다.")
        if (target.desertSlot == slot) return entries
        check(target.desertSlot == null && entries.none { it.desertSlot == slot }) { "이미 심은 자리입니다." }
        check(target.status in setOf(HistoryStatus.ANALYZED, HistoryStatus.COMPLETED))
        return write(entries.map { if (it.id == id) it.copy(desertSlot = slot) else it })
    }

    private fun write(entries: List<WorryHistoryEntry>): List<WorryHistoryEntry> {
        val temp = File(file.parentFile, "${file.name}.tmp")
        try {
            FileOutputStream(temp).use { output ->
                output.write(json.encodeToString(entries).toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            try {
                Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(temp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
            }
            committed.value = entries
            return entries
        } finally { temp.delete() }
    }
}
