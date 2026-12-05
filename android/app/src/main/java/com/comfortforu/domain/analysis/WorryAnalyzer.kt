package com.comfortforu.domain.analysis

import com.comfortforu.domain.model.worry.WorryAction
import com.comfortforu.domain.model.worry.WorryMetadata

interface WorryAnalyzer {

    fun extractCase(text: String): String

    fun extractMetadata(text: String): WorryMetadata

    fun extractActions(text: String): List<WorryAction>
}