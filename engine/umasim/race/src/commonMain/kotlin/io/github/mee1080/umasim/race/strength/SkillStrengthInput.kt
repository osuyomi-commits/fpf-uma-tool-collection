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
// 【派生版で追加】スキルの強さの測定・シミュレーションの入力（JSON）を読む。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.calc2.DebuffType
import io.github.mee1080.umasim.race.calc2.RaceSetting
import io.github.mee1080.umasim.race.calc2.SystemSetting
import io.github.mee1080.umasim.race.calc2.Track
import io.github.mee1080.umasim.race.calc2.UmaStatus
import io.github.mee1080.umasim.race.calc2.hasRandomPosition
import io.github.mee1080.umasim.race.data.Condition
import io.github.mee1080.umasim.race.data.CourseCondition
import io.github.mee1080.umasim.race.data.FitRank
import io.github.mee1080.umasim.race.data.PositionKeepMode
import io.github.mee1080.umasim.race.data.SkillActivateAdjustment
import io.github.mee1080.umasim.race.data.Style
import io.github.mee1080.umasim.race.data.TrackDetail
import io.github.mee1080.umasim.race.data.trackData
import io.github.mee1080.umasim.race.data2.SkillData
import io.github.mee1080.umasim.race.data2.findSkills
import io.github.mee1080.umasim.race.data2.skillData2
import io.github.mee1080.umasim.race.data2.skillDataMap2
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull

/** 入力の誤り。メッセージはそのまま利用者に見せる */
class InputException(message: String) : IllegalArgumentException(message)

/** 元にした upstream（mee1080/umasim）のコミット */
const val UPSTREAM_COMMIT = "38c8759a5d4a24f9485d6c36d15eb5edbf7b66bc"

/** 出力の形式の名前 */
const val RESULT_FORMAT = "umasim-skill-strength/1"

/** 分位の数 Q の既定 */
const val DEFAULT_QUANTILES = 100

/** 種の組の数 S の既定 */
const val DEFAULT_SEEDS = 8

/** 種の既定（同じ入力なら同じ結果になるよう固定） */
const val DEFAULT_BASE_SEED = 1L

/** 選んだコース */
data class CourseChoice(
    val track: Track,
    val locationName: String,
    val detail: TrackDetail,
)

/** ポジションキープの設定（upstream の RaceSetting の項目そのまま） */
data class PositionKeepChoice(
    val mode: PositionKeepMode,
    // positionKeepRate（VIRTUAL ではペースメーカーのスピードアップモード確率、SPEED_UP では自身の確率。0〜100）
    val rate: Int?,
    // virtualLeader（VIRTUAL のときだけ）
    val virtualLeader: UmaStatus?,
)

