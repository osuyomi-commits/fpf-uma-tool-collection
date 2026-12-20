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
import kotlin.math.roundToLong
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
 *     位置が決まっているスキルは、1組あたり fixed_position_runs 回（【派生版で変更】2026-12-19: 既定 1 → 100）。
 *   - 【派生版で変更】2026-12-19: 分位はスキルごとに独立に割り当てる（quantile_mode=INDEPENDENT、既定）。
 *     測るスキルは i 回目に分位 (i+0.5)/Q。対照のスキル k は、組 s とスキルの id から決まる 0..Q-1 の並べ替え π_{s,k} で
 *     (π_{s,k}(i)+0.5)/Q（ラテン超方格: どのスキルも Q 通りを1回ずつ通るが、スキルどうしの発動位置に相関がない）。
 *     対照だけのレースとスキルありのレースで、対照のスキルの分位は同じ（並べ替えは対照のスキルの id だけで決まる）。
 *     SHARED にすると前と同じく、1回のレースの全スキルに同じ分位 (i+0.5)/Q がかかる。
 *   - 【派生版で変更】2026-12-19: スキル発動の調整の既定は NONE（ゲームどおり）。賢さの発動判定（max(100−9000/賢さ, 20)%）・random_lot・
 *     区間ごとの速度の乱数・掛かり・出遅れ・下り坂モード・スパート候補の判定を毎レース引く。どれも用途ごと・スキルごとの乱数
 *     （"skill:<id>"・"section"・"temptation"・"startDelay"・"downSlope"・"spurt" など）で引くので、同じ種なら対照とスキルありで
 *     同じ値になり、測るスキルを足してもほかの用途の乱数の並びはずれない（レースの途中で状態が分かれた後に引く分は、分かれた状態で引く）。
 *     ALL を指定すると前と同じく全部止める（発動率 100%・random_lot は必ず満たす・区間の速度は中央値）。
 *   - 【派生版で追加】2026-12-20: 測るスキルの賢さの発動判定は、発動率をそろえる（lot_mode=STRATIFIED、既定）。
 *     抽選のあるスキルはどれも、走らせる n 回（1組の回数 × S）のうちちょうど round(n × 発動率) 回だけ判定を通す（RaceSetting.forcedLots）。
 *     発動率はエンジンの式（RaceSetting.skillActivateRate）のままで全スキル同じ。どの回で通すかは組ごとの並べ替え（lotPassed）で決め、
 *     スキルによらず同じなので、発動位置の分位とは独立。抽選の乱数そのものは引く（そのスキルの発動位置の乱数の並びはずれない）。
 *     前は各回で抽選を引いていたので、実際に通った割合がスキルごとに理論の発動率から上下にずれ、点数がその分ぶれていた（RANDOM で前と同じ）。
 *     抽選の無いスキル（固有・ほとんどの緑スキル）と、対照のスキルの抽選は今までどおり（対照のスキルは対照とスキルありで同じ値）。
 *   - 止められない乱数（ゲート・追い比べ・位置取り調整・リード確保・近似条件など）は、種の組 s=0..S-1 で平均する。
 *     組 s・分位 i の種は mixSeed(mixSeed(seed, s), i)（位置が決まっているスキルの j 回目は i=-1-j）。分位ごとに種も変えるので、
 *     組の平均には Q 回分の乱数が入る。
 *   - 【派生版で追加】相手のデバフ（debuffs・debuff_percents）は、対照とスキルありの両方で受ける。受ける位置は用途ごとの乱数
 *     （"debuff"・"staminaDrain"）で決まるので、同じ種なら両方で同じ位置になり、ほかの用途の乱数の並びもずれない（check_stamina と同じ考え方）。
 *   - 平均 = 組ごとの平均（分位で平均、発動しなかった分位は差 0 のまま入れる）の平均。
 *     CI95 = t(0.975, S-1) × 組ごとの平均の標準偏差 / √S。S=1 では出さない。
 *   - 【派生版で追加】2026-12-19: 適性・ステータスの比べ（target_aptitudes・target_statuses）。
 *     短縮秒数 = 今の想定の uma のゴールタイム − uma の1つだけ（適性かステータス）を変えたゴールタイム。対照のスキルは両方で持つ。
 *     位置が決まっているスキルと同じ扱いで、対照のレースを使い回し、同じ組・同じ回・同じ種で走らせる（対照に位置が乱数のスキルがあれば
 *     Q 個の分位の回で、対照のスキルの分位は対照と同じ並べ替え。無ければ fixed_position_runs 回）。平均と CI95 はスキルと同じ式。
 *     変えるのは入力の uma の値（画面に出るステータス・適性）。やる気・1200 超えの半減・コースの補正・緑スキルの加算・適性の補正は
 *     エンジンの今の計算がそのまま通る。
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
    // 【派生版で追加】発動判定に使った発動率（0〜1。抽選の無いスキルは null。2026-12-20）
    val lotRate: Double? = null,
)

