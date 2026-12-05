package com.comfortforu.data.llama

import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class VerifiedModelImportTest {
    @get:Rule val directory = TemporaryFolder()
    private val data = ByteBuffer.allocate(32).order(ByteOrder.LITTLE_ENDIAN)
        .put(byteArrayOf(0x47, 0x47, 0x55, 0x46)).putInt(3).array()

    @Test fun commitsOnlyAfterRuntimeValidation() {
        val target = directory.newFile("model.gguf")
        var validated = false
        ByteArrayInputStream(data).use { input ->
            VerifiedModelImport.copy(input, target, data.size.toLong()) { temporary ->
                assertArrayEquals(data, temporary.readBytes())
                assertEquals(0L, target.length())
                validated = true
            }
        }
        assertTrue(validated)
        assertArrayEquals(data, target.readBytes())
        assertFalse(directory.root.resolve("model.gguf.importing").exists())
    }

    @Test fun incompatibleModelDoesNotReplaceExistingModel() {
        val target = directory.newFile("model.gguf")
        target.writeText("previous model")
        assertThrows(IllegalStateException::class.java) {
            ByteArrayInputStream(data).use { input ->
                VerifiedModelImport.copy(input, target, data.size.toLong()) { error("Cannot load model") }
            }
        }
        assertEquals("previous model", target.readText())
        assertFalse(directory.root.resolve("model.gguf.importing").exists())
    }

    @Test fun truncatedAndOversizedImportsAreRejected() {
        val target = directory.newFile("model.gguf")
        target.writeText("previous model")
        for (size in listOf(data.size - 1L, data.size + 1L)) {
            assertThrows(IllegalStateException::class.java) {
                ByteArrayInputStream(data).use { VerifiedModelImport.copy(it, target, size) { fail("Unexpected validation") } }
            }
        }
        assertEquals("previous model", target.readText())
        assertFalse(directory.root.resolve("model.gguf.importing").exists())
    }

    @Test fun unknownSizeAndDifferentGgufVersionsAreAccepted() {
        val target = directory.newFile("model.gguf")
        for (version in listOf(2, 3)) {
            val bytes = data.copyOf().also { it[4] = version.toByte() }
            ByteArrayInputStream(bytes).use { VerifiedModelImport.copy(it, target, null) {} }
            assertArrayEquals(bytes, target.readBytes())
        }
    }

    @Test fun invalidHeaderAndVersionAreRejected() {
        val target = directory.newFile("model.gguf")
        for (bytes in listOf(byteArrayOf(), ByteArray(32), data.copyOf().also { it[4] = 99 })) {
            assertThrows(IllegalStateException::class.java) {
                ByteArrayInputStream(bytes).use { VerifiedModelImport.copy(it, target, null) { fail("Unexpected validation") } }
            }
        }
        assertEquals(0L, target.length())
    }

    @Test fun interruptedCopyKeepsPreviousModelAndRemovesTemporaryFile() {
        val target = directory.newFile("model.gguf")
        target.writeText("previous model")
        val input = object : InputStream() { override fun read(): Int = throw IOException("Interrupted") }
        assertThrows(IOException::class.java) { input.use { VerifiedModelImport.copy(it, target, null) {} } }
        assertEquals("previous model", target.readText())
        assertFalse(directory.root.resolve("model.gguf.importing").exists())
    }
}
