package com.comfortforu.data.history

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.UUID

internal object LetterPhoto {
    private const val MAX_EDGE = 1024

    // 큰 원본은 디코딩할 때부터 축소하고 앱 전용 저장소에는 분석한 JPEG만 남긴다.
    fun decode(context: Context, uri: Uri): ByteArray {
        val resolver = context.contentResolver
        val bitmap = if (Build.VERSION.SDK_INT >= 28) {
            ImageDecoder.decodeBitmap(ImageDecoder.createSource(resolver, uri)) { decoder, info, _ ->
                val size = info.size
                val scale = minOf(1.0, MAX_EDGE.toDouble() / maxOf(size.width, size.height))
                decoder.setTargetSize(maxOf(1, (size.width * scale).toInt()), maxOf(1, (size.height * scale).toInt()))
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            }
        } else {
            val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
            check(options.outWidth > 0 && options.outHeight > 0)
            options.inJustDecodeBounds = false
            while (maxOf(options.outWidth, options.outHeight) / options.inSampleSize.coerceAtLeast(1) > MAX_EDGE)
                options.inSampleSize = options.inSampleSize.coerceAtLeast(1) * 2
            checkNotNull(resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) })
        }
        return try {
            ByteArrayOutputStream().use {
                check(bitmap.compress(Bitmap.CompressFormat.JPEG, 88, it))
                it.toByteArray()
            }
        } finally { bitmap.recycle() }
    }

    fun file(context: Context, id: String) = File(context.filesDir, "letter-${UUID.fromString(id)}.jpg")
}
