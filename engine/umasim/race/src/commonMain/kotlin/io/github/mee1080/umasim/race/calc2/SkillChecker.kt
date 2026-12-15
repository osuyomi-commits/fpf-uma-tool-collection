/*
 * Copyright 2023 mee1080
 *
 * This file is part of umasim.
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
// Modified by osuyomi-commits on 2026-12-11, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】発動位置を分位で決められるようにし、乱数を渡せるようにした。変更の一覧は CHANGES.md
/*
 * This file was ported from uma-clock-emu by Romulus Urakagi Tsai(@urakagi)
 * https://github.com/urakagi/uma-clock-emu
 */
package io.github.mee1080.umasim.race.calc2

import io.github.mee1080.umasim.race.data.Corner
import io.github.mee1080.umasim.race.data.RandomPosition
import io.github.mee1080.umasim.race.data.horseLane
import io.github.mee1080.umasim.race.data2.SkillCondition
import io.github.mee1080.umasim.race.data2.SkillData
import io.github.mee1080.umasim.race.data2.approximateTypeToState
import io.github.mee1080.umasim.race.data2.ignoreConditions
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt
import kotlin.random.Random

// 【派生版で変更】このスキルの条件を作るときに使う乱数 random を受け取る（既定は upstream と同じ Random.Default）
class CalculatedConditions(
    val random: Random = Random.Default,
) {
    val calculatedAreas: MutableMap<String, List<RandomEntry>> = mutableMapOf()
    val sharedLot: Int = random.nextInt(100)
}

fun checkCondition(
    skill: SkillData,
    conditions: List<List<SkillCondition>>,
    setting: RaceSetting,
    calculatedConditions: CalculatedConditions,
): RaceState.() -> Boolean {
    val checks = conditions.map { andConditions ->
        andConditions.mapNotNull { checkCondition(skill, it, setting, calculatedConditions) }
    }
    if (checks.isEmpty()) return { true }
    return {
        checks.any { andConditions ->
            andConditions.all { it.invoke(this) }
        }
    }
}

