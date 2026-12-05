package com.comfortforu.data.notebook

import com.comfortforu.domain.retrieval.NotebookCategory
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

class CategoryNamesTest {
    private fun category(ids: Set<String> = setOf("1", "2", "3", "4"), worries: List<String> = listOf("실패가 걱정돼요")) =
        NotebookCategory(ids.sorted().joinToString(), ids, setOf("ticket"), worries, listOf("다시 시도할 용기가 필요한 상황"), "모음 1")

    @Test fun parsesShortNamesAndRejectsExplanationsOrUnclosedThinking() {
        assertEquals("다시 시작하고 싶을 때", CategoryNamePrompt.parse("<think>reason</think>```json\n{\"name\":\"다시 시작하고 싶을 때\"}\n```"))
        listOf("설명: {\"name\":\"다시 시작\"}", "<think>{\"name\":\"다시 시작\"}",
            "{\"name\":\"너무 긴 이름을 계속해서 생성합니다\"}", "{\"name\":\"\"}", "{\"name\":\"이름!\"}").forEach {
            assertThrows(Exception::class.java) { CategoryNamePrompt.parse(it) }
        }
    }
    @Test fun promptUsesBoundedOriginalsAndCasesWithoutQuoteTextOrLabels() {
        val prompt = CategoryNamePrompt.build(category(worries = List(10) { "가".repeat(500) }))
        assertTrue(prompt.contains("/no_think"))
        assertTrue(prompt.contains("${CategoryNamePrompt.MIN_LENGTH}~${CategoryNamePrompt.MAX_LENGTH}자"))
        assertTrue(prompt.contains("다시 시도할 용기"))
        assertFalse(prompt.contains("가".repeat(121)))
        assertTrue(prompt.length < 1600)
    }
    @Test fun persistsAndReusesMinorMembershipChanges() {
        val file = File.createTempFile("category", ".json").apply { delete() }
        try {
            CategoryNames(file).save(category(), "실패가 두려울 때")
            val store = CategoryNames(file)
            assertEquals("실패가 두려울 때", store.find(category()))
            assertEquals("실패가 두려울 때", store.find(category(setOf("1","2","3","4","5"))))
            assertNull(store.find(category(setOf("1","8","9"))))
            assertNull(store.find(category(worries = listOf("다른 고민"))))
        } finally { file.delete() }
    }
    @Test fun manualNameSurvivesEvidenceChangesForSameGroup() {
        val file = File.createTempFile("category", ".json").apply { delete() }
        try {
            CategoryNames(file).save(category(), "내 용기", edited = true)
            assertEquals("내 용기", CategoryNames(file).find(category(worries = listOf("수정된 고민"))))
        } finally { file.delete() }
    }
    @Test fun corruptCacheIsNotOverwritten() {
        val file = File.createTempFile("category", ".json").apply { writeText("broken") }
        try {
            assertThrows(Exception::class.java) { CategoryNames(file).save(category(), "실패가 두려울 때") }
            assertEquals("broken", file.readText())
        } finally { file.delete() }
    }
    @Test fun generatedNamesRequireSituationSuffixAndWordLimits() {
        assertTrue(CategoryNamePrompt.validGenerated("쉬고 싶을 때"))
        assertTrue(CategoryNamePrompt.validGenerated("가".repeat(16) + " 때"))
        listOf("마음의 위로", "지칠때", "때", "가".repeat(17) + " 때", "가 나 다 라 마 때").forEach {
            assertFalse(it, CategoryNamePrompt.validGenerated(it))
        }
        assertTrue(CategoryNamePrompt.valid("내 용기"))
    }
    @Test fun oldGeneratedNamesAreRegeneratedButManualNamesArePreserved() {
        val file = File.createTempFile("category", ".json")
        val c = category()
        val old = CategoryNameRecord(c.id,c.quoteIds,c.worries,c.cases,"마음의 위로")
        try {
            file.writeText(Json.encodeToString(listOf(old)))
            assertNull(CategoryNames(file).find(c))
            assertNull(CategoryNames(file).find(category(setOf("1","2","3","4","5"))))
            file.writeText(Json.encodeToString(listOf(old.copy(name="용기",edited=true))))
            assertEquals("용기",CategoryNames(file).find(c))
            file.writeText(Json.encodeToString(listOf(old.copy(name="실패가 두려울 때"))))
            assertNull(CategoryNames(file).find(c))
            file.writeText(Json.encodeToString(listOf(old.copy(name="실패가 두려울 때",promptVersion=1))))
            assertNull(CategoryNames(file).find(c))
        } finally { file.delete() }
    }
    @Test fun changingImportedModelInvalidatesAutomaticNamesIncludingSimilarGroups() {
        val file = File.createTempFile("category", ".json").apply { delete() }
        try {
            val store = CategoryNames(file)
            store.save(category(), "실패가 두려울 때", modelKey = "import-a")
            assertEquals("실패가 두려울 때", CategoryNames(file).find(category(), "import-a"))
            assertNull(store.find(category(), "import-b"))
            assertNull(store.find(category(setOf("1","2","3","4","5")), "import-b"))
            store.save(category(), "내 용기", edited = true)
            assertEquals("내 용기", CategoryNames(file).find(category(), "import-b"))
        } finally { file.delete() }
    }
    @Test fun explicitRegenerationBypassesAutomaticCacheButKeepsManualNames() {
        val file = File.createTempFile("category", ".json").apply { delete() }
        try {
            val store = CategoryNames(file)
            store.save(category(), "실패가 두려울 때", modelKey="model")
            assertNull(store.find(category(), "model", reuseAutomatic=false))
            assertNull(store.find(category(setOf("1","2","3","4","5")), "model", reuseAutomatic=false))
            assertEquals("실패가 두려울 때",store.find(category(), "model"))
            store.save(category(), "내 용기", edited=true)
            assertEquals("내 용기",store.find(category(), "model", reuseAutomatic=false))
        } finally { file.delete() }
    }
}
