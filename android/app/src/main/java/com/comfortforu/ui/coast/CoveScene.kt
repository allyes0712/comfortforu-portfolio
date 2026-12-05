package com.comfortforu.ui.coast

import android.content.Context
import android.opengl.Matrix
import androidx.compose.runtime.mutableIntStateOf
import com.example.chatagent.platform.rendering3d.engine.*
import com.google.android.filament.*
import kotlin.math.*
import java.time.Instant

// Coordinates are viewport fractions saved by the gestures. Intersect the camera ray
// with the sea plane so a drag changes the mesh's world position and perspective depth.
internal data class BottlePose(val x: Float, val y: Float, val angle: Float, val empty: Boolean,
    val voyage: Float, val departing: Boolean, val heading: Float, val opening: Float, val front: Boolean)

internal class CoveScene : Scene3D {
    val poses = mutableMapOf<String, () -> BottlePose>()
    private lateinit var ctx: FilamentContext
    private lateinit var filledGlass: ByteArray
    private lateinit var emptyGlass: ByteArray
    private lateinit var environment: IndirectLight
    private val skyMaterials = mutableListOf<Pair<MaterialInstance, FloatArray>>()
    private var lightingSecond = Long.MIN_VALUE
    private lateinit var sunMoon: MaterialInstance
    private var light = 0
    private var aspect = .5f
    private var time = 0f
    private val waves = FloatArray(4)
    private var waveMeshes = intArrayOf()
    private val matrix = FloatArray(16)
    class Glint(val phase: Float) {
        var x = 0f
        var y = 0f
        var radius = 0f
        var alpha = 0f
    }
    val glintFrame = mutableIntStateOf(0)
    fun forEachGlint(draw: (Glint) -> Unit) = bottles.values.forEach { if (it.glint.alpha > 0f) draw(it.glint) }
    private var hadGlints = false
    private var nightWeight = 0f
    private class Bottle(val model: GlbModel, val cork: Int, val empty: Boolean,
        val sealMaterial: MaterialInstance, val glassMaterial: MaterialInstance, val rimLight: Int, val glint: Glint,
        var emission: Float = -1f)
    private val bottles = mutableMapOf<String, Bottle>()
    private val owners = mutableMapOf<Int,String>()
    fun owner(entity: Int) = owners[entity]

    fun bottleCenterAt(x: Float, y: Float): String? {
        // The transparent sea also participates in GPU picking. Through water, accept a
        // touch near the center of a resting bottle, giving the lifted bottle precedence.
        val nearby = poses.mapValues { it.value() }.filterValues { p ->
            val dx = (p.x - x) / .06f
            val dy = (p.y - y) / .03f
            p.voyage == 0f && dx*dx + dy*dy <= 1f
        }
        return nearby.maxWithOrNull(compareBy({ it.value.front }, { it.value.y }))?.key
    }

    override fun setup(context: Context, ctx: FilamentContext) {
        this.ctx = ctx
        ctx.view.isTransparentPickingEnabled = true
        ctx.camera.lookAt(0.0, EYE_Y, EYE_Z, 0.0, EYE_Y - sin(PITCH), EYE_Z - cos(PITCH), 0.0, 1.0, 0.0)
        light = EntityManager.get().create()
        LightManager.Builder(LightManager.Type.DIRECTIONAL).direction(-.35f,-.75f,.55f)
            .color(1f,.9f,.78f).intensity(95000f).build(ctx.engine, light)
        ctx.scene.addEntity(light)
        environment = IndirectLight.Builder().irradiance(1,floatArrayOf(.65f,.75f,.82f)).intensity(32000f).build(ctx.engine)
        ctx.scene.indirectLight = environment
        val shore = ctx.modelLoader.load(context,"coast3d/cove.glb")
        val rm = ctx.engine.renderableManager
        // 자체 발광처럼 그려지는 배경 메시에도 조명 색을 곱해 야간의 노을 잔광을 낮춘다.
        fun registerTint(node: String, red: Float, green: Float, blue: Float) {
            val renderable = rm.getInstance(shore.asset.getFirstEntityByName(node))
            skyMaterials += rm.getMaterialInstanceAt(renderable, 0) to floatArrayOf(red, green, blue)
        }
        registerTint("Dusk sky", 1f, 1f, 1f)
        sunMoon = rm.getMaterialInstanceAt(rm.getInstance(shore.asset.getFirstEntityByName("저녁 해")), 0)
        registerTint("햇빛이 부서지는 물길", 1f, .85f, .65f)
        registerTint("보랏빛 먼 섬", .349f, .266f, .324f)
        registerTint("동쪽 곶", .266f, .224f, .266f)
        registerTint("겹친 바위섬", .232f, .199f, .241f)
        updateLighting()
        waveMeshes = shore.asset.renderableEntities.map { rm.getInstance(it) }.filter { rm.getMorphTargetCount(it) == 4 }.toIntArray()
        emptyGlass = context.assets.open("coast3d/empty-bottle.glb").use { it.readBytes() }
        filledGlass = context.assets.open("coast3d/bottle.glb").use { it.readBytes() }
    }