/** スキルの強さの測定の入力（読み取り・解決済み） */
data class MeasureSpec(
    val course: CourseChoice,
    // 測る走者（hasSkills は空。対照のスキルは controlSkills）
    val uma: UmaStatus,
    val controlSkills: List<SkillData>,
    val targets: List<SkillData>,
    // 測る対象を指定したか（false なら「発動しうる全スキル」）
    val targetsSpecified: Boolean,
    // 測らなかった対象と理由
    val skipped: List<Pair<SkillData, String>>,
    val quantiles: Int,
    val seeds: Int,
    // 位置が決まっているスキルを1組で何回（別の種で）走らせるか。既定 1
    val fixedRuns: Int,
    val baseSeed: Long,
    val hpConsumption: Boolean,
    val skillActivateAdjustment: SkillActivateAdjustment,
    val positionKeep: PositionKeepChoice,
    val system: SystemSetting,
    val threads: Int?,
    val estimateOnly: Boolean,
    // 【派生版で追加】相手から受けるデバフの数（check_stamina の debuffs と同じ形・同じ意味。0 のものは入れない）。
    // 対照と対象の両方のレースで受ける。既定の空なら前と同じ
    val debuffs: Map<DebuffType, Int> = emptyMap(),
    // 【派生版で追加】相手のスタミナデバフの合計の想定（最大持久力に対する %。check_stamina の debuff_percents の1つ分）。
    // 中盤のどこか1か所でまとめて受ける。既定の 0 なら前と同じ（乱数も引かない）
    val debuffPercent: Double = 0.0,
    // 【派生版で追加】元の umasim と同じスパートの選び方にするか（check_stamina の original_spurt_choice と同じ意味）。
    // 既定の false では、体力が少し足りない回に「スパートしない候補」が誤って最速と計算されて選ばれる元の不具合を外す
    // （RaceSetting.dropSlowSpurtCandidates = true）。対照と対象の両方のレースに同じ設定がかかる
    val originalSpurtChoice: Boolean = false,
) {
    /** 対照だけの設定（activationRate はレースごとに入れる） */
    fun baseSetting(skills: List<SkillData>): RaceSetting {
        return RaceSetting(
            umaStatus = uma.copy(hasSkills = skills),
            track = course.track,
            skillActivateAdjustment = skillActivateAdjustment,
            positionKeepMode = positionKeep.mode,
            positionKeepRate = positionKeep.rate ?: RaceSetting().positionKeepRate,
            virtualLeader = positionKeep.virtualLeader ?: UmaStatus(),
            noHpConsumption = !hpConsumption,
            // 【派生版で追加】デバフ。check_stamina と同じく、元の既定（全部 0）に足す。指定が無ければ元の既定そのまま
            debuffCounts = RaceSetting().debuffCounts + debuffs,
            // 【派生版で追加】合計 % のスタミナデバフ。0 なら元どおり
            staminaDrainPercent = debuffPercent,
            // 【派生版で追加】スパートの選び方（元の不具合を外すか）。original_spurt_choice=true なら元と同じ
            dropSlowSpurtCandidates = !originalSpurtChoice,
        )
    }

    /** 対照のスキルに発動位置が乱数で決まるものがあるか（あれば全対象を Q 個の分位で回す） */
    val controlHasRandomPosition: Boolean by lazy { controlSkills.any { it.hasRandomPosition() } }

    /** 対象 [skill] を分位で回すか（自身か対照に発動位置が乱数で決まるスキルがあるか） */
    fun usesQuantiles(skill: SkillData): Boolean = controlHasRandomPosition || skill.hasRandomPosition()

    /** 対象 [skill] を回す分位の数（分位で回さないなら 1） */
    fun quantileCount(skill: SkillData): Int = if (usesQuantiles(skill)) quantiles else 1

    /** 対象 [skill] を1組で走らせる回数（分位で回すなら Q、回さないなら fixedRuns） */
    fun runsPerSeed(skill: SkillData): Int = if (usesQuantiles(skill)) quantiles else fixedRuns
}

// ---- JSON の読み取りの道具（【派生版で変更】check_stamina でも使うものは internal にした） ----

internal fun JsonObject.opt(key: String): JsonElement? = this[key]?.takeUnless { it is JsonNull }

internal fun JsonElement.asPrimitive(label: String): JsonPrimitive {
    return this as? JsonPrimitive ?: throw InputException("$label は文字か数で指定してください")
}

internal fun JsonObject.optInt(key: String, label: String): Int? {
    val element = opt(key) ?: return null
    val primitive = element.asPrimitive(label)
    return primitive.intOrNull ?: primitive.doubleOrNull?.takeIf { it == it.toInt().toDouble() }?.toInt()
    ?: throw InputException("$label（$key）は整数で指定してください: $primitive")
}

private fun JsonObject.optLong(key: String, label: String): Long? {
    val element = opt(key) ?: return null
    val primitive = element.asPrimitive(label)
    return primitive.longOrNull ?: throw InputException("$label（$key）は整数で指定してください: $primitive")
}

private fun JsonObject.optDouble(key: String, label: String): Double? {
    val element = opt(key) ?: return null
    val primitive = element.asPrimitive(label)
    return primitive.doubleOrNull ?: throw InputException("$label（$key）は数で指定してください: $primitive")
}

private fun JsonObject.optString(key: String, label: String): String? {
    val element = opt(key) ?: return null
    val primitive = element.asPrimitive(label)
    return primitive.contentOrNull
}

