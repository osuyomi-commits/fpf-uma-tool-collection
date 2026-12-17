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
// 【派生版で追加】スタミナの計算（check_stamina）。掛かりの状況ごとに、最大スパート率・完走率・体力が足りないことによる遅れを出す。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.DebuffTrigger
import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.calc2.FixedTemptation
import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceRandom
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.RaceState
import io.github.mee1080.umasim.race.calc2.TemptationStart
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data.secondPerFrame
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt
import kotlin.random.Random
import kotlin.time.TimeSource

/*
 * 回し方:
 *   - 1人で走る。発動位置は乱数のまま（分位は指定しない）。乱数は用途ごとに分ける（RaceSetting.splitRandom）。
 *   - i 回目のレースの種は mixSeed(seed, i)。スタミナの値・状況・「体力が減る側／減らない側」のどれでも同じ種を使うので、
 *     差は i ごとの1対の差（ペアの差）でとれる。
 *   - 「natural」で掛かった回は、同じ i の「区間の頭から掛かる」状況と同じ区間で掛かり始める（乱数を同じ順に引くため）。
 *
 * 体力が減らない側（noHpConsumption=true）の使い回し:
 *   掛かりの長さは体力の消費にだけ効く（エンジンで長さを見るのは calcConsumePerSecond だけ。ほかは「掛かったことがあるか」だけを見る）。
 *   体力が減らなければ 3・6・9・12 秒のレースは同じになるので、始まり方ごとに1回だけ走らせて使い回す。
 */

/** 回数の既定（CLI の stamina） */
const val DEFAULT_STAMINA_COUNT = 10000

/** 回数の既定（MCP の check_stamina。呼び出しの待ち時間を短くするため CLI より少なくする） */
const val DEFAULT_STAMINA_COUNT_MCP = 2000

/** 回数の上限 */
const val MAX_STAMINA_COUNT = 100000

/** 1回に調べるスタミナの値の数の上限 */
const val MAX_STAMINA_VALUES = 10

/** 1種類のデバフの数の上限（元の画面の入力欄と同じ） */
const val MAX_DEBUFF_COUNT = 17

/** 1回に調べるスタミナデバフの合計（%）の数の上限 */
const val MAX_DEBUFF_PERCENTS = 10

/** 調べる掛かりの長さ（秒） */
val STAMINA_TEMPTATION_SECONDS = listOf(3, 6, 9, 12)

/** 掛かりの状況 */
class StaminaScenario(
    val id: String,
    val label: String,
    // 掛かりの指定。null なら元と同じ（賢さの抽選）
    val temptation: FixedTemptation?,
) {
    /** 体力が減らない側を使い回す単位（始まり方が同じなら同じ） */
    val enoughHpGroup: String = when {
        temptation == null -> "natural"
        temptation.frames == 0 -> "none"
        else -> temptation.start.name
    }
}

/** 元と同じ（賢さで決まる確率で掛かる） */
private val scenarioNatural = StaminaScenario("natural", "元と同じ（賢さの抽選で掛かる）", null)

/** 掛かりなし */
private val scenarioNone = StaminaScenario("none", "掛かりなし", FixedTemptation(0.0))

/** 区間の頭から 3・6・9・12 秒掛かる */
private val scenariosSection = STAMINA_TEMPTATION_SECONDS.map {
    StaminaScenario("temptation_${it}s", "掛かり${it}秒（区間の頭から）", FixedTemptation(it.toDouble(), TemptationStart.SECTION))
}

/** 位置取り争いと同時に 3・6・9・12 秒掛かる */
private val scenariosLead = STAMINA_TEMPTATION_SECONDS.map {
    StaminaScenario(
        "temptation_${it}s_with_lead_competition", "掛かり${it}秒（位置取り争いと同時）",
        FixedTemptation(it.toDouble(), TemptationStart.LEAD_COMPETITION),
    )
}

