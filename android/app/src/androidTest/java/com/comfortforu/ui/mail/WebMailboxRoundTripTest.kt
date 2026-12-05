package com.comfortforu.ui.mail

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.MainActivity
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class WebMailboxRoundTripTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()

    // PC에서 테스트 답장을 보내는 동안 실제 기기 화면으로 무선 왕복을 확인한다.
    @Test fun appSendsLetterAndReadsWebReply() {
        val address = InstrumentationRegistry.getArguments().getString("relayServer")
        assumeTrue(address != null)
        val body = "[연결 확인] 시험을 앞두고 긴장돼요."
        compose.onNodeWithText("웹 편지함").performClick()
        val inputs = compose.onAllNodes(hasSetTextAction())
        inputs[0].performTextReplacement(checkNotNull(address))
        inputs[1].performTextReplacement(body)
        compose.onNodeWithText("웹으로 보내기").performClick()
        compose.waitUntil(120000) { compose.onAllNodesWithText("웹 편지함에 도착했어요.").fetchSemanticsNodes().isNotEmpty() }
        compose.waitUntil(120000) {
            val refresh = compose.onNodeWithText("웹 답장 확인")
            if (compose.onAllNodes(hasText("웹 답장 확인") and isEnabled()).fetchSemanticsNodes().isNotEmpty()) refresh.performClick()
            Thread.sleep(500)
            compose.onAllNodesWithText("천천히 해도 괜찮아요.").fetchSemanticsNodes().isNotEmpty()
        }
    }
}
