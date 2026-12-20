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
// 【派生版で追加】MCP の道具 check_stamina（スタミナの計算）。
package io.github.mee1080.umasim.mcp.tools

import io.github.mee1080.umasim.mcp.DataInfo
import io.github.mee1080.umasim.mcp.errorResult
import io.github.mee1080.umasim.mcp.textResult
import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.strength.BASE_SET_LABEL
import io.github.mee1080.umasim.race.strength.DEFAULT_BASE_SEED
import io.github.mee1080.umasim.race.strength.DEFAULT_STAMINA_COUNT_MCP
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.MAX_COMPARE_SETS
import io.github.mee1080.umasim.race.strength.MAX_DEBUFF_COUNT
import io.github.mee1080.umasim.race.strength.MAX_DEBUFF_PERCENTS
import io.github.mee1080.umasim.race.strength.MAX_STAMINA_COUNT
import io.github.mee1080.umasim.race.strength.MAX_STAMINA_VALUES
import io.github.mee1080.umasim.race.strength.STAMINA_TEMPTATION_SECONDS
import io.github.mee1080.umasim.race.strength.StaminaOutcome
import io.github.mee1080.umasim.race.strength.StaminaSpec
import io.github.mee1080.umasim.race.strength.chartJson
import io.github.mee1080.umasim.race.strength.checkStamina
import io.github.mee1080.umasim.race.strength.conditionsJson
import io.github.mee1080.umasim.race.strength.estimateJson
import io.github.mee1080.umasim.race.strength.parseStaminaRequest
import io.github.mee1080.umasim.race.strength.sampleStaminaMsPerRace
import io.github.mee1080.umasim.race.strength.toCsv
import io.github.mee1080.umasim.race.strength.toJson
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.types.ToolSchema
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.File