/** スタミナの計算の入力 */
data class StaminaSpec(
    // コース・ウマ娘・持っているスキル（controlSkills）・ポジションキープなど。measure_skill_strength と同じ読み取り
    val measure: MeasureSpec,
    // 1つの状況の回数
    val count: Int,
    // 調べるスタミナの値
    val staminaValues: List<Int>,
    // 受けるデバフの数（0 のものは入れない）
    val debuffs: Map<DebuffType, Int>,
    // 調べるスタミナデバフの合計（最大持久力に対する %）。中盤でまとめて受ける
    val debuffPercents: List<Double> = listOf(0.0),
    // 長さを決めた掛かりの状況（掛かりなし・3/6/9/12 秒）も調べるか。既定は調べない（掛かりは賢さの抽選のまま、分布で見る）
    val fixedTemptation: Boolean = false,
) {
    // 【派生版で変更】元の umasim と同じスパートの選び方にするか（original_spurt_choice）は measure_skill_strength と共有になったので、
    // 入力は measure（MeasureSpec）の側で読む。既定の false では、体力が少し足りない回に「スパートしない候補」が
    // 誤って最速と計算されて選ばれる元の不具合を外す（RaceSetting.dropSlowSpurtCandidates。baseSetting が入れる）
    val originalSpurtChoice: Boolean get() = measure.originalSpurtChoice

    /** 位置取り争いが起きる作戦か（エンジンの判定と同じ。大逃げは作戦「逃げ」＋スキル） */
    val hasLeadCompetition: Boolean get() = measure.uma.basicRunningStyle == Style.NIGE

    /** 調べる状況。既定は元と同じ1つだけ。位置取り争いと同時の状況は、争いが起きる作戦だけ */
    val scenarios: List<StaminaScenario>
        get() = if (!fixedTemptation) listOf(scenarioNatural) else {
            listOf(scenarioNatural, scenarioNone) + scenariosSection + (if (hasLeadCompetition) scenariosLead else emptyList())
        }

    /** 出さない状況 */
    val skippedScenarios: List<StaminaScenario> get() = if (!fixedTemptation || hasLeadCompetition) emptyList() else scenariosLead

    /** 全部のレースの数（体力が減る側は状況ごと、減らない側は始まり方ごと） */
    val totalRaces: Int
        get() = staminaValues.size * debuffPercents.size * count * (scenarios.size + scenarios.distinctBy { it.enoughHpGroup }.size)

    /** レースの設定（体力が減る側） */
    fun setting(stamina: Int, scenario: StaminaScenario, debuffPercent: Double = 0.0): RaceSetting {
        val base = measure.copy(uma = measure.uma.copy(stamina = stamina), hpConsumption = true).baseSetting(measure.controlSkills)
        return base.copy(
            debuffCounts = base.debuffCounts + debuffs,
            fixedTemptation = scenario.temptation,
            staminaDrainPercent = debuffPercent,
            splitRandom = true,
            // スパートの選び方（dropSlowSpurtCandidates）は baseSetting が入れる。体力が減らない側もこの設定を copy するので、両側で同じ選び方になる
        )
    }
}

/** この道具では使わない項目と、そのわけ（書いても効かないことを黙っておかない） */
private val unsupportedKeys = mapOf(
    "skills" to "持っているスキルは control_skills に入れてください（measure_skill_strength と同じ名前です）",
    "target_skills" to "測るスキルはありません。持っているスキルは control_skills に入れてください",
    "quantiles" to "発動位置は乱数のまま走らせるので、分位はありません",
    "seeds" to "回数は count、種は seed で指定してください",
    "fixed_position_runs" to "回数は count で指定してください",
    "hp_consumption" to "体力が減る側と減らない側の両方を走らせるので、指定はありません",
)

