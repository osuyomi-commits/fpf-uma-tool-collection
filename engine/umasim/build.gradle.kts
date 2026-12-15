// Modified by osuyomi-commits on 2026-12-11, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】実行・テストの JVM のメモリの上限（1g）を足した。変更の一覧は CHANGES.md
plugins {
    alias(libs.plugins.buildkonfig) apply false
    alias(libs.plugins.compose) apply false
    alias(libs.plugins.kotlin.js) apply false
    alias(libs.plugins.kotlin.jvm) apply false
    alias(libs.plugins.kotlin.kapt) apply false
    alias(libs.plugins.kotlin.multiplatform) apply false
    alias(libs.plugins.kotlin.serialization) apply false
    alias(libs.plugins.compose.compiler) apply false
}

buildscript {
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

allprojects {
    repositories {
        mavenCentral()
        google()
        maven("https://maven.pkg.jetbrains.space/public/p/compose/dev")
        maven("https://maven.pkg.jetbrains.space/kotlin/p/kotlin/kotlin-js-wrappers/")
        maven("https://maven.pkg.jetbrains.space/kotlin/p/wasm/experimental")
    }
}

// JDK 19以降、パイプ出力時の System.out は stdout.encoding（Windowsでは MS932）になり、
// UTF-8 で読む Gradle / IntelliJ の実行ペインで文字化けするため UTF-8 に固定する
subprojects {
    tasks.withType<JavaExec>().configureEach {
        jvmArgs("-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8")
        // 【派生版で追加】実行 JVM のヒープの既定を 1g にする（指定しないと物理メモリの 1/4 を取る）
        if (maxHeapSize == null) maxHeapSize = "1g"
    }
    // 【派生版で追加】テスト JVM も 1g・1本ずつ
    tasks.withType<Test>().configureEach {
        maxHeapSize = "1g"
        maxParallelForks = 1
    }
}