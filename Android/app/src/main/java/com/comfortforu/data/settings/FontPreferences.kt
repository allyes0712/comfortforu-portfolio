package com.comfortforu.data.settings

import android.content.Context
import android.graphics.Typeface

object AppFonts {
    const val SYSTEM = ""
    const val DEFAULT = SYSTEM
    private val cached = mutableMapOf<String, Typeface>()

    fun available(context: Context): List<String> = context.assets.list("Font").orEmpty()
        .filter { it.endsWith(".ttf", true) || it.endsWith(".otf", true) }.sorted()

    @Synchronized
    fun typeface(context: Context, name: String): Typeface {
        if (name == SYSTEM) return Typeface.DEFAULT
        require(name in available(context)) { "선택한 글꼴 파일을 찾을 수 없습니다." }
        return cached.getOrPut(name) { Typeface.createFromAsset(context.assets, "Font/$name") }
    }

    fun displayName(name: String) = if (name == SYSTEM) "시스템 기본" else name.substringBeforeLast('.')
}

class FontPreferences(private val context: Context, preferenceName: String = "appearance") {
    private val preferences = context.getSharedPreferences(preferenceName, Context.MODE_PRIVATE)

    fun read(): String {
        val name = preferences.getString("font", AppFonts.DEFAULT) ?: AppFonts.DEFAULT
        return try { AppFonts.typeface(context, name); name } catch (_: RuntimeException) { AppFonts.SYSTEM }
    }

    /** Validate first; keep the previous selection if loading or persistence fails. */
    fun save(name: String) {
        AppFonts.typeface(context, name)
        check(preferences.edit().putString("font", name).commit()) { "글꼴 설정을 저장하지 못했습니다." }
    }
}