/**
 * 【派生版で追加】適性・ステータスを1つだけ変えた比べの測定結果（2026-12-19）。
 * 項目の意味はスキルの SkillStrengthResult と同じ（発動率は無い）。
 * 短縮秒数 = 今の想定のゴールタイム − その1つだけ変えたゴールタイム（正ほど速くなる）
 */
data class VariantStrengthResult(
    val variant: UmaVariant,
    // 回した分位の数（対照に位置が乱数のスキルがあれば Q、無ければ 1）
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
)

/** 見込み */
data class MeasureEstimate(
    val targets: Int,
    val randomTargets: Int,
    val fixedTargets: Int,
    val controlRaces: Int,
    val targetRaces: Int,
    // 【派生版で追加】適性・ステータスの比べの数（2026-12-19。既定 0 なら前と同じ）
    val variantTargets: Int = 0,
    // 【派生版で追加】適性・ステータスの比べのレース数（targetRaces とは別に数える）
    val variantRaces: Int = 0,
) {
    // 【派生版で変更】適性・ステータスの比べのレースも足す（無ければ前と同じ）
    val totalRaces get() = controlRaces + targetRaces + variantRaces
}

/** 測定全体の結果 */
data class MeasureOutcome(
    val spec: MeasureSpec,
    val estimate: MeasureEstimate,
    val results: List<SkillStrengthResult>,
    val elapsedMs: Long,
    val threads: Int,
    // 【派生版で追加】適性・ステータスの比べの結果（2026-12-19。入力の順。頼まなければ空）
    val variantResults: List<VariantStrengthResult> = emptyList(),
)

/** 1レースの結果（ゴールタイムと、測るスキルが発動したか） */
private class RaceOutcome(val time: Double, val activated: Boolean)

/** 見込みのレース数 */
fun estimateMeasure(spec: MeasureSpec): MeasureEstimate {
    val randomTargets = spec.targets.count { spec.usesQuantiles(it) }
    val fixedTargets = spec.targets.size - randomTargets
    // 対照は「分位を回す組」と「q=0.5 の組」で別に走らせる（スキルありとは別に1回ずつ、全対象で使い回す）
    // 【派生版で変更】2026-12-19: 適性・ステータスの比べも同じ対照を使い回す（どちらの組を使うかは variantUsesQuantiles）
    val controlRaces = (if (spec.needRandomGrid(randomTargets)) spec.seeds * spec.quantiles else 0) +
            (if (spec.needFixedGrid(fixedTargets)) spec.seeds * spec.fixedRuns else 0)
    val targetRaces = spec.targets.sumOf { spec.runsPerSeed(it) * spec.seeds }
    // 【派生版で追加】適性・ステータスの比べのレース数（比べごとに S × 1組の回数）
    val variantRaces = spec.variants.size * spec.variantRunsPerSeed * spec.seeds
    return MeasureEstimate(spec.targets.size, randomTargets, fixedTargets, controlRaces, targetRaces, spec.variants.size, variantRaces)
}

/** 【派生版で追加】対照の「分位の組」を走らせるか（位置が乱数で決まる対象か、分位で回す適性・ステータスの比べがあるとき） */
private fun MeasureSpec.needRandomGrid(randomTargets: Int): Boolean =
    randomTargets > 0 || (variants.isNotEmpty() && variantUsesQuantiles)

