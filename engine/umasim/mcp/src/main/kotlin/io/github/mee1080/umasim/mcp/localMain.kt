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
// 【派生版で追加】手元のデータ（data/skill_data.txt）を読んで動く起動口。
//   umasim-mcp stdio   … MCP サーバー（stdio）
//   umasim-mcp sse     … MCP サーバー（SSE、既定のポート 22223）
//   umasim-mcp measure <request.json> … スキルの強さを測って <request>.result.json / .csv を書く
//   umasim-mcp green <request.json>   … 【派生版で追加】最初から持たせる緑スキル（スピード）の既定の候補を stdout に JSON で出す
//   umasim-mcp positions <request.json> … 【派生版で追加】スキルの発動位置を調べて <request>.positions.json を書く
//   umasim-mcp stamina <request.json> … 【派生版で追加】スタミナの計算をして <request>.stamina.json / .stamina.csv / .stamina.html（分布のグラフ）を書く
package io.github.mee1080.umasim.mcp

import io.github.mee1080.umasim.mcp.tools.prettyJson
import io.github.mee1080.umasim.mcp.tools.positionEstimateJson
import io.github.mee1080.umasim.mcp.tools.writeOutcome
import io.github.mee1080.umasim.mcp.tools.staminaEstimateJson
import io.github.mee1080.umasim.mcp.tools.writePositions
import io.github.mee1080.umasim.mcp.tools.writeStamina
import io.github.mee1080.umasim.race.data.loadRecentEventTrackListFromString
import io.github.mee1080.umasim.race.data2.loadSkillDataFromString
import io.github.mee1080.umasim.race.strength.InputException
import io.github.mee1080.umasim.race.strength.checkStamina
import io.github.mee1080.umasim.race.strength.conditionsJson
import io.github.mee1080.umasim.race.strength.estimateMeasure
import io.github.mee1080.umasim.race.strength.findSkillActivationPositions
import io.github.mee1080.umasim.race.strength.listGreenSpeedSkills
import io.github.mee1080.umasim.race.strength.parseGreenSpeedRequest
import io.github.mee1080.umasim.race.strength.measureSkillStrength
import io.github.mee1080.umasim.race.strength.parseMeasureRequest
import io.github.mee1080.umasim.race.strength.parsePositionRequest
import io.github.mee1080.umasim.race.strength.parseStaminaRequest
import io.github.mee1080.umasim.race.strength.sampleMsPerRace
import io.github.mee1080.umasim.race.strength.toJson
import io.ktor.server.cio.CIO
import io.ktor.server.engine.embeddedServer
import io.modelcontextprotocol.kotlin.sdk.server.StdioServerTransport
import io.modelcontextprotocol.kotlin.sdk.server.mcp
import kotlinx.coroutines.Job
import kotlinx.coroutines.runBlocking
import kotlinx.io.asSink
import kotlinx.io.asSource
import kotlinx.io.buffered
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import java.io.File
import java.io.FilterInputStream
import java.io.InputStream
import java.io.PrintStream
import java.security.MessageDigest
import kotlin.system.exitProcess

/** 使ったデータの記録（結果の JSON の data 欄に入れる） */
object DataInfo {
    @Volatile
    private var info: Map<String, String> = mapOf(
        "skill_data_source" to "未記録（upstream の起動方法では GitHub から取得し、ハッシュは記録しない）",
    )

    fun asMap(): Map<String, String> = info

    fun set(value: Map<String, String>) {
        info = value
    }
}

private const val USAGE = """使い方:
  umasim-mcp stdio [--threads N] [--data-dir <dir>]
  umasim-mcp sse [--port 22223] [--threads N] [--data-dir <dir>]
  umasim-mcp measure <request.json> [--threads N] [--data-dir <dir>]
  umasim-mcp green <request.json> [--data-dir <dir>]   （list_green_speed_skills と同じ。入力は course と uma）
  umasim-mcp positions <request.json> [--threads N] [--data-dir <dir>]   （skill_activation_positions と同じ）
  umasim-mcp stamina <request.json> [--threads N] [--data-dir <dir>]   （check_stamina と同じ。回数の既定は 10000）
<dir> は skill_data.txt のあるフォルダ（省略時は環境変数 UMASIM_DATA_DIR → ./data → ../data → プログラムの置き場から上へ data/ を探す）"""

