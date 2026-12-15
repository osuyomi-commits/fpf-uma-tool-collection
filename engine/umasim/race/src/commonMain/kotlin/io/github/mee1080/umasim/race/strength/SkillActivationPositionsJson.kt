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
// 【派生版で追加】スキルの発動位置の結果（SkillActivationPositions.kt）を JSON にする。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.TrackDetail
import io.github.mee1080.umasim.race.data.secondPerFrame
import io.github.mee1080.umasim.race.data2.approximateTypeToState
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import kotlin.math.pow
import kotlin.math.round

/** 出力の形式の名前 */
const val POSITIONS_RESULT_FORMAT = "umasim-skill-activation-positions/1"

// ---- 書き方の道具 ----

private fun rounded(value: Double, digits: Int): Double {
    val scale = 10.0.pow(digits)
    // + 0.0 は -0.0 を 0.0 にするため
    return round(value * scale) / scale + 0.0
}

private fun rate(count: Int, all: Int): Double = rounded(count.toDouble() / all, 4)

private fun JsonObjectBuilder.putMeters(key: String, value: Double) = put(key, rounded(value, 1))
private fun JsonObjectBuilder.putSeconds(key: String, value: Double) = put(key, rounded(value, 3))

/** 平均と幅。種で変わらなければ平均だけ */
private fun JsonObjectBuilder.putMetersWithRange(key: String, values: List<Double>) {
    putMeters("${key}_m", values.average())
    if (values.max() - values.min() >= 0.1) {
        putMeters("${key}_min_m", values.min())
        putMeters("${key}_max_m", values.max())
    }
}

/** いちばん多い値。種で分かれたときは数も <key>_counts に書く */
private fun JsonObjectBuilder.putLabel(key: String, labels: List<String>) {
    val counts = labels.groupingBy { it }.eachCount()
    val top = counts.maxByOrNull { it.value } ?: return
    put(key, top.key)
    if (counts.size > 1) putJsonObject("${key}_counts") { counts.forEach { (label, count) -> put(label, count) } }
}

// ---- 位置の名前 ----

/** 区間の名前（区切りは umasim の getPhase と同じ） */
internal fun RaceSetting.phaseLabel(position: Double): String = when {
    position < 0 -> "助走"
    position < phase1Start -> "序盤"
    position < phase2Start -> "中盤"
    position < phase3Start -> "終盤"
    else -> "ラストスパート"
}

/** コーナーか直線か（コーナーの番号は umasim の cornerNumber と同じ数え方） */
internal fun TrackDetail.sectionLabel(position: Double): String {
    val index = corners.indexOfFirst { position in it.start..it.end }
    if (index >= 0) {
        val number = (16 + index - corners.size) % 4 + 1
        return "第${number}コーナー" + if (index == corners.lastIndex) "（最終）" else ""
    }
    val straight = straights.indexOfFirst { position in it.start..it.end }
    return when {
        straight < 0 -> "不明（コースのデータに直線・コーナーの記載なし）"
        straight == straights.lastIndex -> "最終直線"
        else -> "直線"
    }
}

/** 坂の名前（コースのデータの坂の区間で決める） */
internal fun TrackDetail.slopeLabel(position: Double): String {
    val slope = getSlope(position)
    return if (slope > 0.0) "上り坂" else if (slope < 0.0) "下り坂" else "平坦"
}

// ---- 発動のまとめ ----

/** [samples] のうち [pick] で選んだ発動のまとめ */
private fun JsonObjectBuilder.putActivationSummary(
    setting: RaceSetting, samples: List<PairSample>, pick: (PairSample) -> Activation?,
) {
    val detail = setting.trackDetail
    val pairs = samples.mapNotNull { sample -> pick(sample)?.let { sample to it } }
    val activations = pairs.map { it.second }
    put("activated_rate", rate(activations.size, samples.size))
    if (activations.isEmpty()) return
    val positions = activations.map { it.positionM }
    putMetersWithRange("position", positions)
    putMeters("remaining_m", setting.courseLength - positions.average())
    putLabel("phase", positions.map { setting.phaseLabel(it) })
    putLabel("section", positions.map { detail.sectionLabel(it) })
    putLabel("slope", positions.map { detail.slopeLabel(it) })
    // 効果時間の無い発動（常時・回復だけなど）は、ここまで
    if (activations.none { it.timed }) return
    putSeconds("effect_seconds", activations.map { it.seconds }.average())
    putMeters("effect_end_m", activations.map { it.endM }.average())
    putLabel("effect_end_phase", activations.map { setting.phaseLabel(it.endM) })
    val endedByGoal = activations.count { it.endedByGoal }
    if (endedByGoal > 0) put("ended_by_goal_rate", rate(endedByGoal, activations.size))
    putSeconds("accelerating_seconds_in_effect", activations.map { it.acceleratingSeconds }.average())
    putWindowOverlap(pairs)
}

