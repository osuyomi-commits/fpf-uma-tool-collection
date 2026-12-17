/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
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
// 【派生版で追加】スキルの強さ（単騎の短縮秒数）の測定。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceRandom
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.RaceState
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.calc2.hasRandomPosition
import io.github.mee1080.umasim.race.data2.SkillData
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import kotlin.math.sqrt
import kotlin.random.Random
import kotlin.time.TimeSource

/*
 * 定義:
 *   スキルの強さ = 対照（土台のスキル）だけで走ったゴールタイム − 対照＋測るスキルで走ったゴールタイム（秒、正ほど強い）。
 *   ゴールタイムは upstream の RaceSimulationResult.raceTimeWithoutRunUp（助走を除いたタイム）。
 *
 * 回し方:
 *   - 1人で走る（upstream の calc2 は単騎のシミュレーション）。
 *   - 対照とスキルありは同じ種の Random で走らせて差をとる（ペア比較）。activationRate を入れるので
 *     乱数は用途ごとに分かれ（RaceRandom.split）、スキルを足しても他の用途の乱数の並びがずれない。
 *   - 発動位置が乱数で決まるスキル（対照に含まれる場合も）は、分位 q=(i+0.5)/Q（i=0..Q-1）ごとに走らせる。
 *     位置が決まっているスキルは q=0.5 で、1組あたり fixed_position_runs 回（既定 1）だけ。
 *   - 止められない乱数（ゲート・追い比べ・位置取り調整・リード確保・近似条件など）は、種の組 s=0..S-1 で平均する。
 *     組 s・分位 i の種は mixSeed(mixSeed(seed, s), i)（位置が決まっているスキルの j 回目は i=-1-j）。分位ごとに種も変えるので、
 *     組の平均には Q 回分の乱数が入る。
 *   - 【派生版で追加】相手のデバフ（debuffs・debuff_percents）は、対照とスキルありの両方で受ける。受ける位置は用途ごとの乱数
 *     （"debuff"・"staminaDrain"）で決まるので、同じ種なら両方で同じ位置になり、ほかの用途の乱数の並びもずれない（check_stamina と同じ考え方）。
 *   - 平均 = 組ごとの平均（分位で平均、発動しなかった分位は差 0 のまま入れる）の平均。
 *     CI95 = t(0.975, S-1) × 組ごとの平均の標準偏差 / √S。S=1 では出さない。
 */

/** 1つのスキルの測定結果 */
data class SkillStrengthResult(
    val skill: SkillData,
    // 位置が乱数で決まるか（このスキル自身）
    val randomPosition: Boolean,
    // 回した分位の数（1 なら q=0.5 だけ）
    val quantiles: Int,
    // 1組で走らせた回数（分位で回すなら Q、回さないなら fixed_position_runs）
    val runsPerSeed: Int,
    val seeds: Int,
    // ペアの数（= runsPerSeed × seeds）
    val pairs: Int,
    // 平均の短縮秒数
    val meanSeconds: Double,
    // 組ごとの平均の標準偏差
    val seedSd: Double?,
    // CI95 の半幅
    val ci95Half: Double?,
    // 発動したペアの割合
    val activatedRate: Double,
    // 発動したペアだけの平均の短縮秒数
    val meanIfActivated: Double?,
)

/** 見込み */
data class MeasureEstimate(
    val targets: Int,
    val randomTargets: Int,
    val fixedTargets: Int,
    val controlRaces: Int,
    val targetRaces: Int,
) {
    val totalRaces get() = controlRaces + targetRaces
}

/** 測定全体の結果 */
data class MeasureOutcome(
    val spec: MeasureSpec,
    val estimate: MeasureEstimate,
    val results: List<SkillStrengthResult>,
    val elapsedMs: Long,
    val threads: Int,
)

/** 1レースの結果（ゴールタイムと、測るスキルが発動したか） */
private class RaceOutcome(val time: Double, val activated: Boolean)

