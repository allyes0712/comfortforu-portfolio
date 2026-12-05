package com.comfortforu.domain.retrieval

import org.junit.Assert.*
import org.junit.Test

class QuoteFilterTest {
    private val quote = DbQuote("q", 0, "다시 시작할 수 있어요", "가족과 갈등", setOf("가족", "자아"),
        behavior = "CHANGE", solution = "Hope Induction", author = "Author")

    @Test fun emptyFilterShowsAllAndSearchUsesTextAuthorAndCase() {
        assertTrue(QuoteFilter().matches(quote))
        for (query in listOf(" 시작 ", "author", "갈등")) assertTrue(QuoteFilter(query).matches(quote))
        assertFalse(QuoteFilter("없는 명언").matches(quote))
    }

    @Test fun labelsUseOrWithinCategoryAndAndAcrossCategories() {
        assertTrue(QuoteFilter(situations = setOf("가족", "건강/신체"), behaviors = setOf("CHANGE"),
            solutions = setOf("Hope Induction")).matches(quote))
        assertFalse(QuoteFilter(situations = setOf("가족"), behaviors = setOf("STOP")).matches(quote))
        assertFalse(QuoteFilter(situations = setOf("건강/신체")).matches(quote))
    }

    @Test fun missingLabelsAreNotInvented() {
        assertFalse(QuoteFilter(emotions = setOf("불안")).matches(quote))
        assertFalse(QuoteFilter(solutions = setOf("Hope Induction")).matches(quote.copy(solution = null)))
    }
}