fun main(args: Array<String>) {
    val positional = mutableListOf<String>()
    var threads = defaultThreads()
    var port = 22223
    var dataDir: File? = null
    var index = 0
    while (index < args.size) {
        when (val arg = args[index]) {
            "--threads" -> threads = args.getOrNull(++index)?.toIntOrNull() ?: usageError("--threads の値が必要です")
            "--port" -> port = args.getOrNull(++index)?.toIntOrNull() ?: usageError("--port の値が必要です")
            "--data-dir" -> dataDir = File(args.getOrNull(++index) ?: usageError("--data-dir の値が必要です"))
            "-h", "--help" -> {
                System.err.println(USAGE)
                return
            }

            else -> positional += arg
        }
        index++
    }
    when (positional.firstOrNull() ?: "stdio") {
        "stdio" -> {
            // stdout は MCP の通信に使うので、ほかの出力（upstream の println を含む）は stderr へ回す
            val mcpOut = System.out
            System.setOut(PrintStream(System.err, true, Charsets.UTF_8))
            loadLocalData(dataDir)
            runLocalStdio(threads, mcpOut)
        }

        "sse" -> {
            loadLocalData(dataDir)
            embeddedServer(CIO, port = port) {
                mcp { createMcpServer(threads) }
            }.start(wait = true)
        }

        "measure" -> {
            val request = positional.getOrNull(1) ?: usageError("measure にはリクエストの JSON ファイルが必要です")
            // stdout には結果の要約だけを出す（upstream の条件の警告などの println は stderr へ）
            val resultOut = System.out
            System.setOut(PrintStream(System.err, true, Charsets.UTF_8))
            loadLocalData(dataDir)
            exitProcess(runMeasureCli(File(request), threads, resultOut))
        }

        // 【派生版で追加】緑スキル（スピード）の既定の候補（MCP の list_green_speed_skills と同じ）
        "green" -> {
            val request = positional.getOrNull(1) ?: usageError("green にはリクエストの JSON ファイルが必要です")
            // stdout には結果の JSON だけを出す（upstream の println は stderr へ）
            val resultOut = System.out
            System.setOut(PrintStream(System.err, true, Charsets.UTF_8))
            loadLocalData(dataDir)
            exitProcess(runGreenCli(File(request), resultOut))
        }

        // 【派生版で追加】スキルの発動位置（MCP の skill_activation_positions と同じ）
        "positions" -> {
            val request = positional.getOrNull(1) ?: usageError("positions にはリクエストの JSON ファイルが必要です")
            // stdout には結果の要約だけを出す（upstream の println は stderr へ）
            val resultOut = System.out
            System.setOut(PrintStream(System.err, true, Charsets.UTF_8))
            loadLocalData(dataDir)
            exitProcess(runPositionsCli(File(request), threads, resultOut))
        }

        // 【派生版で追加】スタミナの計算（MCP の check_stamina と同じ）
        "stamina" -> {
            val request = positional.getOrNull(1) ?: usageError("stamina にはリクエストの JSON ファイルが必要です")
            // stdout には結果の表だけを出す（upstream の println は stderr へ）
            val resultOut = System.out
            System.setOut(PrintStream(System.err, true, Charsets.UTF_8))
            loadLocalData(dataDir)
            exitProcess(runStaminaCli(File(request), threads, resultOut))
        }

        else -> usageError("不明なコマンド: ${positional.first()}")
    }
}

private fun usageError(message: String): Nothing {
    System.err.println(message)
    System.err.println(USAGE)
    exitProcess(2)
}

/** 既定の並列の数（論理コアの半分、1〜8） */
private fun defaultThreads(): Int = (Runtime.getRuntime().availableProcessors() / 2).coerceIn(1, 8)