private fun JsonObject.optBoolean(key: String, label: String): Boolean? {
    val element = opt(key) ?: return null
    val primitive = element.asPrimitive(label)
    return primitive.booleanOrNull ?: throw InputException("$label（$key）は true か false で指定してください: $primitive")
}

internal fun JsonObject.optObject(key: String, label: String): JsonObject? {
    val element = opt(key) ?: return null
    return element as? JsonObject ?: throw InputException("$label（$key）はオブジェクト（{...}）で指定してください")
}

private fun JsonObject.optStringList(key: String, label: String): List<String>? {
    val element = opt(key) ?: return null
    val array = element as? JsonArray ?: throw InputException("$label（$key）は文字列の配列で指定してください")
    return array.map { it.asPrimitive(label).content }
}

private fun JsonObject.requireInt(key: String, label: String): Int =
    optInt(key, label) ?: throw InputException("$label（$key）が必要です")

private fun JsonObject.requireString(key: String, label: String): String =
    optString(key, label) ?: throw InputException("$label（$key）が必要です")

// ---- 列挙の読み取り（日本語名と英字名の両方を受ける） ----

/** 作戦（逃げ/先行/差し/追込、または NIGE/SEN/SASI/OI） */
fun parseStyle(text: String): Style {
    val basic = listOf(Style.NIGE, Style.SEN, Style.SASI, Style.OI)
    return basic.firstOrNull { it.text == text || it.name.equals(text, ignoreCase = true) }
        ?: throw InputException("作戦「$text」は使えません（逃げ/先行/差し/追込）")
}

/** やる気（絶好調/好調/普通/不調/絶不調、または BEST/GOOD/NORMAL/BAD/WORST） */
fun parseCondition(text: String): Condition {
    return Condition.entries.firstOrNull { it.label == text || it.name.equals(text, ignoreCase = true) }
        ?: throw InputException("やる気「$text」は使えません（${Condition.entries.joinToString("/") { it.label }}）")
}

/** 適性（S〜G） */
fun parseFit(text: String, label: String): FitRank {
    return FitRank.entries.firstOrNull { it.name.equals(text, ignoreCase = true) }
        ?: throw InputException("$label「$text」は使えません（S/A/B/C/D/E/F/G）")
}

/** バ場状態（良/稍重/重/不良、または GOOD/YAYAOMO/OMO/BAD） */
fun parseCourseCondition(text: String): CourseCondition {
    return CourseCondition.entries.firstOrNull { it.label == text || it.name.equals(text, ignoreCase = true) }
        ?: throw InputException("バ場状態「$text」は使えません（${CourseCondition.entries.joinToString("/") { it.label }}）")
}

/** ポジションキープのモード（APPROXIMATE/VIRTUAL/SPEED_UP/NONE、または日本語の名前） */
fun parsePositionKeepMode(text: String): PositionKeepMode {
    return PositionKeepMode.entries.firstOrNull { it.name.equals(text, ignoreCase = true) || it.label == text }
        ?: throw InputException(
            "ポジションキープのモード「$text」は使えません（${PositionKeepMode.entries.joinToString("/") { "${it.name}=${it.label}" }}）"
        )
}

/** スキル発動の調整（NONE/YES/ALL、または 無/確定発動/全乱数固定） */
fun parseSkillActivateAdjustment(text: String): SkillActivateAdjustment {
    return SkillActivateAdjustment.entries.firstOrNull { it.name.equals(text, ignoreCase = true) || it.label == text }
        ?: throw InputException("skill_activate_adjustment「$text」は使えません（NONE=無/YES=確定発動/ALL=全乱数固定）")
}

// ---- コース ----

/** 芝/ダートの値（upstream の surface: 1=芝, 2=ダート） */
private fun parseSurface(text: String): Int {
    return when (text.lowercase()) {
        "芝", "turf", "1" -> 1
        "ダート", "ダ", "dirt", "2" -> 2
        else -> throw InputException("芝ダ「$text」は使えません（芝/ダート）")
    }
}

/** 回りの表示（upstream の turn: 1=右, 2=左, 4=直線 など。その他は数値のまま） */
fun turnLabel(turn: Int): String = when (turn) {
    1 -> "右"
    2 -> "左"
    4 -> "直線"
    else -> "turn=$turn"
}

