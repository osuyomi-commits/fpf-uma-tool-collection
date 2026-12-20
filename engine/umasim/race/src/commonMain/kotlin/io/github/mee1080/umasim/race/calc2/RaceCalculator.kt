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
// Modified by osuyomi-commits on 2026-12-11, 2026-12-14 and 2026-12-17, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】乱数の出どころを渡せるようにし、掛かりの長さと始まり方を指定できるようにした。スタートのスキルも発動条件を確かめる（2026-12-17）。変更の一覧は CHANGES.md
/*
 * This file was ported from uma-clock-emu by Romulus Urakagi Tsai(@urakagi)
 * https://github.com/urakagi/uma-clock-emu
 */
package io.github.mee1080.umasim.race.calc2

import io.github.mee1080.umasim.race.data.*
import io.github.mee1080.umasim.race.data2.approximateConditions
import kotlin.math.*
import kotlin.random.Random
import kotlin.random.nextInt

class RaceCalculator(
    private val system: SystemSetting,
    // 【派生版で追加】乱数。既定の Random.Default なら upstream と同じ動き。種を入れた Random を渡すと結果が再現できる
    private val random: Random = Random.Default,
) {

    fun simulate(setting: RaceSetting): Pair<RaceSimulationResult, RaceState> {
        // 【派生版で追加】分位の指定（activationRate・activationRates）か splitRandom があるときだけ、用途ごとに乱数を分ける（測定用）。
        // 既定は1本の乱数を共有し、呼ぶ順番も upstream と同じ
        val raceRandom = if (setting.activationRate != null || setting.activationRates != null || setting.splitRandom) {
            RaceRandom.split(random.nextLong())
        } else {
            RaceRandom.shared(random)
        }
        val state = setting.initializeState(raceRandom)
        val result = state.progressRace()
        return result to state
    }

    // 【派生版で変更】乱数の出どころ raceRandom を受け取る
    private fun RaceSetting.initializeState(raceRandom: RaceRandom, isVirtualLeader: Boolean = false): RaceState {
        val invokedSkills = invokeSkills(raceRandom)
        val gateCount = track.gateCount
        // 【派生版で変更】Random → raceRandom.of("gate")（共有モードでは同じ1本）
        val gateRandom = raceRandom.of("gate")
        val gateNumber = when (umaStatus.gateNumber) {
            0 -> gateRandom.nextInt(1..gateCount)
            -1 -> gateRandom.nextInt(1..((3..6).maxBy { gateNumberToPostNumber[it][gateCount] <= 3 }))
            -2 -> gateRandom.nextInt(((6..12).maxBy { gateNumberToPostNumber[it][gateCount] >= 6 })..gateCount)
            else -> umaStatus.gateNumber
        }
        val initialLane = gateNumber * horseLane + track.initialLaneAdjuster
        val simulationState = RaceSimulationState(
            currentLane = initialLane,
            targetLane = initialLane,
            invokedSkills = invokedSkills,
            postNumber = gateNumberToPostNumber[gateNumber][gateCount],
            position = -trackDetail.runUp.toDouble(),
            startTime = if (trackDetail.runUp > 0) 100000.0 else 0.0,
        )
        val settingWithPassive = applyPassive(system, simulationState, raceRandom)
        simulationState.passiveTriggered = settingWithPassive.passiveBonus.skills.size
//        settingWithPassive.passiveBonus.skills.forEach {
//            simulationState.coolDownMap[it.invoke.coolDownId] = 0
//        }

        val virtualLeader = if (!isVirtualLeader && positionKeepMode == PositionKeepMode.VIRTUAL) {
            // 【派生版で変更】ペースメーカーは持久力・掛かりの opt-in を引き継がない（既定の false・null では upstream と同じ）。
            // 乱数は child（共有モードでは同じ1本、分割モードでは別系統）
            // 【派生版で追加】スキルごとの分位（activationRates）は走者のスキル用なので引き継がない（2026-12-19）。
            // 同じ id のスキルをペースメーカーが持っていても、走者と同じ位置に揃わない（ペースメーカーのスキルは activationRate か乱数で決まる）
            // 【派生版で追加】発動判定の結果の指定（forcedLots）も走者のスキル用なので引き継がない（2026-12-20）
            copy(
                umaStatus = virtualLeader, positionKeepMode = PositionKeepMode.SPEED_UP,
                noHpConsumption = false, fixedTemptation = null, activationRates = null, forcedLots = null,
            )
                .initializeState(raceRandom.child("virtualLeader"), true)
        } else null
        val state = RaceState(settingWithPassive, simulationState, system, virtualLeader, raceRandom)
        val simulation = state.simulation
        if (!state.setting.fixRandom) {
            simulation.startDelay = raceRandom.of("startDelay").nextDouble() * 0.1
        }

        state.triggerStartSkills()

        // initTemptation
        // 【派生版で変更】Random → raceRandom.of("temptation")
        val temptationRandom = raceRandom.of("temptation")
        val fixedTemptation = state.setting.fixedTemptation
        if (fixedTemptation == null) {
            if (temptationRandom.nextDouble() * 100.0 < state.setting.temptationRate) {
                simulation.temptationSection = 1 + temptationRandom.nextInt(8)
            }
        } else {
            // 【派生版で追加】掛かりの指定があるとき。乱数は抽選・区間の順に元と同じ数だけ引くので、
            // 乱数を分けたとき（splitRandom）は、同じ種の「元どおりに掛かった」レースと同じ区間になる
            temptationRandom.nextDouble()
            val section = 1 + temptationRandom.nextInt(8)
            if (fixedTemptation.start == TemptationStart.SECTION && fixedTemptation.frames > 0) {
                simulation.temptationSection = section
            }
        }
        simulation.isStartDash = true
        simulation.delayTime = simulation.startDelay
        simulation.sp = state.setting.spMax
        simulation.sectionTargetSpeedRandoms = state.initSectionTargetSpeedRandoms()

        approximateConditions.forEach { entry ->
            simulation.specialState[entry.key] = entry.value.valueOnStart
        }

        simulation.forceInSpeed = raceRandom.of("forceIn").nextDouble(0.1) * forceInFixed[umaStatus.style]!!

        if (!isVirtualLeader) {
            debuffCounts.forEach { (type, count) ->
                if (type.distanceType != null && type.distanceType != trackDetail.distanceType) return@forEach
                val range = when (type.trigger) {
                    is DebuffTrigger.RandomInPhase -> {
                        getPhaseStartEnd(type.trigger.phase)
                    }

                    is DebuffTrigger.RandomLaterHalf -> {
                        trackDetail.distance / 2.0 to trackDetail.distance.toDouble()
                    }

                    else -> null
                }
                if (range != null) {
                    repeat(count) {
                        val position = raceRandom.of("debuff").nextDouble(range.first, range.second)
                        // 【派生版で変更】1発ごとの当たる確率の指定があれば、外れた1発は入れない（位置は外れても引くので、位置の乱数の流れは変わらない）。
                        // 指定が無ければ upstream どおり全部入れる
                        if (debuffHits(type, raceRandom)) simulation.debuffTriggers += position to type
                    }
                }
            }
            // 【派生版で追加】合計 % で指定したスタミナデバフは、中盤のどこか1か所でまとめて受ける
            if (staminaDrainPercent > 0.0) {
                val range = getPhaseStartEnd(1)
                simulation.staminaDrainPosition = raceRandom.of("staminaDrain").nextDouble(range.first, range.second)
            }
        }

        return state
    }

}

