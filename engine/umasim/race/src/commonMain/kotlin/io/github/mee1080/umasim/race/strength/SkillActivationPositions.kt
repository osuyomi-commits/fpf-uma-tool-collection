/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-13 (not part of the original umasim).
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
// 【派生版で追加】スキルの発動位置（何 m 地点・どの区間）と、位置ごとの強さ、「加速している間」の目安の計算。
// 結果の JSON は SkillActivationPositionsJson.kt
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.OperatingSkill
import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceRandom
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.RaceSimulationResult
import io.github.mee1080.umasim.race.calc2.RaceState
import io.github.mee1080.umasim.race.calc2.hasRandomPosition
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.PositionKeepState
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.secondPerFrame
import io.github.mee1080.umasim.race.data2.SkillData
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlin.random.Random
import kotlin.time.TimeSource

/*
 * 回し方は measure_skill_strength（SkillStrengthMeasurer.kt）と同じ:
 *   - 対照（control_skills だけ）と、対照＋調べるスキル1つを、同じ種・同じ分位で1対で走らせる。
 *   - 発動位置が乱数で決まるスキル（対照に含まれる場合も）は分位 q=(i+0.5)/Q ごと、決まっているスキルは fixed_position_runs 回。
 *     【派生版で変更】2026-12-19: 分位の入れ方は measure_skill_strength と同じ settingForRun（既定はスキルごとに独立。quantile_mode=SHARED で前と同じ）。
 *   - 種は pairSeed。分位・種・回数・skill_activate_adjustment が同じなら、位置ごとの短縮秒数の平均は measure_skill_strength の平均と一致する。
 *   - 【派生版で変更】2026-12-19: measure_skill_strength の既定は NONE（発動判定あり）・fixed_position_runs 100 に変えたが、
 *     この道具は発動位置と「加速している間」を見るためのものなので、既定は前と同じ ALL（全乱数固定）・1 回のままにする。
 *
 * フレームの読み方（calc2 の updateFrame の順番）:
 *   - frames[0] はスタート時。frames[k]（k>=1）は k 回目の移動。移動のあとでスキルの発動を判定する。
 *     → frames[k] で発動したスキルの位置は frames[k].startPosition + movement、効くのは k+1 回目の移動から。
 *   - ゴールした移動のフレームは frames に入らない。
 *   - k 回目の移動のあとの速度は frames[k+1].speed（ポジションキープなど、移動 k で使った状態も frames[k+1] に入る）。
 */

/** 分位の数 Q の既定（位置ごとに1行返すので、measure_skill_strength の既定より少なくする） */
const val DEFAULT_POSITION_QUANTILES = 20

/** 種の組の数 S の既定（位置ごとの CI95 は S 個の差から出すので、measure_skill_strength の既定より多くする） */
const val DEFAULT_POSITION_SEEDS = 20

/** 1回に調べるスキルの数の上限 */
const val MAX_POSITION_TARGETS = 10

/** 分位の数の上限 */
const val MAX_POSITION_QUANTILES = 200

/** 発動位置の調べの入力 */
data class PositionSpec(
    // 条件・対照・調べるスキルは measure_skill_strength と同じ形
    val measure: MeasureSpec,
    // true なら位置ごとの短縮秒数も返す
    val measureByPosition: Boolean,
)

