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
// 【派生版で追加】MCP の道具 measure_skill_strength（スキルの強さ＝単騎の短縮秒数）。
package io.github.mee1080.umasim.mcp.tools

import io.github.mee1080.umasim.mcp.DataInfo
import io.github.mee1080.umasim.mcp.errorResult
import io.github.mee1080.umasim.mcp.textResult
import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.data.Condition
import io.github.mee1080.umasim.race.data.CourseCondition
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.strength.DEFAULT_BASE_SEED
import io.github.mee1080.umasim.race.strength.DEFAULT_FIXED_POSITION_RUNS
import io.github.mee1080.umasim.race.strength.DEFAULT_QUANTILES
import io.github.mee1080.umasim.race.strength.DEFAULT_SEEDS
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.MAX_DEBUFF_COUNT
import io.github.mee1080.umasim.race.strength.MeasureOutcome
import io.github.mee1080.umasim.race.strength.conditionsJson
import io.github.mee1080.umasim.race.strength.estimateMeasure
import io.github.mee1080.umasim.race.strength.measureSkillStrength
import io.github.mee1080.umasim.race.strength.parseMeasureRequest
import io.github.mee1080.umasim.race.strength.sampleMsPerRace
import io.github.mee1080.umasim.race.strength.toCsv
import io.github.mee1080.umasim.race.strength.toJson
import io.github.mee1080.umasim.race.strength.toVariantCsv
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.types.ToolSchema
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.File

/** ウマ娘の能力の JSON スキーマ（測る走者と仮想ペースメーカーで共通） */
internal fun JsonObjectBuilder.umaStatusProperties(forLeader: Boolean) {
    val required = "必須"
    val optional = if (forLeader) "必須" else "省略可"
    putJsonObject("speed") { put("type", "integer"); put("description", "スピード（$required）") }
    putJsonObject("stamina") { put("type", "integer"); put("description", "スタミナ（$required）") }
    putJsonObject("power") { put("type", "integer"); put("description", "パワー（$required）") }
    putJsonObject("guts") { put("type", "integer"); put("description", "根性（$required）") }
    putJsonObject("wisdom") { put("type", "integer"); put("description", "賢さ（$required）") }
    putJsonObject("style") {
        put("type", "string")
        put("description", "作戦（$required）: 逃げ/先行/差し/追込（大逃げは「大逃げ」スキルを持たせる）")
    }
    putJsonObject("distance_fit") { put("type", "string"); put("description", "距離適性 S〜G（$required）") }
    putJsonObject("surface_fit") { put("type", "string"); put("description", "バ場適性 S〜G（$required）") }
    putJsonObject("style_fit") { put("type", "string"); put("description", "脚質適性 S〜G（$required）") }
    putJsonObject("condition") {
        put("type", "string")
        put("description", "やる気（$optional${if (forLeader) "" else "、省略時は upstream の既定の絶好調"}）: ${Condition.entries.joinToString("/") { it.label }}")
    }
    putJsonObject("gate_number") {
        put("type", "integer")
        put("description", "ゲート番号（$optional${if (forLeader) "" else "、省略時は 0"}）。0=ランダム、1〜18=その枠")
    }
    putJsonObject("popularity") {
        put("type", "integer")
        put("description", "人気（$optional${if (forLeader) "" else "、省略時は 1"}）。人気の条件のスキルに効く")
    }
    putJsonObject("unique_level") {
        put("type", "integer")
        put("description", "固有スキルのレベル 1〜6（$optional${if (forLeader) "" else "、省略時は 6"}）")
    }
    putJsonObject("name") { put("type", "string"); put("description", "表示用の名前（省略可）") }
}