// 【派生版で変更】乱数の出どころ raceRandom を受け取る。スキルごとの抽選・発動位置はそのスキル用の乱数で決める
// （共有モードでは同じ1本なので、呼ぶ順番は upstream と同じ）
private fun RaceSetting.invokeSkills(raceRandom: RaceRandom): List<InvokedSkill> {
    val invokeRate = if (skillActivateAdjustment != SkillActivateAdjustment.NONE) 100.0 else skillActivateRate
    return buildList {
        umaStatus.hasSkills.map {
            if (it.rarity == "unique") {
                it.applyLevel(umaStatus.uniqueLevel)
            } else it
        }.forEach { skill ->
            val skillRandom = raceRandom.ofSkill(skill.id)
            val calculatedConditions = CalculatedConditions(skillRandom)
            // 【派生版で追加】スキルごとの分位（activationRates）があれば、このスキルの条件はその分位で発動位置を決める（2026-12-19）。
            // 載っていなければ元の設定のまま（activationRate か乱数）。設定の写しは位置の分位だけが違う
            val skillSetting = activationRates?.get(skill.id)
                ?.let { copy(activationRate = it, activationRates = null) } ?: this@invokeSkills
            // 【派生版で変更】発動判定の結果の指定（forcedLots）があれば、抽選の乱数を引いたうえでその値で決める（2026-12-20）。
            // 指定が無ければ upstream と同じ式（抽選の無いスキルは乱数を引かない）
            if (skill.activateLot == 0 || (skillRandom.nextDouble() * 100 < invokeRate).let { drawn -> forcedLots?.get(skill.id) ?: drawn }) {
                skill.invokes.forEach { invoke ->
                    add(
                        InvokedSkill(
                            skill,
                            invoke,
                            // 【派生版で変更】this@invokeSkills → skillSetting（分位の指定が無ければ同じもの）
                            checkCondition(skill, invoke.preConditions, skillSetting, calculatedConditions),
                            checkCondition(skill, invoke.conditions, skillSetting, calculatedConditions),
                        )
                    )
                }
            }
        }
    }
}

// 【派生版で変更】判定用の RaceState にも乱数の出どころを渡す
private fun RaceSetting.applyPassive(
    system: SystemSetting,
    simulation: RaceSimulationState,
    raceRandom: RaceRandom,
): RaceSettingWithPassive {
    var passiveBonus = PassiveBonus()
    val stateForCheck = RaceState(RaceSettingWithPassive(this, passiveBonus), simulation, system, null, raceRandom)
    if (simulation.invokedSkills.any { it.invoke.isIgnorePopularity && it.check(stateForCheck) }) {
        simulation.ignorePopularity = true
    }
    simulation.invokedSkills.forEach { skill ->
        if (skill.invoke.isPassive && skill.check(stateForCheck)) {
            passiveBonus = passiveBonus.add(stateForCheck, skill)
        }
    }
    return RaceSettingWithPassive(this, passiveBonus)
}