/** 発動・効果と、対照の「加速している間」の重なり */
private fun JsonObjectBuilder.putWindowOverlap(pairs: List<Pair<PairSample, Activation>>) {
    putJsonObject("windows") {
        WindowKind.entries.forEach { kind ->
            val overlaps = pairs.map { (sample, activation) ->
                val window = sample.windows.firstOrNull { it.kind == kind }
                val inside = window?.contains(activation.positionM) ?: false
                val frames = window?.let { w -> activation.movePositions.count { w.isAccelerating(it) } } ?: 0
                inside to frames * secondPerFrame
            }
            // 重ならない区間は書かない
            if (overlaps.any { it.first || it.second > 0.0 }) {
                putJsonObject(kind.id) {
                    put("starts_inside_rate", rate(overlaps.count { it.first }, overlaps.size))
                    putSeconds("overlap_seconds", overlaps.map { it.second }.average())
                }
            }
        }
    }
}

/** 短縮秒数（平均と CI95） */
private fun JsonObjectBuilder.putTimeSaved(strength: SkillStrengthResult) {
    putJsonObject("time_saved") {
        put("mean_seconds", strength.meanSeconds)
        strength.ci95Half?.let {
            put("ci95_half", it)
            put("ci95_low", strength.meanSeconds - it)
            put("ci95_high", strength.meanSeconds + it)
        }
        put("n", strength.pairs)
    }
}

// ---- 「加速している間」のまとめ ----

/** 素の目標速度まで（シートの序盤加速・終盤加速と比べる用） */
private fun plainTargetJson(windows: List<AccelWindow>): JsonObject = buildJsonObject {
    put("target_speed", rounded(windows.map { it.plainTarget.targetSpeed }.average(), 3))
    val arrived = windows.filter { it.plainTarget.endM != null }
    put("reached_rate", rate(arrived.size, windows.size))
    if (arrived.isNotEmpty()) {
        putMetersWithRange("end", arrived.map { it.plainTarget.endM!! })
        putMeters("length_m", arrived.map { it.plainTarget.endM!! - it.startM }.average())
        putSeconds("seconds", arrived.map { it.plainTarget.seconds!! }.average())
    }
}

/** 対照のレース全体の「加速している間」 */
private fun PositionOutcome.windowsJson(): JsonArray = buildJsonArray {
    WindowKind.entries.forEach { kind ->
        val windows = controls.flatMap { control -> control.windows.filter { it.kind == kind } }
        if (windows.isEmpty()) return@forEach
        add(buildJsonObject {
            put("id", kind.id)
            put("label", kind.label)
            put("occurred_rate", rate(windows.size, controls.size))
            putMetersWithRange("start", windows.map { it.startM })
            putMetersWithRange("end", windows.map { it.endM })
            putMeters("length_m", windows.map { it.endM - it.startM }.average())
            putSeconds("seconds", windows.map { it.frames * secondPerFrame }.average())
            put("reached_rate", rate(windows.count { it.reached }, windows.size))
            putLabel("ended_by", windows.map { it.endReason })
            put("speed_at_end", rounded(windows.map { it.endSpeed }.average(), 3))
            putSeconds("accelerating_seconds", windows.map { it.acceleratingFrames * secondPerFrame }.average())
            putSeconds("accelerating_seconds_after_end", windows.map { it.acceleratingFramesAfter * secondPerFrame }.average())
            // 加速が途中で切れているとき（ペースダウンなど）に分かるよう、1つ目のレースの内訳を添える
            putJsonArray("example_accelerating_ranges") {
                windows.first().segments.forEach {
                    add(buildJsonObject {
                        putMeters("start_m", it.startM)
                        putMeters("end_m", it.endM)
                        putSeconds("seconds", it.frames * secondPerFrame)
                    })
                }
            }
            put("to_plain_target", plainTargetJson(windows))
            // 判定に影響しうるものと、それがあったレースの割合
            putJsonObject("influences") {
                windows.flatMap { it.influences }.groupingBy { it }.eachCount().forEach { (name, count) ->
                    put(name, rate(count, windows.size))
                }
            }
        })
    }
}