/** コースの JSON スキーマ */
internal fun JsonObjectBuilder.courseSchema() {
    put("type", "object")
    put(
        "description",
        "コース。course_id（upstream のコース番号、例 10506=中山芝2500m(内)）か、racecourse・surface・distance で指定する"
    )
    putJsonObject("properties") {
        putJsonObject("course_id") { put("type", "integer"); put("description", "upstream のコース番号（指定すると下の3つは不要）") }
        putJsonObject("racecourse") { put("type", "string"); put("description", "競馬場の名前（例 中山・東京・京都）か番号（例 10005）") }
        putJsonObject("surface") { put("type", "string"); put("description", "芝 か ダート") }
        putJsonObject("distance") { put("type", "integer"); put("description", "距離（m）") }
        putJsonObject("variant") { put("type", "string"); put("description", "同じ距離に内回り・外回りがあるときの 内 / 外") }
        putJsonObject("condition") {
            put("type", "string")
            put("description", "バ場状態（省略時は良）: ${CourseCondition.entries.joinToString("/") { it.label }}")
        }
        putJsonObject("gate_count") { put("type", "integer"); put("description", "頭数（省略時は upstream の既定の 9）") }
    }
}

/** ポジションキープの設定の JSON スキーマ */
internal fun JsonObjectBuilder.positionKeepSchema(required: Boolean) {
    put("type", "object")
    put(
        "description",
        (if (required) "ポジションキープの設定（必須、既定値なし）。" else "ポジションキープの設定（省略時は upstream の既定の APPROXIMATE）。") +
                "mode: ${PositionKeepMode.entries.joinToString("/") { "${it.name}=${it.label}" }}。" +
                "VIRTUAL は利用者が定義した仮想ペースメーカー（virtual_leader）との差でポジションキープを判定する。" +
                "ペースメーカーは upstream どおり SPEED_UP モードで走り、rate% と賢さの判定でスピードアップモードに入る"
    )
    putJsonObject("properties") {
        putJsonObject("mode") { put("type", "string"); put("description", "APPROXIMATE / VIRTUAL / SPEED_UP / NONE") }
        putJsonObject("rate") {
            put("type", "integer")
            put("description", "upstream の positionKeepRate（0〜100）。VIRTUAL ではペースメーカーがスピードアップモードに入る確率、SPEED_UP では自身の確率。この2つのモードでは必須")
        }
        putJsonObject("virtual_leader") {
            put("type", "object")
            put("description", "仮想ペースメーカー（VIRTUAL で必須）。名前以外の項目はすべて必須")
            putJsonObject("properties") {
                umaStatusProperties(forLeader = true)
                putJsonObject("skills") {
                    put("type", "array")
                    put("description", "ペースメーカーのスキル（必須、無ければ []）。名前か id、同名が複数なら「名前|rarity」")
                    putJsonObject("items") { put("type", "string") }
                }
            }
        }
    }
}

/**
 * 【派生版で変更】種・体力・乱数の止め方・ポジションキープ・確率・並列の数の JSON スキーマ（skill_activation_positions・check_stamina と共通。中身は前と同じ）。
 * 体力を減らすかを選べない道具（check_stamina）は [withHpConsumption] を false にする。
 * 2026-12-17: スパートの選び方（original_spurt_choice）を足した。check_stamina は自分の説明を持つので [withSpurtChoice] を false にする
 */
