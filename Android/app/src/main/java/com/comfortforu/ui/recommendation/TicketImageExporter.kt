package com.comfortforu.ui.recommendation

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.net.Uri
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import com.comfortforu.data.settings.AppFonts
import com.comfortforu.data.settings.FontPreferences
import com.comfortforu.ui.theme.MainPoint
import com.comfortforu.ui.theme.SubPoint
import com.comfortforu.ui.theme.WarmInk
import androidx.compose.ui.graphics.toArgb
import com.comfortforu.domain.model.notebook.WorryTicket
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object TicketImageExporter {
    fun save(context: Context, ticket: WorryTicket, uri: Uri) {
        val typeface = AppFonts.typeface(context, FontPreferences(context).read())
        val sections = listOf(
            "마음 해결소 / FOR YOU" to 34f,
            SimpleDateFormat("yy-MM-dd HH:mm", Locale.KOREA).format(Date(ticket.createdAt)) to 22f,
            (if (ticket.worry.isBlank()) "주제 #${ticket.keyword}" else "고민 #${ticket.keyword}\n${ticket.worry}") to 26f,
            (if (ticket.worry.isBlank()) "::: 마음에 담은 명언 :::\n\n“${ticket.quote}”" else "::: For You / BEST ${ticket.rank} :::\n\n“${ticket.quote}”") to 32f,
            listOfNotNull(ticket.author, ticket.source).joinToString(" · ") to 22f,
            ticket.comfort to 28f,
            "THANK YOU FOR SHARING YOUR HEART" to 18f,
        ).filter { it.first.isNotBlank() }
        val layouts = sections.map { (text, size) ->
            val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
                this.typeface = typeface; textSize = size; color = WarmInk.toArgb()
            }
            StaticLayout.Builder.obtain(text, 0, text.length, paint, 624)
                .setAlignment(Layout.Alignment.ALIGN_NORMAL).setLineSpacing(8f, 1f).build()
        }
        val height = layouts.sumOf { it.height + 40 } + 120
        val bitmap = Bitmap.createBitmap(720, height, Bitmap.Config.ARGB_8888)
        try {
            val canvas = Canvas(bitmap)
            canvas.drawColor(Color.WHITE)
            var y = 48f
            layouts.forEach { layout ->
                canvas.save(); canvas.translate(48f, y); layout.draw(canvas); canvas.restore()
                y += layout.height + 40
            }
            val paint = Paint()
            repeat(48) { index ->
                paint.color = (if (index % 2 == 0) MainPoint else SubPoint).toArgb()
                val bar = (ticket.id.hashCode().toLong() + index * 1234L).let { Math.floorMod(it, 100L) }
                canvas.drawRect(48f + index * 13, height - 60f, 53f + index * 13 + bar % 5,
                    height - 20f, paint)
            }
            context.contentResolver.openOutputStream(uri, "wt").use { output ->
                checkNotNull(output) { "이미지 저장 위치를 열 수 없습니다." }
                check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, output)) { "이미지를 저장하지 못했습니다." }
            }
        } finally { bitmap.recycle() }
    }
}
