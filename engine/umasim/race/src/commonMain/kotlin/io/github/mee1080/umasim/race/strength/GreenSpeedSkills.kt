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
// 【派生版で追加】想定ステータスの個体に「最初から持たせる緑スキル（スピード）」の既定の候補を出す。
// 決まり（利用者の決定、2026-12-11）:
//   - 基本の形は「右回り・左回りのどちらか（コースで決まる）」と「季節1つ」。その上で、条件の合う白の緑スキルがあるかを見る。
//   - 既定に入れるのは、その条件で発動しうる、スピードを 40 以上上げる常時（パッシブ）の白の緑スキル。
//   - 金の緑スキルは、デッキ（サポカ・キャラ・シナリオ）で取れるときだけ入れる（既定に入れず、利用者に聞く区分 deck_only）。
//   - 名前で決まるもの（おひとり様・勝負師・ラッキーセブン・やまっけは使わない、外枠得意は聞く、シンパシー・コネクトは中距離のときだけ）は
//     GREEN_NAME_RULES に1か所でまとめる。
//   - スピードが 40 未満（+20 など）のものは、入れるかを利用者に聞く。
// 発動しうるかとスピードの量は、新しい判定を作らず、upstream のレースの初期化（パッシブの判定 applyPassive）に任せる。
// 季節は upstream が判定しない（満たす扱い）ので、データの条件の説明（info の「」の語）と季節の条件の数を照らして読むだけにする。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.RaceCalculator
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.SystemSetting
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data2.SkillData
import io.github.mee1080.umasim.race.data2.ignoreConditions
import io.github.mee1080.umasim.race.data2.skillData2
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import kotlin.random.Random

/** 既定に入れるスピードの下限（利用者の決定「スピードが 40 以上上がる緑スキル」） */
const val GREEN_DEFAULT_MIN_SPEED = 40

/** 既定に入れるレアリティ（白だけ。利用者の決定「サポカやキャラ、シナリオから取れない限り緑にレアスキルは入れない」） */
val GREEN_DEFAULT_RARITIES = setOf("normal")

/** デッキで取れるときだけ入れるレアリティ（金） */
val GREEN_DECK_ONLY_RARITIES = setOf("rare")

/** 名前で決まる決まりの扱い */
enum class GreenNameAction {
    // 使わない（除く側）
    EXCLUDE,

    // 入れるかを利用者に聞く
    ASK,

    // コースの距離区分が中距離のときだけ対象（白は聞く、金はデッキで取れるときだけ）。ほかの距離では使わない
    ASK_IF_MIDDLE_DISTANCE,
}

/** 名前で決まる決まり1つ（[names] は名前そのもの、[prefixes] は名前の頭で当てる） */
data class GreenNameRule(
    val names: Set<String> = emptySet(),
    val prefixes: Set<String> = emptySet(),
    val action: GreenNameAction,
    // 利用者に見せるわけ
    val reason: String,
) {
    /** このスキル名に当たるか */
    fun matches(name: String): Boolean = name in names || prefixes.any { name.startsWith(it) }
}

/** 中距離の距離区分の名前（データの条件の説明にある書き方） */
const val MIDDLE_DISTANCE_LABEL = "中距離"

/**
 * シンパシー・コネクトを中距離のときだけ対象にするわけ（ユーザーの言葉どおり）。
 * 「中距離」はこのわけから来ているので、コネクトを使う場面が変われば見直す。
 */
const val SYMPATHY_DISTANCE_WHY = "シンパシーはコネクトが使われる距離で聞く。コネクトを使うのは中距離のネオユニヴァースなので、今は中距離"

/**
 * 名前で決まる決まりの一覧（ユーザーの決定、2026-12-11）。名前で決める決まりはここにだけ書く。上から順に当てる。
 */