internal fun JsonObjectBuilder.raceConditionProperties(
    defaultThreadCount: Int,
    withHpConsumption: Boolean = true,
    withSpurtChoice: Boolean = true,
    // 【派生版で追加】2026-12-19: skill_activate_adjustment の省略時の値（measure_skill_strength は NONE、skill_activation_positions は ALL）
    defaultAdjustment: SkillActivateAdjustment = SkillActivateAdjustment.ALL,
) {
    putJsonObject("seed") { put("type", "integer"); put("description", "種（省略時は $DEFAULT_BASE_SEED）。同じ入力・同じ種なら同じ結果") }
    if (withHpConsumption) putJsonObject("hp_consumption") {
        put("type", "boolean")
        put("description", "体力を減らすか（省略時は true＝upstream どおり）。false なら持久力が減らず、体力切れと切り離して測れる（回復スキルは 0 になる）")
    }
    putJsonObject("skill_activate_adjustment") {
        put("type", "string")
        // 【派生版で変更】2026-12-19: 省略時の値を道具ごとに書く
        put(
            "description",
            "upstream のスキル発動の調整（省略時は ${defaultAdjustment.name}）。" +
                    "NONE=無（ゲームどおり: 賢さの発動判定 max(100−9000/賢さ, 20)%・random_lot・出遅れ・掛かり・下り坂モード・区間の速度の乱数・スパート候補の判定を毎レース引く）/ " +
                    "YES=確定発動 / ALL=全乱数固定（それらを全部止め、スキルは必ず発動する）"
        )
    }
    // 【派生版で追加】スパートの選び方（check_stamina と同じ名前・同じ意味。省略時は元の不具合を外す）
    if (withSpurtChoice) putJsonObject("original_spurt_choice") {
        put("type", "boolean")
        put(
            "description",
            "ふだんは使わない（省略時は false）。省略時は、体力が少し足りない回に終盤のスパートをしない元の umasim の不具合を外して測る" +
                    "（対照と測るスキルの両方に同じ設定）。true にすると元の umasim と同じスパートの選び方になり、体力が足りない回は" +
                    "回復スキルの点数が大きくぶれる。元の画面の結果と比べるときだけ使う。結果の conditions に書く"
        )
    }
    putJsonObject("position_keep") { positionKeepSchema(required = true) }
    putJsonObject("system") {
        put("type", "object")
        put("description", "upstream の SystemSetting の確率（省略時は upstream の既定）")
        putJsonObject("properties") {
            putJsonObject("skill_lane_change_rate") { put("type", "number"); put("description", "速度スキル発動時にレーン移動する確率（既定 0.4）") }
            putJsonObject("position_competition_rate") { put("type", "number"); put("description", "位置取り調整の確率（既定 0.8）") }
            putJsonObject("compete_fight_rate") { put("type", "number"); put("description", "追い比べの確率（既定 0.4）") }
            putJsonObject("secure_lead_rate") { put("type", "number"); put("description", "リード確保の確率（既定 0.3）") }
        }
    }
    putJsonObject("threads") { put("type", "integer"); put("description", "並列の数（省略時はサーバーの起動時の設定 $defaultThreadCount）") }
}

