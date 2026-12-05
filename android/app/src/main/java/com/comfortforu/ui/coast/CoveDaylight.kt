package com.comfortforu.ui.coast

import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit

internal object CoveDaylight {
    val zone: ZoneId = ZoneId.of("Asia/Seoul")

    // chatAgent 정원의 한국 중부 월별 15일 프리셋을 공유 기준으로 삼는다. 단위는 자정 이후 분이다.
    private val sunrise = intArrayOf(465, 440, 405, 360, 325, 310, 325, 350, 375, 400, 430, 460)
    private val sunset = intArrayOf(1055, 1090, 1120, 1150, 1175, 1195, 1190, 1165, 1120, 1075, 1040, 1035)

    data class Light(val red: Float, val green: Float, val blue: Float, val sun: Float, val ambient: Float) {
        fun blend(to: Light, weight: Float): Light {
            fun mix(a: Float, b: Float) = a + (b - a) * weight
            return Light(mix(red, to.red), mix(green, to.green), mix(blue, to.blue),
                mix(sun, to.sun), mix(ambient, to.ambient))
        }
    }

    private val night = Light(.055f, .11f, .24f, 3500f, 7000f)
    private val twilight = Light(1f, .57f, .42f, 42000f, 20000f)
    private val day = Light(.86f, .97f, 1f, 95000f, 32000f)

    // 일몰 뒤 주변광이 줄어드는 비율로 달빛을 밝히고 새벽에는 서서히 햇빛으로 돌린다.
    fun moonWeight(light: Light) =
        ((twilight.ambient - light.ambient) / (twilight.ambient - night.ambient)).coerceIn(0f, 1f)

    fun at(time: ZonedDateTime): Light {
        val date = time.toLocalDate()
        val middle = date.withDayOfMonth(15)
        val before = if (date < middle) middle.minusMonths(1) else middle
        val after = before.plusMonths(1)
        fun days(to: LocalDate) = ChronoUnit.DAYS.between(before, to).toFloat()
        val fraction = days(date) / days(after)
        fun minutes(table: IntArray): Float {
            val start = table[before.monthValue - 1]
            return start + (table[after.monthValue - 1] - start) * fraction
        }
        val rise = minutes(sunrise)
        val set = minutes(sunset)
        val now = time.toLocalTime().toSecondOfDay() / 60f
        // 새벽 30분, 노을 45분, 일몰 뒤 30분 동안 하늘과 반사광을 같은 비율로 전환한다.
        return when {
            now < rise - 30 -> night
            now < rise - 15 -> night.blend(twilight, (now - rise + 30) / 15)
            now < rise -> twilight.blend(day, (now - rise + 15) / 15)
            now < set - 45 -> day
            now < set -> day.blend(twilight, (now - set + 45) / 45)
            now < set + 30 -> twilight.blend(night, (now - set) / 30)
            else -> night
        }
    }
}
