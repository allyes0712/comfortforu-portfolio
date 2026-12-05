package com.comfortforu.data.llama

import android.content.Context
import android.net.Uri
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.util.zip.CRC32
import java.util.zip.CheckedInputStream
import java.util.zip.ZipFile

object ModelFileManager {
    data class ImportedModel(val file: File, val displayName: String)

    fun recommendationModel(context: Context): ImportedModel? = selection(context, null)

    // 본체의 고유 파일명에 연결하여 모델 교체 시 이전 mmproj가 재사용되지 않게 한다.
    fun projector(context: Context): ImportedModel? =
        recommendationModel(context)?.let { selection(context, it.file.name) }

    private fun selection(context: Context, owner: String?): ImportedModel? {
        val directory = File(context.filesDir, "models")
        val prefix = if (owner == null) "recommendation" else "projector"
        val manifest = File(directory, owner?.let { "projector-$it.json" } ?: "recommendation-model.json")
        if (manifest.isFile) {
            return runCatching {
                val record = org.json.JSONObject(manifest.readText())
                val name = record.getString("file")
                check(Regex("$prefix-[a-f0-9-]+\\.gguf").matches(name))
                val file = File(directory, name)
                check(file.isFile && file.length() == record.getLong("size"))
                ImportedModel(file, record.getString("displayName"))
            }.getOrNull()
        }
        if (owner != null) return null
        // Keep a model imported by an earlier app version available after upgrading.
        val legacyName = "google_gemma-4-E2B-it-IQ4_NL.gguf"
        val legacyFile = File(directory, legacyName)
        return if (legacyFile.isFile && legacyFile.length() > 24 &&
            File(directory, "$legacyName.sha256").isFile) ImportedModel(legacyFile, legacyName) else null
    }

    fun isRecommendationModelReady(context: Context) = recommendationModel(context) != null

    @Synchronized
    fun importRecommendationModel(context: Context, uri: Uri, projector: Boolean = false, validate: (File) -> Unit): ImportedModel {
        val directory = File(context.filesDir, "models")
        check(directory.isDirectory || directory.mkdirs()) { "모델 저장 폴더를 만들 수 없습니다." }
        val base = recommendationModel(context)
        val previousProjector = base?.let { selection(context, it.file.name) }
        val owner = if (projector) checkNotNull(base) { "GGUF 본체를 먼저 선택해 주세요." }.file.name else null
        val previous = if (projector) previousProjector else base
        val prefix = if (projector) "projector" else "recommendation"
        var displayName = "가져온 GGUF 모델"
        var expectedSize: Long? = null
        context.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME,
            android.provider.OpenableColumns.SIZE), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val nameColumn = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
                if (nameColumn >= 0 && !cursor.isNull(nameColumn)) displayName = cursor.getString(nameColumn).takeIf { it.isNotBlank() } ?: displayName
                val sizeColumn = cursor.getColumnIndex(android.provider.OpenableColumns.SIZE)
                if (sizeColumn >= 0 && !cursor.isNull(sizeColumn)) {
                    expectedSize = cursor.getLong(sizeColumn).takeIf { it >= 0 }
                }
            }
        }
        val target = File(directory, "$prefix-${java.util.UUID.randomUUID()}.gguf")
        val manifest = File(directory, owner?.let { "projector-$it.json" } ?: "recommendation-model.json")
        val temporaryManifest = File(directory, "${manifest.name}.tmp")
        try {
            context.contentResolver.openInputStream(uri).use { input ->
                checkNotNull(input) { "선택한 모델 파일을 열 수 없습니다." }
                VerifiedModelImport.copy(input, target, expectedSize, validate)
            }
            val record = org.json.JSONObject().put("file", target.name)
                .put("displayName", displayName).put("size", target.length())
            FileOutputStream(temporaryManifest).use { output ->
                output.write(record.toString().toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            VerifiedModelImport.commit(temporaryManifest, manifest)
        } catch (failure: Throwable) {
            target.delete()
            throw failure
        } finally {
            temporaryManifest.delete()
        }
        // Delete only the previous app-managed import after the new selection is committed.
        if (previous?.file?.name?.startsWith("$prefix-") == true) previous.file.delete()
        if (!projector && previousProjector != null && base != null) {
            File(directory, "projector-${base.file.name}.json").delete()
            previousProjector.file.delete()
        }
        return ImportedModel(target, displayName)
    }

    @Synchronized
    fun copyModelToInternal(
        context: Context,
        assetName: String
    ): File {
        val modelDir = File(context.filesDir, "models")
        check(modelDir.isDirectory || modelDir.mkdirs()) {
            "Unable to create model directory: ${modelDir.absolutePath}"
        }

        val assetPath = "models/$assetName"
        val entryName = "assets/$assetPath"
        // 앱 번들로 설치한 경우 모델을 포함한 분할 APK에서도 원본의 길이와 CRC를 찾는다.
        val info = context.applicationInfo
        for (path in listOf(info.sourceDir) + info.splitSourceDirs.orEmpty()) {
            val entry = ZipFile(path).use { it.getEntry(entryName) } ?: continue
            return copyBundledModel(modelDir, assetName, entry.size, entry.crc) { context.assets.open(assetPath) }
        }
        throw IOException("Model asset not found in APK: $assetPath")
    }

    internal fun copyBundledModel(
        modelDir: File, assetName: String, size: Long, crc: Long, open: () -> InputStream,
    ): File {
        val output = File(modelDir, assetName)
        val marker = File(modelDir, "$assetName.complete")
        // 길이가 동일한 모델로 앱이 업데이트돼도 이전 설치본의 캐시를 재사용하지 않는다.
        val fingerprint = "$size:$crc"
        if (output.isFile && output.length() == size && marker.isFile && marker.readText() == fingerprint) return output

        val temporary = File(modelDir, "$assetName.tmp")
        val temporaryMarker = File(modelDir, "$assetName.complete.tmp")
        try {
            val checksum = CRC32()
            val copied = CheckedInputStream(open(), checksum).use { input ->
                FileOutputStream(temporary).use { out ->
                    input.copyTo(out).also { out.fd.sync() }
                }
            }
            check(copied == size && checksum.value == crc) { "모델 파일이 완전히 복사되지 않았습니다: $assetName" }
            FileOutputStream(temporaryMarker).use { out ->
                out.write(fingerprint.toByteArray())
                out.fd.sync()
            }
            // 두 파일 사이에서 앱이 종료되면 다음 요청이 모델을 다시 검증·복사한다.
            check(!marker.exists() || marker.delete()) { "모델 캐시를 갱신할 수 없습니다: $assetName" }
            VerifiedModelImport.commit(temporary, output)
            VerifiedModelImport.commit(temporaryMarker, marker)
            return output
        } finally {
            temporary.delete()
            temporaryMarker.delete()
        }
    }
}