/** 見込みのレース数 */
fun estimateMeasure(spec: MeasureSpec): MeasureEstimate {
    val randomTargets = spec.targets.count { spec.usesQuantiles(it) }
    val fixedTargets = spec.targets.size - randomTargets
    // 対照は「分位を回す組」と「q=0.5 の組」で別に走らせる（スキルありとは別に1回ずつ、全対象で使い回す）
    val controlRaces = (if (randomTargets > 0) spec.seeds * spec.quantiles else 0) +
            (if (fixedTargets > 0) spec.seeds * spec.fixedRuns else 0)
    val targetRaces = spec.targets.sumOf { spec.runsPerSeed(it) * spec.seeds }
    return MeasureEstimate(spec.targets.size, randomTargets, fixedTargets, controlRaces, targetRaces)
}

/** 組 s・分位 i の種（i<0 は位置が決まっているスキル用の q=0.5 の -1-i 回目） */
fun pairSeed(baseSeed: Long, seedIndex: Int, quantileIndex: Int): Long {
    return RaceRandom.mixSeed(RaceRandom.mixSeed(baseSeed, seedIndex.toLong()), quantileIndex.toLong())
}

/** 分位 i（Q 個のうち）の値。i<0 は 0.5 */
fun quantileValue(quantileIndex: Int, quantiles: Int): Double {
    return if (quantileIndex < 0) 0.5 else (quantileIndex + 0.5) / quantiles
}

/** 1レース走らせる */
private fun runRace(spec: MeasureSpec, setting: RaceSetting, seed: Long, quantile: Double, targetId: String?): RaceOutcome {
    val (result, state) = RaceCalculator(spec.system, Random(seed)).simulate(setting.copy(activationRate = quantile))
    return RaceOutcome(result.raceTimeWithoutRunUp, targetId != null && state.triggered(targetId))
}

/** スキル [skillId] がこのレースで発動したか（パッシブはスタート時の発動として記録される） */
fun RaceState.triggered(skillId: String): Boolean {
    return simulation.frames.any { frame -> frame.triggeredSkills.any { it.invoke.skill.id == skillId } }
}

/** 自由度 df の t 分布の 97.5% 点（df>30 は 1.96 で近似） */
fun tQuantile975(df: Int): Double {
    val table = doubleArrayOf(
        12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
    )
    return if (df in 1..30) table[df - 1] else 1.96
}

/**
 * 測定する。[threads] 本で並列に回す（Dispatchers.Default を絞って使う）。
 * [progress] には（終わったレース数, 全レース数）が時々渡る。
 */
