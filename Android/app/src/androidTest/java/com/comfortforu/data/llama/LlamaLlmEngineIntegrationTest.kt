package com.comfortforu.data.llama

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.LargeTest
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@LargeTest
class LlamaLlmEngineIntegrationTest {
    @Test
    fun generateReturnsNonBlankResponse() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        // 생성 모델은 APK에서 제외하므로 앱 설정에서 검증한 GGUF를 사용한다.
        val modelFile = checkNotNull(ModelFileManager.recommendationModel(context)) {
            "계측 테스트를 실행할 앱의 설정에서 추천용 GGUF 모델을 먼저 가져와 주세요."
        }.file

        LlamaLlmEngine(modelFile.absolutePath, contextSize = 2048, maxTokens = 128).use { engine ->
            val response = engine.generate("자기소개해줘")
            assertTrue("모델 응답이 비어 있습니다", response.isNotBlank())
        }
    }
}
