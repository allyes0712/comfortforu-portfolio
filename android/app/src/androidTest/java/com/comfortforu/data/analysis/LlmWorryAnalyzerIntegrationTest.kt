package com.comfortforu.data.analysis

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.filters.LargeTest
import com.comfortforu.data.llama.LlamaLlmEngine
import com.comfortforu.data.llama.ModelFileManager
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@LargeTest
class LlmWorryAnalyzerIntegrationTest {
    @Test
    fun analyzeReturnsCaseMetadataAndActions() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        // 생성 모델은 APK에서 제외하므로 앱 설정에서 검증한 GGUF를 사용한다.
        val modelFile = checkNotNull(ModelFileManager.recommendationModel(context)) {
            "계측 테스트를 실행할 앱의 설정에서 추천용 GGUF 모델을 먼저 가져와 주세요."
        }.file

        LlamaLlmEngine(modelFile.absolutePath, contextSize = 2048, maxTokens = 256).use { engine ->
            val analyzer = LlmWorryAnalyzer(engine, LlmResponseParser(), MetaLabels)
            val text = "몸이 아프니까 힘들고 안좋은 생각만 든다.."
            val caseSentence = analyzer.extractCase(text)
            val metadata = analyzer.extractMetadata(text)
            val actions = analyzer.extractActions(text)

            assertTrue("상황 요약이 비어 있습니다", caseSentence.isNotBlank())
            assertTrue(metadata.emotions.size in 1..2)
            assertTrue(metadata.emotions.all { it in MetaLabels.getEmotionLabels() })
            assertTrue(metadata.situations.size in 1..2)
            assertTrue(metadata.situations.all { it in MetaLabels.getSituationLabels() })
            assertTrue(metadata.solution in MetaLabels.getSolutionLabels())
            assertTrue("행동 제안은 1~2개여야 합니다", actions.size in 1..2)
            assertTrue(actions.all { it.content.isNotBlank() && it.reason.isNotBlank() })
        }
    }
}