/** 「加速している間」の全体 */
private fun PositionOutcome.accelerationJson(): JsonObject = buildJsonObject {
    put(
        "how",
        "対照のスキルだけのレースのフレームから読む。エンジンは速度を min(速度+加速度×1/15, 目標速度) で決めるので、" +
                "速度の増え方が 加速度×1/15 に足りなくなった最初の移動を「目標速度に届いた」とする（end_m・seconds）。" +
                "この目標速度・加速度は、その瞬間にエンジンが使った値で、坂・スキル・ポジションキープなどを含む。" +
                "start はスタートから（スタートダッシュの v0 は目標速度とみなさず、ペースダウン中も届いたとみなさない）、" +
                "late は終盤入り（コースの 2/3）から、spurt は終盤入りより後にスパートが始まったときだけ、そこから。"
    )
    put(
        "how_to_plain_target",
        "to_plain_target は、坂・スキル・ポジションキープなどを入れない素の目標速度に、実際の速度が初めて届くまで。" +
                "start は序盤の目標速度 opening_target_v1、late と spurt はスパートの目標速度（体力が足りれば max_spurt_target）。" +
                "しらす丼さんのシートの「序盤加速（序盤目標速度まで）」「終盤加速（スパート目標速度まで）」と比べるときはこちら。" +
                "位置取りの影響（ペースダウンなど）を除いた値は without_position_keep（対照だけをポジションキープなしで走らせたもの）。" +
                "シートの式との一致は確かめていない"
    )
    put("control_races", controls.size)
    put("max_spurt_rate", rate(controls.count { it.maxSpurt }, controls.size))
    putJsonObject("reference_speeds") { referenceSpeeds.forEach { (key, value) -> put(key, rounded(value, 3)) } }
    put("windows", windowsJson())
    if (controlsWithoutKeep.isNotEmpty()) putJsonObject("without_position_keep") {
        put("control_races", controlsWithoutKeep.size)
        putJsonArray("windows") {
            WindowKind.entries.forEach { kind ->
                val windows = controlsWithoutKeep.flatMap { control -> control.windows.filter { it.kind == kind } }
                if (windows.isNotEmpty()) add(buildJsonObject {
                    put("id", kind.id)
                    putMetersWithRange("start", windows.map { it.startM })
                    put("to_plain_target", plainTargetJson(windows))
                })
            }
        }
    }
    putJsonArray("notes") {
        add("目安。influences にあるもの（値はあったレースの割合）は目標速度や加速度を動かすので、区間の終わりがぶれる")
        add("accelerating_seconds は区間の中で実際に加速していた秒数。seconds より短いときは、途中で加速が止まっている（ペースダウンなど）。内訳の例は example_accelerating_ranges")
        add("accelerating_seconds_after_end は、一度届いたあとに目標速度が上がって（坂の終わり・追い比べ・速度スキルなど）もう一度加速した秒数。0 でなければ、区間の外でも加速スキルが効くことがある")
        add("単騎の計算なので、他のウマ娘によるブロックは入らない")
        if (spec.measure.skillActivateAdjustment != SkillActivateAdjustment.ALL) {
            add("skill_activate_adjustment が ALL でないので、掛かり・出遅れ・下り坂モード・区間ごとの速度の乱数も入り、区間の終わりがさらにぶれる")
        }
    }
}

// ---- スキルごとの結果 ----