val GREEN_NAME_RULES = listOf(
    // 「おひとり様は除く」
    GreenNameRule(prefixes = setOf("おひとり様"), action = GreenNameAction.EXCLUDE, reason = "決まりで除く（おひとり様は使わない）"),
    // 「勝負師は使わない」
    GreenNameRule(names = setOf("勝負師"), action = GreenNameAction.EXCLUDE, reason = "決まりで除く（勝負師は使わない）"),
    // 「ラッキーセブン、やまっけも外す」
    GreenNameRule(names = setOf("ラッキーセブン", "やまっけ"), action = GreenNameAction.EXCLUDE, reason = "決まりで除く（ラッキーセブン・やまっけは使わない）"),
    // ラッキーセブンの金（データで同じ系統）なので、ラッキーセブンと同じく外す
    GreenNameRule(names = setOf("スーパーラッキーセブン"), action = GreenNameAction.EXCLUDE, reason = "決まりで除く（ラッキーセブンの金で同じ系統なので使わない）"),
    // 「外枠得意を入れるかは利用者に聞く」
    GreenNameRule(prefixes = setOf("外枠得意"), action = GreenNameAction.ASK, reason = "決まりで聞く（外枠得意）"),
    // 「シンパシーは中距離なら入れるか聞く」（わけは SYMPATHY_DISTANCE_WHY。コネクトを使う場面が変われば見直す）
    GreenNameRule(names = setOf("シンパシー"), action = GreenNameAction.ASK_IF_MIDDLE_DISTANCE, reason = "決まりで聞く（中距離なら入れるか聞く。$SYMPATHY_DISTANCE_WHY）"),
    // コネクト（シンパシーの金で、データで同じ系統）もシンパシーと同じく中距離のときだけ対象。金なのでデッキで取れるときだけ入れる
    GreenNameRule(names = setOf("コネクト"), action = GreenNameAction.ASK_IF_MIDDLE_DISTANCE, reason = "決まり: 中距離のときだけ対象（$SYMPATHY_DISTANCE_WHY）"),
)

/** スキル名に当たる名前の決まり（無ければ null） */
fun greenNameRule(name: String): GreenNameRule? = GREEN_NAME_RULES.firstOrNull { it.matches(name) }

/**
 * 距離区分の値（upstream の distance_type）の名前を、データの条件の説明から読む。
 * 発動条件が1組だけで、その最初の条件が distance_type==[value] のスキルの説明（「」の中の最初の「、」より前）を集め、
 * すべて同じ名前のときだけ返す（例 「中距離、直線ランダム==1」 → 中距離）。読めなければ null。
 */
fun distanceTypeLabel(value: Int): String? {
    val labels = skillData2.mapNotNull { skill ->
        // 発動が1つで、前提条件が無く、条件の組が1つのものだけ見る
        val invoke = skill.invokes.singleOrNull() ?: return@mapNotNull null
        if (invoke.preConditions.isNotEmpty()) return@mapNotNull null
        val first = invoke.conditions.singleOrNull()?.firstOrNull() ?: return@mapNotNull null
        // 最初の条件が、その値の距離区分か
        if (first.type != "distance_type" || first.operator != "==" || first.value != value) return@mapNotNull null
        // 説明の「」の中の、最初の「、」より前
        val line = skill.info.firstOrNull { it.contains("「") } ?: return@mapNotNull null
        Regex("「([^、」]+)").find(line)?.groupValues?.get(1)
    }.distinct()
    // 1つの名前にそろったときだけ読めたとする
    return labels.singleOrNull()
}

/** 季節の条件の種類（upstream のデータの条件 type） */
private const val SEASON_TYPE = "season"

/** 調べた緑スキル1つ分の結果 */
data class GreenSkillEntry(
    val skill: SkillData,
    // 発動した枠のうち、最も多く上がったスピード（upstream の PassiveBonus.speed。発動しなければ 0）
    val speed: Int,
    // 発動した枠の数
    val activatedGates: Int,
    // 調べた枠の数（1〜頭数）
    val totalGates: Int,
    // スキルの条件のうち、upstream が判定せず満たす扱いにするもの（季節・天候など）の説明
    val ignoredNotes: List<String>,
    // 既定に入れない・聞く・除くわけ（既定に入るものは空）
    val reasons: List<String>,
)