/** この道具が受け付ける項目（save_to は MCP の道具側で使う）。書き間違いが黙って無視されないように、これ以外はエラーにする */
private val supportedKeys = setOf(
    "course", "uma", "control_skills", "position_keep", "system", "seed", "threads",
    "skill_activate_adjustment", "stamina_values", "debuffs", "debuff_percents", "fixed_temptation", "original_spurt_choice",
    "count", "estimate_only", "save_to",
)

/**
 * 入力を読む。コース・ウマ娘・持っているスキル・ポジションキープなどは measure_skill_strength と同じ読み取り（parseMeasureRequest）を通し、
 * 回数・スタミナの値・デバフだけ足す。スキルの発動の抽選の既定は元の既定（NONE＝抽選あり）。
 */
fun parseStaminaRequest(root: JsonObject, defaultCount: Int = DEFAULT_STAMINA_COUNT): StaminaSpec {
    unsupportedKeys.forEach { (key, reason) ->
        if (root.opt(key) != null) throw InputException("$key は使えません。$reason")
    }
    (root.keys - supportedKeys - unsupportedKeys.keys).firstOrNull()?.let {
        throw InputException("「$it」という項目はありません。使えるもの: ${supportedKeys.joinToString("・")}")
    }
    val measure = parseMeasureRequest(buildJsonObject {
        // 【派生版で変更】デバフ（debuffs・debuff_percents）はこの道具で読む（measure_skill_strength の読み取りは debuff_percents を1つしか受けないため渡さない）
        root.forEach { (key, value) -> if (key != "debuffs" && key != "debuff_percents") put(key, value) }
        // 測るスキルは無し（省略すると全スキルを集めてしまうため空にする）
        put("target_skills", JsonArray(emptyList()))
        // measure_skill_strength の既定（ALL）ではなく、元の既定にする
        if (root.opt("skill_activate_adjustment") == null) {
            put("skill_activate_adjustment", JsonPrimitive(SkillActivateAdjustment.NONE.name))
        }
    })
    val count = root.optInt("count", "回数") ?: defaultCount
    if (count !in 1..MAX_STAMINA_COUNT) throw InputException("回数（count）は 1〜$MAX_STAMINA_COUNT で指定してください")
    return StaminaSpec(
        measure, count, parseStaminaValues(root, measure),
        parseDebuffs(root, measure.course.detail.distanceType), parseDebuffPercents(root, MAX_DEBUFF_PERCENTS),
        parseFixedTemptation(root),
    )
}

/** 長さを決めた掛かりの状況も調べるか（fixed_temptation）。省略時は false */
private fun parseFixedTemptation(root: JsonObject): Boolean {
    val element = root.opt("fixed_temptation") ?: return false
    return element.asPrimitive("掛かりの長さを決めて調べるか（fixed_temptation）").content.toBooleanStrictOrNull()
        ?: throw InputException("fixed_temptation は true か false で指定してください: $element")
}

/** スタミナの値の一覧（stamina_values）。省略時はウマ娘のスタミナだけ */
private fun parseStaminaValues(root: JsonObject, measure: MeasureSpec): List<Int> {
    val element = root.opt("stamina_values") ?: return listOf(measure.uma.stamina)
    val array = element as? JsonArray ?: throw InputException("スタミナの値の一覧（stamina_values）は整数の配列で指定してください")
    val values = array.map {
        it.asPrimitive("スタミナの値（stamina_values）").content.toIntOrNull()
            ?: throw InputException("スタミナの値（stamina_values）は整数で指定してください: $it")
    }.distinct()
    if (values.isEmpty() || values.size > MAX_STAMINA_VALUES) {
        throw InputException("スタミナの値（stamina_values）は 1〜$MAX_STAMINA_VALUES 個で指定してください: ${values.size} 個")
    }
    // 範囲はウマ娘のステータスと同じ
    values.firstOrNull { it !in 1..9999 }?.let { throw InputException("スタミナの値（stamina_values）は 1〜9999 で指定してください: $it") }
    return values
}

