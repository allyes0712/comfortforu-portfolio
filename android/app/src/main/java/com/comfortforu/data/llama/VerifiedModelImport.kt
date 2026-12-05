package com.comfortforu.data.llama

import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.io.RandomAccessFile

internal object VerifiedModelImport {
    fun copy(input: InputStream, target: File, expectedSize: Long?, validate: (File) -> Unit) {
        val temp = File(target.parentFile, "${target.name}.importing")
        try {
            var total = 0L
            FileOutputStream(temp).use { output ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val size = input.read(buffer)
                    if (size < 0) break
                    total += size
                    check(expectedSize == null || total <= expectedSize) { "모델 파일의 크기가 일치하지 않습니다." }
                    output.write(buffer, 0, size)
                }
                output.fd.sync()
            }
            check(total >= 24 && (expectedSize == null || total == expectedSize)) {
                "모델 파일이 비어 있거나 복사가 완료되지 않았습니다."
            }
            RandomAccessFile(temp, "r").use { file ->
                check(file.readInt() == 0x47475546) { "GGUF 형식의 생성 모델을 선택해 주세요." }
                val version = Integer.reverseBytes(file.readInt())
                check(version in 2..3) { "지원하지 않는 GGUF 버전입니다: $version" }
            }
            validate(temp)
            commit(temp, target)
        } finally {
            temp.delete()
        }
    }

    fun commit(source: File, target: File) {
        try {
            Files.move(source.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING)
        } catch (_: AtomicMoveNotSupportedException) {
            Files.move(source.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }
    }
}