suspend fun measureSkillStrength(
    spec: MeasureSpec,
    threads: Int,
    progress: (Int, Int) -> Unit = { _, _ -> },
): MeasureOutcome {
    val start = TimeSource.Monotonic.markNow()
    val estimate = estimateMeasure(spec)
    val dispatcher = Dispatchers.Default.limitedParallelism(threads.coerceAtLeast(1))
    val controlSetting = spec.baseSetting(spec.controlSkills)
    val seeds = spec.seeds
    val quantiles = spec.quantiles
    var done = 0
    val doneLock = Mutex()
    suspend fun report(count: Int) {
        doneLock.lock()
        try {
            done += count
            progress(done, estimate.totalRaces)
        } finally {
            doneLock.unlock()
        }
    }

    val needRandomGrid = estimate.randomTargets > 0
    val needFixedGrid = estimate.fixedTargets > 0
    // 対照のタイム: [s][i]（分位の組）と [s]（q=0.5 の組）
    val (controlGrid, controlFixed) = withContext(dispatcher) {
        coroutineScope {
            val grid = if (needRandomGrid) {
                (0 until seeds).map { s ->
                    async {
                        DoubleArray(quantiles) { i ->
                            runRace(spec, controlSetting, pairSeed(spec.baseSeed, s, i), quantileValue(i, quantiles), null).time
                        }.also { report(quantiles) }
                    }
                }.awaitAll()
            } else emptyList()
            val fixed = if (needFixedGrid) {
                (0 until seeds).map { s ->
                    async {
                        DoubleArray(spec.fixedRuns) { j ->
                            runRace(spec, controlSetting, pairSeed(spec.baseSeed, s, -1 - j), 0.5, null).time
                        }.also { report(spec.fixedRuns) }
                    }
                }.awaitAll()
            } else emptyList()
            grid to fixed
        }
    }

    val results = withContext(dispatcher) {
        coroutineScope {
            spec.targets.map { target ->
                async {
                    val useQuantiles = spec.usesQuantiles(target)
                    val runs = spec.runsPerSeed(target)
                    val setting = spec.baseSetting(spec.controlSkills + target)
                    // 組ごとに並列に回す
                    val perSeed = (0 until seeds).map { s ->
                        async {
                            val diffs = DoubleArray(runs)
                            val activated = BooleanArray(runs)
                            for (i in 0 until runs) {
                                val quantileIndex = if (useQuantiles) i else -1 - i
                                val outcome = runRace(
                                    spec, setting, pairSeed(spec.baseSeed, s, quantileIndex),
                                    quantileValue(quantileIndex, quantiles), target.id,
                                )
                                val controlTime = if (useQuantiles) controlGrid[s][i] else controlFixed[s][i]
                                diffs[i] = controlTime - outcome.time
                                activated[i] = outcome.activated
                            }
                            report(runs)
                            diffs to activated
                        }
                    }.awaitAll()
                    aggregate(target, spec.quantileCount(target), runs, perSeed)
                }
            }.awaitAll()
        }
    }
    return MeasureOutcome(
        spec = spec,
        estimate = estimate,
        results = results.sortedByDescending { it.meanSeconds },
        elapsedMs = start.elapsedNow().inWholeMilliseconds,
        threads = threads,
    )
}

/** 組ごとの差から集計する（【派生版で変更】skill_activation_positions でも使うため internal にした） */
internal fun aggregate(
    target: SkillData,
    q: Int,
    runs: Int,
    perSeed: List<Pair<DoubleArray, BooleanArray>>,
): SkillStrengthResult {
    val seedMeans = perSeed.map { it.first.average() }
    val s = seedMeans.size
    val mean = seedMeans.average()
    val sd = if (s >= 2) sqrt(seedMeans.sumOf { (it - mean) * (it - mean) } / (s - 1)) else null
    val ci = sd?.let { tQuantile975(s - 1) * it / sqrt(s.toDouble()) }
    var activatedCount = 0
    var activatedSum = 0.0
    perSeed.forEach { (diffs, activated) ->
        diffs.indices.forEach { i ->
            if (activated[i]) {
                activatedCount++
                activatedSum += diffs[i]
            }
        }
    }
    val pairs = runs * s
    return SkillStrengthResult(
        skill = target,
        randomPosition = target.hasRandomPosition(),
        quantiles = q,
        runsPerSeed = runs,
        seeds = s,
        pairs = pairs,
        meanSeconds = mean,
        seedSd = sd,
        ci95Half = ci,
        activatedRate = activatedCount.toDouble() / pairs,
        meanIfActivated = if (activatedCount > 0) activatedSum / activatedCount else null,
    )
}

// ---- 出力 ----

