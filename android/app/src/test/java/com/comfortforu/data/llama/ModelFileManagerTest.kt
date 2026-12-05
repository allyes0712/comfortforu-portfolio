package com.comfortforu.data.llama

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.zip.CRC32

class ModelFileManagerTest {
    @get:Rule val directory = TemporaryFolder()
    private fun crc(bytes: ByteArray) = CRC32().apply { update(bytes) }.value

    @Test fun sameSizeAppUpdateReplacesCachedModelAndCacheHitSkipsCopy() {
        val old = "old".toByteArray()
        val new = "new".toByteArray()
        val target = ModelFileManager.copyBundledModel(directory.root, "model", 3, crc(old)) { old.inputStream() }
        ModelFileManager.copyBundledModel(directory.root, "model", 3, crc(new)) { new.inputStream() }
        ModelFileManager.copyBundledModel(directory.root, "model", 3, crc(new)) { error("캐시 적중") }
        assertArrayEquals(new, target.readBytes())
    }

    @Test fun incompleteOrCorruptCopyPreservesPreviousCacheAndRemovesPartialFiles() {
        val old = "old".toByteArray()
        val target = ModelFileManager.copyBundledModel(directory.root, "model", 3, crc(old)) { old.inputStream() }
        for (broken in listOf("n", "bad")) {
            assertThrows(IllegalStateException::class.java) {
                ModelFileManager.copyBundledModel(directory.root, "model", 3, crc("new".toByteArray())) {
                    broken.byteInputStream()
                }
            }
        }
        assertArrayEquals(old, target.readBytes())
        assertEquals(setOf("model", "model.complete"), directory.root.list()!!.toSet())
    }
}