/** 入力を読む。measure_skill_strength と同じ読み取り（parseMeasureRequest）を通し、この道具の決まりだけ足す */
fun parsePositionRequest(root: JsonObject): PositionSpec {
    val names = root["target_skills"] as? JsonArray
    if (names.isNullOrEmpty()) {
        throw InputException(
            "調べるスキル（target_skills）が必要です（1〜$MAX_POSITION_TARGETS 本の配列）。" +
                    "全スキルをまとめて見るときは measure_skill_strength を使ってください"
        )
    }
    // 【派生版で追加】相手のデバフは measure_skill_strength だけに足した。この道具では受けない（書いても黙って効かせない）
    listOf("debuffs", "debuff_percents").firstOrNull { root[it] != null && root[it] != JsonNull }?.let {
        throw InputException("$it は skill_activation_positions では使えません（measure_skill_strength と check_stamina で使えます）")
    }
    // 【派生版で追加】2026-12-19: 適性・ステータスの比べは measure_skill_strength だけに足した。この道具では測らない（書いても黙って無視しない）
    listOf("target_aptitudes", "target_statuses").firstOrNull { root[it] != null && root[it] != JsonNull }?.let {
        throw InputException("$it は skill_activation_positions では使えません（measure_skill_strength で使えます）")
    }
    // 【派生版で変更】2026-12-19: スキル発動の調整と fixed_position_runs の既定は、この道具では前と同じ ALL と 1
    val measure = parseMeasureRequest(
        root, DEFAULT_POSITION_QUANTILES, DEFAULT_POSITION_SEEDS,
        defaultAdjustment = SkillActivateAdjustment.ALL, defaultFixedRuns = 1,
    )
    if (measure.targets.size > MAX_POSITION_TARGETS) {
        throw InputException("調べるスキル（target_skills）は $MAX_POSITION_TARGETS 本までです: ${measure.targets.size} 本")
    }
    if (measure.targets.isEmpty()) {
        val reasons = measure.skipped.joinToString("、") { "${it.first.name}（${it.second}）" }
        throw InputException("調べるスキルが残りません: $reasons")
    }
    if (measure.quantiles > MAX_POSITION_QUANTILES) {
        throw InputException("分位の数（quantiles）は、この道具では 1〜$MAX_POSITION_QUANTILES で指定してください")
    }
    val byPosition = when (val element = root["measure_by_position"]) {
        null, JsonNull -> false
        else -> (element as? JsonPrimitive)?.booleanOrNull
            ?: throw InputException("位置ごとの短縮秒数を返すか（measure_by_position）は true か false で指定してください: $element")
    }
    return PositionSpec(measure, byPosition)
}

// ---- 「加速している間」の目安 ----

/** 加速の区間の種類 */
enum class WindowKind(val id: String, val label: String) {
    START("start", "序盤加速（スタートから序盤の目標速度まで）"),
    LATE("late", "終盤加速（終盤入りから目標速度まで）"),
    SPURT("spurt", "遅れて始まったスパートの加速（終盤入りより後にスパートが始まったときだけ）"),
}

/** 実際に加速していた一続きの区間（[startM, endM)） */
internal class AccelSegment(val startM: Double, val endM: Double, val frames: Int)

/**
 * 素の目標速度（坂・スキル・ポジションキープなどを入れない、序盤の目標速度かスパートの目標速度）に届くまで。
 * しらす丼さんのシートの「序盤加速」「終盤加速」と比べるための値
 */
internal class PlainTargetReach(
    val targetSpeed: Double,
    // 届いた位置（届かなければ null）
    val endM: Double?,
    val seconds: Double?,
)

/** 1レースの「加速している間」 */
internal class AccelWindow(
    val kind: WindowKind,
    val startM: Double,
    val endM: Double,
    // 区間の長さ（移動の回数）
    val frames: Int,
    // 目標速度に届いて終わったか（届く前に区間が終わったら false）
    val reached: Boolean,
    val endReason: String,
    // 終わったときの速度（m/s）
    val endSpeed: Double,
    // 区間の中で実際に加速していた所
    val segments: List<AccelSegment>,
    // 区間が終わったあと、次の区切りまでに加速していた移動の数（速度スキルなどで目標速度が上がると増える）
    val acceleratingFramesAfter: Int,
    // 区間の中で判定に影響しうるもの
    val influences: Set<String>,
    val plainTarget: PlainTargetReach,
) {
    val acceleratingFrames get() = segments.sumOf { it.frames }

    /** 位置 [position] がこの区間の中か（両端を含む） */
    fun contains(position: Double) = position in startM..endM

    /** 位置 [position] から始まる移動が、実際に加速していた所に入るか */
    fun isAccelerating(position: Double) = segments.any { position >= it.startM && position < it.endM }
}

/** k 回目の移動のあとの位置 */
private fun RaceState.positionAfter(k: Int): Double = simulation.frames[k].let { it.startPosition + it.movement }

