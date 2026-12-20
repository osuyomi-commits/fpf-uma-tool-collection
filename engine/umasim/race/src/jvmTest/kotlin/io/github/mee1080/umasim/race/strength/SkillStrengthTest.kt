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
import io.github.mee1080.umasim.race.calc2.hasRandomPosition
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data2.SkillData
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.math.abs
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
    // 【派生版で変更】スタミナと種の組の数を変えられるようにした（省略時は前と同じ 1100・3）。2026-12-19: 賢さも変えられるようにした（省略時 1100）
    private fun request(
        targets: List<String>, control: List<String> = emptyList(), extra: String = "", stamina: Int = 1100, seeds: Int = 3,
        wisdom: Int = 1100,
    ): MeasureSpec {
        loaded
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": $stamina, "power": 1100, "guts": 800, "wisdom": $wisdom,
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
            // 【派生版で変更】2026-12-19: 既定で賢さの発動判定があるので、賢さ 1100 の発動率 91.8% 前後になる（前は > 0.9）
            assertTrue(result.activatedRate > 0.8, "${result.skill.name} の発動率が低い: ${result.activatedRate}")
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

    // 見込みのレース数 = 対照（分位の組 S×Q ＋ 位置が決まっている組 S×fixed_position_runs）＋ 対象ごとの S×回数
    @Test
    fun testEstimate() {
        // 【派生版で変更】2026-12-19: fixed_position_runs の既定は 100（前は 1）
        val estimate = estimateMeasure(request(listOf("差し切り体勢", "右回り○")))
        assertEquals(3 * 8 + 3 * DEFAULT_FIXED_POSITION_RUNS, estimate.controlRaces)
        assertEquals(3 * 8 + 3 * DEFAULT_FIXED_POSITION_RUNS, estimate.targetRaces)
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
    // 【派生版で変更】2026-12-19: デバフの効き方だけを見るテストなので、前と同じ ALL（全乱数固定）で測る
    @Test
    fun testDebuffRaisesRecovery() {
        val targets = listOf("コーナー回復○", "円弧のマエストロ")
        val all = """, "skill_activate_adjustment": "ALL""""
        val before = measure(request(targets, stamina = 1700, seeds = 8, extra = all)).results.associateBy { it.skill.name }
        val after = measure(request(targets, stamina = 1700, seeds = 8, extra = """$all, "debuff_percents": [6]""")).results.associateBy { it.skill.name }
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
    // 【派生版で変更】2026-12-19: スパートの選び方だけを見るテストなので、前と同じ ALL（全乱数固定）・1 回で測る（数値は前の記録のまま）
    @Test
    fun testSpurtFixStabilizesRecovery() {
        val targets = listOf("円弧のマエストロ", "コーナー回復○")
        val extra = """, "debuff_percents": [12], "skill_activate_adjustment": "ALL", "fixed_position_runs": 1, "quantile_mode": "SHARED""""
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

    // ---- 【派生版で追加】2026-12-19: 既定の測り方（発動判定あり・区間の速度の乱数あり・分位はスキルごとに独立） ----

    // 既定は NONE（ゲームどおり）・分位は INDEPENDENT・位置が決まっているスキルは1組 100 回。指定すれば前の作り方に戻せる
    @Test
    fun testDefaultsAreGameLike() {
        val spec = request(listOf("右回り○"))
        assertEquals(SkillActivateAdjustment.NONE, spec.skillActivateAdjustment)
        assertEquals(QuantileMode.INDEPENDENT, spec.quantileMode)
        assertEquals(DEFAULT_FIXED_POSITION_RUNS, spec.fixedRuns)
        assertEquals("NONE", spec.conditionsJson(2)["skill_activate_adjustment"]!!.jsonPrimitive.content)
        assertEquals("INDEPENDENT", spec.conditionsJson(2)["quantile_mode"]!!.jsonPrimitive.content)
        val old = request(listOf("右回り○"), extra = """, "skill_activate_adjustment": "ALL", "quantile_mode": "SHARED", "fixed_position_runs": 1""")
        assertEquals(SkillActivateAdjustment.ALL, old.skillActivateAdjustment)
        assertEquals(QuantileMode.SHARED, old.quantileMode)
        assertEquals(1, old.fixedRuns)
        // 日本語の名前でも指定できる。ほかの値はエラー
        assertEquals(QuantileMode.SHARED, request(listOf("右回り○"), extra = """, "quantile_mode": "共通"""").quantileMode)
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "quantile_mode": "ばらばら"""") }
    }

    // 賢さの発動判定が入る: 賢さ 300 なら発動率は max(100 − 9000/300, 20) = 70%。ALL では必ず発動する。
    // 緑スキル（右回り○など、データの activateLot が 0）はゲームと同じく抽選が無い
    @Test
    fun testWisdomActivationLot() {
        val byName = measure(request(listOf("がむしゃら", "右回り○"), wisdom = 300)).results.associateBy { it.skill.name }
        val lot = byName.getValue("がむしゃら")
        assertEquals(3 * DEFAULT_FIXED_POSITION_RUNS, lot.pairs)
        assertTrue(lot.activatedRate in 0.6..0.8, "発動率: ${lot.activatedRate}")
        // 発動しなかったレースは差 0 として平均に入るので、平均 ＝ 発動率 × 発動したときの平均
        assertEquals(lot.activatedRate * lot.meanIfActivated!!, lot.meanSeconds, 1e-9)
        assertEquals(1.0, byName.getValue("右回り○").activatedRate)
        val all = measure(request(listOf("がむしゃら"), wisdom = 300, extra = """, "skill_activate_adjustment": "ALL"""")).results.single()
        assertEquals(1.0, all.activatedRate)
    }

    // 区間ごとの速度の乱数は、NONE では種ごとに違い、ALL では中央値に固定される
    @Test
    fun testSectionRandomIsDrawn() {
        fun randoms(spec: MeasureSpec, s: Int): Map<Int, Double> {
            val setting = spec.settingForRun(spec.baseSetting(spec.controlSkills), s, 0, null)
            return RaceCalculator(spec.system, Random(pairSeed(spec.baseSeed, s, 0))).simulate(setting).second.simulation.sectionTargetSpeedRandoms
        }
        val none = request(listOf("右回り○"))
        assertTrue(randoms(none, 0) != randoms(none, 1), "NONE で区間の速度の乱数が種で変わらない")
        assertTrue(randoms(none, 0).values.toSet().size > 1, "NONE で区間の速度の乱数が区間で変わらない")
        val all = request(listOf("右回り○"), extra = """, "skill_activate_adjustment": "ALL"""")
        assertEquals(randoms(all, 0), randoms(all, 1))
    }

    // INDEPENDENT の分位: 測るスキルは (i+0.5)/Q を順に、対照の位置が乱数のスキルはスキルごとに並べ替えた分位を通る
    // （各スキルは Q 通りを1回ずつ通る。スキルどうしの並びは違う。対照だけのレースとスキルありのレースで、対照のスキルの分位は同じ）
    @Test
    fun testIndependentQuantiles() {
        val spec = request(listOf("差し切り体勢"), control = listOf("直線巧者", "コーナー巧者○"))
        val target = spec.targets.single()
        val q = spec.quantiles
        val ids = spec.controlRandomSkillIds
        assertEquals(2, ids.size)
        val all = (0 until q).map { (it + 0.5) / q }.toSet()
        val controlBase = spec.baseSetting(spec.controlSkills)
        val targetBase = spec.baseSetting(spec.controlSkills + target)
        (0 until spec.seeds).forEach { s ->
            val controlRuns = (0 until q).map { i -> spec.settingForRun(controlBase, s, i, null) }
            val targetRuns = (0 until q).map { i -> spec.settingForRun(targetBase, s, i, target) }
            controlRuns.zip(targetRuns).forEachIndexed { i, (c, t) ->
                assertEquals(null, c.activationRate)
                assertTrue(c.splitRandom)
                // 測るスキルは i 回目に (i+0.5)/Q
                assertEquals((i + 0.5) / q, t.activationRates!![target.id])
                // 対照のスキルの分位は、対照だけのレースとスキルありのレースで同じ
                assertEquals(c.activationRates, t.activationRates!! - target.id)
            }
            // どのスキルも Q 通りを1回ずつ通る
            ids.forEach { id -> assertEquals(all, controlRuns.map { it.activationRates!![id]!! }.toSet()) }
            // スキルどうしの並びは違う（同じ分位にそろって動かない）
            val sequences = ids.map { id -> controlRuns.map { it.activationRates!![id]!! } } + listOf(targetRuns.map { it.activationRates!![target.id]!! })
            assertEquals(sequences.size, sequences.toSet().size, "組 $s で並びがそろっている")
        }
        // 組が違えば並べ替えも違う
        assertTrue((0 until q).map { spec.settingForRun(controlBase, 0, it, null).activationRates } !=
                (0 until q).map { spec.settingForRun(controlBase, 1, it, null).activationRates })
        // SHARED は前と同じく、全スキルに同じ分位（activationRate）
        val shared = request(listOf("差し切り体勢"), control = listOf("直線巧者"), extra = """, "quantile_mode": "SHARED"""")
        val sharedSetting = shared.settingForRun(shared.baseSetting(shared.controlSkills), 0, 3, null)
        assertEquals((3 + 0.5) / q, sharedSetting.activationRate)
        assertEquals(null, sharedSetting.activationRates)
    }

    // スキルごとの分位がエンジンで効く: 測るスキルの発動位置はそのスキルの分位で決まり、ほかのスキルの分位を変えても動かない
    @Test
    fun testPerSkillActivationRateInEngine() {
        val spec = request(listOf("差し切り体勢"), control = listOf("直線巧者"), extra = """, "skill_activate_adjustment": "ALL"""")
        val target = spec.targets.single()
        val control = spec.controlSkills.single()
        val base = spec.baseSetting(spec.controlSkills + target)
        fun position(rates: Map<String, Double>): Double {
            val (result, state) = RaceCalculator(spec.system, Random(7L)).simulate(base.copy(activationRates = rates, splitRandom = true))
            return state.readActivations(target.id, result).first().positionM
        }
        val early = position(mapOf(target.id to 0.05, control.id to 0.5))
        val late = position(mapOf(target.id to 0.95, control.id to 0.5))
        assertTrue(late > early + 50.0, "測るスキルの分位で位置が動かない: $early → $late")
        // 対照のスキルの分位だけを変えても、測るスキルの発動位置は1回の移動（2m）以内しか動かない
        val other = position(mapOf(target.id to 0.05, control.id to 0.95))
        assertTrue(abs(other - early) <= 2.0, "ほかのスキルの分位で測るスキルの位置が動いた: $early → $other")
        // 全スキルに同じ分位をかける作り方（activationRate）と、そのスキルだけに分位をかける作り方で、同じ位置
        val (sharedResult, sharedState) = RaceCalculator(spec.system, Random(7L)).simulate(base.copy(activationRate = 0.05))
        val sharedPosition = sharedState.readActivations(target.id, sharedResult).first().positionM
        assertEquals(position(mapOf(target.id to 0.05, control.id to 0.05)), sharedPosition, 1e-9)
    }

    // 共通乱数: 発動判定・区間の速度の乱数・掛かり・出遅れなどをゲームどおりに引いても、発動しないスキルの差は厳密に 0。
    // 仮想ペースメーカー（位置が乱数のスキルを持つ）とデバフを入れても同じ（測るスキルを足しても、ほかの用途の乱数の並びがずれない）
    @Test
    fun testNoEffectIsExactlyZeroGameLike() {
        val leader = """
            "position_keep": {"mode": "VIRTUAL", "rate": 100, "virtual_leader": {
              "speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 900, "condition": "絶好調",
              "style": "逃げ", "distance_fit": "S", "surface_fit": "A", "style_fit": "A", "popularity": 1, "gate_number": 0,
              "unique_level": 6, "skills": ["直線巧者", "コーナー巧者○", "先駆け"]}}
        """.trimIndent()
        val spec = request(
            listOf("左回り○", "左回り◎"), control = listOf("直線巧者", "コーナー巧者○", "差し切り体勢", "コーナー回復○"), wisdom = 300,
            extra = """, $leader, "debuff_percents": [4], "fixed_position_runs": 4""",
        )
        assertEquals(SkillActivateAdjustment.NONE, spec.skillActivateAdjustment)
        measure(spec).results.forEach { result ->
            assertEquals(0.0, result.meanSeconds, result.skill.name)
            assertEquals(0.0, result.seedSd, result.skill.name)
            assertEquals(0.0, result.activatedRate, result.skill.name)
        }
        // 賢さ 300（発動率 70%）なので、対照のスキルは発動しないレースがある（判定が入っている）のに差は 0
        val control = spec.baseSetting(spec.controlSkills)
        val activated = (0 until spec.seeds).flatMap { s ->
            (0 until spec.quantiles).map { i ->
                val setting = spec.settingForRun(control, s, i, null)
                RaceCalculator(spec.system, Random(pairSeed(spec.baseSeed, s, i))).simulate(setting).second.triggered(spec.controlSkills[3].id)
            }
        }
        assertTrue(activated.any { !it } && activated.any { it }, "コーナー回復○の発動にばらつきが無い: $activated")
    }

    // ---- 【派生版で追加】2026-12-19: 適性・ステータスの比べ（target_aptitudes・target_statuses） ----

    // 変化 0（delta 0・同じ適性）なら差は厳密に 0。対照に位置が乱数のスキルがあっても無くても、仮想ペースメーカーとデバフを入れても同じ
    @Test
    fun testVariantNoChangeIsExactlyZero() {
        val zero = """, "target_aptitudes": [{"kind": "distance", "to": "S"}, {"kind": "surface", "to": "A"}, {"kind": "style", "to": "A"}],
            "target_statuses": [{"stat": "speed", "delta": 0}, {"stat": "stamina", "delta": 0}, {"stat": "power", "delta": 0},
                                {"stat": "guts", "delta": 0}, {"stat": "wisdom", "delta": 0}], "fixed_position_runs": 4"""
        // 対照のスキル無し（位置が決まっている回し方）
        val plain = measure(request(emptyList(), extra = zero))
        assertEquals(8, plain.variantResults.size)
        plain.variantResults.forEach { r ->
            assertEquals(0.0, r.meanSeconds, r.variant.label)
            assertEquals(0.0, r.seedSd, r.variant.label)
            assertEquals(1, r.quantiles, r.variant.label)
            assertEquals(4, r.runsPerSeed, r.variant.label)
        }
        // 対照に位置が乱数のスキル（差し切り体勢）があると Q 個の分位の回になり、それでも差は厳密に 0
        val leader = """
            "position_keep": {"mode": "VIRTUAL", "rate": 100, "virtual_leader": {
              "speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 900, "condition": "絶好調",
              "style": "逃げ", "distance_fit": "S", "surface_fit": "A", "style_fit": "A", "popularity": 1, "gate_number": 0,
              "unique_level": 6, "skills": ["直線巧者", "コーナー巧者○", "先駆け"]}}
        """.trimIndent()
        val random = measure(
            request(
                emptyList(), control = listOf("直線巧者", "コーナー巧者○", "差し切り体勢", "コーナー回復○"), wisdom = 300,
                extra = "$zero, $leader, \"debuff_percents\": [4]",
            )
        )
        random.variantResults.forEach { r ->
            assertEquals(0.0, r.meanSeconds, r.variant.label)
            assertEquals(0.0, r.seedSd, r.variant.label)
            assertEquals(8, r.quantiles, r.variant.label)
            assertEquals(8, r.runsPerSeed, r.variant.label)
        }
        // スキルは測っていない（target_skills が空）
        assertTrue(random.results.isEmpty())
    }

    // 向きの確かめ: スピード +100・パワー +100・バ場適性 A→S は速くなり（CI95 の下限も正）、距離適性 S→A は遅くなる（CI95 の上限も負）
    @Test
    fun testVariantDirections() {
        val outcome = measure(
            request(
                emptyList(), control = listOf("直線巧者", "コーナー巧者○"),
                extra = """, "target_aptitudes": [{"kind": "surface", "to": "S"}, {"kind": "distance", "to": "A"}],
                    "target_statuses": ["speed", {"stat": "power", "delta": 100}], "fixed_position_runs": 20""",
            )
        )
        val byName = outcome.variantResults.associateBy { it.variant.label }
        listOf("スピード +100", "パワー +100", "バ場適性 A→S").forEach { name ->
            val r = byName[name] ?: error("$name が無い: ${byName.keys}")
            assertTrue(r.meanSeconds - r.ci95Half!! > 0.0, "$name の CI95 の下限が正でない: ${r.meanSeconds} ± ${r.ci95Half}")
        }
        val down = byName["距離適性 S→A"]!!
        assertTrue(down.meanSeconds + down.ci95Half!! < 0.0, "距離適性 S→A の CI95 の上限が負でない: ${down.meanSeconds} ± ${down.ci95Half}")
        // 並びは入力の順（適性 → ステータス）
        assertEquals(listOf("バ場適性 A→S", "距離適性 S→A", "スピード +100", "パワー +100"), outcome.variantResults.map { it.variant.label })
    }

    // 共通乱数: 同じ入力で2回測ると同じ値。スキルと一緒に頼んでも、スキルの結果は適性・ステータスを頼まないときとそっくり同じ
    @Test
    fun testVariantDeterministicAndKeepsSkillResults() {
        val control = listOf("直線巧者", "差し切り体勢")
        val variants = """, "target_aptitudes": ["surface"], "target_statuses": ["speed", "wisdom"], "fixed_position_runs": 4"""
        val spec = request(listOf("右回り○", "末脚"), control = control, extra = variants)
        val first = measure(spec)
        val second = measure(spec)
        assertEquals(first.variantResults.map { it.meanSeconds }, second.variantResults.map { it.meanSeconds })
        assertEquals(first.variantResults.map { it.seedSd }, second.variantResults.map { it.seedSd })
        // 適性・ステータスを頼まないとき（前と同じ入力）のスキルの結果と比べる
        val skillsOnly = measure(request(listOf("右回り○", "末脚"), control = control, extra = """, "fixed_position_runs": 4"""))
        assertEquals(skillsOnly.results.map { it.skill.id to it.meanSeconds }, first.results.map { it.skill.id to it.meanSeconds })
        assertEquals(skillsOnly.results.map { it.seedSd }, first.results.map { it.seedSd })
        assertEquals(skillsOnly.results.map { it.activatedRate }, first.results.map { it.activatedRate })
        // 頼まなければ出力に適性・ステータスの項目は出ない（前と同じ形）
        val json = skillsOnly.toJson(emptyMap())
        assertTrue("aptitude_status_results" !in json)
        assertTrue("target_aptitudes" !in json["conditions"]!!.jsonObject)
        assertTrue("target_statuses" !in json["conditions"]!!.jsonObject)
        assertTrue(skillsOnly.variantResults.isEmpty())
        // 頼んだら出る（項目の名前はスキルの results とそろえてある）
        val withVariants = first.toJson(emptyMap())
        val item = (withVariants["aptitude_status_results"] as kotlinx.serialization.json.JsonArray).first().jsonObject
        listOf("kind", "target", "name", "from", "to", "n", "mean_seconds", "ci95_half", "ci95_low", "ci95_high", "seed_sd").forEach {
            assertTrue(it in item, "$it が無い: $item")
        }
        assertEquals("aptitude", item["kind"]!!.jsonPrimitive.content)
        assertEquals("A", item["from"]!!.jsonPrimitive.content)
        assertEquals("S", item["to"]!!.jsonPrimitive.content)
        assertTrue(first.toVariantCsv().lines().first().startsWith("kind,target,name,from,to,delta"))
    }

    // 見込み: 適性・ステータスの比べは S × 1組の回数ずつ。スキルが無くても対照を走らせる
    @Test
    fun testVariantEstimate() {
        val spec = request(emptyList(), extra = """, "target_statuses": ["speed", "power"], "fixed_position_runs": 4""")
        val estimate = estimateMeasure(spec)
        assertEquals(3 * 4, estimate.controlRaces)
        assertEquals(0, estimate.targetRaces)
        assertEquals(2 * 3 * 4, estimate.variantRaces)
        assertEquals(3 * 4 + 2 * 3 * 4, estimate.totalRaces)
        // 対照に位置が乱数のスキルがあれば Q 回の分位の組
        val random = estimateMeasure(request(emptyList(), control = listOf("差し切り体勢"), extra = """, "target_statuses": ["speed"]"""))
        assertEquals(3 * 8, random.controlRaces)
        assertEquals(3 * 8, random.variantRaces)
    }

    // 入力: target_skills を省いて適性・ステータスだけを書くとスキルは集めない。to の省略は1段上。書き間違い・範囲外はエラー
    @Test
    fun testVariantInput() {
        loaded
        val base = """
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "差し", "distance_fit": "S", "surface_fit": "B", "style_fit": "A"},
              "position_keep": {"mode": "APPROXIMATE"}
        """.trimIndent()
        fun parse(extra: String) = parseMeasureRequest(Json.parseToJsonElement("{ $base $extra }").jsonObject)
        val only = parse(""", "target_aptitudes": ["surface", {"kind": "脚質"}], "target_statuses": [{"stat": "賢さ", "delta": -50}]""")
        assertTrue(only.targets.isEmpty())
        assertTrue(only.targetsSpecified)
        assertEquals(
            listOf(
                UmaVariant.Aptitude(AptitudeKind.SURFACE, io.github.mee1080.umasim.race.data.FitRank.B, io.github.mee1080.umasim.race.data.FitRank.A),
                UmaVariant.Aptitude(AptitudeKind.STYLE, io.github.mee1080.umasim.race.data.FitRank.A, io.github.mee1080.umasim.race.data.FitRank.S),
                UmaVariant.Status(StatusKind.WISDOM, 1100, -50),
            ),
            only.variants,
        )
        // 変えるのは uma の値そのもの（画面のステータス・適性）
        assertEquals(1050, only.variants[2].apply(only.uma).wisdom)
        assertEquals(io.github.mee1080.umasim.race.data.FitRank.A, only.variants[0].apply(only.uma).surfaceFit)
        // 新しい欄が無ければ前と同じ（全スキルを集める・比べは無し）
        val plain = parse("")
        assertTrue(plain.variants.isEmpty())
        assertTrue(plain.targets.isNotEmpty())
        assertTrue(!plain.targetsSpecified)
        // 今が S の適性を to なしで上げようとするとエラー
        assertFailsWith<InputException> { parse(""", "target_aptitudes": ["distance"]""") }
        // 書き間違い・範囲外
        assertFailsWith<InputException> { parse(""", "target_aptitudes": [{"kind": "distance", "too": "S"}]""") }
        assertFailsWith<InputException> { parse(""", "target_aptitudes": [{"kind": "length", "to": "S"}]""") }
        assertFailsWith<InputException> { parse(""", "target_statuses": [{"stat": "speed", "delta": 9000}]""") }
        assertFailsWith<InputException> { parse(""", "target_statuses": "speed"""") }
        // skill_activation_positions では使えない
        assertFailsWith<InputException> {
            parsePositionRequest(Json.parseToJsonElement("""{ $base, "target_skills": ["右回り○"], "target_statuses": ["speed"] }""").jsonObject)
        }
    }

    // ---- 【派生版で追加】2026-12-20: 発動率をそろえる測り方（lot_mode=STRATIFIED） ----

    // スキル [target] を走らせる全部の回（組 s × 回 i）で、発動判定を通ったか（エンジンの invokedSkills に入ったか）
    private fun lotPasses(spec: MeasureSpec, target: SkillData): List<Boolean> {
        val base = spec.baseSetting(spec.controlSkills + target)
        val useQuantiles = spec.usesQuantiles(target)
        return (0 until spec.seeds).flatMap { s ->
            (0 until spec.runsPerSeed(target)).map { i ->
                val quantileIndex = if (useQuantiles) i else -1 - i
                val setting = spec.settingForRun(base, s, quantileIndex, target)
                val (_, state) = RaceCalculator(spec.system, Random(pairSeed(spec.baseSeed, s, quantileIndex))).simulate(setting)
                state.simulation.invokedSkills.any { it.skill.id == target.id }
            }
        }
    }

    // 既定は STRATIFIED。抽選のあるスキルはどれも、n 回のうちちょうど round(n × 発動率) 回だけ判定を通る
    // （賢さ 300 なら発動率は max(100 − 9000/300, 20) = 70%）。同じ回数のスキルは同じ回で通る。
    // RANDOM（前の作り方）では、実際に通った回数がスキルごとにぶれる
    @Test
    fun testStratifiedLotSameCount() {
        val names = listOf("がむしゃら", "王手", "差し切り体勢", "直線巧者", "コーナー巧者○")
        val extra = """, "fixed_position_runs": 40"""
        val spec = request(names, wisdom = 300, extra = extra)
        assertEquals(LotMode.STRATIFIED, spec.lotMode)
        assertEquals(0.7, spec.lotRate, 1e-12)
        val passes = spec.targets.associate { it.name to lotPasses(spec, it) }
        spec.targets.forEach { target ->
            val list = passes.getValue(target.name)
            val expected = Math.round(list.size * spec.lotRate).toInt()
            assertEquals(expected, list.count { it }, "${target.name} の通った回数（n=${list.size}）")
            // エンジンで通った回は、測る側が決めた回と同じ
            val useQuantiles = spec.usesQuantiles(target)
            val decided = (0 until spec.seeds).flatMap { s -> (0 until spec.runsPerSeed(target)).map { i -> spec.lotPassed(target, s, i) } }
            assertEquals(decided, list, target.name)
            assertTrue(useQuantiles == target.hasRandomPosition(), target.name)
        }
        // 同じ回数のスキル（位置が決まっているものどうし・分位で回すものどうし）は同じ回で通る
        val groups = spec.targets.groupBy { spec.runsPerSeed(it) }
        assertTrue(groups.values.all { it.size >= 2 }, "どちらの回し方にもスキルが2つ以上いる: ${groups.mapValues { g -> g.value.map { it.name } }}")
        groups.values.forEach { group ->
            group.forEach { assertEquals(passes.getValue(group.first().name), passes.getValue(it.name), it.name) }
        }
        // 前の作り方（RANDOM）: 各回で抽選を引くので、通った回数は理論の回数からずれ、スキルどうしでも違う
        val random = request(names, wisdom = 300, extra = """$extra, "lot_mode": "RANDOM"""")
        assertEquals(LotMode.RANDOM, random.lotMode)
        val randomCounts = random.targets.associate { it.name to lotPasses(random, it).count { pass -> pass } }
        println("RANDOM の通った回数（位置が決まっている n=120・分位 n=24、理論 84・16.8）: $randomCounts")
        assertTrue(randomCounts.values.toSet().size > 1 || randomCounts.values.any { it != 84 && it != 17 }, "RANDOM でぶれが無い: $randomCounts")
        // 結果の activated_rate（条件も満たして発動した割合）は、判定を通した割合を超えない
        measure(spec).results.forEach { r ->
            val n = r.pairs
            assertTrue(r.activatedRate <= Math.round(n * spec.lotRate).toDouble() / n + 1e-12, "${r.skill.name}: ${r.activatedRate}")
            assertEquals(0.7, r.lotRate!!, 1e-12)
        }
    }

    // 抽選の無いスキル（右回り○など activateLot が 0）は、STRATIFIED でも RANDOM でも同じ結果（指定を入れない）。発動率 100% の ALL も同じ
    @Test
    fun testNoLotSkillUnchanged() {
        val stratified = request(listOf("右回り○"), wisdom = 300, extra = """, "fixed_position_runs": 20""")
        val random = request(listOf("右回り○"), wisdom = 300, extra = """, "fixed_position_runs": 20, "lot_mode": "RANDOM"""")
        val target = stratified.targets.single()
        assertTrue(!stratified.hasLot(target))
        assertEquals(null, stratified.lotOverride(target, 0, -1))
        val a = measure(stratified).results.single()
        val b = measure(random).results.single()
        assertEquals(b.meanSeconds, a.meanSeconds)
        assertEquals(b.seedSd, a.seedSd)
        assertEquals(1.0, a.activatedRate)
        assertEquals(null, a.lotRate)
        // ALL では発動率 100% なので指定を入れず、前と同じ
        val all = request(listOf("がむしゃら"), wisdom = 300, extra = """, "skill_activate_adjustment": "ALL"""")
        assertEquals(1.0, all.lotRate)
        assertEquals(null, all.lotOverride(all.targets.single(), 0, -1))
        // 対照だけのレース（target = null）には指定を入れない
        assertEquals(null, stratified.settingForRun(stratified.baseSetting(emptyList()), 0, -1, null).forcedLots)
    }

    // 通常のレースの計算は変わらない: 既定の forcedLots は null。指定しても抽選の乱数は引くので、引いた結果と同じ値を指定すれば
    // 1本の乱数を共有する upstream どおりのレース（分割しない）でも全フレームが同じ。違う値を指定したときだけ変わる
    @Test
    fun testForcedLotsKeepsRandomSequence() {
        loaded
        assertEquals(null, RaceSetting().forcedLots)
        val spec = request(listOf("がむしゃら"), control = listOf("直線巧者", "コーナー巧者○"), wisdom = 300)
        val target = spec.targets.single()
        val base = spec.baseSetting(spec.controlSkills + target)
        var checked = 0
        for (seed in 1L..12L) {
            val (plainResult, plainState) = RaceCalculator(spec.system, Random(seed)).simulate(base)
            val drawn = plainState.simulation.invokedSkills.any { it.skill.id == target.id }
            val (sameResult, sameState) = RaceCalculator(spec.system, Random(seed)).simulate(base.copy(forcedLots = mapOf(target.id to drawn)))
            assertEquals(plainResult.raceTimeWithoutRunUp, sameResult.raceTimeWithoutRunUp)
            assertEquals(plainState.simulation.frames.size, sameState.simulation.frames.size)
            assertEquals(plainState.simulation.frames.map { it.speed }, sameState.simulation.frames.map { it.speed })
            // 逆の値を指定すると、そのスキルの判定だけが入れ替わる
            val (_, flipped) = RaceCalculator(spec.system, Random(seed)).simulate(base.copy(forcedLots = mapOf(target.id to !drawn)))
            assertEquals(!drawn, flipped.simulation.invokedSkills.any { it.skill.id == target.id })
            // 対照のスキルの判定は変わらない
            spec.controlSkills.forEach { skill ->
                assertEquals(
                    plainState.simulation.invokedSkills.any { it.skill.id == skill.id },
                    flipped.simulation.invokedSkills.any { it.skill.id == skill.id },
                    skill.name,
                )
            }
            checked++
        }
        assertEquals(12, checked)
    }

    // 入力と出力: lot_mode は STRATIFIED/RANDOM（そろえる/毎回引く）。conditions に lot_mode・lot_rate、results に lot_rate（抽選のあるスキルだけ）
    @Test
    fun testLotModeInputOutput() {
        assertEquals(LotMode.RANDOM, request(listOf("右回り○"), extra = """, "lot_mode": "毎回引く"""").lotMode)
        assertFailsWith<InputException> { request(listOf("右回り○"), extra = """, "lot_mode": "half"""") }
        val spec = request(listOf("がむしゃら", "右回り○"), wisdom = 300, extra = """, "fixed_position_runs": 10""")
        val conditions = spec.conditionsJson(2)
        assertEquals("STRATIFIED", conditions["lot_mode"]!!.jsonPrimitive.content)
        assertEquals(0.7, conditions["lot_rate"]!!.jsonPrimitive.content.toDouble(), 1e-12)
        val json = measure(spec).toJson(emptyMap())
        assertEquals(RESULT_FORMAT, json["format"]!!.jsonPrimitive.content)
        val rows = (json["results"] as JsonArray).map { it.jsonObject }.associateBy { it["name"]!!.jsonPrimitive.content }
        assertEquals(0.7, rows.getValue("がむしゃら")["lot_rate"]!!.jsonPrimitive.content.toDouble(), 1e-12)
        assertTrue(rows.getValue("右回り○")["lot_rate"] == null)
        // 説明は短く、発動率をそろえたことを書く
        val definition = json["definition"]!!.jsonPrimitive.content
        assertTrue(definition.contains("そろえて"), definition)
        assertTrue(definition.length < 200, "説明が長い: ${definition.length} 文字")
    }
}