/**
 * スタミナデバフの合計の想定の一覧（debuff_percents）。[0, 6, 9] の形。省略時は 0 だけ（受けない）。
 * 【派生版で変更】measure_skill_strength でも同じ形で読むため internal にし、個数の上限 [maxCount] を渡せるようにした（check_stamina は MAX_DEBUFF_PERCENTS）
 */
internal fun parseDebuffPercents(root: JsonObject, maxCount: Int): List<Double> {
    val element = root.opt("debuff_percents") ?: return listOf(0.0)
    val array = element as? JsonArray ?: throw InputException("スタミナデバフの合計の一覧（debuff_percents）は数の配列で指定してください（例 [0, 6]）")
    val values = array.map {
        it.asPrimitive("スタミナデバフの合計（debuff_percents）").content.toDoubleOrNull()
            ?: throw InputException("スタミナデバフの合計（debuff_percents）は数で指定してください: $it")
    }.distinct()
    if (values.isEmpty() || values.size > maxCount) {
        // 1つしか受けない道具（measure_skill_strength）では、想定ごとに呼び分けてもらう
        val hint = if (maxCount == 1) "。いくつかの想定を比べるときは、想定ごとに分けて測ってください" else ""
        throw InputException("スタミナデバフの合計（debuff_percents）は ${if (maxCount == 1) "1" else "1〜$maxCount"} 個で指定してください: ${values.size} 個$hint")
    }
    // 範囲の外（NaN を含む）は受け付けない
    values.firstOrNull { it !in 0.0..100.0 }?.let { throw InputException("スタミナデバフの合計（debuff_percents）は 0〜100（%）で指定してください: $it") }
    return values
}

/**
 * 受けるデバフの数（debuffs）。{"スタミナイーター": 2} の形。種類は元の debuffCounts（DebuffType）にあるものだけ。
 * 【派生版で変更】measure_skill_strength でも同じ形で読むため internal にし、コースの距離区分 [distanceType] を受け取るようにした（判定は前と同じ）
 */
internal fun parseDebuffs(root: JsonObject, distanceType: Int): Map<DebuffType, Int> {
    val obj = root.optObject("debuffs", "受けるデバフの数") ?: return emptyMap()
    // 元の画面と同じく、距離区分が合うものだけを使えるようにする
    val usable = DebuffType.entries.filter { it.distanceType == null || it.distanceType == distanceType }
    fun list() = usable.joinToString("/") { it.label }
    return buildMap {
        obj.keys.forEach { key ->
            val type = DebuffType.entries.firstOrNull { it.label == key || it.name.equals(key, ignoreCase = true) }
                ?: throw InputException("デバフ「$key」は使えません（このコースで使えるもの: ${list()}）")
            if (type !in usable) throw InputException("デバフ「${type.label}」は、このコースの距離では効きません（使えるもの: ${list()}）")
            val count = obj.optInt(key, "デバフ「${type.label}」の数") ?: 0
            if (count !in 0..MAX_DEBUFF_COUNT) throw InputException("デバフ「${type.label}」の数は 0〜$MAX_DEBUFF_COUNT で指定してください: $count")
            if (count > 0) put(type, count)
        }
    }
}

// ---- レースから読むもの ----

/** 掛かり・位置取り争いで体力の消費が増えていたフレームの数 */
class TemptationFrames(val temptation: Int, val leadCompetition: Int, val overlap: Int)

/**
 * 掛かり・位置取り争い・両方が重なったフレームの数。
 * frames の記録は判定の前の状態なので、始まりと終わりのフレームから数える（体力の消費の計算と同じ範囲）。ゴールで切れたらそこまで
 */
