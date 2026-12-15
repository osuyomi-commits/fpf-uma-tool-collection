// Modified by osuyomi-commits on 2026-12-11, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】乱数の種とポジションキープの設定を受け取れるようにした。変更の一覧は CHANGES.md
package io.github.mee1080.umasim.mcp.tools

import io.github.mee1080.umasim.mcp.errorResult
import io.github.mee1080.umasim.mcp.textResult
import io.github.mee1080.umasim.race.calc2.*
import io.github.mee1080.umasim.race.data.Condition
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data2.findSkills
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.parsePositionKeep
import io.github.mee1080.utility.averageOf
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.types.ToolSchema
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.joinAll
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.*
import kotlin.random.Random

private const val defaultSimulateCount = 10000

fun Server.simulateUmaRace(threadCount: Int) {
    val sampleStatus = UmaStatus()
    addTool(
        name = "simulate_uma_race",
        description = "ウマ娘のレースをシミュレートして、平均タイム、最速タイム、最遅タイム、平均余剰体力、持久力温存発生率を取得します",
        inputSchema = ToolSchema(
            properties = buildJsonObject {
                putJsonObject("speed") {
                    put("type", "number")
                    put("description", "スピード、省略時は${sampleStatus.speed}")
                }
                putJsonObject("stamina") {
                    put("type", "number")
                    put("description", "スタミナ、省略時は${sampleStatus.stamina}")
                }
                putJsonObject("power") {
                    put("type", "number")
                    put("description", "パワー、省略時は${sampleStatus.power}")
                }
                putJsonObject("guts") {
                    put("type", "number")
                    put("description", "根性、省略時は${sampleStatus.guts}")
                }
                putJsonObject("wisdom") {
                    put("type", "number")
                    put("description", "賢さ、省略時は${sampleStatus.wisdom}")
                }
                putJsonObject("condition") {
                    putJsonArray("enum") {
                        Condition.entries.forEach { add(it.label) }
                    }
                    put("description", "やる気、省略時は${sampleStatus.condition.label}")
                }
                putJsonObject("style") {
                    putJsonArray("enum") {
                        Style.entries.forEach { add(it.text) }
                    }
                    put("description", "作戦、省略時は${sampleStatus.style.text}")
                }
                putJsonObject("skill_names") {
                    put("description", "所持しているスキルの名称、省略時はスキルなし")
                    put("type", "array")
                    put("items", buildJsonObject {
                        put("type", "string")
                    })
                }
                putJsonObject("count") {
                    put("description", "シミュレートする回数、省略時は$defaultSimulateCount")
                    put("type", "number")
                }
                // 【派生版で追加】乱数の種とポジションキープの設定（省略時は upstream と同じ）
                putJsonObject("seed") {
                    put("description", "乱数の種（整数）。省略時は upstream どおり毎回違う乱数。指定すると同じ入力で同じ結果になる")
                    put("type", "integer")
                }
                putJsonObject("position_keep") { positionKeepSchema(required = false) }
            },
        ),
    ) { request ->
        var status = UmaStatus()
        val errors = mutableListOf<String>()
        val arguments = request.arguments ?: return@addTool textResult("入力パラメータがありません")
        arguments["speed"]?.let { status = status.copy(speed = it.jsonPrimitive.int) }
        arguments["stamina"]?.let { status = status.copy(stamina = it.jsonPrimitive.int) }
        arguments["power"]?.let { status = status.copy(power = it.jsonPrimitive.int) }
        arguments["guts"]?.let { status = status.copy(guts = it.jsonPrimitive.int) }
        arguments["wisdom"]?.let { status = status.copy(wisdom = it.jsonPrimitive.int) }
        arguments["condition"]?.let { e ->
            val condition = Condition.entries.firstOrNull { it.label == e.jsonPrimitive.content }
            if (condition == null) {
                errors += "やる気の設定が不正です"
            } else {
                status = status.copy(condition = condition)
            }
        }
        arguments["style"]?.let { e ->
            val style = Style.entries.firstOrNull { it.text == e.jsonPrimitive.content }
            if (style == null) {
                errors += "作戦の設定が不正です"
            } else {
                status = status.copy(style = style)
            }
        }
        arguments["skill_names"]?.let { e ->
            val hasSkills = e.jsonArray.mapNotNull {
                val name = it.jsonPrimitive.content
                val skills = findSkills(name)
                if (skills == null) {
                    errors += "スキル「$name」は存在しません"
                    null
                } else {
                    skills.first()
                }
            }
            status = status.copy(hasSkills = hasSkills)
        }
        var setting = RaceSetting(status)
        // 【派生版で追加】ポジションキープの設定（省略時は upstream の既定のまま）
        val positionKeep = try {
            parsePositionKeep(arguments, required = false)
        } catch (e: InputException) {
            return@addTool errorResult(e.message ?: "ポジションキープの設定が正しくありません")
        }
        if (positionKeep != null) {
            setting = setting.copy(
                positionKeepMode = positionKeep.mode,
                positionKeepRate = positionKeep.rate ?: setting.positionKeepRate,
                virtualLeader = positionKeep.virtualLeader ?: setting.virtualLeader,
            )
        }
        // 【派生版で追加】種があれば、i 回目のレースは種と i から作った Random で走らせる（並列でも結果がそろう）
        val seed = arguments["seed"]?.jsonPrimitive?.long

        val count = arguments["count"]?.jsonPrimitive?.int ?: defaultSimulateCount
        val calculator = RaceCalculator(SystemSetting())

        val results = mutableListOf<RaceSimulationResult>()
        // 【派生版で追加】種があるときは回の番号の順に並べる（平均の足し算の順番までそろえるため）
        val seededResults = arrayOfNulls<RaceSimulationResult>(if (seed != null) count else 0)
        val mutex = Mutex()
        val scope = CoroutineScope(Dispatchers.Default.limitedParallelism(threadCount))
        List(threadCount) { index ->
            scope.launch {
                if (seed != null) {
                    for (i in index until count step threadCount) {
                        seededResults[i] = RaceCalculator(SystemSetting(), Random(RaceRandom.mixSeed(seed, i.toLong())))
                            .simulate(setting).first
                    }
                    return@launch
                }
                repeat(count / threadCount + (if (index < count % threadCount) 1 else 0)) {
                    val result = calculator.simulate(setting)
                    mutex.withLock {
                        results += result.first
                    }
                }
            }
        }.joinAll()
        if (seed != null) seededResults.forEach { results += it!! }

        val result = buildJsonObject {
            put("平均タイム", results.averageOf { it.raceTime })
            put("最速タイム", results.minOf { it.raceTime })
            put("最遅タイム", results.maxOf { it.raceTime })
            put("平均余剰体力", results.averageOf { it.spDiff })
            put("持久力温存発生率", results.count { it.staminaKeepDistance > 0.0 } / results.size.toDouble())
            if (errors.isNotEmpty()) {
                put("errors", buildJsonArray { errors.forEach { add(it) } })
            }
        }
        textResult(result.toString())
    }
}