/** 緑スキル（スピード）の候補の一式 */
data class GreenSpeedSkillList(
    val course: CourseChoice,
    val uma: UmaStatus,
    // レギュレーションの季節（データの書き方。無ければ null）
    val season: String?,
    // 既定（Claude が利用者に提案する、最初から持たせる緑スキル）
    val defaults: List<GreenSkillEntry>,
    // 入れるかを利用者に聞くもの
    val askUser: List<GreenSkillEntry>,
    // 金の緑スキル。デッキ（サポカ・キャラ・シナリオ）で取れるときだけ入れる
    val deckOnly: List<GreenSkillEntry>,
    // 既定に入れないもの（わけつき）
    val excluded: List<GreenSkillEntry>,
)

/** 緑スキルの候補を出す入力 */
data class GreenSpeedSpec(
    val course: CourseChoice,
    val uma: UmaStatus,
    // レギュレーションの季節（データの条件の説明にある書き方。例 "冬"）。無ければ季節のスキルは聞く側
    val season: String? = null,
)

/**
 * 季節の条件を持つスキルの、データの条件の説明にある季節の語（例 「春」または「桜」 → [春, 桜]）。
 * 読むのはデータだけ: 発動条件の種類が季節だけで、info の最初の「、」より前の「」の語の数が季節の条件の値の数と同じときだけ返す。
 * 季節の条件が無いスキルは空、読めなければ null。
 */
fun SkillData.seasonWords(): List<String>? {
    // 発動条件・前提条件をすべて並べる
    val conditions = invokes.flatMap { (it.preConditions + it.conditions).flatten() }
    // 季節の条件の値（同じ値は1つに数える）
    val seasonValues = conditions.filter { it.type == SEASON_TYPE }.map { it.value }.distinct()
    // 季節の条件が無い
    if (seasonValues.isEmpty()) return emptyList()
    // 季節のほかにも条件があると、「」の語が季節のものか分からないので読まない
    if (conditions.any { it.type != SEASON_TYPE }) return null
    // 値はすべて「==」で比べるものに限る（それ以外は語と値を対応づけられない）
    if (conditions.any { it.operator != "==" }) return null
    // info のうち「」を含む最初の行（データの条件の説明）
    val line = info.firstOrNull { it.contains("「") } ?: return null
    // 最初の「、」より前（条件の部分）の「」の中の語
    val words = Regex("「([^」]+)」").findAll(line.substringBefore("、")).map { it.groupValues[1] }.toList()
    // 語の数が季節の条件の値の数と合うときだけ読めたとする
    return if (words.isNotEmpty() && words.size == seasonValues.size) words else null
}

/** データにある季節の書き方（季節のスキルの条件の説明から集める） */
fun knownSeasonWords(): List<String> {
    return skillData2.mapNotNull { it.seasonWords() }.flatten().distinct()
}

/**
 * 入力を読む。形は measure_skill_strength の course と uma と同じに、season（任意）を足したもの。
 * {"course": {...}, "uma": {...}, "season": "冬"}
 */