/** スキルごとの注記 */
private fun SkillPositionResult.notes(byPosition: Boolean): List<String> = buildList {
    if (strength.activatedRate == 0.0) {
        add("この条件では1回も発動しなかった（脚質・距離・コースなどの条件が合わないか、途中の条件を満たさなかった）")
        return@buildList
    }
    if (strength.activatedRate < 1.0) add("発動しなかったレースがある。位置・効果時間・重なりは、発動したレースだけの平均")
    // umasim が確率で近似している条件
    val approximate = skill.invokes.flatMap { it.conditions + it.preConditions }.flatten()
        .map { it.type }.filter { approximateTypeToState.containsKey(it) }.distinct()
    if (approximate.isNotEmpty()) {
        add("条件 ${approximate.joinToString("・")} は umasim が確率で近似している。出る位置は種でも変わるので、position_min_m・position_max_m の幅も見る")
    }
    if (samples.none { sample -> sample.activations.any { it.timed } }) {
        add("効果時間の無い発動（常時・回復だけなど）なので、終わった位置と重なりは出さない")
    }
    if (!usedQuantiles) {
        add("発動位置を乱数で選ぶ条件が無いので、分位を変えても同じ。1行だけ返す")
    } else if (!randomPosition) {
        add("このスキルの位置は分位で選ばれないが、対照に発動位置がランダムなスキルがあるので、分位ごとに走らせた")
    }
    if (skill.invokes.size > 1) {
        add("効果が ${skill.invokes.size} 段ある。行の値は最初に発動した段、段ごとの値は positions の stages")
        if (byPosition) add("time_saved はスキル全体の差で、段ごとには分けていない")
    }
}

/** 段（データの invokes）ごとの、元の持続と効果の種類 */
private fun SkillPositionResult.stagesJson(): JsonArray = buildJsonArray {
    skill.invokes.forEach { invoke ->
        val activations = samples.flatMap { it.activations }.filter { it.stage == invoke.index }
        add(buildJsonObject {
            put("stage", invoke.index)
            // データの値そのまま（しらす丼さんのシートの「効果時間」に入れる値）
            put("base_duration_seconds", invoke.duration)
            activations.filter { it.timed }.takeIf { it.isNotEmpty() }?.let { timed ->
                putSeconds("engine_duration_seconds", timed.map { it.engineSeconds }.average())
            }
            putJsonArray("effect_types") { invoke.effects.map { it.type }.distinct().forEach { add(it) } }
            put("activated_rate", rate(samples.count { s -> s.activations.any { it.stage == invoke.index } }, samples.size))
        })
    }
}

/** 1行（1つの分位）の結果 */
private fun SkillPositionResult.rowJson(spec: PositionSpec, setting: RaceSetting, samples: List<PairSample>): JsonObject =
    buildJsonObject {
        if (usedQuantiles) put("quantile", rounded(quantileValue(samples.first().row, spec.measure.quantiles), 4))
        put("n", samples.size)
        // 最初の発動
        putActivationSummary(setting, samples) { it.activations.firstOrNull() }
        // 1レースに2回以上発動することがあるとき、その平均の回数（段が複数か、もう一度発動するスキル）
        if (samples.any { it.activations.size > 1 }) {
            put("activations_per_race", rounded(samples.map { it.activations.size }.average(), 3))
        }
        if (skill.invokes.size > 1) putJsonArray("stages") {
            skill.invokes.forEach { invoke ->
                add(buildJsonObject {
                    put("stage", invoke.index)
                    putActivationSummary(setting, samples) { s -> s.activations.firstOrNull { it.stage == invoke.index } }
                })
            }
        }
        if (spec.measureByPosition) {
            val perSeed = samples.groupBy { it.seedIndex }.entries.sortedBy { it.key }.map { it.value }
            putTimeSaved(strengthOf(skill, 1, perSeed))
        }
    }