/** 【派生版で追加】対照の「位置が決まっている組」を走らせるか（位置が決まっている対象か、分位で回さない適性・ステータスの比べがあるとき） */
private fun MeasureSpec.needFixedGrid(fixedTargets: Int): Boolean =
    fixedTargets > 0 || (variants.isNotEmpty() && !variantUsesQuantiles)

/** 組 s・分位 i の種（i<0 は位置が決まっているスキル用の q=0.5 の -1-i 回目） */
fun pairSeed(baseSeed: Long, seedIndex: Int, quantileIndex: Int): Long {
    return RaceRandom.mixSeed(RaceRandom.mixSeed(baseSeed, seedIndex.toLong()), quantileIndex.toLong())
}

/** 分位 i（Q 個のうち）の値。i<0 は 0.5 */
fun quantileValue(quantileIndex: Int, quantiles: Int): Double {
    return if (quantileIndex < 0) 0.5 else (quantileIndex + 0.5) / quantiles
}

/** 【派生版で追加】組 s の分位の並べ替えの種（pairSeed とは別の系統にするため文字列で混ぜる） */
internal fun permutationKey(baseSeed: Long, seedIndex: Int): Long {
    return RaceRandom.mixSeed(RaceRandom.mixSeed(baseSeed, seedIndex.toLong()), "quantilePermutation")
}

/**
 * 【派生版で追加】0..count-1 をスキル [skillId] 用に並べ替えたときの [index] 番目（ラテン超方格の1列）。
 * 並べ替えは種 [key] とスキルの id だけで決まる（Fisher-Yates）。同じ key の中では、どのスキルも 0..count-1 を1回ずつ通り、
 * スキルどうしの並べ替えは別の乱数なので相関がない。毎回作り直す（count=100 で数百回の計算。1レースの計算よりずっと軽い）
 */
internal fun permutedQuantileIndex(key: Long, skillId: String, index: Int, count: Int): Int {
    val order = IntArray(count) { it }
    val random = Random(RaceRandom.mixSeed(key, "perm:$skillId"))
    for (k in count - 1 downTo 1) {
        val j = random.nextInt(k + 1)
        val t = order[k]
        order[k] = order[j]
        order[j] = t
    }
    return order[index]
}

/**
 * 【派生版で追加】組 [seedIndex]・回 [quantileIndex] のレースの設定（発動位置の分位を入れる）。対照とスキルありの両方で使う。
 * - SHARED: 前と同じく、全スキルに分位 quantileValue(quantileIndex, count)（activationRate）。
 * - INDEPENDENT: 測るスキル [target]（位置が乱数で決まるときだけ）に quantileValue(quantileIndex, count)、
 *   対照の位置が乱数のスキルには、スキルごとに並べ替えた分位（activationRates）。quantileIndex<0（位置が決まっているスキルの回）では
 *   対照に位置が乱数のスキルは無いので、分位は入れない。ペースメーカーのスキルの位置はペースメーカー用の乱数で決まる（対照とスキルありで同じ）。
 * [count]・[key] は skill_activation_positions のポジションキープなしの対照（組ごとに1回）で変える。
 */
internal fun MeasureSpec.settingForRun(
    base: RaceSetting,
    seedIndex: Int,
    quantileIndex: Int,
    target: SkillData?,
    count: Int = quantiles,
    key: Long = permutationKey(baseSeed, seedIndex),
): RaceSetting {
    // 【派生版で追加】測るスキルの発動判定の結果（lot_mode=STRATIFIED のとき。2026-12-20）。分位の入れ方とは別に足す
    val lots = target?.let { lotOverride(it, seedIndex, quantileIndex) }
    if (quantileMode == QuantileMode.SHARED) return base.copy(activationRate = quantileValue(quantileIndex, count), forcedLots = lots)
    val rates = HashMap<String, Double>()
    if (quantileIndex >= 0) {
        // 対照のスキル: スキルごとに並べ替えた分位
        controlRandomSkillIds.forEach { id ->
            rates[id] = (permutedQuantileIndex(key, id, quantileIndex, count) + 0.5) / count
        }
        // 測るスキル: i 回目は (i+0.5)/count（層化）
        if (target != null && target.hasRandomPosition()) rates[target.id] = quantileValue(quantileIndex, count)
    }
    // activationRate は入れない（載っていないスキルはそのスキル用の乱数）。乱数は用途ごとに分ける
    return base.copy(activationRate = null, activationRates = rates, splitRandom = true, forcedLots = lots)
}