private fun checkCondition(
    skill: SkillData,
    condition: SkillCondition,
    baseSetting: RaceSetting,
    calculatedConditions: CalculatedConditions,
): (RaceState.() -> Boolean)? {
    val calculatedAreas = calculatedConditions.calculatedAreas
    // 【派生版で追加】発動位置・抽選に使う乱数（このスキル用）
    val random = calculatedConditions.random
    return when (condition.type) {
        "motivation" -> condition.preChecked(baseSetting.umaStatus.condition.value)
        "hp_per" -> condition.checkInRace { (simulation.sp / setting.spMax * 100).toInt() }
        "activate_count_heal" -> condition.checkInRace { simulation.healTriggerCount }
        "activate_count_all" -> condition.checkInRace { simulation.skillTriggerCount.total }
        "activate_count_start" -> condition.checkInRace { simulation.skillTriggerCount.inPhase[0]!! }
        "activate_count_later_half" -> condition.checkInRace { simulation.skillTriggerCount.inLaterHalf }
        "activate_count_middle" -> condition.checkInRace { simulation.skillTriggerCount.inPhase[1]!! }
        "activate_count_end_after" -> condition.checkInRace { simulation.skillTriggerCount.inAfterPhase2 }

        "accumulatetime" -> condition.checkInRace { simulation.currentTime.toInt() }
        "straight_front_type" -> condition.checkInRace { getStraightFrontType() }
        "is_goodstart" -> condition.checkInRace { if (simulation.startDelay <= 0.05) 1 else 0 }
        "is_badstart" -> condition.checkInRace { if (simulation.startDelay >= 0.08) 1 else 0 }
        "temptation_count" -> condition.checkInRace { if (simulation.hasTemptation) 1 else 0 }
        "remain_distance" -> condition.checkInRace { (baseSetting.courseLength - simulation.startPosition).toInt() }
        "distance_rate_after_random" -> condition.withAssert("==") {
            checkInRandom(calculatedAreas, condition.type + value) { baseSetting.initIntervalRandom(value * 0.01, 1.0, random) }
        }

        "corner_random" -> condition.withAssert("==") {
            checkInRandom(calculatedAreas, condition.type + value) { baseSetting.initCornerRandom(value, random) }
        }

        "all_corner_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initAllCornerRandom(random) }
        }

        "slope" -> condition.checkInRace { getSlopeInt() }

        "up_slope_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initSlopeRandom(up = true, random) }
        }

        "up_slope_random_later_half" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initSlopeRandomLaterHalf(up = true, random) }
        }

        "down_slope_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initSlopeRandom(up = false, random) }
        }

        "down_slope_random_later_half" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initSlopeRandomLaterHalf(up = false, random) }
        }

        "running_style" -> condition.preChecked(baseSetting.basicRunningStyle.value)
        "rotation" -> condition.preChecked(baseSetting.trackDetail.turn)
        "ground_type" -> condition.preChecked(baseSetting.trackDetail.surface)
        "ground_condition" -> condition.preChecked(baseSetting.track.surfaceCondition)
        "distance_type" -> condition.preChecked(baseSetting.trackDetail.distanceType)
        "track_id" -> condition.preChecked(baseSetting.trackDetail.raceTrackId)
        "is_dirtgrade" -> condition.preChecked(if (baseSetting.trackDetail.isDirtGrade) 1 else 0)
        "is_basis_distance" -> condition.preChecked(baseSetting.trackDetail.isBasisDistance)
        "distance_rate" -> condition.checkInRace { (simulation.position * 100.0 / baseSetting.courseLength).toInt() }
        "is_abroad" -> condition.preChecked(if (baseSetting.track.location >= 10200) 1 else 0)

        "phase_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseRandom(condition.value, random = random)
        }

        "phase_firsthalf" -> condition.checkInRace {
            val (start, end) = setting.getPhaseStartEnd(currentPhase)
            if (simulation.startPosition < (start + end) / 2) currentPhase else -1
        }

        "phase_firsthalf_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseRandom(condition.value, 0.0 to 0.5, random)
        }

        "phase_firstquarter_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseRandom(condition.value, 0.0 to 0.25, random)
        }

        "phase_laterhalf" -> condition.checkInRace {
            val (start, end) = setting.getPhaseStartEnd(currentPhase)
            if (simulation.startPosition >= (start + end) / 2) currentPhase else -1
        }

        "phase_laterhalf_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseRandom(condition.value, 0.5 to 1.0, random)
        }

        "phase_straight_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseStraightRandom(condition.value, 0.0 to 1.0, random)
        }

        "phase_first_half_straight_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseStraightRandom(condition.value, 0.0 to 0.5, random)
        }

        "phase_latter_half_straight_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseStraightRandom(condition.value, 0.5 to 1.0, random)
        }

        "phase_corner_random" -> checkInRandom(calculatedAreas, condition.type + condition.value) {
            baseSetting.initPhaseCornerRandom(condition.value, random)
        }

        "is_finalcorner_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initFinalCornerRandom(random) }
        }

        "is_finalstraight_random", "last_straight_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initFinalStraightRandom(random) }
        }

        "straight_random" -> condition.withAssert("==", 1) {
            checkInRandom(calculatedAreas, condition.type) { baseSetting.initStraightRandom(random) }
        }

        "is_last_straight" -> condition.withAssert("==", 1) {
            checkInRaceBool { isInFinalStraight() }
        }

        "phase" -> condition.checkInRace { currentPhase }

        "phase_firstquarter" -> {
            val (start, end) = baseSetting.getPhaseStartEnd(condition.value)
            val range = start..(start + (end - start) / 4.0)
            condition.checkInRaceBool { range.contains(simulation.position) }
        }

        "is_finalcorner" -> condition.checkInRaceBool { isAfterFinalCorner }

        "is_finalcorner_laterhalf" -> condition.withAssert("==", 1) {
            checkInRaceBool { isInFinalStraight() || isInFinalCorner(0.5 to 1.0) }
        }

        "corner" -> condition.checkInRace { cornerNumber }

        "is_activate_heal_skill" -> condition.withAssert("==", 1) {
            condition.checkInRaceBool {
                simulation.frames.last().triggeredSkills.any {
                    it.heal != null && it.heal > 0.0
                }
            }
        }

        "is_activate_any_skill" -> condition.withAssert("==", 1) {
            condition.checkInRaceBool { simulation.frames.last().triggeredSkills.isNotEmpty() }
        }

        "is_lastspurt" -> condition.checkInRaceBool { isInSpurt() }

        "lastspurt" -> condition.withAssert("==", 2) {
            { isInSpurt() && simulation.spurtParameters!!.speed == setting.maxSpurtSpeed }
        }

        "base_speed" -> condition.preChecked(baseSetting.umaStatus.speed)
        "base_stamina" -> condition.preChecked(baseSetting.umaStatus.stamina)
        "base_power" -> condition.preChecked(baseSetting.umaStatus.power)
        "base_guts" -> condition.preChecked(baseSetting.umaStatus.guts)
        "base_wiz" -> condition.preChecked(baseSetting.umaStatus.wisdom)
        "course_distance" -> condition.preChecked(baseSetting.courseLength)

        "succession_skill_count" -> condition.preChecked(
            baseSetting.umaStatus.hasSkills.count { it.rarity == "inherit" }
        )

        "random_lot" -> condition.withAssert("==") {
            val result = if (baseSetting.fixRandom) true else value > random.nextInt(100)
            return@withAssert { result }
        }

        "random_lot_shared" -> condition.withAssert("==") {
            val result = if (baseSetting.fixRandom) true else value > calculatedConditions.sharedLot
            return@withAssert { result }
        }

        "always" -> condition.withAssert("==", 1) { { true } }

        "is_last_straight_onetime" -> condition.withAssert("==", 1) {
            { isInFinalStraight() && !isInFinalStraight(simulation.startPosition) }
        }

