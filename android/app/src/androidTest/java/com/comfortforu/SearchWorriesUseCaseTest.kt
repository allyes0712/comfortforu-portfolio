package com.comfortforu

import androidx.test.filters.LargeTest
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.app.AppContainer
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
@LargeTest
class SearchWorriesUseCaseTest {
    @Test
    fun searchWorriesPipelineTest() {
        val context = InstrumentationRegistry
            .getInstrumentation()
            .targetContext
        val input = "시험을 앞두고 긴장해서 공부에 집중하기 어려워요."

        AppContainer(context).use { container ->
            val result = container.searchWorries(input)

            assertTrue(result.analysis.case.isNotBlank())
            assertTrue(result.retrievedWorries.size in 1..5)
            assertFalse(result.matchedWorries.isEmpty())
            assertTrue(result.matchedWorries.all { it.totalScore.isFinite() })

        }
    }
}