/** 【派生版で追加】スキル [skill] の発動判定に使う発動率（抽選の無いスキルは null。2026-12-20） */
fun MeasureSpec.lotRateOf(skill: SkillData): Double? = if (hasLot(skill)) lotRate else null

/** 【派生版で追加】組 s の「発動判定を通す回」の並びの種（分位の並べ替え・pairSeed とは別の系統。2026-12-20） */
internal fun lotOrderKey(baseSeed: Long, seedIndex: Int): Long {
    return RaceRandom.mixSeed(RaceRandom.mixSeed(baseSeed, seedIndex.toLong()), "lotOrder")
}

/**
 * 【派生版で追加】測るスキル [target] が、組 [seedIndex] の [runIndex] 回目（0..runs-1）で発動判定を通すか（2026-12-20）。
 * 1つのスキルを走らせる全部の回 n = runs × S のうち、ちょうど k = round(n × lotRate) 回だけ通す。
 * 組ごとの数は k を S 組に割り振ったもの（k / S、余りは組 0 から1つずつ）。組の中では、組 s だけで決まる 0..runs-1 の並べ替え π_s で
 * π_s(runIndex) < 組の数 の回を通す。並べ替えはスキルによらない（同じ発動率・同じ回数のスキルは同じ回で通る）ので、
 * 発動位置の分位（i 回目に (i+0.5)/Q）とは独立で、どのスキルも同じ回だけ発動判定を通る
 */
internal fun MeasureSpec.lotPassed(target: SkillData, seedIndex: Int, runIndex: Int): Boolean {
    val runs = runsPerSeed(target)
    val total = (runs.toLong() * seeds * lotRate).roundToLong()
    val perSeed = total / seeds + (if (seedIndex < total % seeds) 1 else 0)
    return permutedQuantileIndex(lotOrderKey(baseSeed, seedIndex), "lot", runIndex, runs) < perSeed
}

/**
 * 【派生版で追加】レースに入れる発動判定の結果の指定（RaceSetting.forcedLots。2026-12-20）。
 * STRATIFIED で、測るスキルに抽選があり、発動率が 100% 未満のときだけ指定する（それ以外は null＝エンジンどおり抽選を引く。
 * 100% なら抽選でも必ず通るので同じ）。[quantileIndex] は settingForRun と同じ（0 以上は分位の回、負は位置が決まっている回 -1-j）
 */
internal fun MeasureSpec.lotOverride(target: SkillData, seedIndex: Int, quantileIndex: Int): Map<String, Boolean>? {
    if (lotMode != LotMode.STRATIFIED || !hasLot(target) || lotRate >= 1.0) return null
    val runIndex = if (quantileIndex >= 0) quantileIndex else -1 - quantileIndex
    // skill_activation_positions のポジションキープなしの対照のように、回の数が runsPerSeed と違う使い方では指定しない
    if (runIndex >= runsPerSeed(target)) return null
    return mapOf(target.id to lotPassed(target, seedIndex, runIndex))
}

/** 1レース走らせる（【派生版で変更】2026-12-19: 分位の入れ方を settingForRun にまとめた） */
private fun runRace(spec: MeasureSpec, base: RaceSetting, seedIndex: Int, quantileIndex: Int, target: SkillData?): RaceOutcome {
    val setting = spec.settingForRun(base, seedIndex, quantileIndex, target)
    return runRaceWithSeed(spec, setting, pairSeed(spec.baseSeed, seedIndex, quantileIndex), target?.id)
}