private fun RaceState.triggerStartSkills() {
    val skills = mutableListOf<TriggeredSkill>()
    setting.passiveBonus.skills.forEach { skill ->
        if (!skill.invoke.isStart && !simulation.coolDownMap.containsKey(skill.invoke.coolDownId)) {
            skills += triggerSkill(skill)
            simulation.coolDownMap[skill.invoke.coolDownId] = 0
        }
    }
    simulation.invokedSkills.forEach { skill ->
        // 【派生版で変更】スタートのスキル（出遅れの倍率・加算を持つもの）も、発動条件を満たすときだけ効かせる（2026-12-17）。
        // upstream は条件を確かめずに出遅れ・発動を入れていた（例: 荒磯好みの黄金船が良バ場でも出遅れ +0.1 秒）。
        // 確かめ方はパッシブ（applyPassive）と同じ skill.check。今のデータのスタートのスキルの条件は、
        // always・ground_condition・course_distance・ground_type だけで、どれもレース前に決まる（preChecked）
        if (skill.invoke.isStart && !simulation.coolDownMap.containsKey(skill.invoke.coolDownId) && skill.check(this)) {
            simulation.startDelay *= skill.invoke.startMultiply(this)
            simulation.startDelay += skill.invoke.startAdd(this)
            skills += triggerSkill(skill)
            simulation.coolDownMap[skill.invoke.coolDownId] = 0
        }
    }
    simulation.frames += RaceFrame(
        speed = 0.0,
        sp = setting.spMax,
        startPosition = simulation.position,
        currentLane = simulation.currentLane,
        triggeredSkills = skills,
        paceMakerFrame = paceMaker?.simulation?.frames?.lastOrNull(),
    )
}

private fun RaceState.initSectionTargetSpeedRandoms(): Map<Int, Double> {
    return (currentSection..24).associateWith {
        val max = (setting.modifiedWisdom / 5500.0) *
                log10(setting.modifiedWisdom * 0.1) * 0.01
        if (setting.fixRandom) {
            max - 0.00325
        } else {
            max + raceRandom.of("section").nextDouble() * -0.0065
        }
    }
}

private fun RaceState.progressRace(): RaceSimulationResult {
    while (simulation.position < setting.courseLength) {
        if (updateFrame()) break
    }
    return goal()
}

