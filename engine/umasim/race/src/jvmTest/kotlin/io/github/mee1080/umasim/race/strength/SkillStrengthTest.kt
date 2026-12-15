/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】スキルの強さの測定のテスト。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class SkillStrengthTest {

    companion object {
        private val loaded by lazy { loadLocalSkillData() }
    }

    // 中山芝2500m(内)・差しの測定のリクエスト（Q・S は小さくして速くする）
    private fun request(targets: List<String>, control: List<String> = emptyList(), extra: String = ""): MeasureSpec {
        loaded
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
              "control_skills": ${control.joinToString(",", "[", "]") { "\"$it\"" }},
              "target_skills": ${targets.joinToString(",", "[", "]") { "\"$it\"" }},
              "quantiles": 8,
              "seeds": 3,
              "position_keep": {"mode": "APPROXIMATE"}
              $extra
            }
        """.trimIndent()
        return parseMeasureRequest(Json.parseToJsonElement(text).jsonObject)
    }

    private fun measure(spec: MeasureSpec) = runBlocking { measureSkillStrength(spec, threads = 2) }

    // 発動しないスキル（中山は右回りなので左回り○は発動しない）の差は厳密に 0
    @Test
    fun testNoEffectIsExactlyZero() {
        val outcome = measure(request(listOf("左回り○"), control = listOf("直線巧者", "コーナー巧者○")))
        val result = outcome.results.single()
        assertEquals(0.0, result.meanSeconds)
        assertEquals(0.0, result.seedSd)
        assertEquals(0.0, result.activatedRate)
        // 対照に位置がランダムなスキルがあるので、位置が決まっているスキルでも Q 個の分位で回る
        assertEquals(8, result.quantiles)
    }

    // スキル無しどうし（対照も空）で発動しないスキルを足しても 0
    @Test
    fun testNoEffectWithoutControlIsExactlyZero() {
        val result = measure(request(listOf("左回り○"))).results.single()
        assertEquals(0.0, result.meanSeconds)
        assertEquals(0.0, result.seedSd)
        // 位置が決まっているので q=0.5 の1回だけ
        assertEquals(1, result.quantiles)
    }

    // 代表的な速度・加速スキルは差が正（CI95 の下限も正）
    @Test
    fun testSpeedSkillsArePositive() {
        val outcome = measure(request(listOf("差し切り体勢", "右回り○", "直線巧者")))
        outcome.results.forEach { result ->
            assertTrue(result.meanSeconds > 0.0, "${result.skill.name} の短縮秒数が正でない: ${result.meanSeconds}")
            assertTrue(result.activatedRate > 0.9, "${result.skill.name} の発動率が低い: ${result.activatedRate}")
            val ci = result.ci95Half!!
            assertTrue(result.meanSeconds - ci > 0.0, "${result.skill.name} の CI95 の下限が正でない")
        }
        val byName = outcome.results.associateBy { it.skill.name }
        assertTrue(byName["差し切り体勢"]!!.randomPosition)
        assertTrue(!byName["右回り○"]!!.randomPosition)
    }

    // 同じ入力・同じ種なら同じ結果
    @Test
    fun testDeterministic() {
        val spec = request(listOf("差し切り体勢"))
        assertEquals(measure(spec).results.single().meanSeconds, measure(spec).results.single().meanSeconds)
    }

    // ポジションキープの設定は既定値を決めない（無ければエラー）
    @Test
    fun testPositionKeepRequired() {
        loaded
        val text = """
            {"course": {"course_id": 10506},
             "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                     "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"}}
        """.trimIndent()
        assertFailsWith<InputException> { parseMeasureRequest(Json.parseToJsonElement(text).jsonObject) }
        // VIRTUAL で virtual_leader の項目が欠けていてもエラー
        assertFailsWith<InputException> {
            request(listOf("右回り○"), extra = """, "position_keep": {"mode": "VIRTUAL", "rate": 100, "virtual_leader": {"speed": 1200}}""")
        }
    }

    // 見込みのレース数 = 対照（分位の組 S×Q ＋ q=0.5 の組 S）＋ 対象ごとの S×Q_t
    @Test
    fun testEstimate() {
        val estimate = estimateMeasure(request(listOf("差し切り体勢", "右回り○")))
        assertEquals(3 * 8 + 3, estimate.controlRaces)
        assertEquals(3 * 8 + 3 * 1, estimate.targetRaces)
        // 位置が決まっているスキルを1組4回にすると、その分だけ増える
        val estimate4 = estimateMeasure(request(listOf("差し切り体勢", "右回り○"), extra = """, "fixed_position_runs": 4"""))
        assertEquals(3 * 8 + 3 * 4, estimate4.controlRaces)
        assertEquals(3 * 8 + 3 * 4, estimate4.targetRaces)
        val result = measure(request(listOf("右回り○", "左回り○"), extra = """, "fixed_position_runs": 4"""))
            .results.associateBy { it.skill.name }
        assertEquals(12, result["右回り○"]!!.pairs)
        assertTrue(result["右回り○"]!!.meanSeconds > 0.0)
        assertEquals(0.0, result["左回り○"]!!.meanSeconds)
    }
}