/** 【派生版で追加】種を直に指定して1レース走らせる（設定の分位はできているもの） */
private fun runRaceWithSeed(spec: MeasureSpec, setting: RaceSetting, seed: Long, targetId: String?): RaceOutcome {
    val (result, state) = RaceCalculator(spec.system, Random(seed)).simulate(setting)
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

    // 【派生版で変更】2026-12-19: 適性・ステータスの比べがあるときも対照を走らせる（estimateMeasure と同じ判定）
    val needRandomGrid = spec.needRandomGrid(estimate.randomTargets)
    val needFixedGrid = spec.needFixedGrid(estimate.fixedTargets)
    // 対照のタイム: [s][i]（分位の組）と [s]（q=0.5 の組）
    val (controlGrid, controlFixed) = withContext(dispatcher) {
        coroutineScope {
            val grid = if (needRandomGrid) {
                (0 until seeds).map { s ->
                    async {
                        DoubleArray(quantiles) { i ->
                            runRace(spec, controlSetting, s, i, null).time
                        }.also { report(quantiles) }
                    }
                }.awaitAll()
            } else emptyList()
            val fixed = if (needFixedGrid) {
                (0 until seeds).map { s ->
                    async {
                        DoubleArray(spec.fixedRuns) { j ->
                            runRace(spec, controlSetting, s, -1 - j, null).time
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
                                // 【派生版で変更】分位は settingForRun で入れる（対照のレースと同じ組・同じ回なら、対照のスキルの分位も同じ）
                                val outcome = runRace(spec, setting, s, quantileIndex, target)
                                val controlTime = if (useQuantiles) controlGrid[s][i] else controlFixed[s][i]
                                diffs[i] = controlTime - outcome.time
                                activated[i] = outcome.activated
                            }
                            report(runs)
                            diffs to activated
                        }
                    }.awaitAll()
                    aggregate(target, spec.quantileCount(target), runs, perSeed, spec.lotRateOf(target))
                }
            }.awaitAll()
        }
    }

    // 【派生版で追加】適性・ステータスの比べ（2026-12-19）。
    // 対照のレース（上の controlGrid / controlFixed）と、uma の1つだけを変えたレースを、同じ組 s・同じ回 i・同じ種で走らせる。
    // 持つスキルは対照のスキルだけ（測るスキルは無し）なので、settingForRun の分位は対照と同じ（位置が乱数の対照のスキルは並べ替えた分位のまま）。
    // 乱数は用途ごと・スキルごとのキーで引くので、一様乱数の値は対照と同じ。ステータス・適性が変わって閾値（賢さの発動率・掛かりの確率・
    // 区間の速度の乱数の上限など）が変わるのは本物の効果としてそのまま入る
    val variantResults = withContext(dispatcher) {
        coroutineScope {
            spec.variants.map { variant ->
                async {
                    val useQuantiles = spec.variantUsesQuantiles
                    val runs = spec.variantRunsPerSeed
                    // 変えるのは走者の能力だけ（対照のスキル・デバフ・ポジションキープなどは対照と同じ）
                    val setting = spec.baseSetting(spec.controlSkills, variant.apply(spec.uma))
                    // 組ごとに並列に回す
                    val perSeed = (0 until seeds).map { s ->
                        async {
                            val diffs = DoubleArray(runs)
                            for (i in 0 until runs) {
                                val quantileIndex = if (useQuantiles) i else -1 - i
                                // 測るスキルは無い（target = null）。対照と同じ種・同じ分位
                                val outcome = runRace(spec, setting, s, quantileIndex, null)
                                val controlTime = if (useQuantiles) controlGrid[s][i] else controlFixed[s][i]
                                diffs[i] = controlTime - outcome.time
                            }
                            report(runs)
                            diffs
                        }
                    }.awaitAll()
                    aggregateVariant(variant, spec.variantQuantileCount, runs, perSeed)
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
        // 【派生版で追加】適性・ステータスの比べは入力の順のまま
        variantResults = variantResults,
    )
}

/** 【派生版で追加】適性・ステータスの比べの組ごとの差から集計する（スキルの aggregate と同じ式。発動率は無い） */
private fun aggregateVariant(variant: UmaVariant, q: Int, runs: Int, perSeed: List<DoubleArray>): VariantStrengthResult {
    // 組ごとの平均
    val seedMeans = perSeed.map { it.average() }
    val s = seedMeans.size
    val mean = seedMeans.average()
    // 組ごとの平均の標準偏差と CI95 の半幅（S=1 では出さない）
    val sd = if (s >= 2) sqrt(seedMeans.sumOf { (it - mean) * (it - mean) } / (s - 1)) else null
    val ci = sd?.let { tQuantile975(s - 1) * it / sqrt(s.toDouble()) }
    return VariantStrengthResult(
        variant = variant,
        quantiles = q,
        runsPerSeed = runs,
        seeds = s,
        pairs = runs * s,
        meanSeconds = mean,
        seedSd = sd,
        ci95Half = ci,
    )
}

/** 組ごとの差から集計する（【派生版で変更】skill_activation_positions でも使うため internal にした） */
internal fun aggregate(
    target: SkillData,
    q: Int,
    runs: Int,
    perSeed: List<Pair<DoubleArray, BooleanArray>>,
    // 【派生版で追加】発動判定に使った発動率（結果に書くだけ。2026-12-20）
    lotRate: Double? = null,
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
        lotRate = lotRate,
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
    // 【派生版で追加】適性・ステータスの比べ（2026-12-19）。頼んだときだけ書く（頼まなければ出力は前と同じ）
    variants.filterIsInstance<UmaVariant.Aptitude>().takeIf { it.isNotEmpty() }?.let { list ->
        putJsonArray("target_aptitudes") {
            list.forEach { v -> add(buildJsonObject { put("kind", v.key); put("from", v.from.name); put("to", v.to.name) }) }
        }
    }
    variants.filterIsInstance<UmaVariant.Status>().takeIf { it.isNotEmpty() }?.let { list ->
        putJsonArray("target_statuses") {
            list.forEach { v -> add(buildJsonObject { put("stat", v.key); put("from", v.from); put("delta", v.delta) }) }
        }
    }
    put("quantiles", quantiles)
    put("seeds", seeds)
    put("fixed_position_runs", fixedRuns)
    put("seed", baseSeed)
    put("hp_consumption", hpConsumption)
    // 【派生版で追加】相手のデバフ。指定したときだけ書く（指定しなければ出力は前と同じ）
    if (debuffs.isNotEmpty()) putJsonObject("debuffs") { debuffs.forEach { (type, count) -> put(type.label, count) } }
    if (debuffPercent > 0.0) putJsonArray("debuff_percents") { add(debuffPercent) }
    put("skill_activate_adjustment", skillActivateAdjustment.name)
    // 【派生版で追加】発動位置の分位の割り当て方（2026-12-19）
    put("quantile_mode", quantileMode.name)
    // 【派生版で追加】測るスキルの発動判定の扱いと、使った発動率（全スキル同じ。2026-12-20）
    put("lot_mode", lotMode.name)
    put("lot_rate", lotRate)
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
    // 【派生版で追加】適性・ステータスの比べ（2026-12-19）。頼んだときだけ書く
    if (variantTargets > 0) {
        put("aptitude_status_targets", variantTargets)
        put("aptitude_status_races", variantRaces)
    }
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
        // 【派生版で変更】2026-12-20: 長い説明をやめ、短くした（測り方の細目は conditions と道具の説明にある）
        "短縮秒数 = 対照だけのゴールタイム − 対照＋測るスキルのゴールタイム（秒、正ほど強い）。単騎・同じ種のペア比較、CI95 は種の組 S 個から。" +
                (if (spec.lotMode == LotMode.STRATIFIED) "発動判定のあるスキルは発動率 lot_rate にそろえて測った。" else "発動判定は各回で引いた。") +
                (if (spec.variants.isEmpty()) "" else "aptitude_status_results は uma の適性かステータスを1つだけ変えたときの短縮秒数。")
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
                // 【派生版で追加】発動判定に使った発動率（抽選の無いスキルは書かない＝必ず判定を通る。2026-12-20）
                r.lotRate?.let { put("lot_rate", it) }
                r.meanIfActivated?.let { put("mean_seconds_if_activated", it) }
            })
        }
    })
    // 【派生版で追加】適性・ステータスの比べの結果（2026-12-19）。頼んだときだけ書く。項目の名前はスキルの results とそろえた
    if (variantResults.isNotEmpty()) put("aptitude_status_results", buildJsonArray {
        variantResults.forEach { r -> add(r.toJson()) }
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
    appendLine("id,name,rarity,sp,random_position,quantiles,runs_per_seed,seeds,n,mean_seconds,ci95_half,ci95_low,ci95_high,seed_sd,activated_rate,mean_seconds_if_activated,lot_rate")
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
            // 【派生版で追加】発動判定に使った発動率（抽選の無いスキルは空。2026-12-20）
            r.lotRate?.toString() ?: "",
        )
        appendLine(cells.joinToString(","))
    }
}

