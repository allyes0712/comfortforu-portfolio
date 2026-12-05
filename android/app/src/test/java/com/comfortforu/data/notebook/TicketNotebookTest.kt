package com.comfortforu.data.notebook

import com.comfortforu.domain.model.notebook.WorryTicket
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class TicketNotebookTest {
    @get:Rule val directory = TemporaryFolder()
    private val ticket = WorryTicket("1", "고민\n두 줄", "쉬어도 괜찮아요", "저자", "출처", "위로", "피로", 1L)

    @Test fun savedTicketsSurviveNewRepositoryInstance() {
        val file = directory.root.resolve("notebook.json")
        TicketNotebook(file).write(listOf(ticket))
        assertEquals(listOf(ticket), TicketNotebook(file).read())
    }

    @Test fun duplicatesAndRemovalArePersisted() {
        val repository = TicketNotebook(directory.root.resolve("notebook.json"))
        assertTrue(repository.read().isEmpty())
        repository.write(listOf(ticket, ticket))
        assertEquals(1, repository.read().size)
        repository.write(emptyList())
        assertTrue(repository.read().isEmpty())
    }

    @Test fun corruptNotebookIsNotSilentlyOverwritten() {
        val file = directory.newFile("notebook.json").apply { writeText("broken") }
        assertThrows(IllegalArgumentException::class.java) { TicketNotebook(file).read() }
        assertEquals("broken", file.readText())
    }
}
