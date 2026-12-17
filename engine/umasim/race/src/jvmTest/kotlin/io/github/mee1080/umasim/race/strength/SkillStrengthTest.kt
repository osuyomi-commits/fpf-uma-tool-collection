/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】スキルの強さの測定のテスト。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class SkillStrengthTest {

    companion object {
        private val loaded by lazy { loadLocalSkillData() }
    }

    // 中山芝2500m(内)・差しの測定のリクエスト（Q・S は小さくして速くする）
    // 【派生版で変更】スタミナと種の組の数を変えられるようにした（省略時は前と同じ 1100・3）
    private fun request(targets: List<String>, control: List<String> = emptyList(), extra: String = "", stamina: Int = 1100, seeds: Int = 3): MeasureSpec {
        loaded
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": $stamina, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
              "control_skills": ${control.joinToString(",", "[", "]") { "\"$it\"" }},
              "target_skills": ${targets.joinToString(",", "[", "]") { "\"$it\"" }},
              "quantiles": 8,
              "seeds": $seeds,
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

    // ---- 【派生版で追加】相手のデバフ（debuffs・debuff_percents） ----

    // 指定しなければ、レースの設定は前の作り方（デバフの項目なし）とそっくり同じで、結果も1つも変わらない
    @Test
    fun testNoDebuffKeepsResult() {
        val targets = listOf("差し切り体勢", "右回り○", "コーナー回復○")
        val plain = request(targets)
        assertEquals(emptyMap(), plain.debuffs)
        assertEquals(0.0, plain.debuffPercent)
        val skills = plain.controlSkills + plain.targets
        // 前の baseSetting と同じ項目だけで作った設定
        val before = RaceSetting(
            umaStatus = plain.uma.copy(hasSkills = skills),
            track = plain.course.track,
            skillActivateAdjustment = plain.skillActivateAdjustment,
            positionKeepMode = plain.positionKeep.mode,
            positionKeepRate = plain.positionKeep.rate ?: RaceSetting().positionKeepRate,
            virtualLeader = plain.positionKeep.virtualLeader ?: UmaStatus(),
            noHpConsumption = !plain.hpConsumption,
            // 2026-12-17: スパートの選び方（original_spurt_choice）の既定は、元の不具合を外す側
            dropSlowSpurtCandidates = true,
        )
        assertEquals(before, plain.baseSetting(skills))
        // 0 を明示しても同じ
        val zero = request(targets, extra = """, "debuffs": {"けん制": 0}, "debuff_percents": [0]""")
        assertEquals(plain.baseSetting(skills), zero.baseSetting(skills))
        val a = measure(plain).results.map { Triple(it.skill.id, it.meanSeconds, it.activatedRate) }
        val b = measure(zero).results.map { Triple(it.skill.id, it.meanSeconds, it.activatedRate) }
        assertEquals(a, b)
        // 条件の JSON にもデバフの項目は出ない（出力の形も前と同じ）
        val conditions = plain.conditionsJson(2)
        assertTrue("debuffs" !in conditions && "debuff_percents" !in conditions)
    }

    // デバフを受けると、対照のレースの体力が減る
    @Test
    fun testDebuffReducesHp() {
        val targets = listOf("コーナー回復○")
        val plain = request(targets, stamina = 1300)
        val debuffed = request(targets, stamina = 1300, extra = """, "debuff_percents": [10], "debuffs": {"けん制": 2}""")
        assertEquals(10.0, debuffed.debuffPercent)
        assertEquals(mapOf(DebuffType.Kensei to 2), debuffed.debuffs)
        // 対照だけのレースを同じ種で走らせて、終盤の入り口の体力を比べる
        // （ゴールの体力は、足りない回は残りに合わせてスパートして 0 付近になるので比べない）
        fun lateSp(spec: MeasureSpec, s: Int): Pair<Double, Double> {
            val setting = spec.baseSetting(spec.controlSkills).copy(activationRate = 0.5)
            val state = RaceCalculator(spec.system, Random(pairSeed(spec.baseSeed, s, -1))).simulate(setting).second
            val frame = state.simulation.frames.first { it.startPosition >= state.setting.phase2Start }
            return frame.sp to state.setting.spMax
        }
        (0 until 3).forEach { s ->
            val (before, spMax) = lateSp(plain, s)
            val (after, _) = lateSp(debuffed, s)
            // 10% と、けん制 1% × 2 で、最大持久力の 12% ほど減る（持久力温存などで少しずれてもよいよう半分を線にする）
            assertTrue(before - after > spMax * 0.12 * 0.5, "組 $s でデバフを受けても体力が減っていない: $before → $after（最大 $spMax）")
        }
        // 条件の JSON に受けたデバフが出る
        val conditions = debuffed.conditionsJson(2)
        assertTrue("debuffs" in conditions && "debuff_percents" in conditions)
    }

    // スタミナが足りている個体（1700）でも、デバフ 6% を受けると回復スキルの点数が上がる
    // （足りない所まで減らすと、元の umasim のスパートの選び方で点数が大きくぶれるので、少し足りなくなる所で見る）
    @Test
    fun testDebuffRaisesRecovery() {
        val targets = listOf("コーナー回復○", "円弧のマエストロ")
        val before = measure(request(targets, stamina = 1700, seeds = 8)).results.associateBy { it.skill.name }
        val after = measure(request(targets, stamina = 1700, seeds = 8, extra = """, "debuff_percents": [6]""")).results.associateBy { it.skill.name }
        targets.forEach { name ->
            val b = before[name]!!
            val a = after[name]!!
            assertTrue(
                a.meanSeconds - a.ci95Half!! > b.meanSeconds + b.ci95Half!!,
                "$name の点数がデバフで上がっていない: ${b.meanSeconds} → ${a.meanSeconds}",
            )
        }
    }

    // デバフを受けても、発動しないスキルの差は厳密に 0（対照とスキルありで、デバフを受ける位置も乱数の並びも同じ）
    @Test
    fun testNoEffectIsExactlyZeroWithDebuff() {
        val spec = request(
            listOf("左回り○"), control = listOf("直線巧者", "コーナー巧者○"),
            extra = """, "debuff_percents": [6], "debuffs": {"けん制": 2, "スタミナイーター": 1}""",
        )
        val result = measure(spec).results.single()
        assertEquals(0.0, result.meanSeconds)
        assertEquals(0.0, result.seedSd)
    }

    // ---- 【派生版で追加】スパートの選び方（original_spurt_choice） ----

    // 省略時は元の不具合を外す（dropSlowSpurtCandidates=true）。true を書くと元と同じ。対照と対象の両方に同じ設定がかかり、条件の JSON にも出る
    @Test
    fun testOriginalSpurtChoiceSetting() {
        val targets = listOf("コーナー回復○")
        val fixed = request(targets)
        assertEquals(false, fixed.originalSpurtChoice)
        assertTrue(fixed.baseSetting(fixed.controlSkills).dropSlowSpurtCandidates)
        assertTrue(fixed.baseSetting(fixed.controlSkills + fixed.targets).dropSlowSpurtCandidates)
        assertEquals("false", fixed.conditionsJson(2)["original_spurt_choice"].toString())
        // false を明示しても同じ
        assertEquals(fixed, request(targets, extra = """, "original_spurt_choice": false"""))
        val original = request(targets, extra = """, "original_spurt_choice": true""")
        assertEquals(true, original.originalSpurtChoice)
        assertEquals(false, original.baseSetting(original.controlSkills).dropSlowSpurtCandidates)
        assertEquals(false, original.baseSetting(original.controlSkills + original.targets).dropSlowSpurtCandidates)
        assertEquals("true", original.conditionsJson(2)["original_spurt_choice"].toString())
        // true か false 以外はエラー
        assertFailsWith<InputException> { request(targets, extra = """, "original_spurt_choice": "はい"""") }
        // skill_activation_positions でも同じ（対照・対象の設定と条件の JSON）
        fun position(extra: String): PositionSpec {
            val text = """
                {"course": {"course_id": 10506},
                 "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                         "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
                 "target_skills": ["差し切り体勢"], "position_keep": {"mode": "APPROXIMATE"}$extra}
            """.trimIndent()
            return parsePositionRequest(Json.parseToJsonElement(text).jsonObject)
        }
        val p = position("")
        assertTrue(p.measure.baseSetting(p.measure.controlSkills).dropSlowSpurtCandidates)
        assertEquals("false", p.measure.conditionsJson(2)["original_spurt_choice"].toString())
        val po = position(""", "original_spurt_choice": true""")
        assertEquals(false, po.measure.baseSetting(po.measure.controlSkills).dropSlowSpurtCandidates)
        assertEquals("true", po.measure.conditionsJson(2)["original_spurt_choice"].toString())
    }

    // 体力が足りない前提（スタミナ1100・デバフ12%）で、直した側は回復スキルの点数が負にならず、元の選び方よりぶれが小さい
    @Test
    fun testSpurtFixStabilizesRecovery() {
        val targets = listOf("円弧のマエストロ", "コーナー回復○")
        val extra = """, "debuff_percents": [12]"""
        val fixed = measure(request(targets, stamina = 1100, seeds = 8, extra = extra)).results.associateBy { it.skill.name }
        val original = measure(request(targets, stamina = 1100, seeds = 8, extra = """$extra, "original_spurt_choice": true""")).results.associateBy { it.skill.name }
        targets.forEach { name ->
            val f = fixed[name]!!
            val o = original[name]!!
            // 直した側は、回復スキルの点数が負にならない（CI95 の下限も正）。元の選び方では、中山2500・差し・スタミナ1100・デバフ12% で
            // 円弧のマエストロが −0.91 ± 0.51 秒（負）、コーナー回復○が −0.22 ± 0.65 秒になる（seeds=8、2026-12-17）
            assertTrue(f.meanSeconds - f.ci95Half!! > 0.0, "$name が直した側で正でない: ${f.meanSeconds} ± ${f.ci95Half}")
            // ぶれ（CI95）も、元の選び方より小さい
            assertTrue(f.ci95Half < o.ci95Half!!, "$name のぶれが小さくなっていない: ${f.ci95Half}（直した） ${o.ci95Half}（元）")
        }
        // 元の選び方では、円弧のマエストロが負になる（直す前の不具合の再現）
        assertTrue(original["円弧のマエストロ"]!!.meanSeconds < 0.0)
    }

    // 体力が足りない前提でも、発動しないスキルの差は厳密に 0（直した側・元の側の両方。対照とスキルありで、スパートの選び方も乱数の並びも同じ）
    @Test
    fun testNoEffectIsExactlyZeroWithSpurtChoice() {
        listOf("", """, "original_spurt_choice": true""").forEach { choice ->
            val spec = request(
                listOf("左回り○"), control = listOf("直線巧者", "コーナー巧者○"), stamina = 1100,
                extra = """, "debuff_percents": [12]$choice""",
            )
            val result = measure(spec).results.single()
            assertEquals(0.0, result.meanSeconds, "choice=[$choice]")
            assertEquals(0.0, result.seedSd, "choice=[$choice]")
        }
    }

    // デバフの入力の誤り
    @Test
    fun testDebuffInputErrors() {
        // この道具では debuff_percents は1つだけ
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "debuff_percents": [0, 6]""") }
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "debuff_percents": [101]""") }
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "debuff_percents": 6""") }
        // 体力が減らないとデバフは効かないのでエラー
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "hp_consumption": false, "debuff_percents": [6]""") }
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "hp_consumption": false, "debuffs": {"けん制": 1}""") }
        // 0 だけなら体力が減らなくてもよい（何も受けない）
        request(listOf("右回り○"), extra = """, "hp_consumption": false, "debuff_percents": [0]""")
        // 種類と距離は check_stamina と同じ判定（逃亡禁止令は短距離だけ）
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "debuffs": {"ないデバフ": 1}""") }
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "debuffs": {"逃亡禁止令": 1}""") }
        // skill_activation_positions では受けない
        val positionText = """
            {"course": {"course_id": 10506},
             "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                     "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
             "target_skills": ["差し切り体勢"], "position_keep": {"mode": "APPROXIMATE"}, "debuff_percents": [6]}
        """.trimIndent()
        assertFailsWith<InputException> { parsePositionRequest(Json.parseToJsonElement(positionText).jsonObject) }
    }
}