fun parseGreenSpeedRequest(root: JsonObject): GreenSpeedSpec {
    // コースは measure_skill_strength と同じ読み取り
    val courseObj = root["course"] as? JsonObject ?: throw InputException("コース（course）が必要です")
    val course = parseCourse(courseObj)
    // ウマ娘も measure_skill_strength と同じ読み取り（5つのステータス・作戦・3つの適性は必須）
    val umaObj = root["uma"] as? JsonObject ?: throw InputException("ウマ娘の能力（uma）が必要です")
    val uma = parseUmaStatus(umaObj, "ウマ娘", requireAll = false, skills = emptyList())
    // 季節（任意）。データの条件の説明にある書き方だけを受ける
    val season = (root["season"] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
    if (season != null) {
        val known = knownSeasonWords()
        if (season !in known) {
            throw InputException("季節「$season」はデータの条件の説明に出てきません（データにある書き方: ${known.joinToString("/")}）")
        }
    }
    return GreenSpeedSpec(course, uma, season)
}

/** スピードを上げうる常時（パッシブ）のスキルか（効果の種類だけを見る。量と発動は走らせて確かめる） */
private fun SkillData.hasPassiveSpeedEffect(): Boolean {
    return invokes.any { invoke ->
        // 常時のスキルで、効果にスピード（または全ステータス）の加算があるもの
        invoke.isPassive && invoke.effects.any { it.type == "passiveSpeed" || it.type == "passiveAll" }
    }
}

/** スキルの条件のうち、upstream が判定しない（満たす扱いの）ものの説明（upstream の ignoreConditions の文言）。[skipTypes] の種類は除く */
private fun SkillData.ignoredConditionNotes(skipTypes: Set<String> = emptySet()): List<String> {
    return invokes.flatMap { invoke ->
        // 前提条件と発動条件の両方を見る
        (invoke.preConditions + invoke.conditions).flatten()
            .filter { it.type !in skipTypes }
            .mapNotNull { ignoreConditions[it.type] }
    }.distinct()
}

/** 発動の条件にある抽選（upstream の random_lot / random_lot_shared。値 N は N% で当たる）の値。全乱数固定では必ず当たる扱いになる */
private fun SkillData.lotPercents(): List<Int> {
    return invokes.flatMap { invoke ->
        // 前提条件と発動条件の両方を見る
        (invoke.preConditions + invoke.conditions).flatten()
            .filter { it.type == "random_lot" || it.type == "random_lot_shared" }
            .map { it.value }
    }.distinct()
}

/**
 * スキル1つだけを持たせて枠 [gate] で走らせ、スタート時に足されたスピードを読む。
 * 判定は upstream のレースの初期化（applyPassive）そのもの。乱数は全部止める（ALL）。発動しなければ null。
 */
private fun passiveSpeedAt(spec: GreenSpeedSpec, skill: SkillData, gate: Int): Int? {
    val setting = RaceSetting(
        // そのスキルだけを持たせ、枠を固定する
        umaStatus = spec.uma.copy(hasSkills = listOf(skill), gateNumber = gate),
        track = spec.course.track,
        // 賢さの発動抽選や random_lot などの乱数を止める（upstream の「全乱数固定」）
        skillActivateAdjustment = SkillActivateAdjustment.ALL,
        // パッシブの判定には関係しないので、ポジションキープは使わない
        positionKeepMode = PositionKeepMode.NONE,
        // 乱数の出どころを用途ごとに分ける（同じ入力なら同じ結果）
        activationRate = 0.5,
    )
    // 1レース走らせる（パッシブはレースの初期化で判定される）
    val (_, state) = RaceCalculator(SystemSetting(), Random(DEFAULT_BASE_SEED)).simulate(setting)
    val bonus = state.setting.passiveBonus
    // そのスキルが常時の効果として発動したか
    if (bonus.skills.none { it.skill.id == skill.id }) return null
    // 持たせたのはこのスキルだけなので、足されたスピードがそのままこのスキルの分
    return bonus.speed
}

/** 1つのスキルを全部の枠で調べる */
private fun inspect(spec: GreenSpeedSpec, skill: SkillData): GreenSkillEntry {
    // 枠は 1〜頭数を全部調べる（外枠得意など枠で決まる条件があるため。uma.gate_number は使わない）
    val gates = 1..spec.course.track.gateCount
    val speeds = gates.mapNotNull { passiveSpeedAt(spec, skill, it) }
    return GreenSkillEntry(
        skill = skill,
        speed = speeds.maxOrNull() ?: 0,
        activatedGates = speeds.size,
        totalGates = gates.count(),
        ignoredNotes = skill.ignoredConditionNotes(),
        reasons = emptyList(),
    )
}

/** 季節の照らし合わせの結果 */
private sealed interface SeasonCheck {
    // 季節の条件が無い、または季節が合う
    data object Ok : SeasonCheck

    // 季節が合わない（データの語）
    data class Mismatch(val words: List<String>) : SeasonCheck

    // 決められない（入力に季節が無い、または条件を読めない）。わけの文
    data class Ask(val reason: String) : SeasonCheck
}

/** スキルの季節の条件を、入力の季節と照らす（データの条件の説明を読むだけ） */
private fun SkillData.checkSeason(season: String?): SeasonCheck {
    // 季節の条件が無ければ関係ない
    if (invokes.none { inv -> (inv.preConditions + inv.conditions).flatten().any { it.type == SEASON_TYPE } }) return SeasonCheck.Ok
    // データの条件の説明から季節の語を読む
    val words = seasonWords()
        ?: return SeasonCheck.Ask("季節の条件をデータから読めなかった（${info.joinToString(" / ")}）。利用者に聞く")
    // 入力に季節が無ければ聞く
    if (season == null) {
        return SeasonCheck.Ask("季節の条件がある（データ: ${words.joinToString("または") { "「$it」" }}）。レギュレーションの季節を利用者に聞く（season を入れると判定する）")
    }
    // 語のどれかが入力の季節と同じなら合う
    return if (season in words) SeasonCheck.Ok else SeasonCheck.Mismatch(words)
}

/**
 * 想定ステータスの個体に最初から持たせる緑スキル（スピード）の候補を出す。
 * 1. その脚質・コースで発動しうるスキル（measure_skill_strength と同じ candidateSkills の絞り込み）のうち、
 *    スピードを上げうる常時のスキル（マイナスのスキルは除く）を選ぶ。
 * 2. 1つずつ全部の枠で走らせて、発動とスピードの量を upstream の判定で読む。季節はデータの条件の説明と照らす。
 * 3. 決まりに従って、既定・利用者に聞く・デッキで取れるときだけ（金）・除く、に分ける。同じ系統（upstream の group）は強いもの1つを残す。
 */
fun listGreenSpeedSkills(spec: GreenSpeedSpec): GreenSpeedSkillList {
    // 1. 候補（マイナスのスキルは緑スキルとして持たせないので最初から外す）
    val inspected = candidateSkills(spec.uma.style, spec.course.detail)
        .filter { it.rarity != "minus" && it.hasPassiveSpeedEffect() }
        .distinctBy { it.id }
        // 2. 1つずつ走らせて調べる
        .map { inspect(spec, it) }
        // 発動してもスピードが上がらない（下がる）ものは緑スキル（スピード）ではないので落とす
        .filter { it.activatedGates == 0 || it.speed > 0 }

    val defaults = mutableListOf<GreenSkillEntry>()
    val askUser = mutableListOf<GreenSkillEntry>()
    val deckOnly = mutableListOf<GreenSkillEntry>()
    val excluded = mutableListOf<GreenSkillEntry>()
    // 3. 決まりで分ける
    inspected.forEach { entry ->
        val skill = entry.skill
        // 季節を照らす（季節が決まったら、季節の「判定しない条件」の注意は外す）
        val season = skill.checkSeason(spec.season)
        val notes = if (season == SeasonCheck.Ok) skill.ignoredConditionNotes(setOf(SEASON_TYPE)) else entry.ignoredNotes.filter { it != ignoreConditions[SEASON_TYPE] }
        // 名前で決まる決まり
        val rule = greenNameRule(skill.name)
        // 中距離のときだけ対象にする決まり（シンパシー・コネクト）のための、コースの距離区分の名前（データから読む）
        val distanceLabel = if (rule?.action == GreenNameAction.ASK_IF_MIDDLE_DISTANCE) distanceTypeLabel(spec.course.detail.distanceType) else null
        when {
            // 決まり: 使わない（おひとり様・勝負師・ラッキーセブン・やまっけなど）
            rule?.action == GreenNameAction.EXCLUDE ->
                excluded += entry.copy(reasons = listOf(rule.reason))

            // 決まり: 中距離のときだけ対象（シンパシー・コネクト）。中距離でないと読めたら使わない
            rule?.action == GreenNameAction.ASK_IF_MIDDLE_DISTANCE && distanceLabel != null && distanceLabel != MIDDLE_DISTANCE_LABEL ->
                excluded += entry.copy(reasons = listOf("決まりで除く（${skill.name}は中距離のときだけ対象。このコースの距離区分は $distanceLabel。$SYMPATHY_DISTANCE_WHY）"))

            // その条件（コース・脚質・ステータス・全部の枠）では一度も発動しない
            entry.activatedGates == 0 ->
                excluded += entry.copy(reasons = listOf("この条件では発動しない（upstream の判定。全部の枠で調べた）"))

            // 白・金のどちらでもない（進化スキル・固有・シナリオなど、キャラや育成に限られる）
            skill.rarity !in GREEN_DEFAULT_RARITIES && skill.rarity !in GREEN_DECK_ONLY_RARITIES ->
                excluded += entry.copy(reasons = listOf("キャラや育成に限られるスキル（rarity=${skill.rarity}）なので既定に入れない"))

            // 季節が合わない
            season is SeasonCheck.Mismatch ->
                excluded += entry.copy(reasons = listOf("季節が合わない（レギュレーション: ${spec.season}、データの条件: ${season.words.joinToString("または") { "「$it」" }}）"))

            else -> {
                // 聞くわけを集める（1つでもあれば利用者に聞く側）
                val ask = buildList {
                    // 決まり: 名前で聞くもの（外枠得意、中距離のときのシンパシー）
                    if (rule != null && rule.action != GreenNameAction.EXCLUDE) add(rule.reason)
                    // 中距離のときだけ聞く決まりで、距離区分の名前を読めなかった
                    if (rule?.action == GreenNameAction.ASK_IF_MIDDLE_DISTANCE && distanceLabel == null) add("コースの距離区分の名前をデータから読めなかった（中距離かを利用者に確かめる）")
                    // 決まり: スピードが 40 未満（+20 など）のものは聞く
                    if (entry.speed < GREEN_DEFAULT_MIN_SPEED) add("スピード +${entry.speed}（${GREEN_DEFAULT_MIN_SPEED} 未満）")
                    // 枠で発動が変わる
                    if (entry.activatedGates < entry.totalGates) add("枠で変わる（${entry.activatedGates}/${entry.totalGates} 枠で発動）")
                    // 発動に抽選がある（全乱数固定で調べたので、ここでは必ず当たった扱いになっている）
                    skill.lotPercents().forEach { add("発動に抽選がある（upstream の判定では $it% で当たる。ここでは当たった扱い）") }
                    // 季節が決められない
                    if (season is SeasonCheck.Ask) add(season.reason)
                    // upstream が判定しない条件（天候・他のウマ娘のスキルなど）がある＝レギュレーションに合うか分からない
                    notes.forEach { add("umasim では判定しない条件がある: $it（レギュレーションに合うか確かめる）") }
                }
                when {
                    // 金はデッキで取れるときだけ（ほかに聞くわけがあれば並べて添える）
                    skill.rarity in GREEN_DECK_ONLY_RARITIES ->
                        deckOnly += entry.copy(reasons = listOf("金スキル: デッキ（サポカ・キャラ・シナリオ）で取れるときだけ入れる") + ask)

                    ask.isEmpty() -> defaults += entry
                    else -> askUser += entry.copy(reasons = ask)
                }
            }
        }
    }

    // 同じ系統（group）は強いもの1つを残す。
    // 既定のものは既定の中だけで比べる（聞く側・金のもっと強いものが選ばれないこともあるため、既定からは落とさない）
    val bestInDefaults = defaults.groupBy { it.skill.group }.mapValues { (_, list) -> list.maxOf { it.speed } }
    // 聞く側のものは既定と聞く側をまとめて比べる
    val bestOverall = (defaults + askUser).groupBy { it.skill.group }.mapValues { (_, list) -> list.maxOf { it.speed } }
    // 金どうしは金の中で比べる
    val bestInDeckOnly = deckOnly.groupBy { it.skill.group }.mapValues { (_, list) -> list.maxOf { it.speed } }
    // 系統で一番強いものの名前（わけの文に使う）
    fun strongestName(group: Int, speed: Int, pool: List<GreenSkillEntry>) =
        pool.filter { it.skill.group == group && it.speed == speed }.joinToString("・") { it.skill.name }
    val weakerDefaults = defaults.filter { it.speed < bestInDefaults.getValue(it.skill.group) }
    val weakerAsks = askUser.filter { it.speed < bestOverall.getValue(it.skill.group) }
    val weakerDeckOnly = deckOnly.filter { it.speed < bestInDeckOnly.getValue(it.skill.group) }
    weakerDefaults.forEach { entry ->
        val best = bestInDefaults.getValue(entry.skill.group)
        excluded += entry.copy(reasons = listOf("同じ系統（group ${entry.skill.group}）の既定に強いもの（${strongestName(entry.skill.group, best, defaults)}）がある"))
    }
    weakerAsks.forEach { entry ->
        val best = bestOverall.getValue(entry.skill.group)
        excluded += entry.copy(reasons = listOf("同じ系統（group ${entry.skill.group}）に強いもの（${strongestName(entry.skill.group, best, defaults + askUser)}）がある"))
    }
    weakerDeckOnly.forEach { entry ->
        val best = bestInDeckOnly.getValue(entry.skill.group)
        excluded += entry.copy(reasons = listOf("同じ系統（group ${entry.skill.group}）の金に強いもの（${strongestName(entry.skill.group, best, deckOnly)}）がある"))
    }
    defaults.removeAll(weakerDefaults.toSet())
    askUser.removeAll(weakerAsks.toSet())
    deckOnly.removeAll(weakerDeckOnly.toSet())

    // 既定の中で同じ系統・同じスピードのものが複数あるときは、データの順で最初の1つを既定に残し、残りは聞く側へ
    // （同時に持てるかは umasim のデータでは分からないため）
    val keptDefaults = defaults.distinctBy { it.skill.group }
    (defaults - keptDefaults.toSet()).forEach { entry ->
        val kept = keptDefaults.first { it.skill.group == entry.skill.group }
        askUser += entry.copy(reasons = listOf("既定の ${kept.skill.name} と同じ系統・同じ +${entry.speed}。どちらを持たせるか（両方か）を聞く"))
    }
    // 金に、同じ系統の既定があれば添える（金を入れるなら、どちらを持たせるかを決める）
    val deckOnlyWithNote = deckOnly.map { entry ->
        val same = keptDefaults.firstOrNull { it.skill.group == entry.skill.group } ?: return@map entry
        entry.copy(reasons = entry.reasons + "同じ系統の既定に ${same.skill.name}（+${same.speed}）がある。入れるならどちらを持たせるかを決める")
    }

    // 強い順（同じならデータの順）に並べる
    val order = compareByDescending<GreenSkillEntry> { it.speed }
    return GreenSpeedSkillList(
        course = spec.course,
        uma = spec.uma,
        season = spec.season,
        defaults = keptDefaults.sortedWith(order),
        askUser = askUser.sortedWith(order),
        deckOnly = deckOnlyWithNote.sortedWith(order),
        excluded = excluded.sortedWith(order),
    )
}

// ---- 出力 ----

/** 発動条件の種類（データの条件 type。重ならないように並べる） */
private fun SkillData.conditionTypes(): List<String> =
    invokes.flatMap { (it.preConditions + it.conditions).flatten().map { c -> c.type } }.distinct()

/** 1つ分の JSON */
private fun GreenSkillEntry.toJson(): JsonObject = buildJsonObject {
    put("name", skill.name)
    put("id", skill.id)
    put("rarity", skill.rarity)
    put("group", skill.group)
    put("speed", speed)
    put("activated_gates", "$activatedGates/$totalGates")
    // データの条件の種類（例 rotation・season・base_speed）。どの条件で決まったかを見る手がかり
    putJsonArray("condition_types") { skill.conditionTypes().forEach { add(it) } }
    // データの日本語の説明（条件の文言）
    if (skill.info.isNotEmpty()) put("info", skill.info.joinToString(" / "))
    if (reasons.isNotEmpty()) putJsonArray("reasons") { reasons.forEach { add(it) } }
}

/** 結果の JSON（data は使ったデータの記録） */
fun GreenSpeedSkillList.toJson(dataInfo: Map<String, String>): JsonObject = buildJsonObject {
    putJsonObject("conditions") {
        put("course", course.toJson())
        put("uma", umaJson(uma, emptyList()))
        // コースの距離区分の名前（データの条件の説明から読んだもの）
        put("distance_type", distanceTypeLabel(course.detail.distanceType) ?: "読めない（distance_type=${course.detail.distanceType}）")
        put("season", season ?: "未指定（季節の条件のあるスキルは ask_user。レギュレーションの季節を利用者に聞く）")
        put("gates", "1〜${course.track.gateCount} の全部の枠で調べた（uma.gate_number は使わない）")
        put("min_speed_for_default", GREEN_DEFAULT_MIN_SPEED)
        put("default_rarities", GREEN_DEFAULT_RARITIES.joinToString("/"))
        put("deck_only_rarities", GREEN_DECK_ONLY_RARITIES.joinToString("/"))
        put(
            "judgement",
            "その脚質・コースで発動しうるスキル（measure_skill_strength と同じ絞り込み）のうち常時のスピードの緑スキルを、" +
                    "1つだけ持たせて各枠で走らせ、upstream のパッシブの判定で足されたスピードを読んだ（全乱数固定 ALL）。" +
                    "季節は upstream が判定しないので、データの条件の説明（info の「」の語）と照らした"
        )
        put(
            "rules",
            "基本は回りの向き1つ（コースで決まる）と季節1つ。既定=白で +$GREEN_DEFAULT_MIN_SPEED 以上、全部の枠で抽選なしに発動し、季節が合うもの。" +
                    "金はデッキで取れるときだけ（deck_only）。+$GREEN_DEFAULT_MIN_SPEED 未満は利用者に聞く。同じ系統は強いもの1つ。名前の決まり: " +
                    GREEN_NAME_RULES.joinToString("／") { it.reason }
        )
    }
    putJsonArray("default") { defaults.forEach { add(it.toJson()) } }
    putJsonArray("ask_user") { askUser.forEach { add(it.toJson()) } }
    putJsonArray("deck_only") { deckOnly.forEach { add(it.toJson()) } }
    putJsonArray("excluded") { excluded.forEach { add(it.toJson()) } }
    // measure_skill_strength の control_skills にそのまま渡せる形（既定だけ）
    putJsonArray("control_skills_for_measure") { defaults.forEach { add(it.skill.id) } }
    putJsonObject("data") {
        dataInfo.forEach { (key, value) -> put(key, value) }
        put("upstream_commit", UPSTREAM_COMMIT)
    }
}