fun Server.measureSkillStrength(defaultThreadCount: Int) {
    addTool(
        name = "measure_skill_strength",
        // 【派生版で変更】2026-12-19: 既定の測り方（発動判定あり・分位はスキルごとに独立）を書いた
        // 【派生版で変更】2026-12-19: 適性・ステータス価値も同じやり方で測れることを書き足した（末尾の1文）
        description = "スキルの強さ（単騎の短縮秒数）を測ります。同じ条件・同じ種で、対照のスキルだけのゴールタイムと、" +
                "対照＋測るスキルのゴールタイムの差（秒、正ほど強い）をとります。既定ではスキルが必ず発動する前提にせず、" +
                "賢さの発動判定・区間の速度の乱数・掛かりなどをゲームどおりに毎レース引きます（発動しなかったレースは差 0 で平均に入る）。" +
                // 【派生版で追加】2026-12-20: 発動率をそろえる測り方
                "測るスキルの発動判定は、どのスキルも同じ発動率（賢さから決まる値。結果の lot_rate）にそろえます" +
                "（n 回のうちちょうど round(n×発動率) 回だけ通す。判定の無いスキルは必ず発動）。" +
                "発動位置がランダムなスキルは分位 (i+0.5)/Q で回して平均し、対照のスキルの発動位置はスキルごとに独立に並べ替えた分位にします。" +
                "種を S 組変えて平均し CI95 を出します。" +
                "重い計算なので、先に estimate_only=true でレース数の見込みを確かめてください。" +
                "target_aptitudes（適性を1段上げるなど）・target_statuses（ステータスを +100 など）を書くと、uma のその1つだけを変えたときに" +
                "縮む秒数も同じやり方（同じ種のペア比較・S 組の CI95）で測り、aptitude_status_results に返します。",
        inputSchema = ToolSchema(
            properties = buildJsonObject {
                putJsonObject("course") { courseSchema() }
                putJsonObject("uma") {
                    put("type", "object")
                    put("description", "測る走者の能力")
                    putJsonObject("properties") { umaStatusProperties(forLeader = false) }
                }
                putJsonObject("control_skills") {
                    put("type", "array")
                    // 【派生版で変更】説明だけ直した: ベースの個体が最初から持つ緑スキルもここに入れる
                    put(
                        "description",
                        "対照（土台）のスキル＝ベースの個体が最初から持っているスキル。省略時はなし。名前か id、同名が複数なら「名前|rarity」。" +
                                "想定ステータスの個体に持たせる緑スキル（常時のスキル）もここに入れる（list_green_speed_skills の control_skills_for_measure をそのまま渡せる）。" +
                                "対照と測るスキルの両方のレースで持つので、緑スキルで上がったステータスの上で測ることになる"
                    )
                    putJsonObject("items") { put("type", "string") }
                }
                putJsonObject("target_skills") {
                    put("type", "array")
                    put("description", "測るスキル。省略時はその脚質・コースで発動しうる全スキル（upstream の compose と同じ絞り込み）")
                    putJsonObject("items") { put("type", "string") }
                }
                // 【派生版で追加】2026-12-19: 適性・ステータスを1つだけ変えて測る比べ
                putJsonObject("target_aptitudes") {
                    put("type", "array")
                    put(
                        "description",
                        "測る適性（省略時はなし）。例 [{\"kind\": \"distance\", \"to\": \"S\"}]。kind は distance=距離/surface=バ場/style=脚質、" +
                                "to は上げ先 S〜G（省くと今の想定から1段上。今が S なら to が必要）。文字だけ（例 \"distance\"）でもよい。" +
                                "uma のその適性だけを変えたレースと今の想定のレースを同じ種で走らせ、縮む秒数と CI95 を aptitude_status_results に返す。" +
                                "回し方は位置が決まっているスキルと同じ（対照に位置がランダムなスキルがあれば Q 回、無ければ fixed_position_runs 回 × S 組）。" +
                                "target_skills を省いてこれだけ書くと、スキルは測らない"
                    )
                    putJsonObject("items") {}
                }
                putJsonObject("target_statuses") {
                    put("type", "array")
                    put(
                        "description",
                        "測るステータス（省略時はなし）。例 [{\"stat\": \"speed\", \"delta\": 100}]。stat は speed/stamina/power/guts/wisdom、" +
                                "delta は伸ばす量（省略時は 100。負でもよい）。文字だけ（例 \"speed\"）でもよい。" +
                                "変えるのは uma の値（画面に出るステータス）で、やる気・1200 を超えた分の半減・コースの補正・緑スキルの加算はエンジンがそのまま計算する。" +
                                "結果は aptitude_status_results。target_skills を省いてこれだけ書くと、スキルは測らない"
                    )
                    putJsonObject("items") {}
                }
                putJsonObject("exclude_rarities") {
                    put("type", "array")
                    put("description", "全スキルを測るときに除くレアリティ（例 [\"unique\",\"evo\"]）。normal/rare/unique/inherit/evo/scenario/special/minus")
                    putJsonObject("items") { put("type", "string") }
                }
                putJsonObject("quantiles") {
                    put("type", "integer")
                    put("description", "発動位置の分位の数 Q（省略時は $DEFAULT_QUANTILES）。位置が決まっているスキルは fixed_position_runs 回")
                }
                putJsonObject("seeds") {
                    put("type", "integer")
                    put("description", "種の組の数 S（省略時は $DEFAULT_SEEDS）。CI95 はこの S 組から出す")
                }
                putJsonObject("fixed_position_runs") {
                    put("type", "integer")
                    // 【派生版で変更】2026-12-19: 省略時は 1 → 100
                    put("description", "位置が決まっているスキル（分位で回さないもの）を1組で何回、別の種で走らせるか（省略時は $DEFAULT_FIXED_POSITION_RUNS）。増やすと CI95 が狭くなる")
                }
                // 【派生版で追加】2026-12-19: 発動位置の分位の割り当て方
                putJsonObject("quantile_mode") { quantileModeSchema() }
                // 【派生版で追加】2026-12-20: 測るスキルの発動判定の扱い
                putJsonObject("lot_mode") {
                    put("type", "string")
                    put(
                        "description",
                        "ふだんは使わない（省略時は STRATIFIED）。STRATIFIED=そろえる: 発動判定のあるスキルはどれも、走らせる n 回のうち" +
                                "ちょうど round(n×発動率) 回だけ判定を通す（どの回かは組ごとに決めた並びで全スキル共通）。" +
                                "RANDOM=毎回引く: 前の作り方で、実際に通った割合がスキルごとにぶれる。前の記録と比べるときだけ使う"
                    )
                }
                // 【派生版で変更】2026-12-19: スキル発動の調整の省略時は NONE（ゲームどおり）
                raceConditionProperties(defaultThreadCount, defaultAdjustment = SkillActivateAdjustment.NONE)
                // 【派生版で追加】相手のデバフ（check_stamina の debuffs・debuff_percents と同じ形・同じ意味。debuff_percents はここでは1つだけ）
                putJsonObject("debuffs") {
                    put("type", "object")
                    put(
                        "description",
                        "受けるデバフの数（省略時はなし。例 {\"スタミナイーター\": 2}。check_stamina の debuffs と同じ）。1種類 0〜$MAX_DEBUFF_COUNT。" +
                                "対照と測るスキルの両方のレースで受ける。hp_consumption が false では効かないのでエラー。" +
                                "種類は元の umasim にあるものだけで、距離が合わないものはエラー: ${DebuffType.entries.joinToString("/") { it.label }}"
                    )
                }
                putJsonObject("debuff_percents") {
                    put("type", "array")
                    put(
                        "description",
                        "相手のスタミナデバフの合計の想定（最大持久力に対する %、0〜100。例 [6]。check_stamina の debuff_percents と同じ意味）。" +
                                "この道具では1つだけ（いくつかの想定を比べるときは想定ごとに呼び分ける）。省略時は [0]（受けない）。" +
                                "中盤のどこか1か所でまとめて受け、対照と測るスキルの両方のレースで同じ位置で受ける。何 % と想定するかは利用者に聞く。" +
                                "hp_consumption が false では効かないのでエラー。debuffs と両方書くと両方受ける"
                    )
                    putJsonObject("items") { put("type", "number") }
                }
                putJsonObject("estimate_only") {
                    put("type", "boolean")
                    put("description", "true ならレースを回さず、スキル数×Q×S のレース数の見込み（と1レースの時間の目安から出した時間）だけを返す")
                }
                putJsonObject("max_results") { put("type", "integer"); put("description", "返す結果の数の上限（強い順。省略時は全部）") }
                putJsonObject("save_to") {
                    put("type", "string")
                    // 【派生版で変更】2026-12-19: 適性・ステータスの表のファイルを書き足した
                    put(
                        "description",
                        "結果を保存するファイルの名前の元（例 C:/work/nakayama2500）。<save_to>.result.json と .csv を書く。" +
                                "適性・ステータスを測ったときは <save_to>.result.aptitude_status.csv も書く"
                    )
                }
            },
            required = listOf("course", "uma", "position_keep"),
        ),
    ) { request ->
        try {
            val arguments = request.arguments ?: return@addTool errorResult("入力パラメータがありません")
            val spec = parseMeasureRequest(arguments)
            val threads = spec.threads ?: defaultThreadCount
            if (spec.estimateOnly) {
                val estimate = estimateMeasure(spec)
                // 【派生版で変更】2026-12-19: 適性・ステータスだけでも1レースの時間の目安を出す
                val msPerRace = if (spec.targets.isNotEmpty() || spec.variants.isNotEmpty()) sampleMsPerRace(spec) else null
                return@addTool textResult(buildJsonObject {
                    put("estimate", estimate.toJson(msPerRace, threads))
                    put("conditions", spec.conditionsJson(threads))
                }.toString())
            }
            // 【派生版で変更】2026-12-19: 適性・ステータスの比べがあれば、測るスキルが無くても回す
            if (spec.targets.isEmpty() && spec.variants.isEmpty()) return@addTool errorResult("測るスキル・適性・ステータスがありません")
            val outcome = measureSkillStrength(spec, threads)
            val maxResults = arguments["max_results"]?.jsonPrimitive?.int
            val json = outcome.toJson(DataInfo.asMap())
            saveTo(arguments)?.let { stem -> writeOutcome(outcome, stem) }
            val shown = if (maxResults != null && maxResults < outcome.results.size) {
                JsonObject(json.toMutableMap().apply {
                    put("results", JsonArray((json["results"] as JsonArray).take(maxResults)))
                    put("note", JsonPrimitive("結果は強い順に $maxResults 件だけ返した（全 ${outcome.results.size} 件）"))
                })
            } else json
            textResult(shown.toString())
        } catch (e: InputException) {
            errorResult(e.message ?: "入力が正しくありません")
        } catch (e: Exception) {
            e.printStackTrace()
            errorResult("エラーが発生しました: ${e.message}")
        }
    }
}