//        "weather" -> condition.preChecked(baseSetting.weather)

        "is_move_lane" -> condition.checkSpecialState()

        "change_order_onetime" -> condition.checkSpecialState()

        "is_overtake" -> condition.checkSpecialState()

        "overtake_target_time" -> condition.checkSpecialState(-1)

        "compete_fight_count" -> condition.checkInRaceBool { simulation.competeFight }

        "blocked_front" -> condition.checkSpecialState()

        "blocked_front_continuetime" -> condition.checkSpecialState(-1)

        "blocked_side_continuetime" -> condition.checkSpecialState(-1)

        "infront_near_lane_time" -> condition.checkSpecialState(-1)

        "behind_near_lane_time" -> condition.checkSpecialState(-1)

        "behind_near_lane_time_set1" -> condition.checkSpecialState(-1)

        "near_count" -> condition.checkSpecialState()

        "near_infront_count" -> condition.checkSpecialState()

        "is_surrounded" -> condition.checkSpecialState()

        "temptation_opponent_count_behind" -> condition.checkSpecialState()

        "is_other_character_activate_advantage_skill",
        "is_popularity_top_character_activate_advantage_skill" -> condition.withAssert("==") {
            val key = "is_other_character_activate_advantage_skill${condition.value}"
            { (simulation.specialState[key] ?: 0) > 0 }
        }

        "change_order_up_middle" -> condition.checkSpecialState()

        "change_order_up_end_after" -> condition.checkSpecialState()

        "change_order_up_finalcorner_after" -> condition.checkSpecialState()

        "is_activate_other_skill_detail" -> condition.withAssert("==") {
            val targetId = skill.invokes.firstOrNull { it.index == condition.value }?.coolDownId ?: skill.id
            { simulation.coolDownMap.containsKey(targetId) }
        }

        "popularity" -> {
            { simulation.ignorePopularity || condition.check(setting.umaStatus.popularity) }
        }

        "post_number" -> condition.checkInRace { simulation.postNumber }

        "corner_count" -> condition.preChecked(baseSetting.trackDetail.corners.size)

        "furlong" -> condition.checkInRace { (simulation.startPosition / 200.0).toInt() }

        "is_used_skill_id" -> {
            { simulation.coolDownMap.containsKey(condition.value.toString()) }
        }

        "is_used_skill_id_with_detail_one" -> {
            { simulation.coolDownMap.containsKey(condition.value.toString()) }
        }

        "overtake_target_no_order_up_time" -> condition.checkSpecialState()

        "is_tight_track" -> condition.preChecked(baseSetting.trackDetail.tightTrack)

        "is_run_at_full_speed" -> condition.checkInRaceBool { simulation.fullSpurt }

        "run_at_full_speed_random" -> condition.checkInRaceBool {
            val position = simulation.fullSpurtRandomPosition[skill.id] ?: return@checkInRaceBool false
            simulation.startPosition >= position
        }

        else -> {
            if (!ignoreConditions.containsKey(condition.type)) {
                println("not supported condition: $condition")
            }
            null
        }
    }
}