/** 【派生版で追加】適性・ステータスの比べの1件の JSON（2026-12-19。項目の名前はスキルの results とそろえた） */
internal fun VariantStrengthResult.toJson(): JsonObject = buildJsonObject {
    put("kind", variant.kind)
    put("target", variant.key)
    put("name", variant.label)
    // 今の想定と変えた後の値（適性は S〜G、ステータスは数）
    when (val v = variant) {
        is UmaVariant.Aptitude -> {
            put("from", v.from.name)
            put("to", v.to.name)
        }
        is UmaVariant.Status -> {
            put("from", v.from)
            put("to", v.to)
            put("delta", v.delta)
        }
    }
    put("quantiles", quantiles)
    put("runs_per_seed", runsPerSeed)
    put("seeds", seeds)
    put("n", pairs)
    put("mean_seconds", meanSeconds)
    ci95Half?.let {
        put("ci95_half", it)
        put("ci95_low", meanSeconds - it)
        put("ci95_high", meanSeconds + it)
    }
    seedSd?.let { put("seed_sd", it) }
}

/** 【派生版で追加】適性・ステータスの比べの表（CSV、UTF-8・ヘッダーつき。2026-12-19） */
fun MeasureOutcome.toVariantCsv(): String = buildString {
    appendLine("kind,target,name,from,to,delta,quantiles,runs_per_seed,seeds,n,mean_seconds,ci95_half,ci95_low,ci95_high,seed_sd")
    variantResults.forEach { r ->
        // 今の想定・変えた後・伸ばす量（適性では伸ばす量は空）
        val (from, to, delta) = when (val v = r.variant) {
            is UmaVariant.Aptitude -> Triple(v.from.name, v.to.name, "")
            is UmaVariant.Status -> Triple(v.from.toString(), v.to.toString(), v.delta.toString())
        }
        val cells = listOf(
            r.variant.kind,
            r.variant.key,
            csvEscape(r.variant.label),
            from,
            to,
            delta,
            r.quantiles.toString(),
            r.runsPerSeed.toString(),
            r.seeds.toString(),
            r.pairs.toString(),
            r.meanSeconds.toString(),
            r.ci95Half?.toString() ?: "",
            r.ci95Half?.let { (r.meanSeconds - it).toString() } ?: "",
            r.ci95Half?.let { (r.meanSeconds + it).toString() } ?: "",
            r.seedSd?.toString() ?: "",
        )
        appendLine(cells.joinToString(","))
    }
}

private fun csvEscape(text: String): String {
    return if (text.any { it == ',' || it == '"' || it == '\n' }) "\"" + text.replace("\"", "\"\"") + "\"" else text
}

/** 1レースにかかる時間の目安（ms）を [count] 回走らせて測る（見込みの時間を出すため） */
fun sampleMsPerRace(spec: MeasureSpec, count: Int = 5): Double {
    val target = spec.targets.firstOrNull()
    // 【派生版で変更】分位は本番と同じ入れ方（組 0・分位の真ん中）
    val setting = spec.settingForRun(spec.baseSetting(spec.controlSkills + listOfNotNull(target)), 0, spec.quantiles / 2, target)
    // 1回目は JIT の暖機に回す
    runRaceWithSeed(spec, setting, 0L, null)
    val mark = TimeSource.Monotonic.markNow()
    repeat(count) { runRaceWithSeed(spec, setting, it + 1L, null) }
    return mark.elapsedNow().inWholeMicroseconds / 1000.0 / count
}