/** skill_data.txt のあるフォルダを探す */
private fun findDataDir(explicit: File?): File {
    val candidates = buildList {
        explicit?.let { add(it) }
        System.getenv("UMASIM_DATA_DIR")?.takeIf { it.isNotBlank() }?.let { add(File(it)) }
        add(File("data"))
        add(File("../data"))
        // プログラム（jar）の置き場から上へたどる
        val codeSource = runCatching {
            File(DataInfo::class.java.protectionDomain.codeSource.location.toURI())
        }.getOrNull()
        var dir = codeSource?.absoluteFile
        repeat(8) {
            dir = dir?.parentFile
            dir?.let { add(File(it, "data")) }
        }
    }
    return candidates.firstOrNull { File(it, "skill_data.txt").isFile }
        ?: throw IllegalStateException(
            "skill_data.txt が見つかりません（探した場所: ${candidates.joinToString { it.absolutePath }}）。--data-dir で指定してください"
        )
}

/** 手元の skill_data.txt（と event_track.txt）を読む。ネットからは取らない */
fun loadLocalData(explicitDir: File?) {
    val dir = findDataDir(explicitDir).absoluteFile
    val skillFile = File(dir, "skill_data.txt")
    val bytes = skillFile.readBytes()
    loadSkillDataFromString(String(bytes, Charsets.UTF_8))
    val eventTrack = File(dir, "event_track.txt")
    if (eventTrack.isFile) {
        loadRecentEventTrackListFromString(eventTrack.readText(Charsets.UTF_8))
    }
    DataInfo.set(
        mapOf(
            "skill_data_source" to "手元のファイル",
            "skill_data_path" to skillFile.path,
            "skill_data_sha256" to sha256(bytes),
        )
    )
    System.err.println("skill_data.txt を読みました: ${skillFile.path}")
}

/** SHA-256（16進の小文字） */
fun sha256(bytes: ByteArray): String {
    return MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
}

/** stdio の MCP サーバー（upstream の runStdioMcpServer と同じ形で、データは手元から読む） */
private fun runLocalStdio(threads: Int, mcpOut: PrintStream) {
    runBlocking {
        val server = createMcpServer(threads)
        // stdin が閉じたら（呼び出し元が終わったら）プロセスを終える。upstream の作りでは終わらず、
        // .bat 経由で起動されたときに java が残るため
        val transport = StdioServerTransport(
            ExitOnEofInputStream(System.`in`).asSource().buffered(),
            mcpOut.asSink().buffered(),
        )
        server.createSession(transport)
        val done = Job()
        server.onClose {
            done.complete()
        }
        done.join()
    }
}

/** 読み終わり（EOF）でプロセスを終える入力 */
private class ExitOnEofInputStream(inner: InputStream) : FilterInputStream(inner) {
    override fun read(): Int = super.read().also { if (it < 0) exitOnEof() }

    override fun read(b: ByteArray, off: Int, len: Int): Int = super.read(b, off, len).also { if (it < 0) exitOnEof() }

    private fun exitOnEof() {
        System.err.println("stdin が閉じたので終わります")
        exitProcess(0)
    }
}