private fun SkillCondition.withAssert(
    operator: String,
    value: Int? = null,
    check: SkillCondition.() -> (RaceState.() -> Boolean)
): RaceState.() -> Boolean {
    return if (this.operator != operator || (value != null && this.value != value)) {
        println("not supported : ${this.type} ${this.operator} ${this.value}")
        return { true }
    } else check()
}

private fun SkillCondition.preChecked(target: Int): RaceState.() -> Boolean {
    val result = check(target)
    return { result }
}

private fun SkillCondition.checkInRaceBool(target: RaceState.() -> Boolean): RaceState.() -> Boolean {
    return { check(if (target()) 1 else 0) }
}

private fun SkillCondition.checkInRace(target: RaceState.() -> Int): RaceState.() -> Boolean {
    return { check(target()) }
}

private inline fun checkInRandom(
    calculated: MutableMap<String, List<RandomEntry>>,
    key: String,
    calcAreas: () -> List<RandomEntry>,
): RaceState.() -> Boolean {
    val areas = calculated.getOrPut(key, calcAreas)
    return { areas.any { simulation.position in it } }
}

private fun SkillCondition.checkSpecialState(adjust: Int = 0): RaceState.() -> Boolean {
    val key = approximateTypeToState[type]
    return { check((simulation.specialState[key] ?: 0) + adjust) }
}

/**
 * 0: Not in straight
 * 1: In front of stand
 * 2: Opposite of stand
 */
private fun RaceState.getStraightFrontType(position: Double = simulation.position): Int {
    setting.trackDetail.straights.reversed().forEachIndexed { index, straight ->
        if (position >= straight.start && position <= straight.end) {
            return if (index % 2 == 0) 1 else 2
        }
    }
    return 0
}

class RandomEntry(start: Double, end: Double) : ClosedFloatingPointRange<Double> by start..end {
    override fun toString() = "$start..$endInclusive"
}

// 【派生版で変更】乱数 random を受け取る。activationRate があればその分位を使う（乱数は使わない）
private fun RaceSetting.chooseRandom(zoneStart: Double, zoneEnd: Double, random: Random): List<RandomEntry> {
    val rate = activationRate?.let { clampActivationRate(it) } ?: when (randomPosition) {
        RandomPosition.RANDOM -> random.nextDouble()
        RandomPosition.FASTEST -> 0.0
        RandomPosition.FAST -> 0.25
        RandomPosition.MIDDLE -> 0.5
        RandomPosition.SLOW -> 0.75
        RandomPosition.SLOWEST -> 0.98
    }

    val start = min(rate * (zoneEnd - zoneStart) + zoneStart, zoneEnd - 2.0)
    val end = min(start + 10.0, zoneEnd)
    return listOf(RandomEntry(start, end))
}

// 【派生版で変更】乱数 random を受け取る。activationRate があればその分位を使う（乱数は使わない）
private fun RaceSetting.chooseRandom(entries: List<Pair<Double, Double>>, random: Random): List<RandomEntry> {
    if (entries.isEmpty()) return emptyList()
    val total = entries.sumOf { it.second - it.first }
    val rate = activationRate?.let { clampActivationRate(it) } ?: when (randomPosition) {
        RandomPosition.RANDOM -> random.nextDouble()
        RandomPosition.FASTEST -> 0.0
        RandomPosition.FAST -> 0.25
        RandomPosition.MIDDLE -> 0.5
        RandomPosition.SLOW -> 0.75
        RandomPosition.SLOWEST -> 0.98
    }
    var startInArea = rate * total
    for (entry in entries) {
        if (startInArea < entry.second - entry.first) {
            val start = min(entry.first + startInArea, entry.second - 2.0)
            val end = min(start + 10.0, entry.second)
            return listOf(RandomEntry(start, end))
        }
        startInArea -= entry.second - entry.first
    }
    return emptyList()
}

private fun RaceSetting.initCornerRandom(value: Int, random: Random): List<RandomEntry> {
    val corners: MutableList<Corner?> = trackDetail.corners.takeLast(4).toMutableList()
    repeat(4 - corners.size) {
        corners.add(0, null)
    }
    val corner = corners.getOrNull(value - 1) ?: return emptyList()
    return chooseRandom(corner.start, corner.end, random)
}

