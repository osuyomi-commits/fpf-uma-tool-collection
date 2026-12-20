/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-13 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】スキルの発動位置（skill_activation_positions）のテスト。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class SkillActivationPositionsTest {

    companion object {
        private val loaded by lazy { loadLocalSkillData() }

        // 中山芝2500m の終盤入り（2/3）と、終盤の前半の終わり
        private const val LATE_START = 2500 * 2.0 / 3.0
        private const val LATE_HALF = 2500 * 3.0 / 4.0
    }

    private fun quoted(names: List<String>) = names.joinToString(",", "[", "]") { "\"$it\"" }

    // 中山芝2500m(内)・差しのリクエスト（Q・S は小さくして速くする）
    private fun requestJson(
        targets: List<String>?, control: List<String> = emptyList(), keep: String = "APPROXIMATE", extra: String = "",
    ): JsonObject {
        loaded
        val targetText = targets?.let { """"target_skills": ${quoted(it)},""" } ?: ""
        return Json.parseToJsonElement(
            """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
              "control_skills": ${quoted(control)},
              $targetText
              "quantiles": 8,
              "seeds": 3,
              "position_keep": {"mode": "$keep"}
              $extra
            }
            """.trimIndent()
        ).jsonObject
    }

    private fun find(root: JsonObject) = runBlocking { findSkillActivationPositions(parsePositionRequest(root), threads = 2) }

    private fun JsonObject.number(key: String) = getValue(key).jsonPrimitive.double
    private fun JsonObject.text(key: String) = getValue(key).jsonPrimitive.content
    private fun JsonObject.list(key: String) = getValue(key).jsonArray.map { it.jsonObject }
    private fun PositionOutcome.resultJson(index: Int = 0) = toJson(emptyMap()).list("results")[index]

    // 固定位置のスキルは、種が同じなら、どの分位でも同じ位置で発動し、タイムも同じ
    @Test
    fun testFixedSkillIsSameAtEveryQuantile() {
        val spec = parsePositionRequest(requestJson(listOf("がむしゃら"))).measure
        val skill = spec.targets.single()
        val setting = spec.baseSetting(listOf(skill))
        val runs = listOf(0.05, 0.5, 0.95).map { quantile ->
            // 【派生版で変更】2026-12-19: 分位は設定に入れて渡す
            val (result, state) = runRaceWithFrames(spec, setting.copy(activationRate = quantile), 12345L)
            state.readActivations(skill.id, result).single().positionM to result.raceTimeWithoutRunUp
        }
        assertEquals(1, runs.toSet().size, "分位で結果が変わった: $runs")
        // スパートの始まり（体力が足りているので終盤入り）で発動する。1回の移動は 2m もない
        assertTrue(runs.first().first in LATE_START..(LATE_START + 2.0), "発動位置: ${runs.first().first}")
    }

    // 固定位置のスキルは1行だけ返し、分位は書かない
    @Test
    fun testFixedSkillHasSingleRow() {
        val result = find(requestJson(listOf("がむしゃら"))).resultJson()
        assertFalse(result.getValue("random_position").jsonPrimitive.boolean)
        val row = result.list("positions").single()
        assertFalse(row.containsKey("quantile"))
        assertEquals(3, row.getValue("n").jsonPrimitive.int)
        assertEquals("終盤", row.text("phase"))
        assertEquals(1.0, row.number("activated_rate"))
        assertEquals(2500.0, row.number("position_m") + row.number("remaining_m"), 0.11)
        // measure_by_position を指定しなければ短縮秒数は出さない
        assertFalse(row.containsKey("time_saved"))
    }

    // ランダムなスキルは、位置が分位とともに進み、条件の区間（終盤の前半）に収まる
    @Test
    fun testRandomSkillAdvancesWithQuantile() {
        val outcome = find(requestJson(listOf("差し切り体勢")))
        val result = outcome.resultJson()
        assertTrue(result.getValue("random_position").jsonPrimitive.boolean)
        val rows = result.list("positions")
        assertEquals(8, rows.size)
        val positions = rows.map { it.number("position_m") }
        positions.zipWithNext().forEach { (a, b) -> assertTrue(b > a, "位置が進んでいない: $positions") }
        rows.zipWithNext().forEach { (a, b) -> assertTrue(b.number("quantile") > a.number("quantile")) }
        assertTrue(positions.first() >= LATE_START && positions.last() <= LATE_HALF + 2.0, "位置: $positions")
        rows.forEach { row ->
            assertTrue(row.number("effect_end_m") > row.number("position_m"))
            assertEquals(3, row.getValue("n").jsonPrimitive.int)
        }
    }

    // 元の持続（データの値）・エンジンの効果時間・実際に効いた秒数を分けて返す
    @Test
    fun testDurations() {
        val outcome = find(requestJson(listOf("差し切り体勢")))
        val skill = outcome.results.single().skill
        val result = outcome.resultJson()
        val stage = result.list("stages").single()
        assertEquals(skill.invokes.single().duration, stage.number("base_duration_seconds"))
        // エンジンの効果時間は 元の持続 × 距離/1000
        assertEquals(skill.invokes.single().duration * 2.5, stage.number("engine_duration_seconds"), 0.001)
        result.list("positions").forEach { row ->
            val excess = row.number("effect_seconds") - stage.number("engine_duration_seconds")
            // フレーム（1/15 秒）単位なので、エンジンの効果時間より長く、差は1フレーム以内
            assertTrue(excess > -0.001 && excess <= 1.0 / 15.0 + 0.001, "差: $excess")
        }
    }

    // 段が2つ以上あるスキルは、段ごとの元の持続と、行ごとの段の値を返す
    @Test
    fun testStages() {
        loaded
        // 中山芝2500m・差しで発動しうる白・金のうち、段が2つ以上で、両方に効果時間があるもの
        val spec = parsePositionRequest(requestJson(listOf("がむしゃら"))).measure
        val skill = candidateSkills(spec.uma.style, spec.course.detail).first { skill ->
            skill.rarity in listOf("normal", "rare") && skill.invokes.size > 1 && skill.invokes.all { it.duration > 0.0 }
        }
        val result = find(requestJson(listOf(skill.id))).resultJson()
        val stages = result.list("stages")
        assertEquals(skill.invokes.map { it.index }, stages.map { it.getValue("stage").jsonPrimitive.int })
        assertEquals(skill.invokes.map { it.duration }, stages.map { it.number("base_duration_seconds") })
        result.list("positions").forEach { assertEquals(skill.invokes.size, it.list("stages").size) }
    }

    // 発動しないスキル（中山は右回り）は、発動率 0・位置なし・短縮秒数は厳密に 0
    @Test
    fun testNotActivated() {
        val result = find(requestJson(listOf("左回り○"), extra = """, "measure_by_position": true""")).resultJson()
        assertEquals(0.0, result.number("activated_rate"))
        assertFalse(result.containsKey("position_range"))
        val row = result.list("positions").single()
        assertEquals(0.0, row.number("activated_rate"))
        assertFalse(row.containsKey("position_m"))
        assertEquals(0.0, row.getValue("time_saved").jsonObject.number("mean_seconds"))
        assertTrue(result.getValue("notes").jsonArray.single().jsonPrimitive.content.contains("発動しなかった"))
    }

    // 位置ごとの短縮秒数の n は種の数。全体の平均は measure_skill_strength と同じで、位置ごとの平均の平均とも合う
    @Test
    fun testMeasureByPositionMatchesMeasure() {
        val targets = listOf("差し切り体勢", "がむしゃら", "直線巧者")
        val outcome = find(requestJson(targets, extra = """, "measure_by_position": true, "fixed_position_runs": 4"""))
        val measured = runBlocking { measureSkillStrength(outcome.spec.measure, threads = 2) }.results.associateBy { it.skill.id }
        outcome.results.forEachIndexed { index, result ->
            val expected = assertNotNull(measured[result.skill.id])
            // 回し方が同じなので、平均も CI95 もぴったり同じ
            assertEquals(expected.meanSeconds, result.strength.meanSeconds, result.skill.name)
            assertEquals(expected.ci95Half, result.strength.ci95Half, result.skill.name)
            assertEquals(expected.activatedRate, result.strength.activatedRate, result.skill.name)
            val times = outcome.resultJson(index).list("positions").map { it.getValue("time_saved").jsonObject }
            assertEquals(expected.meanSeconds, times.map { it.number("mean_seconds") }.average(), 1e-9)
            // 分位で回すスキルは種の数 3、固定のスキルは 3×4
            val n = if (result.usedQuantiles) 3 else 12
            times.forEach { time ->
                assertEquals(n, time.getValue("n").jsonPrimitive.int)
                assertTrue(time.containsKey("ci95_half"))
            }
        }
    }

    // 対照にランダムなスキルがあれば、固定のスキルも分位ごとに走らせる
    @Test
    fun testRandomControlUsesQuantiles() {
        val result = find(requestJson(listOf("がむしゃら"), control = listOf("差し切り体勢"))).resultJson()
        assertFalse(result.getValue("random_position").jsonPrimitive.boolean)
        val positions = result.list("positions").map { it.number("position_m") }
        assertEquals(8, positions.size)
        // スパートの始まりで発動するので、どの分位でも終盤入りの 2m 以内
        positions.forEach { assertTrue(abs(it - LATE_START) <= 2.0, "位置: $it") }
    }

    // 「加速している間」: 序盤はスタートから、終盤は終盤入りから。終盤入りで発動する加速スキルは終盤の区間と重なる
    @Test
    fun testAccelerationWindows() {
        val json = find(requestJson(listOf("がむしゃら"), keep = "NONE")).toJson(emptyMap())
        val acceleration = json.getValue("acceleration_windows").jsonObject
        assertEquals(1.0, acceleration.number("max_spurt_rate"))
        val windows = acceleration.list("windows").associateBy { it.text("id") }
        assertEquals(setOf("start", "late"), windows.keys)
        val start = windows.getValue("start")
        assertEquals(0.0, start.number("start_m"))
        assertTrue(start.number("end_m") < 2500 / 6.0)
        assertEquals(1.0, start.number("reached_rate"))
        // ポジションキープなし・坂なしなら、エンジンの目標速度と素の目標速度は同じ（届く位置も同じ）
        val speeds = acceleration.getValue("reference_speeds").jsonObject
        val startPlain = start.getValue("to_plain_target").jsonObject
        assertEquals(speeds.number("opening_target_v1"), start.number("speed_at_end"), 0.001)
        assertEquals(start.number("end_m"), startPlain.number("end_m"))
        assertEquals(start.number("seconds"), startPlain.number("seconds"))
        val late = windows.getValue("late")
        assertEquals(LATE_START, late.number("start_m"), 0.1)
        assertEquals(1.0, late.number("reached_rate"))
        assertEquals(speeds.number("max_spurt_target"), late.getValue("to_plain_target").jsonObject.number("target_speed"), 0.001)

        val row = json.list("results").single().list("positions").single()
        val overlap = row.getValue("windows").jsonObject
        assertEquals(setOf("late"), overlap.keys)
        assertEquals(1.0, overlap.getValue("late").jsonObject.number("starts_inside_rate"))
        val seconds = overlap.getValue("late").jsonObject.number("overlap_seconds")
        assertTrue(seconds > 0.0 && seconds <= row.number("effect_seconds") + 1e-9, "重なり: $seconds")
    }

    // ペースダウン（近似のポジションキープ）で目標速度が下がっている間は、序盤の目標速度に届いたとみなさない
    @Test
    fun testPaceDownIsNotReached() {
        val json = find(requestJson(listOf("がむしゃら"))).toJson(emptyMap())
        val start = json.getValue("acceleration_windows").jsonObject.list("windows").first { it.text("id") == "start" }
        assertTrue(start.getValue("influences").jsonObject.containsKey("ポジションキープ（ペースダウン）"))
        // 途中で加速が止まるので、実際に加速していた秒数は区間の長さより短い
        assertTrue(start.number("accelerating_seconds") < start.number("seconds"))
        // ポジションキープなしで走らせた区間は、position_keep を NONE にした結果と同じ長さ（1フレーム以内）で、ペースダウン入りより短い
        val without = json.getValue("acceleration_windows").jsonObject.getValue("without_position_keep").jsonObject
        assertEquals(3, without.getValue("control_races").jsonPrimitive.int)
        val plain = without.list("windows").first { it.text("id") == "start" }.getValue("to_plain_target").jsonObject
        val none = find(requestJson(listOf("がむしゃら"), keep = "NONE")).toJson(emptyMap()).getValue("acceleration_windows").jsonObject
        assertFalse(none.containsKey("without_position_keep"))
        val noneStart = none.list("windows").first { it.text("id") == "start" }
        assertEquals(noneStart.number("seconds"), plain.number("seconds"), 1.0 / 15.0)
        assertTrue(plain.number("seconds") < start.number("seconds"))
    }

    // 体力が足りないと、終盤入りではスパートせず、遅れて始まる（spurt）か始まらない
    @Test
    fun testShortStamina() {
        val root = requestJson(listOf("がむしゃら"))
        val uma = JsonObject(root.getValue("uma").jsonObject + ("stamina" to Json.parseToJsonElement("600")))
        val acceleration = find(JsonObject(root + ("uma" to uma))).toJson(emptyMap()).getValue("acceleration_windows").jsonObject
        assertEquals(0.0, acceleration.number("max_spurt_rate"))
        assertTrue(acceleration.list("windows").any { it.text("id") == "late" })
    }

    // 同じ入力なら同じ結果（並列の数が違っても）
    @Test
    fun testDeterministic() {
        val spec = parsePositionRequest(requestJson(listOf("差し切り体勢"), extra = """, "measure_by_position": true"""))
        val a = runBlocking { findSkillActivationPositions(spec, threads = 1) }.resultJson()
        val b = runBlocking { findSkillActivationPositions(spec, threads = 2) }.resultJson()
        assertEquals(a, b)
    }

    // 入力の誤り
    @Test
    fun testInputErrors() {
        fun fails(root: JsonObject, word: String) {
            val message = assertFailsWith<InputException> { parsePositionRequest(root) }.message!!
            assertTrue(message.contains(word), message)
        }
        // 調べるスキルは必須で、空もだめ
        fails(requestJson(null), "target_skills")
        fails(requestJson(emptyList()), "target_skills")
        // 無いスキル
        fails(requestJson(listOf("無いスキルの名前")), "見つかりません")
        // 多すぎる
        val many = parseMeasureRequest(requestJson(null)).targets.take(MAX_POSITION_TARGETS + 1).map { it.id }
        fails(requestJson(many), "$MAX_POSITION_TARGETS 本まで")
        // 対照に入っているスキルだけ
        fails(requestJson(listOf("がむしゃら"), control = listOf("がむしゃら")), "残りません")
        // 分位の数・真偽値
        fails(requestJson(listOf("がむしゃら"), extra = """, "quantiles": ${MAX_POSITION_QUANTILES + 1}"""), "quantiles")
        fails(requestJson(listOf("がむしゃら"), extra = """, "measure_by_position": "はい""""), "measure_by_position")
        // ポジションキープは既定値を決めない
        fails(JsonObject(requestJson(listOf("がむしゃら")) - "position_keep"), "position_keep")
    }

    // 既定の分位・種の数はこの道具のもの。measure_skill_strength の既定は変わらない
    @Test
    fun testDefaults() {
        val root = JsonObject(requestJson(listOf("がむしゃら")) - "quantiles" - "seeds")
        val spec = parsePositionRequest(root)
        assertEquals(DEFAULT_POSITION_QUANTILES, spec.measure.quantiles)
        assertEquals(DEFAULT_POSITION_SEEDS, spec.measure.seeds)
        assertFalse(spec.measureByPosition)
        val measure = parseMeasureRequest(root)
        assertEquals(DEFAULT_QUANTILES, measure.quantiles)
        assertEquals(DEFAULT_SEEDS, measure.seeds)
        // 【派生版で追加】2026-12-19: measure_skill_strength の既定は NONE（発動判定あり）・100 回・分位は独立。
        // この道具は発動位置を見るためのものなので、前と同じ ALL・1 回のまま（分位の割り当て方は共通で独立）
        assertEquals(SkillActivateAdjustment.NONE, measure.skillActivateAdjustment)
        assertEquals(DEFAULT_FIXED_POSITION_RUNS, measure.fixedRuns)
        assertEquals(QuantileMode.INDEPENDENT, measure.quantileMode)
        assertEquals(SkillActivateAdjustment.ALL, spec.measure.skillActivateAdjustment)
        assertEquals(1, spec.measure.fixedRuns)
        assertEquals(QuantileMode.INDEPENDENT, spec.measure.quantileMode)
    }
}
