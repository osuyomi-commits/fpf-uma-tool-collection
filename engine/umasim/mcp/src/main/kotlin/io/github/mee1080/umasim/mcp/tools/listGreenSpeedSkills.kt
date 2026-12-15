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
// 【派生版で追加】MCP の道具 list_green_speed_skills（想定ステータスの個体に最初から持たせる緑スキル（スピード）の既定の候補）。
package io.github.mee1080.umasim.mcp.tools

import io.github.mee1080.umasim.mcp.DataInfo
import io.github.mee1080.umasim.mcp.errorResult
import io.github.mee1080.umasim.mcp.textResult
import io.github.mee1080.umasim.race.strength.GREEN_DEFAULT_MIN_SPEED
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.listGreenSpeedSkills
import io.github.mee1080.umasim.race.strength.parseGreenSpeedRequest
import io.github.mee1080.umasim.race.strength.toJson
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.types.ToolSchema
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject

fun Server.listGreenSpeedSkills() {
    addTool(
        name = "list_green_speed_skills",
        description = "想定ステータスの個体に最初から持たせる緑スキル（スピード）の既定の候補を出します。" +
                "基本は回りの向き1つ（コースで決まる）と季節1つで、その上で条件の合う白の緑スキルを見ます。" +
                "その脚質・コースで発動しうるスキル（measure_skill_strength と同じ絞り込み）のうち、常時（パッシブ）でスピードを上げる緑スキルを" +
                "1つずつ全部の枠で走らせ、upstream のパッシブの判定で発動とスピードの量を読みます。季節は umasim が判定しないので、" +
                "season を入れるとデータの条件の説明（info の「」の語）と照らします。" +
                "default＝白で、スピード +$GREEN_DEFAULT_MIN_SPEED 以上、全部の枠で抽選なしに発動し、季節が合うもの（同じ系統は強いもの1つ）。" +
                "ask_user＝入れるかを利用者に聞くもの（外枠得意、中距離のときのシンパシー、+$GREEN_DEFAULT_MIN_SPEED 未満、枠で変わる、発動に抽選がある、season が無い季節のスキル、天候など umasim が判定しない条件がある）。" +
                "deck_only＝金の緑スキル。デッキ（サポカ・キャラ・シナリオ）で取れるときだけ入れる（コネクトは中距離のときだけ）。" +
                "excluded＝入れないもの（おひとり様・勝負師・ラッキーセブン・スーパーラッキーセブン・やまっけ・中距離でないときのシンパシー・コネクト・季節が合わない・発動しない・キャラ限定など、わけつき）。" +
                "control_skills_for_measure は default を measure_skill_strength の control_skills に渡せる形にしたもの",
        inputSchema = ToolSchema(
            properties = buildJsonObject {
                // コースは measure_skill_strength と同じ形
                putJsonObject("course") { courseSchema() }
                // ウマ娘も measure_skill_strength と同じ形（ステータスで発動や量が変わる緑スキルがあるため、想定ステータスを入れる）
                putJsonObject("uma") {
                    put("type", "object")
                    put("description", "想定ステータスの個体（measure_skill_strength の uma と同じ）。gate_number は使わず、全部の枠で調べる")
                    putJsonObject("properties") { umaStatusProperties(forLeader = false) }
                }
                // 【追加】レギュレーションの季節（任意）。データの条件の説明にある書き方
                putJsonObject("season") {
                    put("type", "string")
                    put(
                        "description",
                        "レギュレーションの季節（省略可）。データの季節のスキルの条件の説明にある書き方（例 春/夏/秋/冬/桜。違う書き方はエラーで、データにある書き方を返す）。" +
                                "省略すると、季節の条件のあるスキルは ask_user に入る"
                    )
                }
            },
            required = listOf("course", "uma"),
        ),
    ) { request ->
        try {
            val arguments = request.arguments ?: return@addTool errorResult("入力パラメータがありません")
            // 入力を読む（誤りは InputException で返す）
            val spec = parseGreenSpeedRequest(arguments)
            // 候補を出して JSON で返す
            textResult(listGreenSpeedSkills(spec).toJson(DataInfo.asMap()).toString())
        } catch (e: InputException) {
            errorResult(e.message ?: "入力が正しくありません")
        } catch (e: Exception) {
            e.printStackTrace()
            errorResult("エラーが発生しました: ${e.message}")
        }
    }
}