private fun RaceState.updateFrame(): Boolean {
    if (simulation.frameElapsed > 5000 || simulation.position >= setting.courseLength) {
        return true
    }
    paceMaker?.updateFrame()
    simulation.startPosition = simulation.position
    val startSp = simulation.sp
    var frame = RaceFrame(
        speed = simulation.totalSpeed,
        sp = simulation.sp,
        startPosition = simulation.startPosition,
        currentLane = simulation.currentLane,
        temptation = simulation.isInTemptation,
        positionKeepState = simulation.positionKeepState,
        downSlopeMode = simulation.isInDownSlopeMode,
        leadCompetition = inLeadCompetition,
        competeFight = simulation.competeFight,
        conservePower = isInConservePower,
        positionCompetition = simulation.positionCompetition,
        staminaKeep = simulation.staminaKeep,
        secureLead = simulation.secureLead,
        staminaLimitBreak = simulation.staminaLimitBreak,
        fullSpurt = simulation.fullSpurt,
        fullSpurtTargetSpeed = fullSpurtTargetSpeed,
        fullSpurtCurrentSpeed = simulation.fullSpurtCurrentSpeed,
        paceMakerFrame = paceMaker?.simulation?.frames?.lastOrNull(),
    )
    // 1秒おき判定
    val changeSecond = simulation.frameElapsed % framePerSecond == framePerSecond - 1
    val currentSection = currentSection

    // 下り坂モードに入るか・終わるかどうかの判定
    if (isInSlopeDown() && !setting.fixRandom) {
        // 1秒置きなので、このフレームは整数秒を含むかどうかのチェック
        if (changeSecond) {
            if (simulation.downSlopeModeStart == null) {
                if (raceRandom.of("downSlope").nextDouble() < setting.modifiedWisdom * 0.0004) {
                    simulation.downSlopeModeStart = simulation.frameElapsed
                }
            } else {
                if (raceRandom.of("downSlope").nextDouble() < 0.2) {
                    simulation.downSlopeModeStart = null
                }
            }
        }
    } else {
        simulation.downSlopeModeStart = null
    }

    // 掛かり処理
    // 【派生版で変更】掛かりの指定があるときは終わりが決まっているので、終了の抽選をしない
    if (simulation.isInTemptation && setting.fixedTemptation == null) {
        // 掛かり終了判定
        val temptationDuration =
            (simulation.frameElapsed - simulation.temptationModeStart!!) * secondPerFrame
        val prevTemptationDuration =
            (simulation.frameElapsed - 1 - simulation.temptationModeStart!!) * secondPerFrame
        repeat(3) {
            val j = it * 3 + 3
            if (prevTemptationDuration < j && temptationDuration >= j) {
                if (raceRandom.of("temptation").nextDouble() < 0.55) {
                    simulation.temptationModeEnd = simulation.frameElapsed
                }
            }
        }
        if (temptationDuration >= 12) {
            simulation.temptationModeEnd = simulation.frameElapsed
        }
    }

    val triggeredDebuffs = mutableListOf<DebuffType>()

    // 掛かり開始
    if (simulation.temptationSection > 0 && currentSection == simulation.temptationSection) {
        // 【派生版で変更】中身は startTemptation へ移した（位置取り争いと同時に始めるときと共通にするため。処理は同じ）
        startTemptation(triggeredDebuffs)
    }

    // ポジションキープ
    if (currentSection <= 10) {
        applyPositionKeep()
    } else if (currentSection == 11) {
        simulation.positionKeepState = PositionKeepState.NONE
    }

    // デバフ判定
    val debuffs = simulation.debuffTriggers.filter { it.first <= simulation.startPosition }
    debuffs.forEach { (pos, type) ->
        if (simulation.currentTime >= 5.0) {
            // 【派生版で変更】デバフとして記録する（debuff = true。減らし方は同じ）
            consumeSp(setting.spMax * type.value / 10000.0, debuff = true)
            triggeredDebuffs += type
        }
        simulation.debuffTriggers.remove(pos to type)
    }
    // 【派生版で追加】合計 % で指定したスタミナデバフ（staminaDrainPosition が null なら何もしない）
    simulation.staminaDrainPosition?.let {
        if (it <= simulation.startPosition) {
            consumeSp(setting.spMax * setting.staminaDrainPercent / 100.0, debuff = true)
            simulation.staminaDrainPosition = null
        }
    }

    // 位置取り争い
    if (simulation.leadCompetitionStart == null && setting.basicRunningStyle == Style.NIGE && simulation.position >= system.leadCompetitionPosition) {
        simulation.leadCompetitionStart = simulation.frameElapsed
        // 【派生版で追加】位置取り争いと同時に掛かる指定なら、同じフレームで掛かりも始める
        // （移動と持久力の消費はこの後なので、争いの最初のフレームから両方の状態で計算される）
        setting.fixedTemptation?.let {
            if (it.start == TemptationStart.LEAD_COMPETITION && it.frames > 0) startTemptation(triggeredDebuffs)
        }
    }

    // 追い比べ
    if (simulation.competeFight) {
        // HP5%以下で終了
        if (simulation.sp <= 0.05 * setting.spMax) {
            simulation.competeFight = false
            simulation.competeFightEnd = simulation.frameElapsed
        }
    } else {
        // 最終直線でHP15%以上で発動可能、1秒ごとに一定確率で発動するよう近似
        if (changeSecond && simulation.frameElapsed >= framePerSecond * 2 - 1 && isInFinalStraight() && simulation.sp >= 0.15 * setting.spMax && raceRandom.of("competeFight").nextDouble() < system.competeFightRate) {
            simulation.competeFight = true
            simulation.competeFightStart = simulation.frameElapsed
        }
    }

    if (currentSection in 11..15) {
        // 位置取り調整/持久力温存
        if (simulation.frameElapsed >= simulation.positionCompetitionNextFrame) {
            if (simulation.positionCompetition) {
                // 位置取り調整終了後は2秒のクールタイム
                simulation.positionCompetition = false
                simulation.positionCompetitionNextFrame = simulation.frameElapsed + framePerSecond * 2
            } else if (!simulation.staminaKeep) {
                applyPositionCompetition()
            }
        }

        // リード確保
        if (simulation.frameElapsed >= simulation.secureLeadNextFrame) {
            if (simulation.secureLead) {
                // リード確保終了後は2秒のクールタイム
                simulation.secureLead = false
                simulation.secureLeadNextFrame = simulation.frameElapsed + framePerSecond * 2
            } else if (setting.runningStyle != Style.OI) {
                if (raceRandom.of("secureLead").nextDouble() < system.secureLeadRate) {
                    // リード確保発生時は2秒後に終了
                    simulation.secureLead = true
                    simulation.secureLeadNextFrame = simulation.frameElapsed + framePerSecond * 2
                    consumeSp(setting.secureLeadStamina)
                } else {
                    // 非発生時は2秒後に再判定
                    simulation.secureLeadNextFrame = simulation.frameElapsed + framePerSecond * 2
                }
            }
        }
    } else if (currentSection == 16) {
        simulation.positionCompetition = false
        if (simulation.staminaKeep) {
            simulation.staminaKeepDistance += simulation.position - simulation.staminaKeepStart
            simulation.staminaKeep = false
        }
        simulation.secureLead = false
    }

    // スタミナ勝負
    if (setting.courseLength > 2100 && !simulation.staminaLimitBreak) {
        if (simulation.currentSpeed >= setting.maxSpurtSpeed) {
            simulation.staminaLimitBreak = true
        }
    }

    // 全開スパート
    if (!simulation.fullSpurt && setting.umaStatus.speed > 2000 && simulation.currentSpeed >= setting.maxSpurtSpeed) {
        simulation.fullSpurt = true
        simulation.invokedSkills.forEach {
            if (it.invoke.isRunAtFullSpeedRandom) {
                // 【派生版で変更】分位の指定があれば、全開スパート開始位置からゴールまでの分位の位置にする。
                // 無ければ upstream どおり乱数（そのスキル用の乱数）
                // 【派生版で変更】スキルごとの分位（activationRates）があればそれを優先する（2026-12-19）
                val activationRate = setting.activationRates?.get(it.skill.id) ?: setting.activationRate
                simulation.fullSpurtRandomPosition[it.skill.id] = if (activationRate != null) {
                    simulation.position + clampActivationRate(activationRate) *
                            (setting.courseLength.toDouble() - simulation.position)
                } else {
                    raceRandom.ofSkill(it.skill.id).nextDouble(simulation.position, setting.courseLength.toDouble())
                }
            }
        }
    }

    val frameTargetSpeed = targetSpeed + fullSpurtTargetSpeed
    val frameAcceleration = acceleration + fullSpurtAcceleration
    move(secondPerFrame)
    frame = frame.copy(
        movement = simulation.position - simulation.startPosition,
        consume = simulation.sp - startSp,
        targetSpeed = frameTargetSpeed,
        acceleration = frameAcceleration,
        triggeredDebuffs = triggeredDebuffs,
    )
    simulation.frameElapsed++

    if (simulation.startPosition < 0.0 && simulation.position >= 0.0) {
        val excessTime = simulation.position / simulation.totalSpeed
        simulation.startTime = simulation.frameElapsed * secondPerFrame - excessTime
    }

    // 終盤入り
    if (currentPhase == 1 && getPhase(simulation.position) == 2) {
        // ラストスパート計算
        simulation.spurtParameters = calcSpurtParameter()

        // 脚色十分
        applyConservePower()
    }

    if (simulation.position >= setting.courseLength) {
        return true
    }

    // スキル条件近似
    if (changeSecond) {
        approximateConditions.forEach { entry ->
            // 【派生版で変更】乱数を明示して渡す（分割モードでは条件ごとに別の乱数）
            simulation.specialState[entry.key] = entry.value.update(
                this, simulation.specialState[entry.key] ?: 0, raceRandom.of("approx:${entry.key}"),
            )
        }
    }

    // Calculate target speed of next frame and do heal/fatigue
    val skillTriggered = checkSkillTrigger()
    val spurtParameters = simulation.spurtParameters
    val spurting =
        spurtParameters != null && simulation.position + spurtParameters.distance >= setting.courseLength

    // Remove overtime skills
    val endedSkills = simulation.operatingSkills.filter { operatingSkill ->
        val duration = operatingSkill.duration
        (simulation.frameElapsed - operatingSkill.startFrame) * secondPerFrame > duration
    }
    simulation.operatingSkills.removeAll(endedSkills)

    // レーン移動
    applyMoveLane()

    frame = frame.copy(
        triggeredSkills = skillTriggered,
        endedSkills = endedSkills,
        operatingSkills = simulation.operatingSkills.toList(),
        spurting = spurting,
    )
    simulation.frames += frame
    return false
}

