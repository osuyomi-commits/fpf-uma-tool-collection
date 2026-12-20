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
// 【派生版で追加】MCP の道具 skill_activation_positions（スキルの発動位置と、位置ごとの強さ）。
package io.github.mee1080.umasim.mcp.tools

import io.github.mee1080.umasim.mcp.DataInfo
import io.github.mee1080.umasim.mcp.errorResult
import io.github.mee1080.umasim.mcp.textResult
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.strength.DEFAULT_POSITION_QUANTILES
import io.github.mee1080.umasim.race.strength.DEFAULT_POSITION_SEEDS
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.MAX_POSITION_QUANTILES
import io.github.mee1080.umasim.race.strength.MAX_POSITION_TARGETS
import io.github.mee1080.umasim.race.strength.PositionOutcome
import io.github.mee1080.umasim.race.strength.PositionSpec
import io.github.mee1080.umasim.race.strength.conditionsJson
import io.github.mee1080.umasim.race.strength.estimateMeasure
import io.github.mee1080.umasim.race.strength.findSkillActivationPositions
import io.github.mee1080.umasim.race.strength.parsePositionRequest
import io.github.mee1080.umasim.race.strength.sampleMsPerRace
import io.github.mee1080.umasim.race.strength.toJson
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.types.ToolSchema
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.File

fun Server.skillActivationPositions(defaultThreadCount: Int) {
    addTool(
        name = "skill_activation_positions",
        description = "スキルがどこで発動するか（スタートからの m・残り m・序盤/中盤/終盤/ラストスパート・コーナーか直線か・坂）を、umasim の計算から返します。" +
                "発動位置がランダムなスキルは、分位 (i+0.5)/Q ごとに1行返します。" +
                "段（効果が複数あるスキル）ごとの元の持続（base_duration_seconds。しらす丼さんのシートの「効果時間」に入れる値）と、実際に効いた秒数・終わった位置も返します。" +
                "measure_by_position=true なら、位置ごとの短縮秒数（平均・CI95・n）も返します（定義は measure_skill_strength と同じ）。" +
                "acceleration_windows は、対照のスキルだけで走ったときの「加速している間」の目安（スタートから序盤の目標速度まで、終盤入りから目標速度まで）で、" +
                "各スキルの発動・効果がそこに重なる秒数を windows に返します。",
        inputSchema = ToolSchema(
            properties = buildJsonObject {
                // コース・ウマ娘は measure_skill_strength と同じ形
                putJsonObject("course") { courseSchema() }
                putJsonObject("uma") {
                    put("type", "object")
                    put("description", "調べる走者の能力（measure_skill_strength の uma と同じ）")
                    putJsonObject("properties") { umaStatusProperties(forLeader = false) }
                }
                putJsonObject("control_skills") {
                    put("type", "array")
                    put(
                        "description",
                        "対照（土台）のスキル。省略時はなし。最初から持っている緑スキルと、一緒に持つ予定の加速スキルなどを入れる" +
                                "（持たせた加速スキルで「加速している間」が短くなるため）。発動位置がランダムなスキルを入れると、全部のスキルを分位ごとに走らせる"
                    )
                    putJsonObject("items") { put("type", "string") }
                }
                putJsonObject("target_skills") {
                    put("type", "array")
                    put("description", "調べるスキル（必須、$MAX_POSITION_TARGETS 本まで）。名前か id、同名が複数なら「名前|rarity」。1本ずつ対照に足して走らせる")
                    putJsonObject("items") { put("type", "string") }
                }
                putJsonObject("quantiles") {
                    put("type", "integer")
                    put("description", "発動位置の分位の数 Q（省略時は $DEFAULT_POSITION_QUANTILES、$MAX_POSITION_QUANTILES まで）。増やすと位置が細かくなる。位置が決まっているスキルは1行だけ")
                }
                putJsonObject("seeds") {
                    put("type", "integer")
                    put("description", "種の組の数 S（省略時は $DEFAULT_POSITION_SEEDS）。位置ごとの短縮秒数の n になる。増やすと位置ごとの CI95 が狭くなる")
                }
                putJsonObject("fixed_position_runs") {
                    put("type", "integer")
                    put("description", "位置が決まっているスキルを1組で何回、別の種で走らせるか（省略時は 1）")
                }
                putJsonObject("measure_by_position") {
                    put("type", "boolean")
                    put("description", "true なら位置ごとの短縮秒数も返す（省略時は false）。レースの数は変わらない")
                }
                // 【派生版で追加】2026-12-19: 発動位置の分位の割り当て方（measure_skill_strength と同じ）
                putJsonObject("quantile_mode") { quantileModeSchema() }
                // 種・体力・ポジションキープ・確率・並列の数は measure_skill_strength と同じ。
                // 【派生版で変更】2026-12-19: スキル発動の調整の省略時は、この道具では前と同じ ALL（measure_skill_strength は NONE）
                raceConditionProperties(defaultThreadCount, defaultAdjustment = SkillActivateAdjustment.ALL)
                putJsonObject("estimate_only") {
                    put("type", "boolean")
                    put("description", "true なら調べず、レースの数と時間の見込みだけを返す")
                }
                putJsonObject("save_to") {
                    put("type", "string")
                    put("description", "結果を保存するファイルの名前の元（例 C:/work/nakayama2500）。<save_to>.positions.json を書く")
                }
            },
            required = listOf("course", "uma", "target_skills", "position_keep"),
        ),
    ) { request ->
        try {
            val arguments = request.arguments ?: return@addTool errorResult("入力パラメータがありません")
            // 入力を読む（誤りは InputException で返す）
            val spec = parsePositionRequest(arguments)
            val threads = spec.measure.threads ?: defaultThreadCount
            if (spec.measure.estimateOnly) {
                return@addTool textResult(positionEstimateJson(spec, threads).toString())
            }
            val outcome = findSkillActivationPositions(spec, threads)
            saveTo(arguments)?.let { stem -> writePositions(outcome, stem) }
            textResult(outcome.toJson(DataInfo.asMap()).toString())
        } catch (e: InputException) {
            errorResult(e.message ?: "入力が正しくありません")
        } catch (e: Exception) {
            e.printStackTrace()
            errorResult("エラーが発生しました: ${e.message}")
        }
    }
}

/** 見込みの JSON（レースの数の数え方は measure_skill_strength と同じ） */
internal fun positionEstimateJson(spec: PositionSpec, threads: Int): JsonObject = buildJsonObject {
    put("estimate", estimateMeasure(spec.measure).toJson(sampleMsPerRace(spec.measure), threads))
    put("conditions", spec.measure.conditionsJson(threads))
}

/** 結果を <stem>.positions.json に書く。書いたファイルを返す */
fun writePositions(outcome: PositionOutcome, stem: String): File {
    val file = File("$stem.positions.json")
    file.absoluteFile.parentFile?.mkdirs()
    file.writeText(prettyJson.encodeToString(JsonObject.serializer(), outcome.toJson(DataInfo.asMap())), Charsets.UTF_8)
    return file
}