fun Server.checkStamina(defaultThreadCount: Int) {
    val lengths = STAMINA_TEMPTATION_SECONDS.joinToString("・")
    addTool(
        name = "check_stamina",
        description = "スタミナが足りるかを見るための値を、umasim の計算から返します。単騎で何度も走らせ、同じ乱数で体力が減らないようにしたレースと1回ずつ比べて、" +
                "最大スパート率・完走率・持久力温存の発生率と平均距離、体力が足りないことによる遅れ（同じ種で体力が減らないレースとのタイム差、秒）を出します。" +
                "遅れは平均のほか、分位（loss_quantiles_seconds）と、決めた秒数以上遅れた回の割合（loss_at_least）も返します。" +
                "save_to を付けると、足りていた場合といつもどおりのタイムの分布・遅れの分布をグラフにしたページ（.stamina.html）も書きます。利用者にはこのグラフを見せてください。" +
                "掛かりは賢さの抽選のままです。" +
                "体力が少し足りない回に終盤のスパートをしない元の umasim の不具合は、既定で外して計算します（元の画面より遅れが小さく出ます）。" +
                "stamina_values にスタミナの値を並べると、値ごとに比べられます。" +
                "debuff_percents に相手のスタミナデバフの合計の想定（%）を並べると、受けたときも比べられます。" +
                "あわせて、最大HP・回復と持久力消費の名目の効果量と実際に入った量・デバフ・実効HP（最大HP ×（1 ＋ 回復 − 持久力消費 − デバフ））・" +
                "要るHP の目安（体力が減らないレースで使った持久力）を hp に返します。スタミナの値だけでなく、回復の組も compare_sets で振って、実効HP を横軸にして遅れを比べてください。" +
                "いくつなら「足りる」とするかは利用者が判断します。主に見せるのは、体力が必ず足りる場合と比べた遅れ（time_loss_all）で、ほかの割合はあわせて見せます。" +
                "値を並べて見せ、合格・不合格を自分からは言わないでください。" +
                "重い計算なので、先に estimate_only=true で時間の見込みを確かめてください。",
        inputSchema = ToolSchema(
            properties = buildJsonObject {
                // コース・ウマ娘は measure_skill_strength と同じ形
                putJsonObject("course") { courseSchema() }
                putJsonObject("uma") {
                    put("type", "object")
                    put("description", "走者の能力（measure_skill_strength の uma と同じ）")
                    putJsonObject("properties") { umaStatusProperties(forLeader = false) }
                }
                putJsonObject("control_skills") {
                    put("type", "array")
                    put(
                        "description",
                        "持っているスキル（measure_skill_strength の control_skills と同じ名前・同じ書き方）。省略時はなし。" +
                                "回復スキル・緑スキル・速度スキルなど、持たせる予定のものを全部入れる（速度スキルも体力の消費に効く）。名前か id、同名が複数なら「名前|rarity」"
                    )
                    putJsonObject("items") { put("type", "string") }
                }
                putJsonObject("stamina_values") {
                    put("type", "array")
                    put("description", "調べるスタミナの値の一覧（$MAX_STAMINA_VALUES 個まで。例 [1400, 1600]）。省略時は uma.stamina だけ。指定すると uma.stamina は使わない")
                    putJsonObject("items") { put("type", "integer") }
                }
                putJsonObject("debuffs") {
                    put("type", "object")
                    put(
                        "description",
                        "受けるデバフの数（省略時はなし。例 {\"スタミナイーター\": 2}）。1種類 0〜$MAX_DEBUFF_COUNT。" +
                                "種類は元の umasim にあるものだけで、距離が合わないものはエラー: ${DebuffType.entries.joinToString("/") { it.label }}。" +
                                "書いたら debuff_wisdom も必ず書く"
                    )
                }
                // 【派生版で追加】2026-12-19
                putJsonObject("debuff_wisdom") {
                    put(
                        "description",
                        "デバフを撃つ相手の賢さ（debuffs を書いたら必須）。数（例 1200）なら全種類に同じ賢さ、{\"焦り\": 1200, \"スタミナイーター\": \"always\"} の形なら種類ごと。" +
                                "デバフは1発ずつ、その賢さでの発動率（max(100 − 9000 ÷ 賢さ, 20) %）で当たるかを決める。\"always\" なら全部当たる（元の umasim と同じ）。" +
                                "相手の賢さは利用者に聞く（決めて書かない）"
                    )
                }
                putJsonObject("compare_sets") {
                    put("type", "array")
                    put(
                        "description",
                        "比べる回復の組（$MAX_COMPARE_SETS 個まで。省略時は control_skills の組だけ）。例 [{\"label\": \"回復を1つ減らす\", \"remove_skills\": [\"…\"]}, {\"label\": \"金回復を足す\", \"add_skills\": [\"…\"]}]。" +
                                "control_skills から足し引きした組を、同じ種・回数・スタミナの値で走らせ、結果の set に組の名前を入れる（先頭は「$BASE_SET_LABEL」）。" +
                                "実効HP を横軸にして組どうしの遅れを重ねて見るため。レースの数は組の数だけ増える"
                    )
                    putJsonObject("items") { put("type", "object") }
                }
                putJsonObject("debuff_percents") {
                    put("type", "array")
                    put(
                        "description",
                        "相手のスタミナデバフの合計の想定（最大持久力に対する %、0〜100、$MAX_DEBUFF_PERCENTS 個まで。例 [0, 6]）。省略時は [0]（受けない）。" +
                                "中盤のどこか1か所でまとめて受ける。受けた後の合計の前提で、1発ずつの当たり判定はしない（1発ずつ判定したいなら debuffs と debuff_wisdom を使う）。" +
                                "何 % と想定するかは利用者に聞く。種類と数で指定するなら debuffs を使う（両方書くと両方受ける）"
                    )
                    putJsonObject("items") { put("type", "number") }
                }
                putJsonObject("fixed_temptation") {
                    put("type", "boolean")
                    put(
                        "description",
                        "ふだんは使わない（省略時は false）。true なら、掛かりなしと、掛かりの長さを $lengths 秒に決めた状況も足す"
                    )
                }
                putJsonObject("original_spurt_choice") {
                    put("type", "boolean")
                    put(
                        "description",
                        "ふだんは使わない（省略時は false）。true なら、元の umasim と同じスパートの選び方にする（体力が少し足りない回に、" +
                                "体力を残したまま終盤のスパートをしないことがあり、遅れが大きめに出る）。元の画面の結果と比べるときだけ使う"
                    )
                }
                putJsonObject("count") {
                    put("type", "integer")
                    put("description", "1つの状況の回数（省略時は $DEFAULT_STAMINA_COUNT_MCP、$MAX_STAMINA_COUNT まで）。増やすと CI95 が狭くなる。差が小さい所を比べるなら 10000 にする")
                }
                // ポジションキープ・確率・並列の数は measure_skill_strength と同じ。体力と、既定が違う抽選だけ書き直す
                raceConditionProperties(defaultThreadCount, withHpConsumption = false, withSpurtChoice = false)
                putJsonObject("skill_activate_adjustment") {
                    put("type", "string")
                    put("description", "元のスキル発動の調整（省略時は NONE=元の既定。賢さの抽選あり）。YES=確定発動 / ALL=全乱数固定（掛かりの抽選も止まる）")
                }
                putJsonObject("seed") { put("type", "integer"); put("description", "種（省略時は $DEFAULT_BASE_SEED）。同じ入力・同じ種なら同じ結果。スタミナの値と状況を変えても同じ乱数で比べる") }
                putJsonObject("estimate_only") {
                    put("type", "boolean")
                    put("description", "true なら計算せず、レースの数と時間の見込みだけを返す")
                }
                putJsonObject("save_to") {
                    put("type", "string")
                    put("description", "結果を保存するファイルの名前の元（例 C:/work/nakayama2500）。<save_to>.stamina.json・.stamina.csv と、分布のグラフのページ .stamina.html を書く")
                }
            },
            required = listOf("course", "uma", "position_keep"),
        ),
    ) { request ->
        try {
            val arguments = request.arguments ?: return@addTool errorResult("入力パラメータがありません")
            // 入力を読む（誤りは InputException で返す）
            val spec = parseStaminaRequest(arguments, DEFAULT_STAMINA_COUNT_MCP)
            val threads = spec.measure.threads ?: defaultThreadCount
            if (spec.measure.estimateOnly) return@addTool textResult(staminaEstimateJson(spec, threads).toString())
            val outcome = checkStamina(spec, threads)
            saveTo(arguments)?.let { stem -> writeStamina(outcome, stem) }
            textResult(outcome.toJson(DataInfo.asMap()).toString())
        } catch (e: InputException) {
            errorResult(e.message ?: "入力が正しくありません")
        } catch (e: Exception) {
            e.printStackTrace()
            errorResult("エラーが発生しました: ${e.message}")
        }
    }
}

