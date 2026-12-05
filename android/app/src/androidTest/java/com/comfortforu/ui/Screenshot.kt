package com.comfortforu.ui

import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.onRoot
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File

internal fun ComposeTestRule.saveScreenshot(name: String, ready: (Bitmap) -> Boolean = { true }) {
    waitForIdle()
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    val output = File(instrumentation.targetContext.getExternalFilesDir(null), name)
    waitUntil(20_000) {
        // 헤드리스 기기에서 디스플레이 캡처가 비면 Compose 창을 PixelCopy로 읽는다.
        val bitmap = instrumentation.uiAutomation.takeScreenshot() ?: onRoot().captureToImage().asAndroidBitmap()
        try {
            if (!ready(bitmap)) return@waitUntil false
            output.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
            true
        } finally {
            bitmap.recycle()
        }
    }
}