/**
 * k 回目の移動で、加速度をすべて使って加速したか（＝まだ目標速度に届いていないか）。
 * エンジンは min(速度 + 加速度×時間, 目標速度) で速度を決めるので、増え方が 加速度×時間 より小さければ目標速度に届いている。
 * 目標速度の値と直接比べないのは、全開スパートのとき frames の目標速度に上限なしの値が足されていて読めないため。
 * スタートダッシュ（v0 まで）は v0 で頭打ちになるので、速度が上がっていれば加速とみなす。
 */
private fun RaceState.isAcceleratingAt(k: Int): Boolean {
    val frames = simulation.frames
    if (k < 1 || k + 1 >= frames.size) return false
    val before = frames[k].speed
    val after = frames[k + 1].speed
    if (before < setting.v0) return after > before
    return after >= before + frames[k].acceleration * secondPerFrame - 1e-9
}

/** 移動 k で目標速度・加速度に影響しうるものを集める */
private fun RaceState.collectInfluences(k: Int, into: MutableSet<String>) {
    val frames = simulation.frames
    // 移動 k で使った状態は、次のフレームの記録に入る
    val next = frames.getOrNull(k + 1) ?: return
    when (next.positionKeepState) {
        PositionKeepState.NONE -> Unit
        PositionKeepState.PACE_DOWN -> into += "ポジションキープ（ペースダウン）"
        else -> into += "ポジションキープ（ペースアップ・スピードアップ・追い抜き）"
    }
    if (next.temptation) into += "掛かり"
    if (next.downSlopeMode) into += "下り坂モード"
    if (next.leadCompetition) into += "位置取り争い"
    if (next.competeFight) into += "追い比べ"
    if (next.conservePower) into += "脚色十分（加速度が上がる）"
    if (next.positionCompetition) into += "位置取り調整"
    if (next.secureLead) into += "リード確保"
    if (frames[k].sp <= 0.0) into += "体力切れ"
    if (isInSlopeUp(frames[k].startPosition)) into += "上り坂"
    // 移動 k で効いていたスキルは、1つ前のフレームの記録に入る
    frames[k - 1].operatingSkills.forEach {
        if (it.acceleration != 0.0) into += "対照の加速スキル"
        if (it.totalSpeed != 0.0 || it.currentSpeed != 0.0) into += "対照の速度スキル"
    }
}

/**
 * [startFrame] 回目の移動のあとから、目標速度に届く最初の移動までを調べる。
 * [limit] 回目の移動までに届かなければ [limitReason] で終わる。
 * ペースダウン中（ポジションキープで目標速度が下げられている間）は、届いたとみなさない。
 * [plainSpeed] は素の目標速度で、[plainLimit] 回目の移動までに届いたかを別に調べる。
 */
private fun RaceState.traceWindow(
    kind: WindowKind,
    startFrame: Int,
    startM: Double,
    limit: Int,
    limitReason: String,
    plainSpeed: Double,
    plainLimit: Int,
): AccelWindow {
    val frames = simulation.frames
    val influences = linkedSetOf<String>()
    val segments = mutableListOf<AccelSegment>()
    var segmentStart = -1
    // 加速していた区間を [lastFrame] 回目の移動までで閉じる
    fun closeSegment(lastFrame: Int) {
        if (segmentStart < 0) return
        // 最初の移動から加速しているときは、区間の開始位置（コースの値）にそろえる
        val from = if (segmentStart == startFrame + 1) startM else frames[segmentStart].startPosition
        segments += AccelSegment(from, positionAfter(lastFrame), lastFrame - segmentStart + 1)
        segmentStart = -1
    }

    var endFrame = limit
    var reached = false
    var k = startFrame + 1
    while (k <= limit) {
        collectInfluences(k, influences)
        if (isAcceleratingAt(k)) {
            if (segmentStart < 0) segmentStart = k
        } else {
            closeSegment(k - 1)
            val paceDown = frames[k + 1].positionKeepState == PositionKeepState.PACE_DOWN
            if (frames[k].speed >= setting.v0 && !paceDown) {
                // この移動で加速が余った＝目標速度に届いた
                reached = true
                endFrame = k
                break
            }
        }
        k++
    }
    if (!reached) closeSegment(limit)

    // 素の目標速度に届いた移動
    val plainFrame = (startFrame + 1..plainLimit).firstOrNull { frames[it + 1].speed >= plainSpeed - 1e-9 }
    return AccelWindow(
        kind = kind,
        startM = startM,
        endM = if (endFrame > startFrame) positionAfter(endFrame) else startM,
        frames = endFrame - startFrame,
        reached = reached,
        endReason = if (reached) "目標速度に届いた" else limitReason,
        endSpeed = frames[endFrame + 1].speed,
        segments = segments,
        acceleratingFramesAfter = (endFrame + 1..limit).count { isAcceleratingAt(it) },
        influences = influences,
        plainTarget = PlainTargetReach(
            targetSpeed = plainSpeed,
            endM = plainFrame?.let { positionAfter(it) },
            seconds = plainFrame?.let { (it - startFrame) * secondPerFrame },
        ),
    )
}