/**
 * コースを選ぶ。
 * - course_id（upstream のコース番号、例 10506）を指定するか、
 * - racecourse（競馬場の名前か番号、例 "中山" / 10005）・surface（芝/ダート）・distance（m）で引く。
 *   同じ距離に内/外があるときは variant（"内"/"外"）で選ぶ。
 * condition（バ場状態）の既定は upstream の Track と同じ「良」、gate_count の既定は upstream と同じ 9。
 */
fun parseCourse(obj: JsonObject): CourseChoice {
    val condition = obj.optString("condition", "バ場状態")?.let { parseCourseCondition(it) } ?: CourseCondition.GOOD
    val gateCount = obj.optInt("gate_count", "頭数") ?: Track().gateCount
    if (gateCount !in 1..18) throw InputException("頭数（gate_count）は 1〜18 で指定してください")
    val courseId = obj.optInt("course_id", "コース番号")
    if (courseId != null) {
        val location = trackData.entries.firstOrNull { it.value.courses.containsKey(courseId) }
            ?: throw InputException("コース番号 $courseId は見つかりません")
        return CourseChoice(
            Track(location.key, courseId, condition, gateCount),
            location.value.name,
            location.value.courses[courseId]!!,
        )
    }
    val racecourseText = obj.requireString("racecourse", "競馬場（または course_id）")
    val location = trackData.entries.firstOrNull { it.value.name == racecourseText || it.key.toString() == racecourseText }
        ?: throw InputException(
            "競馬場「$racecourseText」は見つかりません（${trackData.values.joinToString("/") { it.name }}）"
        )
    val surface = parseSurface(obj.requireString("surface", "芝ダ"))
    val distance = obj.requireInt("distance", "距離")
    val variant = obj.optString("variant", "内外")
    val candidates = location.value.courses.entries.filter {
        it.value.surface == surface && it.value.distance == distance &&
                (variant == null || it.value.name.contains("($variant)"))
    }
    if (candidates.isEmpty()) {
        val list = location.value.courses.values.joinToString("、") { it.name }
        throw InputException("${location.value.name}に該当するコースがありません（ある: $list）")
    }
    if (candidates.size > 1) {
        val list = candidates.joinToString("、") { "${it.value.name}=${it.key}" }
        throw InputException("コースが1つに決まりません。variant（内/外）か course_id で選んでください: $list")
    }
    val chosen = candidates.first()
    return CourseChoice(Track(location.key, chosen.key, condition, gateCount), location.value.name, chosen.value)
}

// ---- スキル ----

/**
 * スキルを1つ引く。id（例 "200362"）か正式名（例 "直線巧者"）。
 * 同名が複数あるとき（固有と継承など）は「名前|rarity」（例 "レッツ・アナボリック！|unique"）か id で指定する。
 */
fun resolveSkill(ref: String): SkillData {
    val text = ref.trim()
    skillData2.firstOrNull { it.id == text }?.let { return it }
    val byName = skillDataMap2[text]
    if (byName != null) {
        if (byName.size == 1) return byName.first()
        val list = byName.joinToString("、") { "${it.id}（${it.rarity}）" }
        throw InputException("スキル「$text」は同名が複数あります。id か「名前|rarity」で指定してください: $list")
    }
    val separator = text.lastIndexOf('|')
    if (separator > 0) {
        val name = text.substring(0, separator)
        val rarity = text.substring(separator + 1)
        val matched = skillDataMap2[name]?.filter { it.rarity == rarity }.orEmpty()
        if (matched.size == 1) return matched.first()
        if (matched.size > 1) {
            throw InputException("スキル「$text」はまだ複数あります。id で指定してください: ${matched.joinToString("、") { it.id }}")
        }
    }
    val hint = findSkills(text)?.joinToString("、") { "${it.name}（${it.id}・${it.rarity}）" }
    throw InputException("スキル「$text」は見つかりません" + (hint?.let { "（もしかして: $it）" } ?: ""))
}

/**
 * その脚質・コースで発動しうるスキル（upstream の compose のスキル選択の絞り込みと同じ判定）。
 * どれかの発動（invoke）の条件のうち、作戦・回り・芝ダ・距離区分・競馬場・根幹距離・コーナー数が合うもの。
 */