/** 測定の条件の一式（JSON） */
fun MeasureSpec.conditionsJson(threads: Int): JsonObject = buildJsonObject {
    // 【派生版で変更】コースの JSON は list_green_speed_skills と共有する（中身は前と同じ）
    put("course", course.toJson())
    put("uma", umaJson(uma, emptyList()))
    putJsonArray("control_skills") { controlSkills.forEach { add(skillRefJson(it)) } }
    put("targets", if (targetsSpecified) "指定" else "その脚質・コースで発動しうる全スキル（upstream の compose と同じ絞り込み）")
    put("quantiles", quantiles)
    put("seeds", seeds)
    put("fixed_position_runs", fixedRuns)
    put("seed", baseSeed)
    put("hp_consumption", hpConsumption)
    // 【派生版で追加】相手のデバフ。指定したときだけ書く（指定しなければ出力は前と同じ）
    if (debuffs.isNotEmpty()) putJsonObject("debuffs") { debuffs.forEach { (type, count) -> put(type.label, count) } }
    if (debuffPercent > 0.0) putJsonArray("debuff_percents") { add(debuffPercent) }
    put("skill_activate_adjustment", skillActivateAdjustment.name)
    // 【派生版で追加】スパートの選び方（元の不具合を外したか。check_stamina と同じ形）。省略時は false＝外している
    put("original_spurt_choice", originalSpurtChoice)
    putJsonObject("position_keep") {
        put("mode", positionKeep.mode.name)
        positionKeep.rate?.let { put("rate", it) }
        positionKeep.virtualLeader?.let { put("virtual_leader", umaJson(it, it.hasSkills)) }
    }
    putJsonObject("system") {
        put("skill_lane_change_rate", system.skillLaneChangeRate)
        put("position_competition_rate", system.positionCompetitionRate)
        put("compete_fight_rate", system.competeFightRate)
        put("secure_lead_rate", system.secureLeadRate)
    }
    put("threads", threads)
    put("time_metric", "raceTimeWithoutRunUp（助走を除いたゴールタイム）")
}

/** コースの JSON（測定の条件と list_green_speed_skills で共有） */
internal fun CourseChoice.toJson(): JsonObject = buildJsonObject {
    put("racecourse", locationName)
    put("racecourse_id", track.location)
    put("course_id", track.course)
    put("course_name", detail.name)
    put("distance", detail.distance)
    put("surface", if (detail.surface == 1) "芝" else "ダート")
    put("turn", turnLabel(detail.turn))
    put("condition", track.condition.label)
    put("gate_count", track.gateCount)
}

// 【派生版で変更】list_green_speed_skills でも使うため internal にした
internal fun umaJson(status: UmaStatus, skills: List<SkillData>): JsonObject =
    buildJsonObject {
        put("name", status.charaName)
        put("speed", status.speed)
        put("stamina", status.stamina)
        put("power", status.power)
        put("guts", status.guts)
        put("wisdom", status.wisdom)
        put("condition", status.condition.label)
        put("style", status.style.text)
        put("distance_fit", status.distanceFit.name)
        put("surface_fit", status.surfaceFit.name)
        put("style_fit", status.styleFit.name)
        put("popularity", status.popularity)
        put("gate_number", status.gateNumber)
        put("unique_level", status.uniqueLevel)
        if (skills.isNotEmpty()) putJsonArray("skills") { skills.forEach { add(skillRefJson(it)) } }
    }

private fun skillRefJson(skill: SkillData): JsonObject = buildJsonObject {
    put("id", skill.id)
    put("name", skill.name)
    put("rarity", skill.rarity)
}

/** 見込み（JSON） */
fun MeasureEstimate.toJson(msPerRace: Double?, threads: Int): JsonObject = buildJsonObject {
    put("targets", targets)
    put("random_position_targets", randomTargets)
    put("fixed_position_targets", fixedTargets)
    put("control_races", controlRaces)
    put("target_races", targetRaces)
    put("total_races", totalRaces)
    if (msPerRace != null) {
        put("ms_per_race_sample", msPerRace)
        put("estimated_seconds", totalRaces * msPerRace / 1000.0 / threads)
        put("threads", threads)
    }
}