private fun RaceSetting.initAllCornerRandom(random: Random): List<RandomEntry> {
    // 【派生版で追加】分位の指定があるときは、2回の抽選のうち早い方の位置の分布の分位で1か所に決める
    activationRate?.let { return allCornerRandomAtRate(clampActivationRate(it)) }
    val corners = trackDetail.corners.toMutableList()
    val triggers = mutableListOf<RandomEntry>()

    repeat(2) {
        if (corners.isEmpty()) {
            return@repeat
        }
        val i = random.nextInt(corners.size)
        val corner = corners[i]
        val trigger = logTrigger(corner.start, corner.start + corner.length, random)
        triggers.add(trigger)
    }
    triggers.sortBy { it.start }
    return triggers
}

// 【派生版で変更】乱数 random を受け取る
private fun logTrigger(min: Double, max: Double, random: Random): RandomEntry {
    val actualMax = max(min, max - 10.0)
    val start = min + random.nextDouble() * (actualMax - min)
    val end = start + 10.0
    return RandomEntry(start, end)
}

private fun RaceSetting.initStraightRandom(random: Random): List<RandomEntry> {
    val straights = trackDetail.straights
    // 【派生版で追加】分位の指定があるときは、直線を位置順に並べた混合分布の分位で決める
    activationRate?.let { rate ->
        return pickZoneAtRate(straights.map { it.start to it.end }, clampActivationRate(rate))
    }
    val straight = straights[random.nextInt(straights.size)]
    return chooseRandom(straight.start, straight.end, random)
}

private fun RaceSetting.initSlopeRandom(up: Boolean, random: Random): List<RandomEntry> {
    val slopes = trackDetail.slopes.filter { slope ->
        (slope.slope > 0 && up) || (slope.slope < 0 && !up)
    }
    // 【派生版で追加】分位の指定があるときは、坂を位置順に並べた混合分布の分位で決める
    activationRate?.let { rate ->
        return pickZoneAtRate(slopes.map { it.start to it.end }, clampActivationRate(rate))
    }
    // 【派生版で変更】randomOrNull() → randomOrNull(random)（random が Random.Default なら同じ動き）
    val slope = slopes.randomOrNull(random) ?: return emptyList()
    return chooseRandom(slope.start, slope.end, random)
}

private fun RaceSetting.initSlopeRandomLaterHalf(up: Boolean, random: Random): List<RandomEntry> {
    val half = courseLength / 2.0
    val slopes = trackDetail.slopes.filter { slope ->
        slope.end > half && ((slope.slope > 0 && up) || (slope.slope < 0 && !up))
    }
    // 【派生版で追加】分位の指定があるときは、坂（後半の部分）を位置順に並べた混合分布の分位で決める
    activationRate?.let { rate ->
        return pickZoneAtRate(slopes.map { max(it.start, half) to it.end }, clampActivationRate(rate))
    }
    // 【派生版で変更】randomOrNull() → randomOrNull(random)（random が Random.Default なら同じ動き）
    val slope = slopes.randomOrNull(random) ?: return emptyList()
    return chooseRandom(max(slope.start, half), slope.end, random)
}

private fun RaceSetting.initPhaseRandom(
    phase: Int,
    options: Pair<Double, Double> = 0.0 to 1.0,
    random: Random,
): List<RandomEntry> {
    val (startRate, endRate) = options
    val (zoneStart, zoneEnd) = getPhaseStartEnd(phase)
    val zoneLength = zoneEnd - zoneStart
    return chooseRandom(zoneStart + zoneLength * startRate, zoneEnd - zoneLength * (1 - endRate), random)
}

private fun RaceSetting.initFinalCornerRandom(random: Random): List<RandomEntry> {
    val finalCorner = trackDetail.corners.lastOrNull() ?: return emptyList()
    return chooseRandom(finalCorner.start, finalCorner.end, random)
}

private fun RaceSetting.initPhaseStraightRandom(
    phase: Int,
    options: Pair<Double, Double> = 0.0 to 1.0,
    random: Random,
): List<RandomEntry> {
    val (startRate, endRate) = options
    val (phaseStart, phaseEnd) = getPhaseStartEnd(phase)
    val phaseLength = phaseEnd - phaseStart
    val areaStart = phaseStart + phaseLength * startRate
    val areaEnd = phaseEnd - phaseLength * (1 - endRate)
    val candidates = trackDetail.straights.mapNotNull { straight ->
        if (straight.end < areaStart || straight.start > areaEnd) null else {
            maxOf(straight.start, areaStart) to minOf(straight.end, areaEnd)
        }
    }
    return chooseRandom(candidates, random)
}