/**
 * 【派生版で変更】掛かりの開始（updateFrame から分けた。掛かりの指定が無ければ処理は upstream と同じ）。
 * 掛かりの始まりに効くデバフ（トリックなど）もここで受ける
 */
private fun RaceState.startTemptation(triggeredDebuffs: MutableList<DebuffType>) {
    simulation.temptationModeStart = simulation.frameElapsed
    simulation.temptationSection = -1
    // 【派生版で追加】長さの指定があれば、終わりのフレームをここで決める（始まりのフレームを含めて frames 個）
    setting.fixedTemptation?.let {
        simulation.temptationModeEnd = simulation.frameElapsed + it.frames - 1
    }
    setting.debuffCounts.forEach { (type, count) ->
        if (type.trigger is DebuffTrigger.Temptation && type.trigger.phase == currentPhase) {
            repeat(count) {
                // 【派生版で変更】1発ごとの当たる確率の指定があれば、外れた1発は受けない（指定が無ければ upstream どおり全部受ける）
                if (!setting.debuffHits(type, raceRandom)) return@repeat
                consumeSp(setting.spMax * type.value / 10000.0, debuff = true)
                triggeredDebuffs += type
            }
        }
    }
}

private fun RaceState.move(elapsedTime: Double) {
    if (simulation.delayTime > 0.0) {
        simulation.delayTime -= elapsedTime
    }
    if (simulation.delayTime <= 0.0) {
        var timeAfterDelay = elapsedTime
        if (simulation.delayTime < 0.0) {
            timeAfterDelay = abs(simulation.delayTime)
            simulation.delayTime = 0.0
        }

        updateSelfSpeed(elapsedTime /* NOT timeAfterDelay!! */)
        val moveLength = simulation.totalSpeed * timeAfterDelay
        val cornerLoss = currentCorner?.let {
            moveLength / it.length / 4 * 2 * PI * simulation.currentLane
        } ?: 0.0

        // 移動距離及び耐力消耗を算出
        simulation.position += moveLength - cornerLoss
        consumeSp(calcConsumePerSecond() * elapsedTime)

        this.updateStartDash()
    }
}

private fun RaceState.updateSelfSpeed(elapsedTime: Double) {
    val targetSpeed = targetSpeed
    var newSpeed = if (simulation.currentSpeed < targetSpeed) {
        min(simulation.currentSpeed + elapsedTime * acceleration, targetSpeed)
    } else {
        max(simulation.currentSpeed + elapsedTime * deceleration, targetSpeed)
    }
    if (simulation.isStartDash && newSpeed > setting.v0) {
        newSpeed = setting.v0
    }
    newSpeed = max(min(newSpeed, maxSpeed), vMin)

    // TODO ブロック
    // newSpeed = 前のウマ娘の0.988倍(0m)～1.0倍(2m)

    newSpeed -= simulation.speedDebuff
    val speedModification = simulation.operatingSkills.sumOf {
        // 減速スキルの現在速度低下分
        it.currentSpeed
    }
    simulation.speedDebuff = speedModification
    newSpeed += speedModification
    simulation.currentSpeed = newSpeed

    if (simulation.fullSpurt) {
        val fullSpurtTargetSpeed = fullSpurtTargetSpeed
        var newFullSpurtSpeed = if (simulation.fullSpurtCurrentSpeed < fullSpurtTargetSpeed) {
            min(simulation.fullSpurtCurrentSpeed + elapsedTime * fullSpurtAcceleration, fullSpurtTargetSpeed)
        } else {
            max(simulation.fullSpurtCurrentSpeed + elapsedTime * deceleration, fullSpurtTargetSpeed)
        }
        newFullSpurtSpeed = max(newFullSpurtSpeed, 0.0)
        simulation.fullSpurtCurrentSpeed = newFullSpurtSpeed
    }
}

private fun RaceState.updateStartDash() {
    if (simulation.isStartDash && simulation.totalSpeed >= setting.v0) {
        simulation.isStartDash = false
    }
}

