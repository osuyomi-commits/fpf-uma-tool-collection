// Modified by osuyomi-commits on 2026-12-11, based on umasim 38c8759 (https://github.com/mee1080/umasim). License: AGPL v3 (see LICENSE).
// 【派生版で変更】既定でビルドするモジュールを utility・race・mcp に絞った。変更の一覧は CHANGES.md
pluginManagement {
    repositories {
        google()
        gradlePluginPortal()
        maven { url = uri("https://maven.pkg.jetbrains.space/public/p/compose/dev") }
        mavenCentral()
    }

}
plugins {
    id("org.gradle.toolchains.foojay-resolver-convention") version "1.0.0"
}
rootProject.name = "umasim"

// 【派生版で変更】既定ではスキルの強さの計算に要るモジュール（utility・race・mcp）だけをビルドする。
// upstream と同じく全モジュールを読み込むときは -Pfpf.allModules=true を付ける
// （compose・web などは JDK 25 や JS/Wasm のツールを要するので、派生版では確かめていない）
val allModules = providers.gradleProperty("fpf.allModules").orNull == "true"
include("utility")
include("race")
include("mcp")
if (allModules) {
    include("jvm")
    include("core")
    include("web")
    include("desktop")
    include("cli")
    include("compose")
    include("chat")
}