/** 1レースのフレームから「加速している間」を読む */
internal fun RaceState.traceAccelWindows(): List<AccelWindow> {
    val frames = simulation.frames
    // 移動のあとの速度まで読める最後の移動（ゴールした移動は frames に入らない）
    val last = frames.size - 2
    if (last < 1) return emptyList()
    // 位置 position を越えた移動（越えなければ null）
    fun crossing(position: Double): Int? = (1..last).firstOrNull {
        frames[it].startPosition < position && positionAfter(it) >= position
    }

    val windows = mutableListOf<AccelWindow>()
    // 序盤の素の目標速度は v1（脚質の係数と賢さの区間補正の真ん中）。ALL（全乱数固定）ではエンジンの値と同じ
    val middle = crossing(setting.phase1Start) ?: last
    windows += traceWindow(
        WindowKind.START, 0, frames[0].startPosition, middle, "目標速度に届く前に序盤が終わった", setting.v1, middle,
    )
    val late = crossing(setting.phase2Start) ?: return windows
    // スパートの素の目標速度（体力が足りないときは、エンジンが選んだスパートの速度）
    val spurtSpeed = simulation.spurtParameters?.speed ?: setting.maxSpurtSpeed
    // 終盤入りより後にスパートが始まった（体力が足りず、すぐにはスパートしなかった）とき
    val spurt = (late..last).firstOrNull { frames[it].spurting }?.takeIf { it > late }
    windows += traceWindow(
        WindowKind.LATE, late, setting.phase2Start, spurt ?: last,
        if (spurt != null) "目標速度に届く前にスパートが始まった" else "目標速度に届く前にゴールした", spurtSpeed, last,
    )
    if (spurt != null) {
        windows += traceWindow(
            WindowKind.SPURT, spurt, positionAfter(spurt), last, "目標速度に届く前にゴールした", spurtSpeed, last,
        )
    }
    return windows
}

// ---- 発動の読み取り ----

/** 1回の発動 */
internal class Activation(
    // スキルの何段目の効果か（データの invokes の index）
    val stage: Int,
    val positionM: Double,
    // 効果時間のあるものか（常時・回復だけなどは false）
    val timed: Boolean,
    // エンジンが計算した効果時間（秒。距離の倍率などを掛けたあと）
    val engineSeconds: Double,
    // 実際に効いた時間（秒）。フレーム単位。ゴールで切れたらそこまで
    val seconds: Double,
    val endM: Double,
    val endedByGoal: Boolean,
    // 効果中に、実際に加速していた（目標速度に届いていなかった）秒数
    val acceleratingSeconds: Double,
    // 効果中の移動の開始位置（加速の区間との重なりを数えるため）
    val movePositions: DoubleArray,
)

/** スキル [skillId] の発動を、起きた順に読む */
internal fun RaceState.readActivations(skillId: String, result: RaceSimulationResult): List<Activation> {
    return buildList {
        simulation.frames.forEachIndexed { k, frame ->
            frame.triggeredSkills.filter { it.invoke.skill.id == skillId }.forEach { triggered ->
                add(readActivation(k, triggered.invoke.invoke.index, triggered.operating, result))
            }
        }
    }
}

