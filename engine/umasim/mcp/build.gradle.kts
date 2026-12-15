// Modified by osuyomi-commits on 2026-12-11, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】起動スクリプトつきの配布物（installDist）を作れるようにした。変更の一覧は CHANGES.md
plugins {
    alias(libs.plugins.kotlin.jvm)
    // 【派生版で追加】起動スクリプトつきの配布物（installDist）を作るため
    application
}

group = "io.github.mee1080.umasim"
version = "1.0"

repositories {
    mavenCentral()
}

dependencies {
    implementation(project(":utility"))
    implementation(project(":race"))
    implementation(libs.kotlinx.coroutinesCore)
    implementation(libs.ktor.serverCio)
    implementation(libs.mcp)
    implementation(libs.slf4j.simple)
    testImplementation(kotlin("test"))
}

tasks.test {
    useJUnitPlatform()
}
kotlin {
    jvmToolchain(libs.versions.jvmTarget.get().toInt())
}

// 【派生版で追加】手元のデータで動く起動口（stdio / sse / measure）。
// ./gradlew :mcp:installDist で mcp/build/install/umasim-mcp/bin/umasim-mcp(.bat) ができる
application {
    mainClass.set("io.github.mee1080.umasim.mcp.LocalMainKt")
    applicationName = "umasim-mcp"
    applicationDefaultJvmArgs = listOf(
        "-Xmx1g",
        "-Dfile.encoding=UTF-8",
        "-Dstdout.encoding=UTF-8",
        "-Dstderr.encoding=UTF-8",
    )
}

// 【派生版で追加】スキルの強さをリクエストの JSON から測る。
// ./gradlew :mcp:runSkillStrength -PskillStrengthRequest=<絶対パス> [-PskillStrengthThreads=4]
// 結果は入力の隣に <入力>.result.json / .result.csv
tasks.register<JavaExec>("runSkillStrength") {
    group = "application"
    description = "スキルの強さ（単騎の短縮秒数）をリクエストの JSON から測る"
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("io.github.mee1080.umasim.mcp.LocalMainKt")
    workingDir = rootDir
    maxHeapSize = providers.gradleProperty("skillStrengthHeap").getOrElse("1g")
    val request = providers.gradleProperty("skillStrengthRequest")
    val threads = providers.gradleProperty("skillStrengthThreads")
    doFirst {
        val requestPath = request.orNull ?: throw GradleException("-PskillStrengthRequest=<リクエストの JSON の絶対パス> が必要です")
        args = listOf("measure", requestPath, "--data-dir", File(rootDir, "data").path) +
                (threads.orNull?.let { listOf("--threads", it) } ?: emptyList())
    }
}