fun RaceState.calcSpurtParameter(): SpurtParameters {
    val maxDistance = setting.trackDetail.distance - simulation.position
    val spurtDistance = calcSpurtDistance(setting.maxSpurtSpeed)
    val totalConsume = calcRequiredSp(setting.maxSpurtSpeed)
    if (spurtDistance >= maxDistance) {
        if (simulation.position <= (setting.courseLength * 2.0) / 3 + 5) {
            if (simulation.spurtParameters == null) {
                simulation.maxSpurt = true
            }
        }
        return SpurtParameters(
            distance = maxDistance,
            speed = setting.maxSpurtSpeed,
            spDiff = simulation.spurtParameters?.spDiff ?: (simulation.sp - totalConsume),
        )
    }
    // SPが足りない場合の処理
    val totalConsumeV3 = calcRequiredSp(setting.v3)
    val excessSp = simulation.sp - totalConsumeV3
    if (excessSp < 0) {
        return SpurtParameters(
            distance = 0.0,
            speed = setting.v3,
            spDiff = simulation.spurtParameters?.spDiff ?: (simulation.sp - totalConsume),
        )
    }
    // 【派生版で追加】元の計算では、0.1 刻みに切り捨てた最初の候補が v3 をわずかに下回ることがある。
    // すると calcSpurtDistance の分母が負になり、距離が大きな負の値・時間が最短と計算され、体力が余っていてもスパートしない候補が先頭に来る。
    // dropSlowSpurtCandidates が true なら、その候補を外す
    val speeds = ((setting.v3 * 10).toInt()..(setting.maxSpurtSpeed * 10 - 1).toInt()).map { it * 0.1 }
        .filter { !setting.dropSlowSpurtCandidates || it >= setting.v3 }
    if (speeds.isEmpty()) {
        return SpurtParameters(
            distance = 0.0,
            speed = setting.v3,
            spDiff = simulation.spurtParameters?.spDiff ?: (simulation.sp - totalConsume),
        )
    }
    val candidates = speeds.map { v ->
        val distanceV = min(maxDistance, calcSpurtDistance(v))
        SpurtParameters(
            distance = distanceV,
            speed = v,
            spDiff = simulation.spurtParameters?.spDiff ?: (simulation.sp - totalConsume),
            time = distanceV / v + (maxDistance - distanceV) / setting.v3,
        )
    }.sortedBy { it.time }
    for (candidate in candidates) {
        if (setting.fixRandom) return candidate
        if (raceRandom.of("spurt").nextDouble() * 100.0 < 15.0 + 0.05 * setting.modifiedWisdom) return candidate
    }
    return candidates.last()
}

fun RaceState.calcSpurtDistance(v: Double): Double {
    return (
            (simulation.sp -
                    ((setting.courseLength - simulation.position - 60) *
                            20 *
                            spConsumptionCoef[setting.trackDetail.surface]!![
                                setting.track.surfaceCondition
                            ]!! *
                            setting.spurtSpCoef *
                            (setting.v3 - setting.baseSpeed + 12).pow(2)) /
                    144 /
                    setting.v3) /
                    (20 *
                            spConsumptionCoef[setting.trackDetail.surface]!![
                                setting.track.surfaceCondition
                            ]!! *
                            setting.spurtSpCoef *
                            ((v - setting.baseSpeed + 12).pow(2) / 144 / v -
                                    (setting.v3 - setting.baseSpeed + 12).pow(2) / 144 / setting.v3)) +
                    60
            )
}

private fun RaceState.goal(): RaceSimulationResult {
    val excessTime = (simulation.position - setting.courseLength) / simulation.totalSpeed
    val raceTime = simulation.frameElapsed * secondPerFrame - excessTime
    val raceTimeWithoutRunUp = raceTime - simulation.startTime
    val raceTimeDelta = raceTimeWithoutRunUp - setting.trackDetail.finishTimeMax / 1.18
    val competeFightFrame = (simulation.competeFightEnd ?: simulation.frameElapsed) -
            (simulation.competeFightStart ?: simulation.frameElapsed)
    return RaceSimulationResult(
        raceTime = raceTime,
        raceTimeDelta = raceTimeDelta,
        raceTimeWithoutRunUp = raceTimeWithoutRunUp,
        maxSpurt = simulation.maxSpurt,
        spDiff = simulation.spurtParameters?.spDiff ?: 0.0,
        positionCompetitionCount = simulation.positionCompetitionCount,
        staminaKeepDistance = simulation.staminaKeepDistance,
        competeFightFinished = simulation.competeFightEnd == null && simulation.competeFightStart != null,
        competeFightTime = competeFightFrame * secondPerFrame,
        goalSp = simulation.sp,
    )
}

private fun RaceState.applyConservePower() {
    val base = setting.conservePowerAccelerationBase
    if (base == 0.0) return
    val activityCoef = when {
        simulation.hasTemptation -> 0.8
        simulation.hasLeadCompetition -> 0.98
        else -> 1.0
    }
    simulation.conservePowerAcceleration = base * activityCoef
    simulation.conservePowerStart = simulation.frameElapsed
}

fun RaceState.applyPositionCompetition() {
    val requiredSp = calcRequiredSpInPhase2()
    // 【派生版で変更】Random → raceRandom.of("positionCompetition")（呼ぶ順番は同じ）
    val competitionRandom = raceRandom.of("positionCompetition")
    if (simulation.sp < requiredSp * competitionRandom.nextDouble(1.035, 1.04) && competitionRandom.nextDouble() < system.staminaKeepRate) {
        // 持久力温存
        simulation.staminaKeep = true
        simulation.staminaKeepStart = simulation.position
        simulation.positionCompetitionNextFrame = Int.MAX_VALUE
    } else {
        if (simulation.staminaKeep) {
            simulation.staminaKeepDistance += simulation.position - simulation.staminaKeepStart
            simulation.staminaKeep = false
        }
        if (competitionRandom.nextDouble() < system.positionCompetitionRate) {
            // 2秒間位置取り調整
            simulation.positionCompetition = true
            simulation.positionCompetitionNextFrame = simulation.frameElapsed + framePerSecond * 2
            consumeSp(setting.positionCompetitionStamina)
            simulation.positionCompetitionCount++
        } else {
            // 2秒後に再判定
            simulation.positionCompetition = false
            simulation.positionCompetitionNextFrame = simulation.frameElapsed + framePerSecond * 2
        }
    }
}

