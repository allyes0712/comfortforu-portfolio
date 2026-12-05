package com.comfortforu.ui.theme

import android.os.Build
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.unit.dp
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.text.font.FontFamily
import com.comfortforu.data.settings.AppFonts
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.Color

private val DarkColorScheme = darkColorScheme(
    primary = MainPoint, onPrimary = WarmInk,
    primaryContainer = LeafInk, onPrimaryContainer = LeafContainer,
    secondary = SubPoint, onSecondary = WarmInk,
    secondaryContainer = Color(0xFF604B25), onSecondaryContainer = HoneyContainer,
    tertiary = SubPoint, onTertiary = WarmInk,
    background = Color(0xFF20231B), onBackground = CreamBackground,
    surface = Color(0xFF25281F), onSurface = CreamBackground,
    surfaceVariant = Color(0xFF353B2A), onSurfaceVariant = LeafContainer
)

private val LightColorScheme = lightColorScheme(
    primary = MainPoint, onPrimary = WarmInk,
    primaryContainer = LeafContainer, onPrimaryContainer = LeafInk,
    secondary = SubPoint, onSecondary = WarmInk,
    secondaryContainer = HoneyContainer, onSecondaryContainer = Color(0xFF624617),
    tertiary = SubPoint, onTertiary = WarmInk,
    tertiaryContainer = HoneyContainer, onTertiaryContainer = Color(0xFF624617),
    background = CreamBackground, onBackground = WarmInk,
    surface = Color.White, onSurface = WarmInk,
    surfaceVariant = LeafContainer, onSurfaceVariant = WarmMuted,
    surfaceTint = MainPoint,
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color(0xFFF5F7EC),
    surfaceContainer = Color(0xFFF0F3E5),
    surfaceContainerHigh = LeafContainer,
    surfaceContainerHighest = Color(0xFFE2E9D0),
    outline = Color(0xFF81896D), outlineVariant = Color(0xFFD5DCC5),
    inverseSurface = WarmInk, inverseOnSurface = CreamBackground, inversePrimary = MainPoint,
)

@Composable
fun ComfortforUTheme(
    darkTheme: Boolean = false,
    // Dynamic color is available on Android 12+
    dynamicColor: Boolean = false,
    fontName: String = AppFonts.DEFAULT,
    content: @Composable () -> Unit
) {
    val context = LocalContext.current
    val typography = remember(fontName, context) {
        val family = try { FontFamily(AppFonts.typeface(context, fontName)) } catch (_: RuntimeException) { FontFamily.Default }
        appTypography(family)
    }
    val colorScheme = when {
        dynamicColor && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> {
            val context = LocalContext.current
            if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        }

        darkTheme -> DarkColorScheme
        else -> LightColorScheme
    }

    MaterialTheme(
        colorScheme = colorScheme,
        typography = typography,
        shapes = Shapes(
            small = RoundedCornerShape(8.dp),
            medium = RoundedCornerShape(12.dp),
            large = RoundedCornerShape(16.dp),
        ),
        content = content
    )
}
