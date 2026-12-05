package com.comfortforu.domain.retrieval

data class QuoteFilter(
    val query: String = "",
    val situations: Set<String> = emptySet(),
    val emotions: Set<String> = emptySet(),
    val behaviors: Set<String> = emptySet(),
    val solutions: Set<String> = emptySet(),
) {
    fun matches(quote: DbQuote): Boolean {
        val search = query.trim()
        return (search.isEmpty() || listOfNotNull(quote.text, quote.author, quote.source, quote.caseText)
            .any { it.contains(search, ignoreCase = true) }) &&
            (situations.isEmpty() || quote.situations.any { it in situations }) &&
            (emotions.isEmpty() || quote.emotions.any { it in emotions }) &&
            (behaviors.isEmpty() || quote.behavior in behaviors) &&
            (solutions.isEmpty() || quote.solution in solutions)
    }
}
