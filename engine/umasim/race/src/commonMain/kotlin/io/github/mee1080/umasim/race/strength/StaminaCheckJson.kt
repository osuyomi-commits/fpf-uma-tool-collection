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
// 【派生版で追加】スタミナの計算（check_stamina）の結果の JSON と表。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import kotlin.math.roundToLong

/** 出力の形式の名前 */
const val STAMINA_RESULT_FORMAT = "umasim-stamina-check/1"

// measure_skill_strength の条件のうち、この道具に無いもの
private val measureOnlyConditions = setOf("targets", "quantiles", "seeds", "fixed_position_runs", "hp_consumption", "time_metric")

/** 小数を6桁に丸める（結果を読みやすくするため。種の違いによるぶれよりずっと細かい） */
private fun round6(value: Double): Double = (value * 1_000_000).roundToLong() / 1_000_000.0

/** 計算の条件（コース・ウマ娘などは measure_skill_strength と同じ形） */
fun StaminaSpec.conditionsJson(threads: Int): JsonObject = buildJsonObject {
    measure.conditionsJson(threads).forEach { (key, value) ->
        if (key !in measureOnlyConditions) put(key, value)
    }
    put("count", count)
    putJsonArray("stamina_values") { staminaValues.forEach { add(it) } }
    putJsonObject("debuffs") { debuffs.forEach { (type, value) -> put(type.label, value) } }
    putJsonArray("debuff_percents") { debuffPercents.forEach { add(it) } }
    put("time_metric", "raceTime（助走を含むゴールタイム。元の画面の「平均タイム」と同じ）")
    // 【派生版で追加】スパートの選び方（元の不具合を外したか）
    put("original_spurt_choice", originalSpurtChoice)
}

/** 見込み（JSON） */
fun StaminaSpec.estimateJson(msPerRace: Double, threads: Int): JsonObject = buildJsonObject {
    put("scenarios", scenarios.size)
    put("count", count)
    put("total_races", totalRaces)
    put("ms_per_race_sample", msPerRace)
    put("estimated_seconds", totalRaces * msPerRace / 1000.0 / threads)
    put("threads", threads)
}

/** 割合と CI95 */
private fun JsonObjectBuilder.putRate(key: String, stat: RateStat) {
    put(key, round6(stat.rate))
    put("${key}_ci95_low", round6(stat.ci95.first))
    put("${key}_ci95_high", round6(stat.ci95.second))
}

/** ペアの差の平均と CI95 */
private fun DiffStat.toJson(): JsonObject = buildJsonObject {
    put("mean_seconds", round6(mean))
    ci95Half?.let {
        put("ci95_half", round6(it))
        put("ci95_low", round6(mean - it))
        put("ci95_high", round6(mean + it))
    }
    put("n", n)
}

/** 分布（[刻みの番号, 回数] の並び） */
private fun JsonObjectBuilder.putHistogram(key: String, histogram: Histogram) {
    putJsonArray(key) {
        histogram.counts.forEach { (bin, value) -> add(buildJsonArray { add(bin); add(value) }) }
    }
}

/** 遅れの分位と、決めた秒数以上遅れた回の割合 */
private fun JsonObjectBuilder.putLossSummary(distribution: StaminaDistribution) {
    putJsonObject("loss_quantiles_seconds") {
        distribution.lossQuantiles.forEach { (q, value) -> put("p${(q * 100).roundToLong()}", round6(value)) }
    }
    putJsonArray("loss_at_least") {
        distribution.lossAtLeast.forEach { (seconds, stat) ->
            add(buildJsonObject {
                put("seconds", seconds)
                putRate("rate", stat)
            })
        }
    }
}

/** グラフのページに埋め込むデータ（分布つき。状況は「元と同じ」だけ） */
fun StaminaOutcome.chartJson(): JsonObject = buildJsonObject {
    put("histogram_width", HISTOGRAM_WIDTH)
    put("conditions", spec.conditionsJson(threads))
    putJsonArray("cases") {
        results.forEach { value ->
            val r = value.scenarios.first()
            add(buildJsonObject {
                put("stamina", value.stamina)
                put("debuff_percent", value.debuffPercent)
                put("n", r.n)
                putRate("max_spurt_rate", r.maxSpurt)
                put("mean_time_seconds", round6(r.meanTime))
                put("enough_mean_time_seconds", round6(r.enoughHpMeanTime))
                put("time_loss", r.timeLossAll.toJson())
                putLossSummary(r.distribution)
                putHistogram("time", r.distribution.time)
                putHistogram("enough_time", r.distribution.enoughTime)
                putHistogram("loss", r.distribution.loss)
            })
        }
    }
}