/** 【派生版で追加】quantile_mode の JSON スキーマ（measure_skill_strength と skill_activation_positions で共通。2026-12-19） */
internal fun JsonObjectBuilder.quantileModeSchema() {
    put("type", "string")
    put(
        "description",
        "発動位置の分位の割り当て方（省略時は INDEPENDENT）。INDEPENDENT=独立: 測るスキルは分位 (i+0.5)/Q を順に通し、" +
                "対照の位置がランダムなスキルはスキルごとに別の乱数で並べ替えた分位を通す（どのスキルも Q 通りを1回ずつ通るが、スキルどうしの位置に相関がない）。" +
                "SHARED=共通: 前の作り方で、1回のレースの全スキルに同じ分位がかかる"
    )
}

/** save_to の値（【派生版で変更】skill_activation_positions でも使うため internal にした） */
internal fun saveTo(arguments: JsonObject): String? {
    return arguments["save_to"]?.jsonPrimitive?.content?.takeIf { it.isNotBlank() }
}

/** 結果を <stem>.result.json と <stem>.result.csv に書く。書いたファイルを返す */
fun writeOutcome(outcome: MeasureOutcome, stem: String): List<File> {
    val json = File("$stem.result.json")
    val csv = File("$stem.result.csv")
    json.absoluteFile.parentFile?.mkdirs()
    json.writeText(prettyJson.encodeToString(JsonObject.serializer(), outcome.toJson(DataInfo.asMap())), Charsets.UTF_8)
    csv.writeText(outcome.toCsv(), Charsets.UTF_8)
    // 【派生版で追加】2026-12-19: 適性・ステータスを測ったときだけ、その表を別のファイルに書く（スキルの表の形は前と同じ）
    if (outcome.variantResults.isEmpty()) return listOf(json, csv)
    val variantCsv = File("$stem.result.aptitude_status.csv")
    variantCsv.writeText(outcome.toVariantCsv(), Charsets.UTF_8)
    return listOf(json, csv, variantCsv)
}

/** 読みやすい形の JSON */
internal val prettyJson = Json { prettyPrint = true }
