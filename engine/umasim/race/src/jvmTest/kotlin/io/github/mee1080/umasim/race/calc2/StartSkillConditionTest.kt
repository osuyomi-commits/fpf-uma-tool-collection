/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-17 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】スタートのスキル（出遅れの倍率・加算を持つもの）が、発動条件を満たすときだけ効くことのテスト。
package io.github.mee1080.umasim.race.calc2

import io.github.mee1080.umasim.race.data.CourseCondition
import io.github.mee1080.umasim.race.data.FitRank
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data2.SkillData
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import io.github.mee1080.umasim.race.data2.skillData2
import io.github.mee1080.umasim.race.strength.triggered
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class StartSkillConditionTest {

    companion object {
        private val loaded by lazy { loadLocalSkillData() }

        // 荒磯好みの黄金船（条件: 稍重・重・不良。効果: 出遅れ +0.1 秒、パワー・スピード +80）
        private const val ARAISO = "100703211"

        // 巧妙なるギャンビット（1つ目の条件: 2000〜2500m・芝で出遅れ +0.1 秒。2つ目は1つ目の発動後に目標速度）
        private const val GAMBIT = "114501111"
    }

    private fun skill(id: String): SkillData {
        loaded
        return skillData2.first { it.id == id }
    }

    // 1レース走らせる。発動の抽選なし（ALL）なので、出遅れの乱数は引かず 0 から始まる
    private fun simulate(
        skills: List<SkillData>,
        condition: CourseCondition,
        location: Int = 10006,
        course: Int = 10606,
        seed: Long = 1L,
    ): RaceState {
        val setting = RaceSetting(
            umaStatus = UmaStatus(
                speed = 1500, stamina = 1200, power = 1000, guts = 700, wisdom = 1000, style = Style.SEN,
                distanceFit = FitRank.A, surfaceFit = FitRank.A, styleFit = FitRank.A, hasSkills = skills,
            ),
            track = Track(location, course, condition, 9),
            skillActivateAdjustment = SkillActivateAdjustment.ALL,
        )
        return RaceCalculator(SystemSetting(), Random(seed)).simulate(setting).second
    }

    // 良バ場では、荒磯好みの黄金船は出遅れもステータスも入らず、発動に数えない
    @Test
    fun testAraisoOnGoodHasNoEffect() {
        val state = simulate(listOf(skill(ARAISO)), CourseCondition.GOOD)
        assertEquals(0.0, state.simulation.startDelay, "良バ場で出遅れが入った")
        assertFalse(state.triggered(ARAISO), "良バ場で発動に数えた")
        assertTrue(state.setting.passiveBonus.skills.none { it.skill.id == ARAISO }, "良バ場でパッシブが入った")
        // （スキルなしのレースとは、スキルの抽選で乱数の引く数が変わるので、フレームまでは比べない）
    }

    // 稍重・重・不良では今までどおり、出遅れ +0.1 秒・パッシブ・スタートでの発動が入る
    @Test
    fun testAraisoOnWetGroundIsUnchanged() {
        listOf(CourseCondition.YAYAOMO, CourseCondition.OMO, CourseCondition.BAD).forEach { condition ->
            val state = simulate(listOf(skill(ARAISO)), condition)
            assertEquals(0.1, state.simulation.startDelay, 1e-12, "${condition.label} で出遅れ +0.1 秒が入らない")
            assertTrue(state.triggered(ARAISO), "${condition.label} で発動に数えない")
            assertTrue(state.simulation.frames.first().triggeredSkills.any { it.invoke.skill.id == ARAISO }, "${condition.label} でスタート時に発動しない")
            assertTrue(state.setting.passiveBonus.skills.any { it.skill.id == ARAISO }, "${condition.label} でパッシブが入らない")
        }
    }

    // 巧妙なるギャンビット: 東京芝2400 では出遅れ +0.1 秒と後の速度の両方、中山芝1200 ではどちらも入らない
    @Test
    fun testGambitChecksCourseDistance() {
        val inRange = simulate(listOf(skill(GAMBIT)), CourseCondition.GOOD, location = 10006, course = 10606)
        assertEquals(0.1, inRange.simulation.startDelay, 1e-12)
        val inRangeIndexes = inRange.simulation.frames.flatMap { it.triggeredSkills }
            .filter { it.invoke.skill.id == GAMBIT }.map { it.invoke.invoke.index }
        assertEquals(listOf(1, 2), inRangeIndexes.sorted())

        val outOfRange = simulate(listOf(skill(GAMBIT)), CourseCondition.GOOD, location = 10005, course = 10501)
        assertEquals(0.0, outOfRange.simulation.startDelay)
        assertFalse(outOfRange.triggered(GAMBIT))
    }
}