private fun StaminaScenarioResult.toJson(): JsonObject = buildJsonObject {
    put("id", scenario.id)
    put("label", scenario.label)
    put("n", n)
    putRate("max_spurt_rate", maxSpurt)
    putRate("finish_rate", finish)
    putRate("stamina_keep_rate", staminaKeep)
    put("stamina_keep_distance_mean_m", round6(staminaKeepDistance))
    put("mean_time_seconds", round6(meanTime))
    // 体力が減らない側（「足りていた場合」として比べるレース）
    putJsonObject("enough_hp") {
        put("mean_time_seconds", round6(enoughHpMeanTime))
        put("max_spurt_rate", round6(enoughHpMaxSpurt.rate))
        put("stamina_keep_rate", round6(enoughHpStaminaKeep.rate))
    }
    put("time_loss_all", timeLossAll.toJson())
    put("time_loss_without_max_spurt", timeLossWithoutMaxSpurt?.toJson() ?: JsonNull)
    putLossSummary(distribution)
    putRate("temptation_rate", tempted)
    put("temptation_seconds_mean", round6(temptationSeconds))
    put("lead_competition_seconds_mean", round6(leadCompetitionSeconds))
    put("overlap_seconds_mean", round6(overlapSeconds))
}

/** 結果の注意書き */
private fun StaminaSpec.notes(): List<String> = buildList {
    add("いくつなら「足りる」とするかは、使う人が判断します。この道具は割合と遅れの値をそのまま返します。")
    add(
        "タイム差（time_loss_*）には、持久力温存に入って位置取り調整をしなくなった分も入ります。" +
                "追い比べが体力の残りの割合で始まらない・途中で終わる分も入ります。"
    )
    add("体力の割合を条件にするスキルは、体力が減らない側では発動の仕方が変わります。その違いもタイム差に入ります。")
    add("単騎の計算です。順位や他のウマ娘の条件は、umasim の近似か「満たす」扱いです。")
    if (fixedTemptation && hasLeadCompetition) {
        add(
            "位置取り争いと同時の状況でも、争いの長さ（lead_competition_seconds_mean）より長い掛かりは、はみ出した分が掛かりだけになります。" +
                    "両方が重なった長さは overlap_seconds_mean です。"
        )
    }
    if (measure.skillActivateAdjustment == SkillActivateAdjustment.ALL) {
        add("skill_activate_adjustment が ALL（全乱数固定）なので、natural でも掛かりません（none と同じになります）。")
    }
    if (debuffPercents.any { it > 0.0 }) {
        add("debuff_percents は、相手のスタミナデバフの合計の想定です。最大持久力のその割合を、中盤のどこか1か所でまとめて減らします。終盤で受けるデバフ（八方にらみなど）は debuffs で数を指定してください。")
    }
    if (debuffs.keys.any { it.onTemptation }) {
        add("トリック系のデバフは、中盤で掛かり始めた回だけ効きます（元の umasim と同じ）。序盤で掛かり始めた回では効きません。")
    }
}

