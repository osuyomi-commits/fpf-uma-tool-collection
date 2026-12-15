/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】乱数の注入・分位の指定・体力の opt-in のテスト。
package io.github.mee1080.umasim.race.calc2

import io.github.mee1080.umasim.race.data.FitRank
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data2.getSkill
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlin.math.abs
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotEquals
import kotlin.test.assertTrue

class RaceRandomTest {

    companion object {
        // skill_data.txt は ../data/ から読む（upstream の loadLocalSkillData と同じ）
        private val loaded by lazy { loadLocalSkillData() }
    }

    // 中山芝2500m(内)・差し・いろいろな乱数を使うスキルつき。仮想ペースメーカーあり
    private fun sampleSetting(
        adjustment: SkillActivateAdjustment = SkillActivateAdjustment.NONE,
        activationRate: Double? = null,
        noHp: Boolean = false,
    ): RaceSetting {
        loaded
        val skills = listOf("直線巧者", "コーナー巧者○", "差し切り体勢", "迅速果断", "右回り○", "好転一息", "末脚").map { getSkill(it) }
        return RaceSetting(
            umaStatus = UmaStatus(
                speed = 1600, stamina = 1000, power = 1100, guts = 800, wisdom = 1100,
                style = Style.SASI, distanceFit = FitRank.S, surfaceFit = FitRank.A, styleFit = FitRank.A,
                hasSkills = skills,
            ),
            track = Track(10005, 10506),
            skillActivateAdjustment = adjustment,
            positionKeepMode = PositionKeepMode.VIRTUAL,
            positionKeepRate = 50,
            virtualLeader = UmaStatus(style = Style.NIGE, hasSkills = listOf(getSkill("直線巧者"))),
            activationRate = activationRate,
            noHpConsumption = noHp,
        )
    }

    // レースの経過を比べるための指紋（全フレームの速度・持久力・位置・レーン・発動したスキル）
    private fun fingerprint(state: RaceState): List<Any> {
        return state.simulation.frames.map { frame ->
            listOf(
                frame.speed, frame.sp, frame.startPosition, frame.currentLane,
                frame.triggeredSkills.map { it.invoke.skill.id },
            )
        }
    }

    @Test
    fun testSeededRunsAreIdentical() {
        val setting = sampleSetting()
        val (result1, state1) = RaceCalculator(SystemSetting(), Random(12345)).simulate(setting)
        val (result2, state2) = RaceCalculator(SystemSetting(), Random(12345)).simulate(setting)
        assertEquals(result1, result2)
        assertEquals(fingerprint(state1), fingerprint(state2))
        // 種を変えると（少なくともタイムは）変わる
        val (result3, _) = RaceCalculator(SystemSetting(), Random(54321)).simulate(setting)
        assertNotEquals(result1.raceTime, result3.raceTime)
    }

    @Test
    fun testSeededRunsAreIdenticalWithActivationRate() {
        val setting = sampleSetting(activationRate = 0.3)
        val (result1, state1) = RaceCalculator(SystemSetting(), Random(7)).simulate(setting)
        val (result2, state2) = RaceCalculator(SystemSetting(), Random(7)).simulate(setting)
        assertEquals(result1, result2)
        assertEquals(fingerprint(state1), fingerprint(state2))
    }

    // 共有モード（activationRate=null）では、乱数は渡した Random 1本からだけ取る（グローバルな Random.Default を使わない）。
    // 呼ぶ順番が upstream と同じことは、各呼び出しの Random を同じ1本に差し替えただけであることで保っている（RaceRandom.shared）
    @Test
    fun testSharedModeDrawsOnlyFromInjectedRandom() {
        val counting = CountingRandom(Random(99))
        RaceCalculator(SystemSetting(), counting).simulate(sampleSetting())
        assertTrue(counting.count > 0, "注入した Random が使われていない")
        // 同じ種なら同じ回数だけ引く
        val counting2 = CountingRandom(Random(99))
        RaceCalculator(SystemSetting(), counting2).simulate(sampleSetting())
        assertEquals(counting.count, counting2.count)
    }

    // 分割モード（activationRate あり）では、注入した Random からは種を1つ取るだけ
    @Test
    fun testSplitModeDrawsSeedOnce() {
        val counting = CountingRandom(Random(99))
        RaceCalculator(SystemSetting(), counting).simulate(sampleSetting(activationRate = 0.5))
        assertEquals(2, counting.count) // nextLong() は nextInt 2回分
    }

    // 既定（Random.Default・activationRate=null・noHp=false）でも従来どおり走る
    @Test
    fun testDefaultStillRuns() {
        val (result, state) = RaceCalculator(SystemSetting()).simulate(sampleSetting())
        assertTrue(result.raceTime > 100.0)
        assertTrue(state.simulation.frames.isNotEmpty())
    }

    // 体力の opt-in: 持久力が減らない
    @Test
    fun testNoHpConsumption() {
        val (result, state) = RaceCalculator(SystemSetting(), Random(1)).simulate(sampleSetting(noHp = true))
        // 回復スキルは「足してから上限を超えた分を引く」ので、浮動小数の丸めの分だけずれうる
        assertTrue(abs(result.goalSp - state.setting.spMax) < 1e-6)
        assertTrue(state.simulation.frames.all { it.sp >= state.setting.spMax - 1e-6 })
        val (normal, _) = RaceCalculator(SystemSetting(), Random(1)).simulate(sampleSetting(noHp = false))
        assertTrue(normal.goalSp < result.goalSp)
    }

    // 分位を変えると、位置がランダムなスキルの発動位置が単調に後ろへずれる
    @Test
    fun testActivationRateMovesPosition() {
        fun triggerPosition(rate: Double): Double {
            val (_, state) = RaceCalculator(SystemSetting(), Random(3)).simulate(
                sampleSetting(adjustment = SkillActivateAdjustment.ALL, activationRate = rate)
            )
            val frame = state.simulation.frames.first { frame ->
                frame.triggeredSkills.any { it.invoke.skill.name == "直線巧者" }
            }
            return frame.startPosition
        }

        val positions = listOf(0.05, 0.35, 0.65, 0.95).map { triggerPosition(it) }
        assertEquals(positions.sorted(), positions)
        assertTrue(positions.first() < positions.last())
    }

    @Test
    fun testHasRandomPosition() {
        loaded
        assertTrue(getSkill("直線巧者").hasRandomPosition())
        assertTrue(getSkill("コーナー巧者○").hasRandomPosition())
        assertTrue(!getSkill("右回り○").hasRandomPosition())
        assertTrue(!getSkill("好転一息").hasRandomPosition())
    }
}

/** 引いた回数を数える Random（値は中の Random と同じ） */
private class CountingRandom(private val inner: Random) : Random() {
    var count = 0
        private set

    override fun nextBits(bitCount: Int): Int {
        count++
        return inner.nextBits(bitCount)
    }
}