/** 結果の全体（JSON）。[dataInfo] には skill_data.txt のハッシュなどを入れる */
fun MeasureOutcome.toJson(dataInfo: Map<String, String>): JsonObject = buildJsonObject {
    put("format", RESULT_FORMAT)
    put(
        "definition",
        "短縮秒数 = 対照のスキルだけのゴールタイム − 対照＋測るスキルのゴールタイム（秒、正ほど強い）。単騎・同じ種でのペア比較。" +
                "位置が乱数で決まるスキルは分位 (i+0.5)/Q で回し、発動しなかった分位は 0 として平均。位置が決まっているスキルは q=0.5 で1組 fixed_position_runs 回。" +
                "CI95 は種の組 S 個の平均から t 分布で出す。"
    )
    put("conditions", spec.conditionsJson(threads))
    putJsonObject("data") {
        put("upstream_commit", UPSTREAM_COMMIT)
        dataInfo.forEach { (key, value) -> put(key, value) }
    }
    putJsonObject("stats") {
        put("total_races", estimate.totalRaces)
        put("elapsed_ms", elapsedMs)
        put("ms_per_race_wall", if (estimate.totalRaces > 0) elapsedMs.toDouble() / estimate.totalRaces else 0.0)
    }
    put("results", buildJsonArray {
        results.forEach { r ->
            add(buildJsonObject {
                put("id", r.skill.id)
                put("name", r.skill.name)
                put("rarity", r.skill.rarity)
                put("sp", r.skill.sp)
                put("random_position", r.randomPosition)
                put("quantiles", r.quantiles)
                put("runs_per_seed", r.runsPerSeed)
                put("seeds", r.seeds)
                put("n", r.pairs)
                put("mean_seconds", r.meanSeconds)
                r.ci95Half?.let {
                    put("ci95_half", it)
                    put("ci95_low", r.meanSeconds - it)
                    put("ci95_high", r.meanSeconds + it)
                }
                r.seedSd?.let { put("seed_sd", it) }
                put("activated_rate", r.activatedRate)
                r.meanIfActivated?.let { put("mean_seconds_if_activated", it) }
            })
        }
    })
    put("skipped", buildJsonArray {
        spec.skipped.forEach { (skill, reason) ->
            add(buildJsonObject {
                put("id", skill.id)
                put("name", skill.name)
                put("reason", reason)
            })
        }
    })
}

/** 結果の表（CSV、UTF-8・ヘッダーつき） */
fun MeasureOutcome.toCsv(): String = buildString {
    appendLine("id,name,rarity,sp,random_position,quantiles,runs_per_seed,seeds,n,mean_seconds,ci95_half,ci95_low,ci95_high,seed_sd,activated_rate,mean_seconds_if_activated")
    results.forEach { r ->
        val cells = listOf(
            r.skill.id,
            csvEscape(r.skill.name),
            r.skill.rarity,
            r.skill.sp.toString(),
            r.randomPosition.toString(),
            r.quantiles.toString(),
            r.runsPerSeed.toString(),
            r.seeds.toString(),
            r.pairs.toString(),
            r.meanSeconds.toString(),
            r.ci95Half?.toString() ?: "",
            r.ci95Half?.let { (r.meanSeconds - it).toString() } ?: "",
            r.ci95Half?.let { (r.meanSeconds + it).toString() } ?: "",
            r.seedSd?.toString() ?: "",
            r.activatedRate.toString(),
            r.meanIfActivated?.toString() ?: "",
        )
        appendLine(cells.joinToString(","))
    }
}

private fun csvEscape(text: String): String {
    return if (text.any { it == ',' || it == '"' || it == '\n' }) "\"" + text.replace("\"", "\"\"") + "\"" else text
}

/** 1レースにかかる時間の目安（ms）を [count] 回走らせて測る（見込みの時間を出すため） */
fun sampleMsPerRace(spec: MeasureSpec, count: Int = 5): Double {
    val setting = spec.baseSetting(spec.controlSkills + spec.targets.take(1))
    // 1回目は JIT の暖機に回す
    runRace(spec, setting, 0L, 0.5, null)
    val mark = TimeSource.Monotonic.markNow()
    repeat(count) { runRace(spec, setting, it + 1L, 0.5, null) }
    return mark.elapsedNow().inWholeMicroseconds / 1000.0 / count
}