private fun RaceState.readActivation(
    k: Int, stage: Int, operating: OperatingSkill?, result: RaceSimulationResult,
): Activation {
    val frames = simulation.frames
    val position = positionAfter(k)
    if (operating == null) {
        return Activation(stage, position, false, 0.0, 0.0, position, false, 0.0, DoubleArray(0))
    }
    // 効果が切れた移動（切れずにゴールしたら null）
    val ended = (k + 1 until frames.size).firstOrNull { j -> frames[j].endedSkills.any { it === operating } }
    val moves = (k + 1)..(ended ?: (frames.size - 1))
    return Activation(
        stage = stage,
        positionM = position,
        timed = true,
        engineSeconds = operating.duration,
        seconds = if (ended != null) (ended - k) * secondPerFrame else result.raceTime - k * secondPerFrame,
        endM = if (ended != null) positionAfter(ended) else setting.courseLength.toDouble(),
        endedByGoal = ended == null,
        acceleratingSeconds = moves.count { isAcceleratingAt(it) } * secondPerFrame,
        movePositions = DoubleArray(moves.count()) { frames[moves.first + it].startPosition },
    )
}

// ---- 走らせる ----

/** 1対（対照と、対照＋調べるスキル）の結果 */
internal class PairSample(
    // 分位の番号（位置が決まっているスキルは 0）
    val row: Int,
    val seedIndex: Int,
    // 短縮秒数（対照のタイム − スキルありのタイム）
    val diff: Double,
    val activations: List<Activation>,
    // 対照の「加速している間」
    val windows: List<AccelWindow>,
)

/** 対照の1レース */
internal class ControlSample(
    val windows: List<AccelWindow>,
    // 終盤入りから最高速のスパートができたか（体力が足りたか）
    val maxSpurt: Boolean,
)

/** 1つのスキルの結果 */
class SkillPositionResult internal constructor(
    val skill: SkillData,
    val randomPosition: Boolean,
    // 分位で回したか（false なら q=0.5 だけ）
    val usedQuantiles: Boolean,
    // 全体の強さ（measure_skill_strength と同じ集計）
    val strength: SkillStrengthResult,
    // 分位の順の行
    internal val rows: List<List<PairSample>>,
) {
    internal val samples get() = rows.flatten()
}

/** 全体の結果 */
class PositionOutcome internal constructor(
    val spec: PositionSpec,
    val estimate: MeasureEstimate,
    val results: List<SkillPositionResult>,
    internal val controls: List<ControlSample>,
    // ポジションキープなしで走らせた対照（種の組ごとに1回。元からなしなら空）
    internal val controlsWithoutKeep: List<ControlSample>,
    // 対照の基準の速度（m/s）
    val referenceSpeeds: Map<String, Double>,
    val elapsedMs: Long,
    val threads: Int,
)

/**
 * 1レース走らせる（measure_skill_strength と同じ走らせ方で、フレームも返す）。
 * 【派生版で変更】2026-12-19: 分位は呼ぶ側が settingForRun で入れた設定を渡す（前は全スキルに同じ分位 quantile を入れていた）
 */
internal fun runRaceWithFrames(
    spec: MeasureSpec, setting: RaceSetting, seed: Long,
): Pair<RaceSimulationResult, RaceState> {
    return RaceCalculator(spec.system, Random(seed)).simulate(setting)
}

/** 種の組ごとの差から強さを出す（measure_skill_strength と同じ集計） */
internal fun strengthOf(skill: SkillData, quantiles: Int, perSeed: List<List<PairSample>>): SkillStrengthResult {
    return aggregate(skill, quantiles, perSeed.first().size, perSeed.map { samples ->
        DoubleArray(samples.size) { samples[it].diff } to BooleanArray(samples.size) { samples[it].activations.isNotEmpty() }
    })
}