/** 見込みの JSON */
internal fun staminaEstimateJson(spec: StaminaSpec, threads: Int): JsonObject = buildJsonObject {
    put("estimate", spec.estimateJson(sampleStaminaMsPerRace(spec), threads))
    put("conditions", spec.conditionsJson(threads))
}

/** 結果を <stem>.stamina.json・<stem>.stamina.csv・<stem>.stamina.html（分布のグラフ）に書く。書いたファイルを返す */
fun writeStamina(outcome: StaminaOutcome, stem: String): List<File> {
    val json = File("$stem.stamina.json")
    val csv = File("$stem.stamina.csv")
    json.absoluteFile.parentFile?.mkdirs()
    json.writeText(prettyJson.encodeToString(JsonObject.serializer(), outcome.toJson(DataInfo.asMap())), Charsets.UTF_8)
    csv.writeText(outcome.toCsv(), Charsets.UTF_8)
    val html = File("$stem.stamina.html")
    html.writeText(staminaChartHtml(outcome), Charsets.UTF_8)
    return listOf(json, csv, html)
}

/** 分布のグラフのページ（1つの HTML で完結。外のファイルは読まない） */
fun staminaChartHtml(outcome: StaminaOutcome): String {
    val template = StaminaOutcome::class.java.getResourceAsStream("/stamina-chart.html")
        ?: throw IllegalStateException("グラフのひな形（stamina-chart.html）がありません")
    // script の中に置くので、タグの閉じに見える並びを避ける
    val data = JsonObject.serializer().let { Json.encodeToString(it, outcome.chartJson()) }.replace("</", "<\\/")
    return template.use { it.readBytes().toString(Charsets.UTF_8) }.replace("/*DATA*/null", data)
}
