package com.comfortforu.data.notebook

import com.comfortforu.domain.retrieval.DbQuote
import com.comfortforu.domain.retrieval.NotebookCategory
import com.comfortforu.domain.retrieval.TasteRecommender
import java.io.File

internal class NotebookRepository(
    directory: File,
    val loadQuotes: () -> List<DbQuote>,
    val loadTasteEngine: (List<DbQuote>) -> TasteRecommender,
    private val modelKey: () -> String,
    private val generateName: (NotebookCategory) -> String,
) {
    val tickets = TicketNotebook(File(directory, "ticket-notebook.json"))
    private val names = CategoryNames(File(directory, "notebook-category-names.json"))

    fun categoryName(category: NotebookCategory, force: Boolean): String {
        val key = modelKey()
        // 강제 재생성에서도 사용자가 직접 붙인 이름은 저장소의 우선순위를 따른다.
        return names.find(category, key, reuseAutomatic = !force) ?: generateName(category).also {
            names.save(category, it, modelKey = key)
        }
    }

    fun rename(category: NotebookCategory, name: String) = names.save(category, name, edited = true)
}