/** リクエストの JSON ファイルから測る。終了コードを返す */
fun runMeasureCli(requestFile: File, defaultThreads: Int, out: PrintStream = System.out): Int {
    val root: JsonObject = try {
        prettyJson.parseToJsonElement(requestFile.readText(Charsets.UTF_8)).jsonObject
    } catch (e: Exception) {
        System.err.println("リクエストの JSON を読めません: ${requestFile.path}: ${e.message}")
        return 2
    }
    val spec = try {
        parseMeasureRequest(root)
    } catch (e: InputException) {
        System.err.println("入力の誤り: ${e.message}")
        return 2
    }
    val threads = spec.threads ?: defaultThreads
    val stem = requestFile.path.removeSuffix(".json")
    if (spec.estimateOnly) {
        val estimate = estimateMeasure(spec)
        // 【派生版で変更】2026-12-19: 適性・ステータスだけでも1レースの時間の目安を出す
        val msPerRace = if (spec.targets.isNotEmpty() || spec.variants.isNotEmpty()) sampleMsPerRace(spec) else null
        val json = buildJsonObject {
            put("estimate", estimate.toJson(msPerRace, threads))
            put("conditions", spec.conditionsJson(threads))
        }
        out.println(prettyJson.encodeToString(JsonObject.serializer(), json))
        return 0
    }
    // 【派生版で変更】2026-12-19: 適性・ステータスの比べがあれば、測るスキルが無くても回す
    if (spec.targets.isEmpty() && spec.variants.isEmpty()) {
        System.err.println("測るスキル・適性・ステータスがありません")
        return 2
    }
    val total = estimateMeasure(spec).totalRaces
    // 【派生版で変更】適性・ステータスの数も出す
    System.err.println("測定を始めます: スキル ${spec.targets.size} 本・適性とステータス ${spec.variants.size} 件・レース $total 回・並列 $threads")
    var lastPercent = -1
    val outcome = runBlocking {
        measureSkillStrength(spec, threads) { done, all ->
            val percent = (done * 100L / all.coerceAtLeast(1)).toInt()
            if (percent / 5 != lastPercent / 5) {
                lastPercent = percent
                System.err.println("  進み具合 $percent%（$done / $all）")
            }
        }
    }
    val files = writeOutcome(outcome, stem)
    System.err.println("終わりました: ${outcome.elapsedMs} ms。書いたファイル: ${files.joinToString { it.path }}")
    outcome.results.take(20).forEach { r ->
        val ci = r.ci95Half?.let { " ±%.4f".format(it) } ?: ""
        out.println("%-24s %+.4f 秒%s  発動 %.0f%%".format(r.skill.name, r.meanSeconds, ci, r.activatedRate * 100))
    }
    // 【派生版で追加】2026-12-19: 適性・ステータスの比べ（入力の順）
    outcome.variantResults.forEach { r ->
        val ci = r.ci95Half?.let { " ±%.4f".format(it) } ?: ""
        out.println("%-24s %+.4f 秒%s".format(r.variant.label, r.meanSeconds, ci))
    }
    return 0
}

/** 【派生版で追加】リクエストの JSON ファイルから緑スキル（スピード）の既定の候補を出す。終了コードを返す */
fun runGreenCli(requestFile: File, out: PrintStream = System.out): Int {
    // リクエストを読む
    val root: JsonObject = try {
        prettyJson.parseToJsonElement(requestFile.readText(Charsets.UTF_8)).jsonObject
    } catch (e: Exception) {
        System.err.println("リクエストの JSON を読めません: ${requestFile.path}: ${e.message}")
        return 2
    }
    // 入力の誤りは利用者に見せて終える
    val spec = try {
        parseGreenSpeedRequest(root)
    } catch (e: InputException) {
        System.err.println("入力の誤り: ${e.message}")
        return 2
    }
    // 候補を出して、読みやすい形の JSON で stdout へ
    val json = listGreenSpeedSkills(spec).toJson(DataInfo.asMap())
    out.println(prettyJson.encodeToString(JsonObject.serializer(), json))
    return 0
}

/** 【派生版で追加】リクエストの JSON ファイルからスキルの発動位置を調べる。終了コードを返す */
fun runPositionsCli(requestFile: File, defaultThreads: Int, out: PrintStream = System.out): Int {
    // リクエストを読む
    val root: JsonObject = try {
        prettyJson.parseToJsonElement(requestFile.readText(Charsets.UTF_8)).jsonObject
    } catch (e: Exception) {
        System.err.println("リクエストの JSON を読めません: ${requestFile.path}: ${e.message}")
        return 2
    }
    // 入力の誤りは利用者に見せて終える
    val spec = try {
        parsePositionRequest(root)
    } catch (e: InputException) {
        System.err.println("入力の誤り: ${e.message}")
        return 2
    }
    val threads = spec.measure.threads ?: defaultThreads
    if (spec.measure.estimateOnly) {
        out.println(prettyJson.encodeToString(JsonObject.serializer(), positionEstimateJson(spec, threads)))
        return 0
    }
    val outcome = runBlocking { findSkillActivationPositions(spec, threads) }
    // 結果は入力の隣に <入力>.positions.json
    val file = writePositions(outcome, requestFile.path.removeSuffix(".json"))
    System.err.println("終わりました: ${outcome.estimate.totalRaces} レース・${outcome.elapsedMs} ms。書いたファイル: ${file.path}")
    outcome.results.forEach { r ->
        out.println(
            "%-24s %s  発動 %.0f%%  短縮 %+.4f 秒".format(
                r.skill.name, if (r.randomPosition) "ランダム" else "固定", r.strength.activatedRate * 100, r.strength.meanSeconds,
            )
        )
    }
    return 0
}

