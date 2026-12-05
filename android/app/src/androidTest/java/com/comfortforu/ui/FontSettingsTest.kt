package com.comfortforu.ui

import android.content.Context
import androidx.compose.runtime.*
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.comfortforu.data.settings.AppFonts
import com.comfortforu.data.settings.FontPreferences
import com.comfortforu.ui.recommendation.RecommendationUiState
import com.comfortforu.ui.settings.SettingsScreen
import com.comfortforu.ui.theme.ComfortforUTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class FontSettingsTest {
    @get:Rule val compose = createComposeRule()

    @Test fun allBundledFontsLoadAndSelectionsPersist() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val key = "font-test-${System.nanoTime()}"
        val preferences = FontPreferences(context, key)
        try {
            assertEquals(AppFonts.DEFAULT, preferences.read())
            val fonts = AppFonts.available(context)
            assertEquals(6, fonts.size)
            assertEquals(AppFonts.SYSTEM, AppFonts.DEFAULT)
            (fonts + AppFonts.SYSTEM).forEach { name ->
                assertNotNull(AppFonts.typeface(context, name))
                preferences.save(name)
                assertEquals(name, FontPreferences(context, key).read())
            }
            preferences.save(AppFonts.DEFAULT)
            assertThrows(IllegalArgumentException::class.java) { preferences.save("missing.ttf") }
            assertEquals(AppFonts.DEFAULT, preferences.read())
            context.getSharedPreferences(key, Context.MODE_PRIVATE).edit().putString("font", "removed.ttf").commit()
            assertEquals(AppFonts.SYSTEM, preferences.read())
        } finally { context.deleteSharedPreferences(key) }
    }

    @Test fun pickerChangesThemeAndShowsCurrentSelection() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        var selected by mutableStateOf(AppFonts.DEFAULT)
        compose.setContent {
            ComfortforUTheme(fontName = selected) {
                SettingsScreen(RecommendationUiState(selectedFont = selected, availableFonts = AppFonts.available(context)), {},
                    onSelectFont = { selected = it })
            }
        }
        compose.onNodeWithTag("settings-list").performScrollToNode(hasTestTag("font-selector"))
        compose.onNodeWithTag("font-selector").performScrollTo().performClick()
        compose.onNodeWithTag("font-option-DungGeunMo.ttf").performClick()
        compose.onNodeWithTag("selected-font").assertTextEquals("DungGeunMo")
        compose.onNodeWithTag("font-selector").performClick()
        compose.onNodeWithTag("font-options").performScrollToNode(hasTestTag("font-option-${AppFonts.DEFAULT}"))
        compose.onNodeWithTag("font-option-${AppFonts.DEFAULT}").performClick()
        compose.onNodeWithTag("selected-font").assertTextEquals("시스템 기본")
        compose.saveScreenshot("font-settings.png")
    }
}
