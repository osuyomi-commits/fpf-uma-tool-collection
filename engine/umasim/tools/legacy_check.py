# -*- coding: utf-8 -*-
# This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
# Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
# License: GNU Affero General Public License v3 or later (see LICENSE).
"""
【派生版で追加】既定の動き（activationRate=null など、足した設定を使わないとき）が upstream と同じかを確かめる道具。

upstream のコミット（既定 38c8759）の calc2/*.kt と data2/SkillData.kt を
race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/legacy/ へ別パッケージで写し、
グローバルな Random の呼び出しを、種を入れた1本の Random（LegacyRandom.r）へ機械的に置き換える。
同じ種を新しいコードの RaceCalculator(system, Random(seed)) に渡し、全フレームが一致するかをテスト（LegacyCompareTest）で比べる。

例外は2つ: 位置取り争いの長さ（leadCompetitionTime）は、派生版で脚質適性の係数を掛けるように変えた（2026-12-14）。
スタートのスキル（出遅れの倍率・加算を持つもの）は、派生版で発動条件を確かめるように変えた（2026-12-17。triggerStartSkills）。
写しの側の同じ所にも同じ変更を入れてから比べるので、この2点は「元と同じ」の確かめに入らず、ほかの部分が同じことを確かめる。

【派生版で変更】元のコードの取り方（2026-12-17）:
このリポジトリには upstream のコミットが入っていないので、元のコードは使う人の PC に別に取ってくる。
  - --upstream <フォルダ> で、元の umasim（https://github.com/mee1080/umasim）の git のクローンを渡す。
    コミット 38c8759 が無ければ git fetch する。中身は git show で読むので、そのクローンの作業ツリーは書き換えない。
    git でないフォルダ（GitHub の zip を広げたものなど）を渡したときは、それが 38c8759 の中身だとみなして、そのまま読む。
  - --upstream を書かないときは build/legacy-upstream を使う。無ければ、そこへ git clone して git checkout 38c8759 する
    （build/ は .gitignore で外してあるので、配布リポジトリには入らない）。
  - テストが読む data/skill_data.txt が無ければ、元のコードの同じコミットのものを data/ へ写す。

使い方（engine/umasim で）:
  python tools/legacy_check.py                         # 元のコードを取ってきて（無ければ）、写しとテストを作る
  python tools/legacy_check.py --upstream C:/work/umasim   # 手元のクローンを使う
  ./gradlew :race:jvmTest --tests "*LegacyCompareTest*"
  python tools/legacy_check.py --clean                 # 写しとテストを消す（取ってきた元のコードは残す）
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys

COMMIT = "38c8759a5d4a24f9485d6c36d15eb5edbf7b66bc"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "race/src/commonMain/kotlin/io/github/mee1080/umasim/race/"
OUT = os.path.join(ROOT, "race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/legacy")
FILES = ["calc2/RaceCalculator.kt", "calc2/RaceState.kt", "calc2/SkillChecker.kt", "data2/SkillData.kt"]
# 【派生版で追加】元の umasim の取り先と、既定の置き場（build/ は .gitignore で外してある）
UPSTREAM_URL = "https://github.com/mee1080/umasim.git"
DEFAULT_UPSTREAM = os.path.join(ROOT, "build", "legacy-upstream")
# テストが読むスキルのデータ（RaceCalculator の写しと新しいコードの両方で同じものを使う）
SKILL_DATA = os.path.join(ROOT, "data", "skill_data.txt")

# upstream の leadCompetitionTime（位置取り争いの長さ）の式
LEAD_TIME = "(700.0 * modifiedGuts).pow(0.5) * 0.012"
# upstream の triggerStartSkills の、スタートのスキルを選ぶ条件（派生版ではここに skill.check(this) を足した。2026-12-17）
START_SKILL_IF = "if (skill.invoke.isStart && !simulation.coolDownMap.containsKey(skill.invoke.coolDownId)) {"


def git(*args, **kwargs):
    """git を呼ぶ（失敗したら CalledProcessError）"""
    return subprocess.check_output(["git"] + list(args), **kwargs)


def is_git_top(path):
    """[path] が git のクローンのいちばん上か（ほかのリポジトリの中の、git でないフォルダを取り違えないため）"""
    try:
        top = git("-C", path, "rev-parse", "--show-toplevel", stderr=subprocess.DEVNULL).decode("utf-8").strip()
    except (subprocess.CalledProcessError, OSError):
        return False
    return os.path.normcase(os.path.abspath(top)) == os.path.normcase(os.path.abspath(path))


def has_commit(path):
    """クローン [path] に元のコミットがあるか"""
    try:
        git("-C", path, "cat-file", "-e", COMMIT + "^{commit}", stderr=subprocess.DEVNULL)
        return True
    except subprocess.CalledProcessError:
        return False


def prepare_upstream(path):
    """
    【派生版で追加】元のコードの読み方を決めて、リポジトリの中のパス → 中身（文字列）を返す関数を返す。
    無ければ clone して checkout する。git のクローンなら git show で読む（作業ツリーは見ない）
    """
    path = os.path.abspath(path)
    if not os.path.exists(path):
        print("元の umasim を取ってきます:", UPSTREAM_URL, "->", path, flush=True)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        subprocess.check_call(["git", "clone", UPSTREAM_URL, path])
        subprocess.check_call(["git", "-C", path, "checkout", "--detach", COMMIT])
    if is_git_top(path):
        if not has_commit(path):
            print("コミット", COMMIT[:7], "が無いので取ってきます:", path, flush=True)
            subprocess.check_call(["git", "-C", path, "fetch", UPSTREAM_URL, COMMIT])
            if not has_commit(path):
                sys.exit("コミット " + COMMIT + " が " + path + " にありません。元の umasim のクローンを渡してください")
        print("元のコード: " + path + " のコミット " + COMMIT[:7] + "（git show で読む）")
        # 改行は LF にそろえる（置き換えの目印が LF で書いてあるため）
        return lambda rel: git("-C", path, "show", COMMIT + ":" + rel).decode("utf-8").replace("\r\n", "\n")
    # git でないフォルダは、コミット 38c8759 の中身だとみなして読む（確かめられないので知らせる）
    if not os.path.isfile(os.path.join(path, BASE, FILES[0])):
        sys.exit(path + " に元の umasim のコード（" + BASE + FILES[0] + "）がありません")
    print("元のコード: " + path + "（git ではないので、コミット " + COMMIT[:7] + " の中身だとみなして読む）")

    def read(rel):
        # zip や autocrlf で CRLF になっていることがあるので、LF にそろえる
        with io.open(os.path.join(path, rel), encoding="utf-8", newline="") as f:
            return f.read().replace("\r\n", "\n")
    return read


def convert(text, path):
    text = text.replace("package io.github.mee1080.umasim.race.calc2", "package io.github.mee1080.umasim.race.legacy.calc2")
    text = text.replace("package io.github.mee1080.umasim.race.data2", "package io.github.mee1080.umasim.race.legacy.data2")
    text = text.replace("import io.github.mee1080.umasim.race.calc2.", "import io.github.mee1080.umasim.race.legacy.calc2.")
    text = text.replace("import io.github.mee1080.umasim.race.data2.", "import io.github.mee1080.umasim.race.legacy.data2.")
    # グローバルな乱数を、種を入れた1本へ（機械的な置き換えだけ。呼ぶ順番は変えない）
    text = re.sub(r"(?<![\w.])Random\.next", "LegacyRandom.r.next", text)
    text = text.replace(".randomOrNull()", ".randomOrNull(LegacyRandom.r)")
    text = text.replace(".shuffled()", ".shuffled(LegacyRandom.r)")
    if path == "calc2/RaceCalculator.kt":
        # 派生版でわざと変えた所（スタートのスキルも発動条件を確かめる）を、写しにも入れる
        assert text.count(START_SKILL_IF) == 1, "triggerStartSkills の条件が見つかりません"
        text = text.replace(START_SKILL_IF, START_SKILL_IF[:-3] + " && skill.check(this)) {")
    if path == "calc2/RaceState.kt":
        # 新しいコードの Track と型が違うので、既定のコースだけ upstream の Track() に
        text = text.replace("recentEventTrackList.firstOrNull() ?: Track()", "Track()")
        # 派生版でわざと変えた1か所（位置取り争いの長さに脚質適性の係数を掛ける）を、写しにも入れる
        assert text.count(LEAD_TIME) == 1, "leadCompetitionTime の式が見つかりません"
        text = text.replace(LEAD_TIME, LEAD_TIME + " * styleFitCoef[umaStatus.styleFit]!!")
    if path == "data2/SkillData.kt":
        # 読み込みの関数（expect を含む）を、文字列から読む関数に置き換える
        start = text.index("suspend fun loadSkillData()")
        end = text.index("lateinit var skillData2")
        text = text[:start] + "fun legacyLoadSkillData(text: String) {\n    skillData2 = jsonParser.decodeFromString<List<SkillData>>(text)\n}\n\n" + text[end:]
        text = text.replace("import io.github.mee1080.utility.fetchFromUrl\n", "")
    if path.startswith("calc2/"):
        text = text.replace("import kotlin.random.Random\n", "import io.github.mee1080.umasim.race.legacy.LegacyRandom\nimport kotlin.random.Random\n")
    else:
        text = text.replace("import kotlin.random.Random\n", "import io.github.mee1080.umasim.race.legacy.LegacyRandom\nimport kotlin.random.Random\n")
    if "LegacyRandom" in text and "import io.github.mee1080.umasim.race.legacy.LegacyRandom" not in text:
        text = text.replace("\nimport ", "\nimport io.github.mee1080.umasim.race.legacy.LegacyRandom\nimport ", 1)
    return "// 自動生成（tools/legacy_check.py）。upstream " + COMMIT[:7] + " の " + path + " の写し\n" + text


TEST = r'''// 自動生成（tools/legacy_check.py）。upstream と新しいコードの既定の動きを、同じ種で全フレーム比べる
package io.github.mee1080.umasim.race.legacy

import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.SystemSetting
import io.github.mee1080.umasim.race.calc2.Track
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.data.CourseCondition
import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.data.FitRank
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.RandomPosition
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import io.github.mee1080.umasim.race.data2.skillData2
import io.github.mee1080.umasim.race.legacy.data2.legacyLoadSkillData
import java.io.File
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import io.github.mee1080.umasim.race.legacy.calc2.RaceCalculator as LRaceCalculator
import io.github.mee1080.umasim.race.legacy.calc2.RaceSetting as LRaceSetting
import io.github.mee1080.umasim.race.legacy.calc2.SystemSetting as LSystemSetting
import io.github.mee1080.umasim.race.legacy.calc2.Track as LTrack
import io.github.mee1080.umasim.race.legacy.calc2.UmaStatus as LUmaStatus
import io.github.mee1080.umasim.race.legacy.calc2.DebuffType as LDebuffType
import io.github.mee1080.umasim.race.legacy.data2.skillData2 as lSkillData2

class LegacyCompareTest {
    companion object {
        private val loaded by lazy {
            loadLocalSkillData()
            legacyLoadSkillData(File("../data/skill_data.txt").readText())
        }
    }

    private class Case(
        val name: String,
        val location: Int, val course: Int, val style: Style,
        val adjustment: SkillActivateAdjustment, val keep: PositionKeepMode,
        val randomPosition: RandomPosition, val skillPick: (Int) -> Boolean,
        val debuff: Boolean = false,
        val styleFit: FitRank = FitRank.A,
    )

    private fun cases(): List<Case> = listOf(
        Case("中山2500差し 全スキルの一部 NONE APPROX", 10005, 10506, Style.SASI, SkillActivateAdjustment.NONE, PositionKeepMode.APPROXIMATE, RandomPosition.RANDOM, { it % 7 == 0 }),
        Case("東京2400逃げ VIRTUAL", 10006, 10606, Style.NIGE, SkillActivateAdjustment.NONE, PositionKeepMode.VIRTUAL, RandomPosition.RANDOM, { it % 11 == 3 }),
        Case("中山1200先行 SPEED_UP YES", 10005, 10501, Style.SEN, SkillActivateAdjustment.YES, PositionKeepMode.SPEED_UP, RandomPosition.RANDOM, { it % 13 == 5 }, debuff = true),
        Case("東京2400追込 ALL", 10006, 10606, Style.OI, SkillActivateAdjustment.ALL, PositionKeepMode.APPROXIMATE, RandomPosition.MIDDLE, { it % 9 == 1 }),
        Case("中山3600追込 NONE VIRTUAL", 10005, 10507, Style.OI, SkillActivateAdjustment.NONE, PositionKeepMode.VIRTUAL, RandomPosition.RANDOM, { it % 5 == 2 }),
        // 位置取り争いの長さが変わる条件（脚質適性 A 以外の逃げ）。写しにも同じ係数を掛けてあるので一致する
        Case("中山2500逃げ 脚質S APPROX", 10005, 10506, Style.NIGE, SkillActivateAdjustment.NONE, PositionKeepMode.APPROXIMATE, RandomPosition.RANDOM, { it % 12 == 4 }, debuff = true, styleFit = FitRank.S),
        Case("東京2400逃げ 脚質C スキルなし", 10006, 10606, Style.NIGE, SkillActivateAdjustment.NONE, PositionKeepMode.APPROXIMATE, RandomPosition.RANDOM, { false }, styleFit = FitRank.C),
    )

    @Test
    fun testSameAsUpstream() {
        loaded
        var compared = 0
        for (case in cases()) {
            val picked = skillData2.indices.filter(case.skillPick)
            val newSkills = picked.map { skillData2[it] }
            val oldSkills = picked.map { lSkillData2[it] }
            val leaderNew = UmaStatus(style = Style.NIGE, hasSkills = newSkills.take(5))
            val leaderOld = LUmaStatus(style = Style.NIGE, hasSkills = oldSkills.take(5))
            for (seed in 1L..20L) {
                val debuffNew = if (case.debuff) DebuffType.entries.associateWith { 1 } else DebuffType.entries.associateWith { 0 }
                val debuffOld = if (case.debuff) LDebuffType.entries.associateWith { 1 } else LDebuffType.entries.associateWith { 0 }
                val newSetting = RaceSetting(
                    umaStatus = UmaStatus(speed = 1500, stamina = 900, power = 1000, guts = 700, wisdom = 1000, style = case.style,
                        distanceFit = FitRank.A, surfaceFit = FitRank.A, styleFit = case.styleFit, hasSkills = newSkills),
                    track = Track(case.location, case.course, CourseCondition.GOOD, 9),
                    skillActivateAdjustment = case.adjustment, randomPosition = case.randomPosition,
                    debuffCounts = debuffNew,
                    positionKeepMode = case.keep, positionKeepRate = 60, virtualLeader = leaderNew,
                )
                val oldSetting = LRaceSetting(
                    umaStatus = LUmaStatus(speed = 1500, stamina = 900, power = 1000, guts = 700, wisdom = 1000, style = case.style,
                        distanceFit = FitRank.A, surfaceFit = FitRank.A, styleFit = case.styleFit, hasSkills = oldSkills),
                    track = LTrack(case.location, case.course, CourseCondition.GOOD, 9),
                    skillActivateAdjustment = case.adjustment, randomPosition = case.randomPosition,
                    debuffCounts = debuffOld,
                    positionKeepMode = case.keep, positionKeepRate = 60, virtualLeader = leaderOld,
                )
                val (newResult, newState) = RaceCalculator(SystemSetting(), Random(seed)).simulate(newSetting)
                LegacyRandom.r = Random(seed)
                val (oldResult, oldState) = LRaceCalculator(LSystemSetting()).simulate(oldSetting)
                val newFrames = newState.simulation.frames.map { listOf(it.speed, it.sp, it.startPosition, it.currentLane, it.triggeredSkills.map { s -> s.invoke.skill.id }) }
                val oldFrames = oldState.simulation.frames.map { listOf(it.speed, it.sp, it.startPosition, it.currentLane, it.triggeredSkills.map { s -> s.invoke.skill.id }) }
                assertEquals(oldFrames.size, newFrames.size, "${case.name} seed=$seed フレーム数")
                assertEquals(oldFrames, newFrames, "${case.name} seed=$seed フレーム")
                assertEquals(oldResult.raceTime, newResult.raceTime, "${case.name} seed=$seed タイム")
                assertEquals(oldResult.goalSp, newResult.goalSp, "${case.name} seed=$seed 残り持久力")
                compared++
            }
        }
        println("LegacyCompareTest: $compared レースが全フレーム一致")
    }
}
'''

HOLDER = '''// 自動生成（tools/legacy_check.py）
package io.github.mee1080.umasim.race.legacy

import kotlin.random.Random

/** 旧コードの写しが使う、種を入れた1本の乱数 */
object LegacyRandom {
    var r: Random = Random(0)
}
'''


def main():
    # 【派生版で変更】引数を argparse で読み、元のコードのフォルダ（--upstream）を受け取れるようにした
    parser = argparse.ArgumentParser(description="既定の動きが元の umasim（" + COMMIT[:7] + "）と同じかを確かめる写しとテストを作る")
    parser.add_argument("--clean", action="store_true", help="写しとテストを消す（取ってきた元のコードは残す）")
    parser.add_argument("--upstream", default=DEFAULT_UPSTREAM,
                        help="元の umasim のクローン（無ければそこへ clone する）。省略時は " + DEFAULT_UPSTREAM)
    args = parser.parse_args()
    if args.clean:
        shutil.rmtree(OUT, ignore_errors=True)
        print("消しました:", OUT)
        return
    show = prepare_upstream(args.upstream)
    if not os.path.isfile(SKILL_DATA):
        # テストは data/skill_data.txt を読む。無ければ元のコードの同じコミットのものを写す
        os.makedirs(os.path.dirname(SKILL_DATA), exist_ok=True)
        with io.open(SKILL_DATA, "w", encoding="utf-8", newline="") as f:
            f.write(show("data/skill_data.txt"))
        print("スキルのデータが無かったので、元のコード " + COMMIT[:7] + " のものを写しました:", SKILL_DATA)
    os.makedirs(os.path.join(OUT, "calc2"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "data2"), exist_ok=True)
    for path in FILES:
        with io.open(os.path.join(OUT, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(convert(show(BASE + path), path))
    with io.open(os.path.join(OUT, "LegacyRandom.kt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(HOLDER)
    with io.open(os.path.join(OUT, "LegacyCompareTest.kt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(TEST)
    print("作りました:", OUT)
    print('次に: ./gradlew :race:jvmTest --tests "*LegacyCompareTest*"　終わったら: python tools/legacy_check.py --clean')


if __name__ == "__main__":
    main()