fun RaceState.applyMoveLane() {
    if (setting.trackDetail.corners.isEmpty()) return

    val currentLane = simulation.currentLane

    // 最終コーナー/最終直線での目標レーン計算
    if (simulation.extraMoveLane < 0.0 && isAfterFinalCornerOrInFinalStraight) {
        simulation.extraMoveLane =
            min(currentLane / 0.1, setting.trackDetail.maxLaneDistance) * 0.5 + raceRandom.of("lane").nextDouble(0.1)
    }

    // 固定モード（危険回避）
    val fixLane = simulation.operatingSkills.any { it.fixLane }

    // 追い抜きモード
    val overtake = (simulation.specialState["overtake"] ?: 0) > 0

    // 横ブロック
    val sideBlocked = (simulation.specialState["blocked_side"] ?: 0) > 0

    // 目標レーン計算
    simulation.targetLane = when {
        fixLane -> 9.5 * horseLane

        // 追い抜きモードの場合、内側から1人分外側扱いとする
        overtake -> maxOf(simulation.targetLane, horseLane, simulation.extraMoveLane)

        simulation.sp <= 0.0 -> currentLane
        simulation.positionKeepState == PositionKeepState.PACE_DOWN -> 0.18
        simulation.extraMoveLane > currentLane -> simulation.extraMoveLane
        currentPhase <= 1 && !sideBlocked -> max(0.0, currentLane - 0.05)
        else -> currentLane
    }

    if ((sideBlocked && simulation.targetLane < currentLane) || abs(simulation.targetLane - currentLane) < 0.00001) {
        simulation.laneChangeSpeed = 0.0
    } else {
        val targetSpeed = if (simulation.position < setting.trackDetail.moveLanePoint) {
            setting.baseLaneChangeTargetSpeed * (1 + currentLane / setting.trackDetail.maxLaneDistance * 0.05)
        } else setting.baseLaneChangeTargetSpeed
        // 終盤の順位係数は無視

        simulation.laneChangeSpeed = min(simulation.laneChangeSpeed + laneChangeAccelerationPerFrame, targetSpeed)

        val actualSpeed = min(simulation.laneChangeSpeed + simulation.operatingSkills.sumOf { it.laneChangeSpeed }, 0.6)
        if (simulation.targetLane > currentLane) {
            simulation.currentLane = min(simulation.targetLane, currentLane + actualSpeed)
        } else {
            simulation.currentLane =
                max(simulation.targetLane, currentLane - actualSpeed * (1.0 + currentLane))
        }
    }
}