private fun RaceSetting.initPhaseCornerRandom(phase: Int, random: Random): List<RandomEntry> {
    val (phaseStart, phaseEnd) = getPhaseStartEnd(phase)
    val candidates = trackDetail.corners.mapNotNull { corner ->
        if (corner.end < phaseStart || corner.start > phaseEnd) null else {
            maxOf(corner.start, phaseStart) to minOf(corner.end, phaseEnd)
        }
    }
    return chooseRandom(candidates, random)
}

private fun RaceSetting.initFinalStraightRandom(random: Random): List<RandomEntry> {
    val finalCorner = trackDetail.corners.lastOrNull() ?: return emptyList()
    return chooseRandom(finalCorner.end, courseLength.toDouble(), random)
}

private fun RaceSetting.initIntervalRandom(startRate: Double, endRate: Double, random: Random): List<RandomEntry> {
    return chooseRandom(courseLength * startRate, courseLength * endRate, random)
}

// ---- 【派生版で追加】発動位置の分位の指定（activationRate）用 ----

/** 分位を [0, 1) に収める（1.0 ちょうどだと区間の外になる選び方があるため） */
internal fun clampActivationRate(rate: Double): Double = rate.coerceIn(0.0, 1.0 - 1e-9)

/**
 * 候補の区間 zones から「区間を等確率で1つ選び、その中で chooseRandom と同じ形で位置を選ぶ」ときの、
 * 発動開始位置の分布の分位 rate に当たる位置を返す。区間は開始位置の順に並べ直して使う。
 */
private fun pickZoneAtRate(zones: List<Pair<Double, Double>>, rate: Double): List<RandomEntry> {
    if (zones.isEmpty()) return emptyList()
    val sorted = zones.sortedBy { it.first }
    val scaled = rate * sorted.size
    val index = min(scaled.toInt(), sorted.size - 1)
    val rateInZone = scaled - index
    val (zoneStart, zoneEnd) = sorted[index]
    // upstream の chooseRandom(zoneStart, zoneEnd) と同じ式
    val start = min(rateInZone * (zoneEnd - zoneStart) + zoneStart, zoneEnd - 2.0)
    val end = min(start + 10.0, zoneEnd)
    return listOf(RandomEntry(start, end))
}

/**
 * all_corner_random（コーナーを等確率で選ぶ抽選を2回、各コーナーの [開始, 終了-10m] から一様）で、
 * 2回のうち早い方の発動開始位置の分布の分位 rate に当たる位置を1か所返す。
 * 早い方の分布 G = 1 - (1 - F)^2 なので、F の分位 1 - sqrt(1 - rate) を逆に引く。
 * 2回目の発動の機会は落とす（近似）。
 */
private fun RaceSetting.allCornerRandomAtRate(rate: Double): List<RandomEntry> {
    val corners = trackDetail.corners.sortedBy { it.start }
    if (corners.isEmpty()) return emptyList()
    val singleRate = 1.0 - sqrt(1.0 - rate)
    val scaled = singleRate * corners.size
    val index = min(scaled.toInt(), corners.size - 1)
    val rateInCorner = scaled - index
    val corner = corners[index]
    // upstream の logTrigger と同じ範囲（開始〜終了-10m）
    val actualMax = max(corner.start, corner.start + corner.length - 10.0)
    val start = corner.start + rateInCorner * (actualMax - corner.start)
    return listOf(RandomEntry(start, start + 10.0))
}

/** 【派生版で追加】発動位置・区間を乱数で選ぶ条件の型（activationRate の分位が効くもの） */
val randomPositionConditionTypes = setOf(
    "distance_rate_after_random",
    "corner_random",
    "all_corner_random",
    "up_slope_random",
    "up_slope_random_later_half",
    "down_slope_random",
    "down_slope_random_later_half",
    "phase_random",
    "phase_firsthalf_random",
    "phase_firstquarter_random",
    "phase_laterhalf_random",
    "phase_straight_random",
    "phase_first_half_straight_random",
    "phase_latter_half_straight_random",
    "phase_corner_random",
    "is_finalcorner_random",
    "is_finalstraight_random",
    "last_straight_random",
    "straight_random",
    "run_at_full_speed_random",
)

