// Modified by osuyomi-commits on 2026-12-11, 2026-12-13 and 2026-12-14, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】派生版で足した道具を登録した。変更の一覧は CHANGES.md
package io.github.mee1080.umasim.mcp

import io.github.mee1080.umasim.mcp.tools.checkStamina
import io.github.mee1080.umasim.mcp.tools.getUmaRaceSkillData
import io.github.mee1080.umasim.mcp.tools.listGreenSpeedSkills
import io.github.mee1080.umasim.mcp.tools.measureSkillStrength
import io.github.mee1080.umasim.mcp.tools.simulateUmaRace
import io.github.mee1080.umasim.mcp.tools.skillActivationPositions
import io.modelcontextprotocol.kotlin.sdk.server.Server
import io.modelcontextprotocol.kotlin.sdk.server.ServerOptions
import io.modelcontextprotocol.kotlin.sdk.types.CallToolResult
import io.modelcontextprotocol.kotlin.sdk.types.Implementation
import io.modelcontextprotocol.kotlin.sdk.types.ServerCapabilities
import io.modelcontextprotocol.kotlin.sdk.types.TextContent

fun createMcpServer(simulationThreadCount: Int): Server {
    val server = Server(
        serverInfo = Implementation(
            name = "umasim",
            version = "1.0.0"
        ),
        options = ServerOptions(
            capabilities = ServerCapabilities(
                tools = ServerCapabilities.Tools(
                    listChanged = true,
                ),
            )
        )
    )

    server.simulateUmaRace(simulationThreadCount)
    server.getUmaRaceSkillData()
    // 【派生版で追加】スキルの強さ（単騎の短縮秒数）の測定
    server.measureSkillStrength(simulationThreadCount)
    // 【派生版で追加】想定ステータスの個体に最初から持たせる緑スキル（スピード）の既定の候補
    server.listGreenSpeedSkills()
    // 【派生版で追加】スキルの発動位置と、位置ごとの強さ
    server.skillActivationPositions(simulationThreadCount)
    // 【派生版で追加】スタミナの計算（掛かりの状況ごとの最大スパート率・完走率・遅れ）
    server.checkStamina(simulationThreadCount)

    return server
}

fun textResult(text: String): CallToolResult {
    return CallToolResult(
        content = listOf(TextContent(text)),
    )
}

fun errorResult(message: String): CallToolResult {
    return CallToolResult(
        content = listOf(TextContent(message)),
        isError = true,
    )
}