fun RaceState.applyPositionKeep() {
    // 【派生版で変更】Random → raceRandom.of("positionKeep")（呼ぶ順番は同じ）
    val keepRandom = raceRandom.of("positionKeep")
    when (setting.positionKeepMode) {
        PositionKeepMode.NONE -> return

        PositionKeepMode.APPROXIMATE -> {
            if (simulation.positionKeepState == PositionKeepState.NONE) {
                if (simulation.frameElapsed < simulation.positionKeepNextFrame) return
                if (paceDownModeSetting.getOrElse(currentSection) { false }) {
                    simulation.positionKeepState = PositionKeepState.PACE_DOWN
                    simulation.positionKeepExitPosition =
                        simulation.position + floor(setting.sectionLength) * (if (setting.oonige) 3 else 1)
                } else {
                    simulation.positionKeepNextFrame += framePerSecond * 2
                }
            } else {
                if (simulation.position >= simulation.positionKeepExitPosition) {
                    simulation.positionKeepState = PositionKeepState.NONE
                    simulation.positionKeepNextFrame += framePerSecond * 3
                }
            }
        }

        PositionKeepMode.VIRTUAL -> {
            val paceMaker = paceMaker ?: return
            val behind = paceMaker.simulation.startPosition - simulation.startPosition
            val myStyle = setting.basicRunningStyle
            // 自身が先頭の場合、逃げ先行は常に、差し追込は中盤以降なら、自身がペースメーカーになる
            val paceMakerIsSelf = behind <= 0 && (myStyle <= Style.SEN || currentPhase >= 1)
            val paceMakerStyle = paceMaker.setting.basicRunningStyle
            when (simulation.positionKeepState) {
                PositionKeepState.NONE -> {
                    if (simulation.frameElapsed < simulation.positionKeepNextFrame) return
                    if (behind > 0 && paceMakerStyle > myStyle) {
                        simulation.positionKeepState = PositionKeepState.PACE_UP_EX
                    } else if (myStyle == Style.NIGE) {
                        if (behind <= 0) {
                            val threshold = when {
                                setting.oonige -> -17.5
                                paceMakerStyle != Style.NIGE -> -12.5
                                else -> -4.5
                            }
                            if (behind > threshold && keepRandom.nextDouble() < setting.positionKeepSpeedUpOvertakeRate) {
                                simulation.positionKeepState = PositionKeepState.SPEED_UP
                            }
                        } else {
                            if (keepRandom.nextDouble() < setting.positionKeepSpeedUpOvertakeRate) {
                                simulation.positionKeepState = PositionKeepState.OVERTAKE
                            }
                        }
                    } else {
                        if (behind > setting.positionKeepMaxDistance) {
                            if (keepRandom.nextDouble() < setting.positionKeepPaceUpRate) {
                                simulation.positionKeepState = PositionKeepState.PACE_UP
                                simulation.positionKeepExitDistance = keepRandom.nextDouble(
                                    setting.positionKeepMinDistance, setting.positionKeepMaxDistance,
                                )
                            }
                        } else if (!paceMakerIsSelf && behind < setting.positionKeepMinDistance) {
                            if (simulation.operatingSkills.all { it.totalSpeed <= 0 }) {
                                simulation.positionKeepState = PositionKeepState.PACE_DOWN
                                val max = if (currentPhase == 1) {
                                    setting.positionKeepMinDistance + 0.5 * (setting.positionKeepMaxDistance - setting.positionKeepMinDistance)
                                } else setting.positionKeepMaxDistance
                                simulation.positionKeepExitDistance = keepRandom.nextDouble(
                                    setting.positionKeepMinDistance, max,
                                )
                            }
                        }
                    }
                    if (simulation.positionKeepState == PositionKeepState.NONE) {
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        simulation.positionKeepExitPosition =
                            simulation.position + floor(setting.sectionLength) * (if (setting.oonige) 3 else 1)
                    }
                }

                PositionKeepState.SPEED_UP -> {
                    if (simulation.position >= simulation.positionKeepExitPosition) {
                        simulation.positionKeepState = PositionKeepState.NONE
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        val threshold = when {
                            setting.oonige -> -17.5
                            paceMakerStyle != Style.NIGE -> -12.5
                            else -> -4.5
                        }
                        if (behind < threshold) {
                            simulation.positionKeepState = PositionKeepState.NONE
                            simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                        }
                    }
                }

                PositionKeepState.OVERTAKE -> {
                    if (simulation.position >= simulation.positionKeepExitPosition) {
                        simulation.positionKeepState = PositionKeepState.NONE
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        val threshold = if (setting.oonige) -27.5 else -10.0
                        if (behind < threshold) {
                            simulation.positionKeepState = PositionKeepState.NONE
                            simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                        }
                    }
                }

                PositionKeepState.PACE_UP -> {
                    if (simulation.position >= simulation.positionKeepExitPosition) {
                        simulation.positionKeepState = PositionKeepState.NONE
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        if (behind < simulation.positionKeepExitDistance) {
                            simulation.positionKeepState = PositionKeepState.NONE
                            simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                        }
                    }
                }

                PositionKeepState.PACE_DOWN -> {
                    if (simulation.position >= simulation.positionKeepExitPosition) {
                        simulation.positionKeepState = PositionKeepState.NONE
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        if (
                            paceMakerIsSelf ||
                            behind > simulation.positionKeepExitDistance ||
                            simulation.operatingSkills.any { it.totalSpeed > 0 }
                        ) {
                            simulation.positionKeepState = PositionKeepState.NONE
                            simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                        }
                    }
                }

                PositionKeepState.PACE_UP_EX -> {
                    if (simulation.position >= simulation.positionKeepExitPosition) {
                        simulation.positionKeepState = PositionKeepState.NONE
                        simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                    } else {
                        if (behind <= 0) {
                            simulation.positionKeepState = PositionKeepState.NONE
                            simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                        }
                    }
                }
            }
        }

        PositionKeepMode.SPEED_UP -> {
            if (simulation.positionKeepState == PositionKeepState.NONE) {
                if (simulation.frameElapsed < simulation.positionKeepNextFrame) return
                if (keepRandom.nextInt(100) < setting.positionKeepRate && keepRandom.nextDouble() < setting.positionKeepSpeedUpOvertakeRate) {
                    simulation.positionKeepState = PositionKeepState.SPEED_UP
                    simulation.positionKeepExitPosition =
                        simulation.position + floor(setting.sectionLength) * (if (setting.oonige) 3 else 1)
                } else {
                    simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                }
            } else {
                if (simulation.position >= simulation.positionKeepExitPosition) {
                    simulation.positionKeepState = PositionKeepState.NONE
                    simulation.positionKeepNextFrame = simulation.frameElapsed + framePerSecond * 3
                }
            }
        }
    }
}

// 【派生版で追加】持久力を減らす。noHpConsumption のときは減らさない（既定は upstream と同じ引き算）。
// 2026-12-19: 使おうとした量を、デバフ [debuff] とそれ以外に分けて記録する（記録だけで、減らし方は変えない）
private fun RaceState.consumeSp(amount: Double, debuff: Boolean = false) {
    if (debuff) simulation.debuffSpConsumed += amount else simulation.runSpConsumed += amount
    if (!setting.noHpConsumption) simulation.sp -= amount
}

// 【派生版で追加】相手のデバフ [type] の1発が当たるか（2026-12-19）。当たる確率の指定（debuffActivateRates）にその種類が無ければ、
// upstream どおり必ず当たり、乱数も引かない。指定があれば専用の乱数（"debuffActivate"）を1つ引く。分割モードではほかの乱数の流れを変えない
private fun IRaceSetting.debuffHits(type: DebuffType, raceRandom: RaceRandom): Boolean {
    val rate = debuffActivateRates?.get(type) ?: return true
    return raceRandom.of("debuffActivate").nextDouble() * 100.0 < rate
}