    override fun onResize(width: Int, height: Int) { aspect = width.toFloat() / height }

    private fun updateLighting() {
        val second = System.currentTimeMillis() / 1000
        if (second == lightingSecond) return
        lightingSecond = second
        val color = CoveDaylight.at(Instant.ofEpochSecond(second).atZone(CoveDaylight.zone))
        // 기존 천체 메시만 차가운 달빛으로 전환해 밤바다와 유리병의 노출을 유지한다.
        val moon = CoveDaylight.moonWeight(color)
        nightWeight = moon
        sunMoon.setParameter("baseColorFactor", color.red * (1f - moon) + .88f * moon,
            .86f * color.green * (1f - moon) + .95f * moon,
            .70f * color.blue * (1f - moon) + moon, 1f)
        val lm = ctx.engine.lightManager
        val instance = lm.getInstance(light)
        lm.setColor(instance, color.red, color.green, color.blue)
        lm.setIntensity(instance, color.sun)
        environment.intensity = color.ambient
        for ((material, base) in skyMaterials) {
            material.setParameter("baseColorFactor", base[0] * color.red, base[1] * color.green,
                base[2] * color.blue, 1f)
        }
    }

    override fun update(deltaSeconds: Float) {
        updateLighting()
        time += deltaSeconds.coerceIn(0f,.1f)
        waves[0] = cos(time*1.608f)
        waves[1] = -sin(time*1.608f)
        waves[2] = cos(time*2.352f)
        waves[3] = -sin(time*2.352f)
        val rm = ctx.engine.renderableManager
        waveMeshes.forEach { rm.setMorphWeights(it,waves,0) }
        val visible = poses.mapValues { it.value() }.filterValues { it.x in -.35f..1.35f }
        // A dock ID survives sealing and sending. Replace its geometry whenever its contents change.
        for (id in bottles.keys.toList()) {
            if (bottles.getValue(id).empty == visible[id]?.empty) continue
            val removed = bottles.remove(id)!!
            removed.model.asset.entities.forEach { owners.remove(it) }
            releaseRimLight(removed)
            ctx.modelLoader.destroy(removed.model)
        }
        for ((id,p) in visible) {
            val bottle = bottles.getOrPut(id) {
                val model = ctx.modelLoader.loadFromBytes(if (p.empty) emptyGlass else filledGlass)
                model.asset.entities.forEach { owners[it] = id }
                // 병에만 닿는 측후면 달빛으로 윤곽을 드러내고 주변 바다는 어둡게 유지한다.
                for (entity in model.asset.renderableEntities) {
                    rm.setLightChannel(rm.getInstance(entity), BOTTLE_CHANNEL, true)
                }
                fun material(node: String) = rm.getMaterialInstanceAt(
                    rm.getInstance(model.asset.getFirstEntityByName(node)), 0)
                val lamp = EntityManager.get().create()
                LightManager.Builder(LightManager.Type.POINT).color(.45f, .76f, 1f)
                    .lightChannel(0, false).lightChannel(BOTTLE_CHANNEL, true)
                    .intensity(0f).falloff(RIM_REACH).castShadows(false).build(ctx.engine, lamp)
                Bottle(model, model.asset.getFirstEntityByName("Cork"), p.empty,
                    material("답장 병 · 바다색 · 밀랍"), material("답장 병 · 바다색 · 병"), lamp, Glint(kotlin.random.Random(id.hashCode()).nextFloat()))
            }
            val stacked = p.front && visible.any { (other,q) -> other != id && abs(q.x-p.x)<.23f && abs(q.y-p.y)<.07f }
            position(bottle,p,stacked)
        }
        val hasGlints = bottles.values.any { it.glint.alpha > 0f }
        if (hasGlints || hadGlints) glintFrame.intValue++
        hadGlints = hasGlints
    }

