package com.comfortforu.data.notebook

import com.comfortforu.domain.model.notebook.WorryTicket
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.nio.file.AtomicMoveNotSupportedException
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

class TicketNotebook(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true }

    fun read(): List<WorryTicket> = if (file.exists()) json.decodeFromString(file.readText()) else emptyList()

    fun write(tickets: List<WorryTicket>) {
        val temporary = File(file.parentFile, "${file.name}.tmp")
        try {
            FileOutputStream(temporary).use { output ->
                output.write(json.encodeToString(tickets.distinctBy { it.id }).toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            try {
                Files.move(temporary.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(temporary.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
            }
        } finally {
            temporary.delete()
        }
    }
}