/** 発動位置を調べる。[threads] 本で並列に回す */
suspend fun findSkillActivationPositions(spec: PositionSpec, threads: Int): PositionOutcome {
    val start = TimeSource.Monotonic.markNow()
    val measure = spec.measure
    val controlSetting = measure.baseSetting(measure.controlSkills)
    val dispatcher = Dispatchers.Default.limitedParallelism(threads.coerceAtLeast(1))

    // 種の組 s について、targets を全部の分位（か q=0.5 の繰り返し）で走らせる。対照は1回だけ走らせて使い回す
    fun runSeed(
        s: Int, targets: List<SkillData>, useQuantiles: Boolean,
    ): Pair<List<ControlSample>, List<List<PairSample>>> {
        val controls = mutableListOf<ControlSample>()
        val samples = targets.map { mutableListOf<PairSample>() }
        val settings = targets.map { measure.baseSetting(measure.controlSkills + it) }
        for (i in 0 until if (useQuantiles) measure.quantiles else measure.fixedRuns) {
            val quantileIndex = if (useQuantiles) i else -1 - i
            val seed = pairSeed(measure.baseSeed, s, quantileIndex)
            // 【派生版で変更】分位は measure_skill_strength と同じ入れ方（対照とスキルありで、対照のスキルの分位は同じ）
            val (controlResult, controlState) = runRaceWithFrames(
                measure, measure.settingForRun(controlSetting, s, quantileIndex, null), seed,
            )
            val windows = controlState.traceAccelWindows()
            controls += ControlSample(windows, controlResult.maxSpurt)
            targets.forEachIndexed { index, target ->
                val (result, state) = runRaceWithFrames(
                    measure, measure.settingForRun(settings[index], s, quantileIndex, target), seed,
                )
                samples[index] += PairSample(
                    row = if (useQuantiles) i else 0,
                    seedIndex = s,
                    diff = controlResult.raceTimeWithoutRunUp - result.raceTimeWithoutRunUp,
                    activations = state.readActivations(target.id, result),
                    windows = windows,
                )
            }
        }
        return controls to samples
    }

    // 分位で回すスキルと、q=0.5 だけのスキルに分ける（対照の使い回しは measure_skill_strength と同じ）
    val bySkill = mutableMapOf<String, SkillPositionResult>()
    val controls = mutableListOf<ControlSample>()
    measure.targets.groupBy { measure.usesQuantiles(it) }.forEach { (useQuantiles, targets) ->
        val perSeed = withContext(dispatcher) {
            coroutineScope {
                (0 until measure.seeds).map { s -> async { runSeed(s, targets, useQuantiles) } }.awaitAll()
            }
        }
        perSeed.forEach { controls += it.first }
        targets.forEachIndexed { index, target ->
            val seedSamples = perSeed.map { it.second[index] }
            bySkill[target.id] = SkillPositionResult(
                skill = target,
                randomPosition = target.hasRandomPosition(),
                usedQuantiles = useQuantiles,
                strength = strengthOf(target, measure.quantileCount(target), seedSamples),
                rows = seedSamples.flatten().groupBy { it.row }.entries.sortedBy { it.key }.map { it.value },
            )
        }
    }
    // シートの序盤加速・終盤加速と比べるため、対照だけをポジションキープなしでも走らせる（分位は種の組ごとにずらす）
    val withoutKeep = if (measure.positionKeep.mode == PositionKeepMode.NONE) emptyList() else {
        val setting = controlSetting.copy(positionKeepMode = PositionKeepMode.NONE)
        withContext(dispatcher) {
            // 【派生版で変更】分位は組 s を S 通りに分けたもの（INDEPENDENT では対照のスキルごとに並べ替え、並べ替えの種は全組で共通）
            val key = RaceRandom.mixSeed(measure.baseSeed, "withoutPositionKeep")
            (0 until measure.seeds).map { s ->
                val (result, state) = runRaceWithFrames(
                    measure, measure.settingForRun(setting, s, s, null, count = measure.seeds, key = key),
                    pairSeed(measure.baseSeed, s, -1),
                )
                ControlSample(state.traceAccelWindows(), result.maxSpurt)
            }
        }
    }
    // 基準の速度は常時の効果（緑スキル）で変わるので、対照の1レースの設定から読む
    val (_, reference) = runRaceWithFrames(
        measure, measure.settingForRun(controlSetting, 0, -1, null), pairSeed(measure.baseSeed, 0, -1),
    )
    return PositionOutcome(
        spec = spec,
        estimate = estimateMeasure(measure),
        results = measure.targets.map { bySkill.getValue(it.id) },
        controls = controls,
        controlsWithoutKeep = withoutKeep,
        referenceSpeeds = linkedMapOf(
            "start_dash_end_v0" to reference.setting.v0,
            "opening_target_v1" to reference.setting.v1,
            "late_base_target_v3" to reference.setting.v3,
            "max_spurt_target" to reference.setting.maxSpurtSpeed,
        ),
        elapsedMs = start.elapsedNow().inWholeMilliseconds,
        threads = threads,
    )
}