/** 1つのスキルの結果 */
private fun SkillPositionResult.toJson(spec: PositionSpec, setting: RaceSetting): JsonObject = buildJsonObject {
    put("id", skill.id)
    put("name", skill.name)
    put("rarity", skill.rarity)
    put("random_position", randomPosition)
    put("position_kind", if (randomPosition) "ランダム（発動位置を乱数で選ぶ条件がある）" else "固定（発動位置を乱数で選ぶ条件が無い）")
    put("n", strength.pairs)
    put("activated_rate", rounded(strength.activatedRate, 4))
    val first = samples.mapNotNull { it.activations.firstOrNull() }
    if (first.isNotEmpty()) putJsonObject("position_range") {
        putMeters("min_m", first.minOf { it.positionM })
        putMeters("max_m", first.maxOf { it.positionM })
    }
    put("stages", stagesJson())
    if (spec.measureByPosition) putTimeSaved(strength)
    putJsonArray("positions") { rows.forEach { add(rowJson(spec, setting, it)) } }
    putJsonArray("notes") { notes(spec.measureByPosition).forEach { add(it) } }
    if (skill.messages.isNotEmpty()) putJsonArray("umasim_notes") { skill.messages.forEach { add(it) } }
}

/** 結果の全体（JSON）。[dataInfo] には skill_data.txt のハッシュなどを入れる */
fun PositionOutcome.toJson(dataInfo: Map<String, String>): JsonObject = buildJsonObject {
    val measure = spec.measure
    val setting = measure.baseSetting(measure.controlSkills)
    put("format", POSITIONS_RESULT_FORMAT)
    putJsonObject("definition") {
        put("position_m", "発動した位置。スタートからの m（負の値は助走）。効果は次のフレーム（1/15 秒後）の移動から")
        put("phase", "umasim の区切り: 序盤＝コースの 1/6 まで、中盤＝2/3 まで、終盤＝5/6 まで、ラストスパート＝その後。スパート中かどうかとは別")
        put("quantile", "発動しうる位置の分布の何割の所か（(i+0.5)/Q）。0 に近いほど早い位置")
        put("base_duration_seconds", "データの元の持続（skill_data の duration）。距離で伸びる前の秒数。しらす丼さんのシートの「効果時間」に入れる値。1000 は、ゴールまで続く効果を表す umasim のデータの書き方")
        put("engine_duration_seconds", "エンジンが計算した効果時間（元の持続 × 距離の倍率など）")
        put("effect_seconds", "実際に効いた秒数。フレーム単位なので engine_duration_seconds より最大 1/15 秒長い。ゴールで切れたらそこまで")
        put("windows", "発動・効果と、対照の「加速している間」（acceleration_windows）の重なり。starts_inside_rate＝発動位置が区間の中だった割合、overlap_seconds＝効果中の移動のうち、対照が実際に加速していた所にあった秒数。書いていない区間は重なりなし")
        put("accelerating_seconds_in_effect", "スキルありのレースで、効果中に実際に加速していた（目標速度に届いていなかった）秒数。速度スキルは自分で目標速度を上げるので、その加速も入る")
        if (spec.measureByPosition) {
            put("time_saved", "短縮秒数 = 対照のタイム − 対照＋このスキルのタイム（秒、正ほど強い）。同じ種・同じ分位の1対の差の平均（発動しなければ 0）。CI95 は種の組 S 個から t 分布で出す。定義は measure_skill_strength と同じ")
        }
    }
    put("conditions", measure.conditionsJson(threads))
    putJsonObject("data") {
        put("upstream_commit", UPSTREAM_COMMIT)
        dataInfo.forEach { (key, value) -> put(key, value) }
    }
    putJsonObject("stats") {
        put("total_races", estimate.totalRaces)
        // ポジションキープなしの対照（見込みのレース数には入れていない）
        put("extra_control_races", controlsWithoutKeep.size)
        put("elapsed_ms", elapsedMs)
    }
    // 区間の境界
    putJsonObject("course_phases_m") {
        putMeters("middle_start", setting.phase1Start)
        putMeters("late_start", setting.phase2Start)
        putMeters("last_spurt_start", setting.phase3Start)
        putMeters("goal", setting.courseLength.toDouble())
    }
    put("acceleration_windows", accelerationJson())
    putJsonArray("results") { results.forEach { add(it.toJson(spec, setting)) } }
    // 調べなかったスキル
    putJsonArray("skipped") {
        measure.skipped.forEach { (skill, reason) ->
            add(buildJsonObject {
                put("id", skill.id)
                put("name", skill.name)
                put("reason", reason)
            })
        }
    }
}