    private fun position(b: Bottle, p: BottlePose, stacked: Boolean) {
        // 화면 비율에 따라 병이 작아져도 몸통이 같은 비율로 잠기도록 수면 위 높이를 맞춘다.
        val scale = (aspect*1.35f).coerceIn(.4f,1f)
        val freeboard = scale * if (b.empty) .12f else .06f
        val screenY = (1-2*p.y)*HALF_FOV
        val depth = ((EYE_Y-freeboard)/(sin(PITCH)-screenY*cos(PITCH)).coerceAtLeast(.035)).toFloat()
        val startX = ((2*p.x-1)*depth*aspect*HALF_FOV).toFloat()
        val startZ = (EYE_Z+depth*(-cos(PITCH)-screenY*sin(PITCH))).toFloat()
        val travel = p.voyage
        // The push carries the bottle forward, then the current takes it out of the camera frustum.
        val reach = if (p.departing) 22f else 17f
        val distance = reach * travel
        val z = startZ - distance
        val farEdge = ((depth + reach) * aspect * HALF_FOV).toFloat() + abs(startX) + 2f
        // Enter from offshore along an arc and straighten as the bottle settles.
        val side = if (p.departing) p.heading else -1f
        val drift = side * farEdge * travel * travel
        val x = startX + drift
        val surface = .11f*sin(.66f*x-.87f*z-time*1.608f)+.052f*sin(-1.14f*x-.61f*z-time*2.352f)
        // A held bottle sits in front of its neighbor along the viewing ray, preserving its contact point.
        val toward = if (stacked) .16f else 0f
        Matrix.setIdentityM(matrix,0)
        Matrix.translateM(matrix,0,x*(1-toward),(surface+freeboard+.18f*p.opening)*(1-toward)+toward*EYE_Y.toFloat(),
            z+(EYE_Z.toFloat()-z)*toward)
        val turn = side * 18f * travel
        val releaseRock = if (p.departing) 4f * sin(3f * PI.toFloat() * travel) * (1f-travel) else 0f
        Matrix.rotateM(matrix,0,p.angle+20f+turn,0f,1f,0f)
        Matrix.rotateM(matrix,0,72f+releaseRock+3f*sin(time*1.6f+x),0f,0f,1f)
        Matrix.scaleM(matrix,0,scale,scale,scale)
        b.model.setTransform(matrix)
        updateGlint(b.glint, scale)
        val lights = ctx.engine.lightManager
        val lamp = lights.getInstance(b.rimLight)
        if (b.emission != nightWeight) {
            // 봉인은 작은 온색 표식으로 낮추고 투명 유리에는 약한 청색을 더해 잠긴 몸통도 읽히게 한다.
            b.sealMaterial.setParameter("emissiveFactor", .13f * nightWeight, .055f * nightWeight, .014f * nightWeight)
            b.glassMaterial.setParameter("emissiveFactor", .018f * nightWeight, .055f * nightWeight, .083f * nightWeight)
            if (nightWeight > 0f && b.emission <= 0f) ctx.scene.addEntity(b.rimLight)
            if (nightWeight == 0f && b.emission > 0f) ctx.scene.removeEntity(b.rimLight)
            b.emission = nightWeight
        }
        if (nightWeight > 0f) {
            lights.setPosition(lamp, matrix[12] + scale, matrix[13] + scale, matrix[14] - scale)
            lights.setIntensity(lamp, 3200f * scale * scale * nightWeight)
            lights.setFalloff(lamp, RIM_REACH * scale)
        }
        Matrix.setIdentityM(matrix,0)
        Matrix.translateM(matrix,0,0f,p.opening*.85f,0f)
        val tm = ctx.engine.transformManager
        tm.setTransform(tm.getInstance(b.cork),matrix)

    }

    private fun updateGlint(glint: Glint, scale: Float) {
        glint.alpha = 0f
        if (nightWeight <= 0f) return
        // 밤에만 병마다 다른 위상으로 한 번씩 반짝이고, 항해 중에는 원근에 따라 작아진다.
        val phase = (time / GLINT_PERIOD + glint.phase) % 1f
        if (phase >= GLINT_WINDOW) return
        val pulse = sin(PI.toFloat() * phase / GLINT_WINDOW)
        // 병 어깨의 월드 좌표를 현재 카메라로 투영해 드래그와 물결에도 반짝임 위치가 붙어 있게 한다.
        val x = matrix[12] + matrix[4] * .38f
        val y = matrix[13] + matrix[5] * .38f + scale * .21f - EYE_Y
        val z = matrix[14] + matrix[6] * .38f + scale * .22f - EYE_Z
        val depth = -y * sin(PITCH) - z * cos(PITCH)
        if (depth <= 0) return
        val projection = .5 / (depth * HALF_FOV)
        glint.x = (.5 + x * projection / aspect).toFloat()
        glint.y = (.5 - (y * cos(PITCH) - z * sin(PITCH)) * projection).toFloat()
        glint.radius = (scale * projection * .17 * (.5f + .5f * pulse)).toFloat()
        glint.alpha = nightWeight * pulse * pulse
    }

    private fun releaseRimLight(b: Bottle) {
        ctx.scene.removeEntity(b.rimLight)
        ctx.engine.destroyEntity(b.rimLight)
        EntityManager.get().destroy(b.rimLight)
    }

    override fun release() {
        bottles.values.forEach(::releaseRimLight)
        skyMaterials.clear()
        lightingSecond = Long.MIN_VALUE
        ctx.scene.indirectLight = null
        ctx.engine.destroyIndirectLight(environment)
        ctx.scene.removeEntity(light)
        ctx.engine.destroyEntity(light)
        EntityManager.get().destroy(light)
        bottles.clear()
        owners.clear()
    }
    companion object {
        private const val GLINT_PERIOD = 4.6f
        private const val GLINT_WINDOW = .24f
        private const val BOTTLE_CHANNEL = 1
        private const val RIM_REACH = 3f
        private const val EYE_Y = 2.8
        private const val EYE_Z = 8.0
        private const val PITCH = .18
        private val HALF_FOV = tan(Math.toRadians(22.5))
    }
}