/** 【派生版で追加】スキルの発動位置が乱数で決まるか（条件・前提条件に上の型を含むか） */
fun SkillData.hasRandomPosition(): Boolean {
    return invokes.any { invoke ->
        (invoke.conditions + invoke.preConditions).any { andConditions ->
            andConditions.any { randomPositionConditionTypes.contains(it.type) }
        }
    }
}

private fun RaceState.isInSpurt(): Boolean {
    val spurtParameters = simulation.spurtParameters ?: return false
    return spurtParameters.distance + simulation.position >= setting.courseLength
}

fun RaceState.checkSkillTrigger(): List<TriggeredSkill> {
    val skillTriggered = mutableListOf<TriggeredSkill>()
    val coolDownMap = simulation.coolDownMap
    simulation.invokedSkills.forEach {
        if (!it.preChecked) {
            it.preChecked = it.preCheck(this)
            if (!it.preChecked) {
                return@forEach
            }
        }
        val coolDownStart = coolDownMap[it.invoke.coolDownId]
        if (coolDownStart == null) {
            if (it.check(this)) {
                skillTriggered += triggerSkill(it)
            }
        } else if (it.invoke.cd > 0.0) {
            if (simulation.frameElapsed - coolDownStart > it.invoke.cd * setting.coolDownBaseFrames) {
                if (it.check(this)) {
                    skillTriggered += triggerSkill(it)
                }
            }
        }
    }
    return skillTriggered
}

fun RaceState.triggerSkill(skill: InvokedSkill): List<TriggeredSkill> {
    val (heal, waste) = if (skill.invoke.isHeal) {
        doHeal(skill.invoke.heal(this))
    } else null to null
    val operating = if (skill.invoke.duration > 0.0) {
        OperatingSkill(
            data = skill,
            startFrame = simulation.frameElapsed,
            targetSpeed = skill.targetSpeed(this),
            speedWithDecel = skill.speedWithDecel(this),
            currentSpeed = skill.invoke.currentSpeed(this),
            acceleration = skill.invoke.acceleration(this),
            duration = skill.calcDuration(this) * setting.timeCoef,
            fixLane = skill.invoke.isFixLane,
            laneChangeSpeed = skill.invoke.laneChangeSpeed(this),
            fullSpurtAcceleration = skill.invoke.fullSpurtAcceleration(this),
        ).also {
            simulation.operatingSkills += it
            // 【派生版で変更】Random → そのスキル用の乱数（共有モードでは同じ1本）
            if (it.totalSpeed > 0.0 && !isAfterFinalCornerOrInFinalStraight && raceRandom.ofSkill(skill.skill.id).nextDouble() < system.skillLaneChangeRate) {
                // レーン移動
                simulation.targetLane += horseLane
                simulation.specialState["overtake"] = max(1, simulation.specialState["blocked_side"] ?: 0)
            }
        }
    } else null
    if (skill.invoke.isSpeedWithDecel) {
        simulation.currentSpeed += skill.invoke.speedWithDecel(this)
    }
    if (skill.invoke.isEvoDurationUp) {
        simulation.evoDurationMultiplier = max(simulation.evoDurationMultiplier, skill.invoke.evoDurationUp(this))
    }
    simulation.skillTriggerCount.increment(this)
    simulation.coolDownMap[skill.invoke.coolDownId] = simulation.frameElapsed
    val otherSkills = skill.invoke.invokeOtherSkill(this).flatMap {
        triggerSkill(InvokedSkill(it, it.invokes.first(), { true }, { true }))
    }
    return listOf(
        TriggeredSkill(
            invoke = skill,
            operating = operating,
            heal = heal,
            waste = waste,
        )
    ) + otherSkills
}

fun RaceState.doHeal(value: Double): Pair<Double, Double> {
    val heal = (setting.spMax * value) / 10000.0
    simulation.sp += heal
    val waste = max(0.0, simulation.sp - setting.spMax)
    simulation.sp -= waste
    if (value > 0) {
        simulation.healTriggerCount++
    }
    if (this.currentPhase >= 2) {
        simulation.spurtParameters = calcSpurtParameter()
    }
    if (simulation.staminaKeep) {
        applyPositionCompetition()
    }
    return heal to waste
}