/** 【派生版で追加】リクエストの JSON ファイルからスタミナの計算をする。終了コードを返す */
fun runStaminaCli(requestFile: File, defaultThreads: Int, out: PrintStream = System.out): Int {
    // リクエストを読む
    val root: JsonObject = try {
        prettyJson.parseToJsonElement(requestFile.readText(Charsets.UTF_8)).jsonObject
    } catch (e: Exception) {
        System.err.println("リクエストの JSON を読めません: ${requestFile.path}: ${e.message}")
        return 2
    }
    // 入力の誤りは利用者に見せて終える
    val spec = try {
        parseStaminaRequest(root)
    } catch (e: InputException) {
        System.err.println("入力の誤り: ${e.message}")
        return 2
    }
    val threads = spec.measure.threads ?: defaultThreads
    if (spec.measure.estimateOnly) {
        out.println(prettyJson.encodeToString(JsonObject.serializer(), staminaEstimateJson(spec, threads)))
        return 0
    }
    System.err.println("計算を始めます: 状況 ${spec.scenarios.size} つ・レース ${spec.totalRaces} 回・並列 $threads")
    var lastPercent = -1
    val outcome = runBlocking {
        checkStamina(spec, threads) { done, all ->
            val percent = (done * 100L / all.coerceAtLeast(1)).toInt()
            if (percent / 5 != lastPercent / 5) {
                lastPercent = percent
                System.err.println("  進み具合 $percent%（$done / $all）")
            }
        }
    }
    // 結果は入力の隣に <入力>.stamina.json / .stamina.csv / .stamina.html
    val files = writeStamina(outcome, requestFile.path.removeSuffix(".json"))
    System.err.println("終わりました: ${outcome.elapsedMs} ms。書いたファイル: ${files.joinToString { it.path }}")
    // 画面には要点だけを Markdown の表で出す（CI95 などは書いたファイルに入っている）
    outcome.results.forEach { value ->
        // 【派生版で変更】2026-12-19: 比べる組（compare_sets）があれば組の名前も出す
        val setText = if (spec.compareSets.isEmpty()) "" else "【${value.set?.label}】"
        out.println("${setText}スタミナ ${value.stamina}・スタミナデバフ ${value.debuffPercent}%（${spec.count} 回）")
        out.println("| 状況 | 最大スパート率 | 完走率 | 温存率 | 温存の平均m | 平均タイム | 足りた場合 | 遅れ（全部） | 遅れ（最大スパートでない回） | 掛かり秒 | 争い秒 | 重なり秒 | 最大HP | 実効HP（名目） | 実効HP（実際） | 要るHP |")
        out.println("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        value.scenarios.forEach { r ->
            val all = "%.4f".format(r.timeLossAll.mean) + (r.timeLossAll.ci95Half?.let { " ±%.4f".format(it) } ?: "")
            val failed = r.timeLossWithoutMaxSpurt?.let { diff ->
                "%.3f".format(diff.mean) + (diff.ci95Half?.let { " ±%.3f".format(it) } ?: "") + "（${diff.n} 回）"
            } ?: "0 回"
            out.println(
                "| %s | %.2f%% | %.2f%% | %.1f%% | %.1f | %.3f | %.3f | %s | %s | %.2f | %.2f | %.2f | %.0f | %.0f | %.0f | %.0f |".format(
                    r.scenario.label, r.maxSpurt.rate * 100, r.finish.rate * 100, r.staminaKeep.rate * 100, r.staminaKeepDistance,
                    r.meanTime, r.enoughHpMeanTime, all, failed, r.temptationSeconds, r.leadCompetitionSeconds, r.overlapSeconds,
                    // 【派生版で追加】持久力の使い方（2026-12-19）
                    r.hp.maxHp.mean, r.hp.effectiveNominal, r.hp.effectiveRealized.mean, r.hp.required.mean,
                )
            )
        }
        out.println()
    }
    spec.skippedScenarios.takeIf { it.isNotEmpty() }?.let {
        out.println("位置取り争いと同時の状況は出していません（位置取り争いは、作戦が逃げのときだけ起きるため）")
    }
    return 0
}