fun RaceState.temptationFrames(): TemptationFrames {
    // 最後に動いたフレーム
    val last = simulation.frameElapsed - 1
    // 掛かり: 始まり〜終わり（両端を含む）
    val temptation = simulation.temptationModeStart?.let { it..min(simulation.temptationModeEnd ?: last, last) } ?: IntRange.EMPTY
    // 位置取り争い: 始まりから、経過が leadCompetitionFrame より小さいあいだ
    val lead = simulation.leadCompetitionStart?.let {
        it..min(it + ceil(setting.leadCompetitionFrame).toInt() - 1, last)
    } ?: IntRange.EMPTY
    fun size(range: IntRange) = max(0, range.last - range.first + 1)
    val overlap = if (temptation.isEmpty() || lead.isEmpty()) 0 else {
        size(max(temptation.first, lead.first)..min(temptation.last, lead.last))
    }
    return TemptationFrames(size(temptation), size(lead), overlap)
}

/** 1つの条件のレースの結果（回の番号の順。並列の数が違っても同じ順に足せるよう、全部取っておく） */
private class RaceColumns(count: Int) {
    val time = DoubleArray(count)
    val maxSpurt = BooleanArray(count)
    val finished = BooleanArray(count)
    val staminaKeepDistance = DoubleArray(count)
    val temptationFrames = IntArray(count)
    val leadFrames = IntArray(count)
    val overlapFrames = IntArray(count)

    /** [index] 回目を走らせて入れる */
    fun run(spec: StaminaSpec, setting: RaceSetting, index: Int) {
        val (result, state) = RaceCalculator(spec.measure.system, staminaRandom(spec, index)).simulate(setting)
        // タイムは元の画面の「平均タイム」と同じ raceTime（助走を含む）
        time[index] = result.raceTime
        maxSpurt[index] = result.maxSpurt
        // 完走は元の画面と同じ goalSp >= 0
        finished[index] = result.goalSp >= 0.0
        staminaKeepDistance[index] = result.staminaKeepDistance
        val frames = state.temptationFrames()
        temptationFrames[index] = frames.temptation
        leadFrames[index] = frames.leadCompetition
        overlapFrames[index] = frames.overlap
    }
}

/** [index] 回目のレースの乱数（スタミナの値・状況・体力の減り方によらず同じ） */
private fun staminaRandom(spec: StaminaSpec, index: Int) = Random(RaceRandom.mixSeed(spec.measure.baseSeed, index.toLong()))

// ---- 集計 ----

/** 割合と CI95（Wilson） */
class RateStat(val count: Int, val n: Int) {
    val rate = count.toDouble() / n
    val ci95: Pair<Double, Double> = wilson95(count, n)
}

/** Wilson の信頼区間（95%） */
fun wilson95(count: Int, n: Int): Pair<Double, Double> {
    val z = 1.96
    val p = count.toDouble() / n
    val denominator = 1 + z * z / n
    val center = (p + z * z / (2 * n)) / denominator
    val half = z * sqrt(p * (1 - p) / n + z * z / (4.0 * n * n)) / denominator
    // 0% と 100% の端は計算の丸めではみ出さないように止める
    return max(0.0, center - half) to min(1.0, center + half)
}

/** ペアの差の平均と CI95（t 分布。1対しか無ければ CI95 は出さない） */
class DiffStat(diffs: List<Double>) {
    val n = diffs.size
    val mean = diffs.average()
    val ci95Half: Double? = if (n < 2) null else {
        val sd = sqrt(diffs.sumOf { (it - mean) * (it - mean) } / (n - 1))
        tQuantile975(n - 1) * sd / sqrt(n.toDouble())
    }
}

/** 分布の刻み（秒）。グラフの側でまとめ直せるように細かくしておく */
const val HISTOGRAM_WIDTH = 0.02

/** 分布（刻みの番号 → 回数。番号 k は k×刻み 以上・(k+1)×刻み 未満） */
class Histogram(values: List<Double>) {
    val counts: Map<Int, Int> = values.groupingBy { floor(it / HISTOGRAM_WIDTH + 1e-9).toInt() }.eachCount().toList().sortedBy { it.first }.toMap()
}