fun candidateSkills(style: Style, detail: TrackDetail): List<SkillData> {
    fun Set<Int>.emptyOrContains(value: Int) = isEmpty() || contains(value)
    return skillData2.filter { skill ->
        skill.invokes.any {
            it.targetRunningStyle.emptyOrContains(style.value)
                    && it.targetRotation.emptyOrContains(detail.turn)
                    && it.targetGroundType.emptyOrContains(detail.surface)
                    && it.targetDistanceType.emptyOrContains(detail.distanceType)
                    && it.targetTrackId.emptyOrContains(detail.raceTrackId)
                    && it.targetBasisDistance.emptyOrContains(detail.isBasisDistance)
                    && it.targetCornerCount.emptyOrContains(detail.corners.size)
        }
    }
}

// ---- ウマ娘・ポジションキープ ----

/**
 * ウマ娘の能力を読む。
 * - requireAll=false（測る走者）: 5つのステータス・作戦・3つの適性は必須。やる気・ゲート・固有レベル・人気は省略時に upstream の既定。
 * - requireAll=true（仮想ペースメーカー）: 既定値を決めない。upstream の UmaStatus の項目（名前を除く）をすべて必須にする。
 */
fun parseUmaStatus(obj: JsonObject, label: String, requireAll: Boolean, skills: List<SkillData>): UmaStatus {
    val defaults = UmaStatus()
    fun intField(key: String, name: String, default: Int?): Int {
        val value = obj.optInt(key, "$label の$name")
        return value ?: if (requireAll || default == null) {
            throw InputException("$label の$name（$key）が必要です")
        } else default
    }

    fun stringField(key: String, name: String, default: String?): String {
        val value = obj.optString(key, "$label の$name")
        return value ?: if (requireAll || default == null) {
            throw InputException("$label の$name（$key）が必要です")
        } else default
    }

    val status = UmaStatus(
        charaName = obj.optString("name", "$label の名前") ?: defaults.charaName,
        speed = intField("speed", "スピード", null),
        stamina = intField("stamina", "スタミナ", null),
        power = intField("power", "パワー", null),
        guts = intField("guts", "根性", null),
        wisdom = intField("wisdom", "賢さ", null),
        condition = parseCondition(stringField("condition", "やる気", defaults.condition.label)),
        style = parseStyle(stringField("style", "作戦", null)),
        distanceFit = parseFit(stringField("distance_fit", "距離適性", null), "$label の距離適性"),
        surfaceFit = parseFit(stringField("surface_fit", "バ場適性", null), "$label のバ場適性"),
        styleFit = parseFit(stringField("style_fit", "脚質適性", null), "$label の脚質適性"),
        popularity = intField("popularity", "人気", defaults.popularity),
        gateNumber = intField("gate_number", "ゲート番号（0=ランダム）", defaults.gateNumber),
        hasSkills = skills,
        uniqueLevel = intField("unique_level", "固有スキルのレベル", defaults.uniqueLevel),
    )
    listOf(status.speed, status.stamina, status.power, status.guts, status.wisdom).forEach {
        if (it !in 1..9999) throw InputException("$label のステータスは 1〜9999 で指定してください: $it")
    }
    if (status.uniqueLevel !in 1..6) throw InputException("$label の固有スキルのレベル（unique_level）は 1〜6 で指定してください")
    if (status.gateNumber !in -2..18) throw InputException("$label のゲート番号（gate_number）は 0（ランダム）か 1〜18 で指定してください")
    return status
}

/**
 * ポジションキープの設定を読む。
 * {
 *   "mode": "APPROXIMATE" | "VIRTUAL" | "SPEED_UP" | "NONE",
 *   "rate": 0〜100（VIRTUAL と SPEED_UP で必須。upstream の positionKeepRate）,
 *   "virtual_leader": { ウマ娘の項目すべて ＋ "skills": [...] }（VIRTUAL で必須）
 * }
 * [required] が true のとき、未指定ならエラーにする（既定値を決めない）。false なら null を返す（呼び出し側で upstream の既定）。
 */
