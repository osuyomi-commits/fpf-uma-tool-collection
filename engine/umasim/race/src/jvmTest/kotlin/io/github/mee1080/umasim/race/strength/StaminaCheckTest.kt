/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-14 (not part of the original umasim).
 *
 * umasim is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * umasim is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with umasim.  If not, see <https://www.gnu.org/licenses/>.
 */
// 【派生版で追加】スタミナの計算（check_stamina）と、そのために足したエンジンの設定のテスト
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.calc2.FixedTemptation
import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.RaceState
import io.github.mee1080.umasim.race.calc2.SystemSetting
import io.github.mee1080.umasim.race.calc2.TemptationStart
import io.github.mee1080.umasim.race.calc2.Track
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.data.FitRank
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data.secondPerFrame
import io.github.mee1080.umasim.race.data2.getSkill
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.math.abs
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class StaminaCheckTest {

    companion object {
        private val loaded by lazy { loadLocalSkillData() }

        // 1フレームの秒数＋丸めの余裕
        private const val FRAME = secondPerFrame + 1e-9
    }

    // ---- エンジンの設定 ----

    // 中山芝2500m(内)・逃げ
    private fun setting(
        style: Style = Style.NIGE,
        styleFit: FitRank = FitRank.A,
        guts: Int = 1200,
        temptation: FixedTemptation? = null,
        skills: List<String> = emptyList(),
        debuffs: Map<DebuffType, Int> = emptyMap(),
    ): RaceSetting {
        loaded
        val base = RaceSetting(
            umaStatus = UmaStatus(
                speed = 1800, stamina = 1600, power = 1300, guts = guts, wisdom = 1300, style = style,
                distanceFit = FitRank.S, surfaceFit = FitRank.A, styleFit = styleFit, hasSkills = skills.map { getSkill(it) },
            ),
            track = Track(10005, 10506),
            positionKeepMode = PositionKeepMode.APPROXIMATE,
            fixedTemptation = temptation,
            splitRandom = true,
        )
        return base.copy(debuffCounts = base.debuffCounts + debuffs)
    }

    private fun race(setting: RaceSetting, seed: Long): RaceState = RaceCalculator(SystemSetting(), Random(seed)).simulate(setting).second

    // 体力の消費の倍率を、動いたフレームごとに出す（実際の消費 ÷ 補正なしの消費）。下り坂モード・ペースダウンのフレームは除く
    private fun consumeRates(state: RaceState): Map<Int, Double> {
        val frames = state.simulation.frames
        return (1 until frames.size - 1).mapNotNull { k ->
            val next = frames[k + 1]
            // スタートダッシュが終わるまで（基準の速度が違う）・回復やデバフが入ったフレームは見ない
            if (next.downSlopeMode || frames[k].triggeredDebuffs.isNotEmpty() || frames[k].startPosition !in 100.0..1600.0) return@mapNotNull null
            val plain = 20.0 * (next.speed - state.setting.baseSpeed + 12.0).let { it * it } / 144.0 *
                    state.setting.spConsumptionGroundCoef * secondPerFrame
            // frames[k] は frameElapsed = k-1 の移動
            k - 1 to -frames[k].consume / plain
        }.toMap()
    }

    // 位置取り争いの長さに脚質適性の係数が掛かる（賢さの補正と同じ係数 S 1.1 / A 1.0 / B 0.85 …）
    @Test
    fun testLeadCompetitionTimeFollowsStyleFit() {
        fun time(fit: FitRank) = race(setting(styleFit = fit), 1).setting.leadCompetitionTime
        // 根性 1200・絶好調 → 補正後 1248。適性 A は元の式のまま
        assertEquals(Math.sqrt(700.0 * 1248) * 0.012, time(FitRank.A), 1e-9)
        assertEquals(1.1, time(FitRank.S) / time(FitRank.A), 1e-9)
        assertEquals(0.85, time(FitRank.B) / time(FitRank.A), 1e-9)
        assertEquals(0.75, time(FitRank.C) / time(FitRank.A), 1e-9)
        // 実際に争っていたフレームの数も同じ比（1フレームの誤差まで）
        val frames = race(setting(styleFit = FitRank.S), 1).temptationFrames()
        assertTrue(abs(frames.leadCompetition * secondPerFrame - time(FitRank.S)) <= FRAME)
    }

    // 指定した長さちょうどで終わる（55% の抽選で短くならない）。始まりは区間 1〜8 の頭
    @Test
    fun testFixedTemptationLength() {
        val sections = mutableSetOf<Int>()
        STAMINA_TEMPTATION_SECONDS.forEach { seconds ->
            (1L..40L).forEach { seed ->
                val state = race(setting(temptation = FixedTemptation(seconds.toDouble())), seed)
                assertEquals(seconds * 15, state.temptationFrames().temptation, "$seconds 秒 seed=$seed")
                // 掛かりが始まったフレームの位置が、その区間の頭（1フレームで進む長さまで）
                val start = state.simulation.temptationModeStart!!
                val position = state.simulation.frames[start + 1].startPosition
                val section = state.getSection(position)
                assertTrue(section in 1..8, "区間 $section")
                assertTrue(position - (section - 1) * state.setting.sectionLength < 2.0, "区間の頭から離れている: $position")
                sections += section
            }
        }
        assertEquals((1..8).toSet(), sections)
    }

    // 0秒なら掛からない。12秒を超える指定は受けない
    @Test
    fun testZeroAndTooLongTemptation() {
        TemptationStart.entries.forEach { start ->
            (1L..40L).forEach { seed ->
                val state = race(setting(temptation = FixedTemptation(0.0, start)), seed)
                assertNull(state.simulation.temptationModeStart)
                assertEquals(0, state.temptationFrames().temptation)
            }
        }
        assertFailsWith<IllegalArgumentException> { FixedTemptation(12.1) }
        assertFailsWith<IllegalArgumentException> { FixedTemptation(-1.0) }
    }

    // 位置取り争いと同時: 同じフレームで始まり、重なった長さ = min(掛かり, 争い)。はみ出した分は掛かりだけで続く
    @Test
    fun testTemptationWithLeadCompetition() {
        // 根性 600 は争いが短く（約 8 秒）、9・12 秒の掛かりがはみ出す。脚質S・根性 1200 は約 12.3 秒で、はみ出さない
        listOf(600 to FitRank.A, 1200 to FitRank.S).forEach { (guts, fit) ->
            STAMINA_TEMPTATION_SECONDS.forEach { seconds ->
                val state = race(
                    setting(guts = guts, styleFit = fit, temptation = FixedTemptation(seconds.toDouble(), TemptationStart.LEAD_COMPETITION)), 3,
                )
                assertEquals(state.simulation.leadCompetitionStart, state.simulation.temptationModeStart)
                val frames = state.temptationFrames()
                assertEquals(seconds * 15, frames.temptation)
                val expected = minOf(seconds.toDouble(), state.setting.leadCompetitionTime)
                assertTrue(abs(frames.overlap * secondPerFrame - expected) <= FRAME, "重なり ${frames.overlap} フレーム・期待 $expected 秒")
            }
        }
    }

    // 体力の消費: 争いの最初のフレームから 3.6 倍（大逃げ 7.7 倍）、争いが先に終われば 1.6 倍、掛かりが終われば 1 倍
    @Test
    fun testConsumptionWhileBoth() {
        fun check(guts: Int, seconds: Double, skills: List<String>, both: Double) {
            // 大逃げスキルは賢さの抽選なしで効くが、ほかの抽選と同じ条件で見るため確定発動にする
            val state = race(
                setting(guts = guts, temptation = FixedTemptation(seconds, TemptationStart.LEAD_COMPETITION), skills = skills)
                    .copy(skillActivateAdjustment = SkillActivateAdjustment.YES), 5,
            )
            assertEquals(skills.isNotEmpty(), state.setting.oonige)
            val start = state.simulation.leadCompetitionStart!!
            val frames = state.temptationFrames()
            val rates = consumeRates(state)
            fun assertRate(expected: Double, range: IntRange) {
                val found = range.mapNotNull { rates[it] }
                assertTrue(found.isNotEmpty(), "調べるフレームがない: $range")
                found.forEach { assertEquals(expected, it, 1e-6) }
            }
            assertNotNull(rates[start], "争いの最初のフレームが調べられていない")
            assertRate(both, start..start)
            assertRate(both, start until start + frames.overlap)
            // はみ出した分は掛かりだけ（1.6 倍）
            assertTrue(frames.temptation > frames.overlap)
            assertRate(1.6, start + frames.overlap until start + frames.temptation)
            // どちらも終わったあと
            assertRate(1.0, start + frames.temptation..start + frames.temptation + 10)
        }
        check(600, 12.0, emptyList(), 3.6)
        check(600, 12.0, listOf("大逃げ"), 7.7)
    }

    // 争いと同時に始める指定は、争いが起きない作戦では掛からない
    @Test
    fun testLeadCompetitionStartNeedsNige() {
        val state = race(setting(style = Style.SEN, temptation = FixedTemptation(6.0, TemptationStart.LEAD_COMPETITION)), 1)
        assertNull(state.simulation.leadCompetitionStart)
        assertNull(state.simulation.temptationModeStart)
    }

    // 掛かりの始まりのデバフ（トリック）は、指定した掛かりでも元と同じ（中盤で始まったときだけ）に受ける
    @Test
    fun testTemptationDebuff() {
        val results = (1L..60L).map { seed ->
            val state = race(setting(temptation = FixedTemptation(3.0), debuffs = mapOf(DebuffType.Trick to 2)), seed)
            val start = state.simulation.temptationModeStart!!
            val section = state.getSection(state.simulation.frames[start + 1].startPosition)
            section to state.simulation.frames.sumOf { frame -> frame.triggeredDebuffs.count { it == DebuffType.Trick } }
        }
        // 区間 1〜4 は序盤、5〜8 は中盤
        results.forEach { (section, count) -> if (section != 5) assertEquals(if (section > 5) 2 else 0, count, "区間 $section") }
        assertTrue(results.any { it.first > 5 } && results.any { it.first < 5 })
        // 争いと同時（序盤）では受けない
        val lead = race(
            setting(temptation = FixedTemptation(3.0, TemptationStart.LEAD_COMPETITION), debuffs = mapOf(DebuffType.Trick to 2)), 1,
        )
        assertTrue(lead.simulation.frames.all { it.triggeredDebuffs.isEmpty() })
    }

    // 仮想ペースメーカーには引き継がない
    @Test
    fun testVirtualLeaderDoesNotInherit() {
        val base = setting(style = Style.SASI, temptation = FixedTemptation(12.0)).copy(positionKeepMode = PositionKeepMode.VIRTUAL, positionKeepRate = 50)
        val state = race(base, 1)
        assertNotNull(state.setting.fixedTemptation)
        assertNull(state.paceMaker!!.setting.fixedTemptation)
        // 走者の指定を変えても、ペースメーカーの走りは変わらない
        fun paceMaker(setting: RaceSetting) = race(setting, 1).paceMaker!!.simulation.frames.map { it.speed to it.sp }
        val other = paceMaker(base.copy(fixedTemptation = null))
        val same = paceMaker(base)
        val length = minOf(other.size, same.size)
        assertEquals(other.take(length), same.take(length))
    }

    // 同じ種なら、元どおりに掛かった回と、区間の頭から掛かる指定の回は、同じフレームで掛かり始める
    @Test
    fun testSameSectionAsNatural() {
        var tempted = 0
        (1L..200L).forEach { seed ->
            val natural = race(setting(), seed).simulation.temptationModeStart ?: return@forEach
            tempted++
            assertEquals(natural, race(setting(temptation = FixedTemptation(3.0)), seed).simulation.temptationModeStart)
        }
        assertTrue(tempted > 0)
    }

    // スタミナデバフの合計（%）: 指定した割合だけ、中盤で1回減る。0 なら何も変わらない
    @Test
    fun testStaminaDrain() {
        // 減ったのと同じフレームで持久力温存に入ると、位置取り調整の消費の分も差に混ざるので、温存に入らないだけのスタミナにする
        val base = setting(temptation = FixedTemptation(0.0)).let { it.copy(umaStatus = it.umaStatus.copy(stamina = 4000)) }
        (1L..20L).forEach { seed ->
            val none = race(base, seed)
            val drained = race(base.copy(staminaDrainPercent = 6.0), seed)
            // 途中までは同じレースなので、持久力の差が初めて出たフレームを見る
            val k = none.simulation.frames.zip(drained.simulation.frames).indexOfFirst { (a, b) -> abs(a.sp - b.sp) > 1e-6 }
            assertTrue(k > 0)
            val diff = none.simulation.frames[k].sp - drained.simulation.frames[k].sp
            assertEquals(none.setting.spMax * 0.06, diff, 1e-6)
            val (from, to) = base.getPhaseStartEnd(1)
            assertTrue(drained.simulation.frames[k].startPosition in from..(to + 5.0))
        }
        assertEquals(0.0, RaceSetting().staminaDrainPercent)
        // ペースメーカーは受けない
        val virtual = base.copy(positionKeepMode = PositionKeepMode.VIRTUAL, staminaDrainPercent = 6.0)
        assertNull(race(virtual, 1).paceMaker!!.simulation.staminaDrainPosition)
    }

    // ---- スタミナの計算 ----

    private fun request(
        style: String = "逃げ", stamina: String = "[1600]", count: Int = 100, skills: List<String> = emptyList(), extra: String = "",
        fixed: Boolean = true,
    ): StaminaSpec {
        loaded
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1800, "stamina": 1500, "power": 1300, "guts": 1200, "wisdom": 1300,
                      "style": "$style", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
              "control_skills": ${skills.joinToString(",", "[", "]") { "\"$it\"" }},
              "stamina_values": $stamina,
              "count": $count,
              "fixed_temptation": $fixed,
              "position_keep": {"mode": "APPROXIMATE"}
              $extra
            }
        """.trimIndent()
        return parseStaminaRequest(Json.parseToJsonElement(text).jsonObject)
    }

    private fun check(spec: StaminaSpec, threads: Int = 2) = runBlocking { checkStamina(spec, threads) }

    private fun StaminaValueResult.of(id: String) = scenarios.first { it.scenario.id == id }

    // 既定: 抽選あり・回数 10000・スタミナはウマ娘の値・乱数は分ける・発動位置は分位にしない
    @Test
    fun testDefaults() {
        val spec = request(stamina = "null", count = 100)
        assertEquals(listOf(1500), spec.staminaValues)
        assertEquals(SkillActivateAdjustment.NONE, spec.measure.skillActivateAdjustment)
        val setting = spec.setting(1500, spec.scenarios.first())
        assertTrue(setting.splitRandom)
        assertNull(setting.activationRate)
        assertNull(setting.fixedTemptation)
        // エンジンの既定では、足した設定はどれも切れている
        assertNull(RaceSetting().fixedTemptation)
        assertEquals(false, RaceSetting().splitRandom)
        // 抽選の指定は変えられる
        assertEquals(SkillActivateAdjustment.YES, request(extra = """, "skill_activate_adjustment": "YES"""").measure.skillActivateAdjustment)
    }

    // 入力の誤り
    @Test
    fun testInputErrors() {
        assertFailsWith<InputException> { request(extra = """, "target_skills": ["右回り○"]""") }
        assertFailsWith<InputException> { request(extra = """, "hp_consumption": false""") }
        // 知らない項目（書き間違い）は黙って無視しない
        assertFailsWith<InputException> { request(extra = """, "base_seed": 777""") }
        assertFailsWith<InputException> { request(stamina = "[]") }
        assertFailsWith<InputException> { request(stamina = "[0]") }
        assertFailsWith<InputException> { request(count = 0) }
        assertFailsWith<InputException> { request(extra = """, "debuffs": {"ないデバフ": 1}""") }
        // 短距離だけのデバフは中山2500では使えない
        assertFailsWith<InputException> { request(extra = """, "debuffs": {"逃亡禁止令": 1}""") }
        assertEquals(mapOf(DebuffType.StaminaEater to 2), request(extra = """, "debuffs": {"スタミナイーター": 2, "けん制": 0}""").debuffs)
    }

    // スタミナデバフの合計の想定を並べて比べる
    @Test
    fun testDebuffPercents() {
        assertEquals(listOf(0.0), request().debuffPercents)
        assertFailsWith<InputException> { request(extra = """, "debuff_percents": []""") }
        assertFailsWith<InputException> { request(extra = """, "debuff_percents": [101]""") }
        assertFailsWith<InputException> { request(extra = """, "debuff_percents": 6""") }
        val spec = request(stamina = "[1400, 1600]", count = 100, extra = """, "debuff_percents": [0, 9]""")
        val outcome = check(spec)
        assertEquals(listOf(1400 to 0.0, 1400 to 9.0, 1600 to 0.0, 1600 to 9.0), outcome.results.map { it.stamina to it.debuffPercent })
        // 0% は、指定しないときと同じ結果
        val plain = check(request(stamina = "[1400, 1600]", count = 100))
        assertEquals(plain.results[0].of("natural").meanTime, outcome.results[0].of("natural").meanTime)
        // 受けたほうが、最大スパートできる回は増えない
        assertTrue(outcome.results[1].of("temptation_9s").maxSpurt.count <= outcome.results[0].of("temptation_9s").maxSpurt.count)
        assertEquals(spec.totalRaces, 2 * plain.spec.totalRaces)
    }

    // 逃げでは 10 の状況、先行では位置取り争いと同時の4つを出さず、わけを書く
    @Test
    fun testScenarios() {
        val nige = check(request(count = 10))
        assertEquals(10, nige.results.single().scenarios.size)
        val sen = check(request(style = "先行", count = 10))
        assertEquals(6, sen.results.single().scenarios.size)
        val json = sen.toJson(emptyMap())
        val skipped = json["skipped_scenarios"]!!.jsonArray
        assertEquals(4, skipped.size)
        assertTrue(skipped.all { it.jsonObject["reason"]!!.jsonPrimitive.content.contains("逃げ") })
        assertEquals(0, nige.toJson(emptyMap())["skipped_scenarios"]!!.jsonArray.size)
    }

    // 掛かりの長さを決めた状況は、既定では調べない。「元と同じ」の結果は、足しても足さなくても同じ
    @Test
    fun testWithoutFixedTemptation() {
        val text = """{"course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
            "uma": {"speed": 1800, "stamina": 1500, "power": 1300, "guts": 1200, "wisdom": 1300, "style": "先行", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"}, "position_keep": {"mode": "APPROXIMATE"}}"""
        loaded
        assertEquals(false, parseStaminaRequest(Json.parseToJsonElement(text).jsonObject).fixedTemptation)
        val spec = request(count = 50, fixed = false)
        assertEquals(listOf("natural"), spec.scenarios.map { it.id })
        assertEquals(50 * 2, spec.totalRaces)
        assertEquals(0, spec.skippedScenarios.size)
        assertEquals(check(request(count = 50)).results.single().of("natural").meanTime, check(spec).results.single().of("natural").meanTime)
        assertFailsWith<InputException> { request(extra = """, "fixed_temptation": "3"""") }
    }

    // 分布: 回数の合計・平均・分位・割合が、元のタイムと合う
    @Test
    fun testDistribution() {
        val times = listOf(100.0, 100.05, 101.0, 103.0)
        val enough = listOf(100.0, 100.0, 100.0, 100.0)
        val d = StaminaDistribution(times, enough)
        assertEquals(mapOf(5000 to 1, 5002 to 1, 5050 to 1, 5150 to 1), d.time.counts)
        assertEquals(mapOf(5000 to 4), d.enoughTime.counts)
        assertEquals(mapOf(0.1 to 2, 0.5 to 2, 1.0 to 2, 2.0 to 1), d.lossAtLeast.mapValues { it.value.count })
        assertEquals(0.05, d.lossQuantiles.getValue(0.5), 1e-9)
        assertEquals(3.0, d.lossQuantiles.getValue(0.9), 1e-9)

        val outcome = check(request(stamina = "[1000, 1600]", count = 80, fixed = false))
        outcome.results.forEach { value ->
            val r = value.scenarios.single()
            listOf(r.distribution.time, r.distribution.enoughTime, r.distribution.loss).forEach { assertEquals(80, it.counts.values.sum()) }
            // 刻みの真ん中で出した平均が、元の平均と刻みの半分以内で合う
            val mean = r.distribution.loss.counts.entries.sumOf { (bin, n) -> (bin + 0.5) * HISTOGRAM_WIDTH * n } / 80
            assertEquals(r.timeLossAll.mean, mean, HISTOGRAM_WIDTH / 2 + 1e-9)
        }
        val cases = outcome.chartJson()["cases"]!!.jsonArray
        assertEquals(2, cases.size)
        assertTrue(cases.all { "time" in it.jsonObject && "enough_time" in it.jsonObject && "loss" in it.jsonObject })
    }

    // 体力が足りないときのスパートの候補: 元の計算では負の距離の候補が選ばれることがあり、切り替えると無くなる
    @Test
    fun testDropSlowSpurtCandidates() {
        val spec = request(stamina = "[900]", count = 200, fixed = false)
        val base = spec.setting(900, spec.scenarios.single(), 6.0)
        fun negatives(drop: Boolean) = (0 until 200).count { i ->
            val (_, state) = RaceCalculator(spec.measure.system, Random(i)).simulate(base.copy(dropSlowSpurtCandidates = drop))
            state.simulation.spurtParameters!!.distance < 0.0
        }
        assertTrue(negatives(false) > 0)
        assertEquals(0, negatives(true))
    }

    // スタミナの計算の既定は元の不具合を外す。original_spurt_choice=true なら元と同じ選び方に戻る
    @Test
    fun testOriginalSpurtChoice() {
        val spec = request(count = 50, fixed = false)
        assertEquals(false, spec.originalSpurtChoice)
        assertTrue(spec.setting(1600, spec.scenarios.single()).dropSlowSpurtCandidates)
        val original = request(count = 50, fixed = false, extra = ""","original_spurt_choice": true""")
        assertEquals(true, original.originalSpurtChoice)
        assertEquals(false, original.setting(1600, original.scenarios.single()).dropSlowSpurtCandidates)
        // 結果の条件にも書く
        assertEquals("true", original.conditionsJson(1)["original_spurt_choice"].toString())
    }

    // 掛かった秒数・争いの秒数・重なった秒数
    @Test
    fun testSeconds() {
        val result = check(request(count = 30)).results.single()
        assertEquals(0.0, result.of("none").temptationSeconds)
        val lead = result.of("none").leadCompetitionSeconds
        STAMINA_TEMPTATION_SECONDS.forEach { seconds ->
            assertEquals(seconds.toDouble(), result.of("temptation_${seconds}s").temptationSeconds, 1e-9)
            val both = result.of("temptation_${seconds}s_with_lead_competition")
            assertEquals(seconds.toDouble(), both.temptationSeconds, 1e-9)
            assertEquals(minOf(seconds.toDouble(), lead), both.overlapSeconds, 1e-9)
        }
        // 根性 1200・脚質A の争いは約 11.2 秒なので、12 秒の掛かりは全部は重ならない
        assertTrue(result.of("temptation_12s_with_lead_competition").overlapSeconds < 12.0)
    }

    // 体力が減らない側: 最大スパート率 100%・温存 0%。掛かりの長さを変えても同じレースになる（使い回しの根拠）
    @Test
    fun testEnoughHpSide() {
        val spec = request(stamina = "[900]", count = 60, skills = listOf("円弧のマエストロ", "直線巧者", "末脚"))
        val result = check(spec).results.single()
        result.scenarios.forEach {
            assertEquals(1.0, it.enoughHpMaxSpurt.rate, it.scenario.id)
            assertEquals(0.0, it.enoughHpStaminaKeep.rate, it.scenario.id)
            // 体力が足りないので、足りない側のほうが遅い
            assertTrue(it.timeLossAll.mean > 0.0, it.scenario.id)
            assertTrue(it.maxSpurt.rate < 1.0, it.scenario.id)
            assertEquals(it.n - it.maxSpurt.count, it.timeLossWithoutMaxSpurt!!.n)
        }
        spec.scenarios.filter { it.temptation != null && it.temptation.frames > 0 }.groupBy { it.enoughHpGroup }.values.forEach { group ->
            assertEquals(4, group.size)
            (1L..20L).forEach { seed ->
                val times = group.map {
                    RaceCalculator(SystemSetting(), Random(seed)).simulate(spec.setting(900, it).copy(noHpConsumption = true)).first.raceTime
                }
                assertEquals(1, times.toSet().size, "${group.first().enoughHpGroup} seed=$seed")
            }
        }
    }

    // 体力が十分多ければ、タイム差はちょうど 0（同じ種で同じレースになる）。遅れの内訳は null
    @Test
    fun testNoLossWithPlentyOfStamina() {
        check(request(stamina = "[9999]", count = 60, skills = listOf("直線巧者", "末脚"))).results.single().scenarios.forEach {
            assertEquals(1.0, it.maxSpurt.rate, it.scenario.id)
            assertEquals(0.0, it.timeLossAll.mean, 1e-9, it.scenario.id)
            assertNull(it.timeLossWithoutMaxSpurt)
        }
        val json = check(request(stamina = "[9999]", count = 5)).toJson(emptyMap())
        val scenario = json["results"]!!.jsonArray[0].jsonObject["scenarios"]!!.jsonArray[0].jsonObject
        assertEquals(JsonNull, scenario["time_loss_without_max_spurt"])
    }

    // スタミナを増やすと最大スパート率がおおむね上がる。掛かりが長いほど、おおむね下がる
    @Test
    fun testMaxSpurtRateFollowsStamina() {
        val outcome = check(request(stamina = "[900, 1100, 1300]", count = 200))
        val (low, middle, high) = outcome.results
        val ids = listOf("natural", "none", "temptation_6s", "temptation_6s_with_lead_competition")
        ids.forEach { id ->
            assertTrue(low.of(id).maxSpurt.rate <= middle.of(id).maxSpurt.rate + 0.05, id)
            assertTrue(middle.of(id).maxSpurt.rate <= high.of(id).maxSpurt.rate + 0.05, id)
        }
        assertTrue(ids.any { low.of(it).maxSpurt.rate + 0.2 < high.of(it).maxSpurt.rate })
        outcome.results.forEach {
            assertTrue(it.of("temptation_12s").maxSpurt.rate <= it.of("none").maxSpurt.rate + 0.05)
            assertTrue(it.of("temptation_12s_with_lead_competition").maxSpurt.rate <= it.of("temptation_12s").maxSpurt.rate + 0.05)
        }
    }

    // 同じ種なら、並列の数が違っても結果が同じ。種を変えると変わる
    @Test
    fun testDeterministic() {
        fun results(threads: Int, seed: Int) = check(
            request(stamina = "[1200, 1400]", count = 120, skills = listOf("直線巧者", "末脚"), extra = """, "seed": $seed"""), threads,
        ).toJson(emptyMap())["results"]
        assertEquals(results(1, 1), results(4, 1))
        assertTrue(results(2, 1) != results(2, 2))
    }

    // 見込みのレース数 = スタミナの値 × 回数 ×（状況 10 ＋ 体力が減らない側の始まり方 4）。表は状況ごとに1行
    @Test
    fun testTotalRacesAndCsv() {
        val spec = request(stamina = "[1200, 1400]", count = 10)
        assertEquals(2 * 10 * (10 + 4), spec.totalRaces)
        assertEquals(10 * (6 + 3), request(style = "差し", count = 10).totalRaces)
        val lines = check(spec).toCsv().trim().lines()
        assertEquals(1 + 2 * 10, lines.size)
        assertEquals(1, lines.map { line -> line.count { it == ',' } }.toSet().size)
    }

    // Wilson の信頼区間（0 と 100% でも幅が出る）
    @Test
    fun testWilson() {
        val (low, high) = wilson95(50, 100)
        assertEquals(0.4038, low, 1e-3)
        assertEquals(0.5962, high, 1e-3)
        assertEquals(1.0, wilson95(100, 100).second, 1e-12)
        assertEquals(0.9630, wilson95(100, 100).first, 1e-3)
        assertEquals(0.0, wilson95(0, 100).first, 1e-12)
    }
}