/** 遅れの分位として出す割合 */
val LOSS_QUANTILES = listOf(0.5, 0.9, 0.95, 0.99)

/** 「この秒数以上遅れた回の割合」として出す秒数 */
val LOSS_THRESHOLDS = listOf(0.1, 0.5, 1.0, 2.0)

/** 同じ乱数で走った「いつもどおり」と「体力が足りていた場合」の分布 */
class StaminaDistribution(times: List<Double>, enoughTimes: List<Double>) {
    private val losses = times.indices.map { times[it] - enoughTimes[it] }
    val time = Histogram(times)
    val enoughTime = Histogram(enoughTimes)
    val loss = Histogram(losses)

    // 分位は、小さい順に並べて ceil(q×n) 番目の値
    val lossQuantiles: Map<Double, Double> = losses.sorted().let { sorted ->
        LOSS_QUANTILES.associateWith { sorted[ceil(it * sorted.size - 1e-9).toInt().coerceIn(1, sorted.size) - 1] }
    }
    val lossAtLeast: Map<Double, RateStat> = LOSS_THRESHOLDS.associateWith { seconds ->
        RateStat(losses.count { it >= seconds }, losses.size)
    }
}

/** 1つの状況の結果 */
class StaminaScenarioResult(
    val scenario: StaminaScenario,
    val n: Int,
    val maxSpurt: RateStat,
    val finish: RateStat,
    val staminaKeep: RateStat,
    // 温存した距離の平均（m。温存しなかった回は 0。元の画面の「持久力温存平均距離」と同じ）
    val staminaKeepDistance: Double,
    val meanTime: Double,
    // 体力が減らない側
    val enoughHpMeanTime: Double,
    val enoughHpMaxSpurt: RateStat,
    val enoughHpStaminaKeep: RateStat,
    // 遅れ = 体力が減る側のタイム − 減らない側のタイム（同じ種の1対の差）
    val timeLossAll: DiffStat,
    // 最大スパートできなかった回だけの遅れ（0回なら null）
    val timeLossWithoutMaxSpurt: DiffStat?,
    // 掛かった回の割合
    val tempted: RateStat,
    val temptationSeconds: Double,
    val leadCompetitionSeconds: Double,
    val overlapSeconds: Double,
    // 同じ乱数の1対ごとのタイムと遅れの分布
    val distribution: StaminaDistribution,
)

/** 1つのスタミナの値と、スタミナデバフの合計（%）の結果 */
class StaminaValueResult(val stamina: Int, val debuffPercent: Double, val scenarios: List<StaminaScenarioResult>)

/** スタミナの計算の結果 */
class StaminaOutcome(
    val spec: StaminaSpec,
    val results: List<StaminaValueResult>,
    val elapsedMs: Long,
    val threads: Int,
)

/** 1つの状況を集計する（[enough] は同じ始まり方の、体力が減らない側） */
private fun aggregateScenario(scenario: StaminaScenario, n: Int, races: RaceColumns, enough: RaceColumns): StaminaScenarioResult {
    val diffs = List(n) { races.time[it] - enough.time[it] }
    val failed = diffs.filterIndexed { index, _ -> !races.maxSpurt[index] }
    return StaminaScenarioResult(
        scenario = scenario,
        n = n,
        maxSpurt = RateStat(races.maxSpurt.count { it }, n),
        finish = RateStat(races.finished.count { it }, n),
        // 温存率は元の画面と同じ staminaKeepDistance > 0
        staminaKeep = RateStat(races.staminaKeepDistance.count { it > 0.0 }, n),
        staminaKeepDistance = races.staminaKeepDistance.average(),
        meanTime = races.time.average(),
        enoughHpMeanTime = enough.time.average(),
        enoughHpMaxSpurt = RateStat(enough.maxSpurt.count { it }, n),
        enoughHpStaminaKeep = RateStat(enough.staminaKeepDistance.count { it > 0.0 }, n),
        timeLossAll = DiffStat(diffs),
        timeLossWithoutMaxSpurt = if (failed.isEmpty()) null else DiffStat(failed),
        tempted = RateStat(races.temptationFrames.count { it > 0 }, n),
        temptationSeconds = races.temptationFrames.average() * secondPerFrame,
        leadCompetitionSeconds = races.leadFrames.average() * secondPerFrame,
        overlapSeconds = races.overlapFrames.average() * secondPerFrame,
        distribution = StaminaDistribution(races.time.toList(), enough.time.toList()),
    )
}