fun parsePositionKeep(root: JsonObject, required: Boolean): PositionKeepChoice? {
    val obj = root.optObject("position_keep", "ポジションキープの設定")
    if (obj == null) {
        if (required) {
            throw InputException(
                "ポジションキープの設定（position_keep）が必要です。既定値は決めていません。" +
                        "例: {\"mode\": \"VIRTUAL\", \"rate\": 100, \"virtual_leader\": {...}} / {\"mode\": \"APPROXIMATE\"} / {\"mode\": \"NONE\"}"
            )
        }
        return null
    }
    val mode = parsePositionKeepMode(obj.requireString("mode", "ポジションキープのモード"))
    val rate = obj.optInt("rate", "ポジションキープの確率")
    if (rate != null && rate !in 0..100) throw InputException("ポジションキープの確率（rate）は 0〜100 で指定してください")
    if ((mode == PositionKeepMode.VIRTUAL || mode == PositionKeepMode.SPEED_UP) && rate == null) {
        throw InputException(
            "モード ${mode.name} では position_keep.rate（${
                if (mode == PositionKeepMode.VIRTUAL) "仮想ペースメーカーがスピードアップモードに入る確率" else "スピードアップモードの確率"
            }、0〜100）が必要です"
        )
    }
    val leaderObj = obj.optObject("virtual_leader", "仮想ペースメーカー")
    val leader = if (mode == PositionKeepMode.VIRTUAL) {
        leaderObj ?: throw InputException(
            "モード VIRTUAL では position_keep.virtual_leader（仮想ペースメーカーのキャラ）が必要です。" +
                    "項目: speed, stamina, power, guts, wisdom, condition, style, distance_fit, surface_fit, style_fit, " +
                    "popularity, gate_number, unique_level, skills（すべて必須、skills は空の配列でもよい）"
        )
        val skillNames = leaderObj.optStringList("skills", "仮想ペースメーカーのスキル")
            ?: throw InputException("仮想ペースメーカーのスキル（virtual_leader.skills）が必要です（無ければ []）")
        parseUmaStatus(leaderObj, "仮想ペースメーカー", requireAll = true, skills = skillNames.map { resolveSkill(it) })
    } else {
        if (leaderObj != null) throw InputException("virtual_leader はモード VIRTUAL のときだけ指定できます")
        null
    }
    return PositionKeepChoice(mode, rate, leader)
}

/** upstream の SystemSetting の確率（省略時は upstream の既定） */
fun parseSystemSetting(root: JsonObject): SystemSetting {
    val obj = root.optObject("system", "システム設定") ?: return SystemSetting()
    val defaults = SystemSetting()
    fun rate(key: String, name: String, default: Double): Double {
        val value = obj.optDouble(key, name) ?: return default
        if (value !in 0.0..1.0) throw InputException("$name（$key）は 0〜1 で指定してください")
        return value
    }
    return SystemSetting(
        skillLaneChangeRate = rate("skill_lane_change_rate", "スキル発動時にレーン移動する確率", defaults.skillLaneChangeRate),
        positionCompetitionRate = rate("position_competition_rate", "位置取り調整の確率", defaults.positionCompetitionRate),
        competeFightRate = rate("compete_fight_rate", "追い比べの確率", defaults.competeFightRate),
        secureLeadRate = rate("secure_lead_rate", "リード確保の確率", defaults.secureLeadRate),
    )
}

/**
 * スキルの強さの測定の入力を読む（形は docs のスキーマ、MCP の measure_skill_strength の入力と同じ）。
 * 【派生版で変更】skill_activation_positions とも共有するため、分位の数・種の数の既定を渡せるようにした（省略時は前と同じ）。
 */
