package com.comfortforu.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.sp

private val Base = Typography()
fun appTypography(font: FontFamily) = Base.copy(
    displayLarge = Base.displayLarge.copy(fontFamily = font),
    displayMedium = Base.displayMedium.copy(fontFamily = font),
    displaySmall = Base.displaySmall.copy(fontFamily = font),
    headlineLarge = Base.headlineLarge.copy(fontFamily = font),
    headlineMedium = Base.headlineMedium.copy(fontFamily = font, fontSize = 28.sp, lineHeight = 36.sp),
    headlineSmall = Base.headlineSmall.copy(fontFamily = font, fontSize = 24.sp, lineHeight = 32.sp),
    titleLarge = Base.titleLarge.copy(fontFamily = font, fontSize = 20.sp, lineHeight = 28.sp),
    titleMedium = Base.titleMedium.copy(fontFamily = font),
    titleSmall = Base.titleSmall.copy(fontFamily = font),
    bodyLarge = Base.bodyLarge.copy(fontFamily = font, fontSize = 16.sp, lineHeight = 24.sp, letterSpacing = 0.sp),
    bodyMedium = Base.bodyMedium.copy(fontFamily = font, fontSize = 14.sp, lineHeight = 20.sp, letterSpacing = 0.sp),
    bodySmall = Base.bodySmall.copy(fontFamily = font, fontSize = 12.sp, lineHeight = 16.sp, letterSpacing = 0.sp),
    labelLarge = Base.labelLarge.copy(fontFamily = font),
    labelMedium = Base.labelMedium.copy(fontFamily = font, fontSize = 12.sp, lineHeight = 16.sp, letterSpacing = 0.1.sp),
    labelSmall = Base.labelSmall.copy(fontFamily = font, fontSize = 12.sp, lineHeight = 16.sp, letterSpacing = 0.1.sp),
)