// まとめて1つの仕事にする回数
private const val STAMINA_CHUNK = 50

/**
 * 計算する。[threads] 本で並列に回す（measure_skill_strength と同じく Dispatchers.Default を絞って使う）。
 * [progress] には（終わったレース数, 全レース数）が時々渡る。
 */
suspend fun checkStamina(
    spec: StaminaSpec,
    threads: Int,
    progress: (Int, Int) -> Unit = { _, _ -> },
): StaminaOutcome {
    val start = TimeSource.Monotonic.markNow()
    val dispatcher = Dispatchers.Default.limitedParallelism(threads.coerceAtLeast(1))
    val scenarios = spec.scenarios
    // 体力が減らない側は、始まり方ごとに1つの状況で代表させる
    val enoughScenarios = scenarios.distinctBy { it.enoughHpGroup }
    var done = 0
    val doneLock = Mutex()
    // スタミナの値ごとに、スタミナデバフの合計を変えて並べる
    val cases = spec.staminaValues.flatMap { stamina -> spec.debuffPercents.map { stamina to it } }
    val results = cases.map { (stamina, debuffPercent) ->
        val settings = scenarios.map { spec.setting(stamina, it, debuffPercent) }
        val enoughSettings = enoughScenarios.map { spec.setting(stamina, it, debuffPercent).copy(noHpConsumption = true) }
        val races = scenarios.map { RaceColumns(spec.count) }
        val enough = enoughScenarios.map { RaceColumns(spec.count) }
        withContext(dispatcher) {
            coroutineScope {
                (0 until spec.count step STAMINA_CHUNK).map { from ->
                    async {
                        val indices = from until min(from + STAMINA_CHUNK, spec.count)
                        for (index in indices) {
                            settings.forEachIndexed { i, setting -> races[i].run(spec, setting, index) }
                            enoughSettings.forEachIndexed { i, setting -> enough[i].run(spec, setting, index) }
                        }
                        doneLock.withLock {
                            done += indices.count() * (settings.size + enoughSettings.size)
                            progress(done, spec.totalRaces)
                        }
                    }
                }.awaitAll()
            }
        }
        StaminaValueResult(stamina, debuffPercent, scenarios.mapIndexed { i, scenario ->
            val group = enoughScenarios.indexOfFirst { it.enoughHpGroup == scenario.enoughHpGroup }
            aggregateScenario(scenario, spec.count, races[i], enough[group])
        })
    }
    return StaminaOutcome(spec, results, start.elapsedNow().inWholeMilliseconds, threads)
}

/** 1レースにかかる時間の目安（ms）を [count] 回走らせて測る（見込みの時間を出すため。最初の [count] 回は JIT の暖機） */
fun sampleStaminaMsPerRace(spec: StaminaSpec, count: Int = 50): Double {
    val setting = spec.setting(spec.staminaValues.first(), spec.scenarios.first())
    fun run(index: Int) = RaceCalculator(spec.measure.system, staminaRandom(spec, index)).simulate(setting)
    repeat(count) { run(it) }
    val mark = TimeSource.Monotonic.markNow()
    repeat(count) { run(it) }
    return mark.elapsedNow().inWholeMicroseconds / 1000.0 / count
}

/** 掛かりの始まりで効くデバフ（トリックなど）か */
internal val DebuffType.onTemptation: Boolean get() = trigger is DebuffTrigger.Temptation