fun parseMeasureRequest(
    root: JsonObject,
    defaultQuantiles: Int = DEFAULT_QUANTILES,
    defaultSeeds: Int = DEFAULT_SEEDS,
): MeasureSpec {
    val course = parseCourse(root.optObject("course", "コース") ?: throw InputException("コース（course）が必要です"))
    val umaObj = root.optObject("uma", "ウマ娘") ?: throw InputException("ウマ娘の能力（uma）が必要です")
    val uma = parseUmaStatus(umaObj, "ウマ娘", requireAll = false, skills = emptyList())
    val controlSkills = (root.optStringList("control_skills", "対照のスキル") ?: emptyList()).map { resolveSkill(it) }
    val targetNames = root.optStringList("target_skills", "測るスキル")
    val excludeRarities = root.optStringList("exclude_rarities", "除くレアリティ")?.toSet() ?: emptySet()
    val rawTargets = targetNames?.map { resolveSkill(it) } ?: candidateSkills(uma.style, course.detail)
    val controlIds = controlSkills.map { it.id }.toSet()
    val skipped = mutableListOf<Pair<SkillData, String>>()
    val targets = mutableListOf<SkillData>()
    val seen = mutableSetOf<String>()
    rawTargets.forEach { skill ->
        when {
            !seen.add(skill.id) -> Unit
            controlIds.contains(skill.id) -> skipped += skill to "対照のスキルに含まれている"
            excludeRarities.contains(skill.rarity) -> Unit
            else -> targets += skill
        }
    }
    val quantiles = root.optInt("quantiles", "分位の数 Q") ?: defaultQuantiles
    if (quantiles !in 1..10000) throw InputException("分位の数（quantiles）は 1〜10000 で指定してください")
    val seeds = root.optInt("seeds", "種の数 S") ?: defaultSeeds
    if (seeds !in 1..10000) throw InputException("種の数（seeds）は 1〜10000 で指定してください")
    val fixedRuns = root.optInt("fixed_position_runs", "位置が決まっているスキルの1組の回数") ?: 1
    if (fixedRuns !in 1..10000) throw InputException("fixed_position_runs は 1〜10000 で指定してください")
    val baseSeed = root.optLong("seed", "種") ?: DEFAULT_BASE_SEED
    val hpConsumption = root.optBoolean("hp_consumption", "体力を減らすか") ?: true
    val adjustment = root.optString("skill_activate_adjustment", "スキル発動の調整")
        ?.let { parseSkillActivateAdjustment(it) } ?: SkillActivateAdjustment.ALL
    val positionKeep = parsePositionKeep(root, required = true)!!
    val threads = root.optInt("threads", "スレッド数")
    if (threads != null && threads !in 1..256) throw InputException("スレッド数（threads）は 1〜256 で指定してください")
    // 【派生版で追加】相手のデバフ（check_stamina と同じ読み取り。debuff_percents はここでは1つだけ）
    val debuffs = parseDebuffs(root, course.detail.distanceType)
    val debuffPercent = parseDebuffPercents(root, 1).single()
    if (!hpConsumption && (debuffs.isNotEmpty() || debuffPercent > 0.0)) {
        // 体力が減らないと、デバフを受けても何も変わらない（書いても効かないことを黙っておかない）
        throw InputException("hp_consumption が false では、デバフ（debuffs・debuff_percents）は効きません。デバフを入れるときは hp_consumption を true にしてください")
    }
    return MeasureSpec(
        course = course,
        uma = uma,
        controlSkills = controlSkills,
        targets = targets,
        targetsSpecified = targetNames != null,
        skipped = skipped,
        quantiles = quantiles,
        seeds = seeds,
        fixedRuns = fixedRuns,
        baseSeed = baseSeed,
        hpConsumption = hpConsumption,
        skillActivateAdjustment = adjustment,
        positionKeep = positionKeep,
        system = parseSystemSetting(root),
        threads = threads,
        estimateOnly = root.optBoolean("estimate_only", "見込みだけ返すか") ?: false,
        debuffs = debuffs,
        debuffPercent = debuffPercent,
        originalSpurtChoice = parseOriginalSpurtChoice(root),
    )
}

/** 【派生版で追加】元の umasim と同じスパートの選び方にするか（original_spurt_choice）。省略時は false（元の不具合を外す） */
internal fun parseOriginalSpurtChoice(root: JsonObject): Boolean {
    val element = root.opt("original_spurt_choice") ?: return false
    return element.asPrimitive("元と同じスパートの選び方にするか（original_spurt_choice）").content.toBooleanStrictOrNull()
        ?: throw InputException("original_spurt_choice は true か false で指定してください: $element")
}