/** 結果の全体（JSON）。[dataInfo] には skill_data.txt のハッシュなどを入れる */
fun StaminaOutcome.toJson(dataInfo: Map<String, String>): JsonObject = buildJsonObject {
    put("format", STAMINA_RESULT_FORMAT)
    putJsonObject("definition") {
        put("max_spurt_rate", "最大スパート率。終盤に入ったときに、ゴールまで最高速度で走り切れる体力があった回の割合（元の画面の「最大スパート率」と同じ）")
        put("finish_rate", "完走率。ゴールで体力が 0 以上だった回の割合（元の画面の「完走率」と同じ）")
        put("stamina_keep_rate", "持久力温存の発生率（元の画面の「持久力温存発生率」と同じ）")
        put("stamina_keep_distance_mean_m", "持久力温存の平均距離（m）。温存しなかった回は 0 として平均（元の画面と同じ）")
        put("enough_hp", "同じ種で、体力だけが減らないようにしたレース。「体力が足りていた場合」として比べる相手")
        put("time_loss_all", "体力が足りないことによる遅れ = いつもどおり体力が減るレースのタイム − 体力が減らないレースのタイム（秒、正ほど遅い）。同じ種の1対の差の平均")
        put("time_loss_without_max_spurt", "最大スパートできなかった回だけの遅れ。n はその回数。0 回なら null")
        put("loss_quantiles_seconds", "遅れの分位（秒）。p90 なら、10回に9回はこの値以下の遅れ")
        put("loss_at_least", "その秒数以上遅れた回の割合と CI95")
        put("temptation_seconds_mean", "掛かっていた秒数の平均（掛からなかった回は 0）。1フレーム = 1/15 秒で数える")
        put("overlap_seconds_mean", "掛かりと位置取り争いが重なっていた秒数の平均。この間は体力の消費が 3.6 倍（大逃げは 7.7 倍）")
        put("ci95", "割合の CI95 は Wilson の方法、タイム差の CI95 は1対の差の平均から t 分布で出す")
    }
    put("conditions", spec.conditionsJson(threads))
    putJsonObject("data") {
        put("upstream_commit", UPSTREAM_COMMIT)
        dataInfo.forEach { (key, value) -> put(key, value) }
    }
    putJsonObject("stats") {
        put("total_races", spec.totalRaces)
        put("elapsed_ms", elapsedMs)
        put("ms_per_race_wall", elapsedMs.toDouble() / spec.totalRaces)
    }
    putJsonArray("results") {
        results.forEach { value ->
            add(buildJsonObject {
                put("stamina", value.stamina)
                put("debuff_percent", value.debuffPercent)
                putJsonArray("scenarios") { value.scenarios.forEach { add(it.toJson()) } }
            })
        }
    }
    // 出さなかった状況とわけ
    putJsonArray("skipped_scenarios") {
        spec.skippedScenarios.forEach {
            add(buildJsonObject {
                put("id", it.id)
                put("reason", "位置取り争いは、作戦が逃げ（大逃げを含む）のときだけ起きるため")
            })
        }
    }
    putJsonArray("notes") { spec.notes().forEach { add(it) } }
}

/** 結果の表（CSV、UTF-8・ヘッダーつき） */
fun StaminaOutcome.toCsv(): String = buildString {
    val rate = { key: String -> "$key,${key}_ci95_low,${key}_ci95_high" }
    val diff = { key: String -> "${key}_n,${key}_mean_seconds,${key}_ci95_low,${key}_ci95_high" }
    appendLine(
        "stamina,debuff_percent,id,label,n,${rate("max_spurt_rate")},${rate("finish_rate")},${rate("stamina_keep_rate")},stamina_keep_distance_mean_m," +
                "mean_time_seconds,enough_hp_mean_time_seconds,${diff("time_loss_all")},${diff("time_loss_without_max_spurt")}," +
                "temptation_rate,temptation_seconds_mean,lead_competition_seconds_mean,overlap_seconds_mean"
    )
    fun cells(stat: RateStat) = listOf(stat.rate, stat.ci95.first, stat.ci95.second).map { round6(it).toString() }
    // 0 回のときは空欄
    fun cells(stat: DiffStat?) = listOf(
        (stat?.n ?: 0).toString(),
        stat?.let { round6(it.mean).toString() } ?: "",
        stat?.ci95Half?.let { round6(stat.mean - it).toString() } ?: "",
        stat?.ci95Half?.let { round6(stat.mean + it).toString() } ?: "",
    )
    results.forEach { value ->
        value.scenarios.forEach { r ->
            val row = listOf(value.stamina.toString(), value.debuffPercent.toString(), r.scenario.id, r.scenario.label, r.n.toString()) +
                    cells(r.maxSpurt) + cells(r.finish) + cells(r.staminaKeep) +
                    listOf(r.staminaKeepDistance, r.meanTime, r.enoughHpMeanTime).map { round6(it).toString() } +
                    cells(r.timeLossAll) + cells(r.timeLossWithoutMaxSpurt) +
                    listOf(r.tempted.rate, r.temptationSeconds, r.leadCompetitionSeconds, r.overlapSeconds).map { round6(it).toString() }
            appendLine(row.joinToString(","))
        }
    }
}
