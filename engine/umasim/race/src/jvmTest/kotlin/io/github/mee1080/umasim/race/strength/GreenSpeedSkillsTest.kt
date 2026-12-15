/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
 * License: GNU Affero General Public License v3 or later (see LICENSE).
 */
// 【派生版で追加】緑スキル（スピード）の既定の候補（list_green_speed_skills）のテスト。
package io.github.mee1080.umasim.race.strength

import io.github.mee1080.umasim.race.data2.loadLocalSkillData
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class GreenSpeedSkillsTest {

    companion object {
        // 手元の data/skill_data.txt を1回だけ読む
        private val loaded by lazy { loadLocalSkillData() }
    }

    // 中山芝2500m(内)・差しの入力（ステータスは測るときと同じ形。値はテスト用）
    private fun spec(style: String = "差し", extraCourse: String = "", season: String? = null, distance: Int = 2500): GreenSpeedSpec {
        loaded
        // 季節（任意）の部分
        val seasonPart = if (season != null) ", \"season\": \"$season\"" else ""
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": $distance $extraCourse},
              "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "$style", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"}
              $seasonPart
            }
        """.trimIndent()
        return parseGreenSpeedRequest(Json.parseToJsonElement(text).jsonObject)
    }

    // 既定はすべて +40 以上・全部の枠で発動・白だけ。おひとり様・勝負師・外枠得意は既定に入らない
    @Test
    fun testDefaultsFollowRules() {
        val list = listGreenSpeedSkills(spec(season = "冬"))
        assertTrue(list.defaults.isNotEmpty(), "既定が空")
        list.defaults.forEach {
            assertTrue(it.speed >= GREEN_DEFAULT_MIN_SPEED, "${it.skill.name} のスピードが 40 未満: ${it.speed}")
            assertEquals(it.totalGates, it.activatedGates, "${it.skill.name} が全部の枠で発動していない")
            assertTrue(it.skill.rarity in GREEN_DEFAULT_RARITIES, "${it.skill.name} のレアリティ: ${it.skill.rarity}")
            assertTrue(!it.skill.name.startsWith("おひとり様"))
            assertTrue(!it.skill.name.startsWith("外枠得意"))
            assertEquals("normal", it.skill.rarity, "${it.skill.name} が白でない")
            // 既定には、抽選のあるスキル（勝負師など）を入れない
            assertTrue(it.skill.invokes.flatMap { inv -> inv.conditions.flatten() }.none { c -> c.type.startsWith("random_lot") }, "${it.skill.name} に抽選がある")
            // 既定には、upstream が判定しない条件のスキルを入れない（季節は入力の季節と照らして合ったものだけ）
            val others = it.skill.invokes.flatMap { inv -> inv.conditions.flatten() }.map { c -> c.type }.filter { t -> t != "season" }
            assertTrue(others.none { t -> t in io.github.mee1080.umasim.race.data2.ignoreConditions }, "${it.skill.name} に判定しない条件")
            it.skill.seasonWords()?.takeIf { w -> w.isNotEmpty() }?.let { w -> assertTrue("冬" in w, "${it.skill.name} の季節が冬でない: $w") }
        }
        // 既定の中で同じ系統は1つだけ
        assertEquals(list.defaults.size, list.defaults.map { it.skill.group }.distinct().size)
    }

    // 中山は右回りなので、右回りの系統が既定に入り、左回りはどこにも出ない（candidateSkills の絞り込み）
    @Test
    fun testRotation() {
        val list = listGreenSpeedSkills(spec())
        assertTrue(list.defaults.any { it.skill.name.startsWith("右回り") }, "右回りが既定にない")
        val all = list.defaults + list.askUser + list.excluded
        assertTrue(all.none { it.skill.name.startsWith("左回り") }, "左回りが出ている")
    }

    // おひとり様は除く側（わけつき）、外枠得意は聞く側（わけつき）
    @Test
    fun testOhitorisamaAndSotowaku() {
        val list = listGreenSpeedSkills(spec())
        val all = list.defaults + list.askUser + list.excluded
        all.filter { it.skill.name.startsWith("おひとり様") }.forEach {
            assertTrue(it in list.excluded, "${it.skill.name} が除く側にない")
        }
        // 外枠得意は系統の強いもの1つが聞く側に残る
        val sotowaku = list.askUser.filter { it.skill.name.startsWith("外枠得意") }
        assertEquals(1, sotowaku.size, "外枠得意が聞く側に1つでない: ${sotowaku.map { it.skill.name }}")
        assertTrue(sotowaku.single().reasons.any { it.contains("外枠得意") })
        // 枠で決まるので、全部の枠では発動しない
        assertTrue(sotowaku.single().activatedGates in 1 until sotowaku.single().totalGates)
    }

    // スピードが 40 未満のもの（+20 など）は既定に入らず、聞く側に「未満」のわけつきで出る
    @Test
    fun testBelow40GoesToAsk() {
        val list = listGreenSpeedSkills(spec())
        list.askUser.filter { it.speed < GREEN_DEFAULT_MIN_SPEED }.forEach {
            assertTrue(it.reasons.any { reason -> reason.contains("未満") }, "${it.skill.name} に未満のわけがない")
        }
        // 聞く側・既定のどちらにも、発動しないもの（スピード 0）は出ない
        (list.defaults + list.askUser).forEach { assertTrue(it.speed > 0 && it.activatedGates > 0) }
    }

    // 勝負師は使わない（除く側）。金は既定に入らず、デッキで取れるときだけの区分か除く側
    @Test
    fun testShoubushiAndRare() {
        val list = listGreenSpeedSkills(spec(season = "冬"))
        val all = list.defaults + list.askUser + list.deckOnly + list.excluded
        all.filter { it.skill.name == "勝負師" }.forEach {
            assertTrue(it in list.excluded && it.reasons.any { r -> r.contains("勝負師") }, "勝負師が除く側にない")
        }
        assertTrue((list.defaults + list.askUser).none { it.skill.rarity == "rare" }, "金が既定か聞く側にある")
        list.deckOnly.forEach {
            assertEquals("rare", it.skill.rarity)
            assertTrue(it.reasons.first().contains("デッキ"))
        }
        // 中山は右回りなので、金の右回りの系統（右回りの鬼）はデッキで取れるときだけの区分に出る
        assertTrue(list.deckOnly.any { it.skill.name.startsWith("右回り") }, "金の右回りが deck_only にない")
    }

    // 季節: 冬を入れると冬のスキルが既定に、ほかの季節は除く側に。入れなければ聞く側
    @Test
    fun testSeason() {
        val winter = listGreenSpeedSkills(spec(season = "冬"))
        assertTrue(winter.defaults.any { it.skill.name == "冬ウマ娘◎" }, "冬ウマ娘◎が既定にない")
        val spring = (winter.defaults + winter.askUser + winter.deckOnly + winter.excluded).first { it.skill.name == "春ウマ娘◎" }
        assertTrue(spring in winter.excluded && spring.reasons.any { it.contains("季節が合わない") })
        val none = listGreenSpeedSkills(spec())
        val winterSkill = none.askUser.first { it.skill.name == "冬ウマ娘◎" }
        assertTrue(winterSkill.reasons.any { it.contains("季節を利用者に聞く") })
        // データの条件の説明から季節の語を読む（「春」または「桜」）
        assertEquals(listOf("春", "桜"), io.github.mee1080.umasim.race.data2.skillDataMap2["春ウマ娘◎"]!!.single().seasonWords())
        // データに無い書き方はエラー
        assertFailsWith<InputException> { spec(season = "真冬") }
    }

    // 名前の決まり: ラッキーセブン・スーパーラッキーセブン・やまっけ・勝負師・おひとり様は除く側
    @Test
    fun testNameRulesExclude() {
        val list = listGreenSpeedSkills(spec(season = "冬"))
        val all = list.defaults + list.askUser + list.deckOnly + list.excluded
        listOf("ラッキーセブン", "スーパーラッキーセブン", "やまっけ", "勝負師").forEach { name ->
            all.filter { it.skill.name == name }.forEach {
                assertTrue(it in list.excluded && it.reasons.single().startsWith("決まりで除く"), "$name が決まりで除かれていない: ${it.reasons}")
            }
        }
        // 決まりの一覧は1か所（GREEN_NAME_RULES）にあり、名前で引ける
        assertEquals(GreenNameAction.EXCLUDE, greenNameRule("やまっけ")!!.action)
        assertEquals(GreenNameAction.ASK, greenNameRule("外枠得意◎")!!.action)
        assertEquals(GreenNameAction.ASK_IF_MIDDLE_DISTANCE, greenNameRule("シンパシー")!!.action)
        assertEquals(GreenNameAction.ASK_IF_MIDDLE_DISTANCE, greenNameRule("コネクト")!!.action)
    }

    // 距離区分の名前はデータの条件の説明から読む（4つとも読めて、すべて違う）
    @Test
    fun testDistanceTypeLabel() {
        loaded
        val labels = (1..4).map { distanceTypeLabel(it) }
        assertTrue(labels.all { it != null }, "読めない距離区分がある: $labels")
        assertEquals(4, labels.distinct().size)
        assertTrue(MIDDLE_DISTANCE_LABEL in labels)
    }

    // シンパシー: コースの距離区分が中距離なら聞く側、ほかの距離なら除く側
    @Test
    fun testSympathy() {
        listOf(1200, 1600, 2000, 2500).forEach { distance ->
            val s = runCatching { spec(season = "冬", distance = distance) }.getOrNull() ?: return@forEach
            val list = listGreenSpeedSkills(s)
            val label = distanceTypeLabel(s.course.detail.distanceType)
            val sympathy = (list.defaults + list.askUser + list.deckOnly + list.excluded).firstOrNull { it.skill.name == "シンパシー" }
                ?: return@forEach
            if (label == MIDDLE_DISTANCE_LABEL) {
                assertTrue(sympathy in list.askUser && sympathy.reasons.any { it.contains("中距離なら入れるか聞く") }, "$distance m: シンパシーが聞く側にない")
            } else {
                assertTrue(sympathy in list.excluded && sympathy.reasons.any { it.contains("中距離のときだけ") }, "$distance m: シンパシーが除く側にない")
            }
        }
    }

    // コネクト（シンパシーの金）: 中距離（中山芝2000）ではデッキで取れるときだけの区分、長距離（中山芝2500）では除く側
    @Test
    fun testConnect() {
        // 中山芝2000 と 2500 の距離区分はデータから読む（中距離・中距離以外であることを先に確かめる）
        val middle = spec(season = "冬", distance = 2000)
        val other = spec(season = "冬", distance = 2500)
        assertEquals(MIDDLE_DISTANCE_LABEL, distanceTypeLabel(middle.course.detail.distanceType))
        assertTrue(distanceTypeLabel(other.course.detail.distanceType) != MIDDLE_DISTANCE_LABEL)
        val inMiddle = listGreenSpeedSkills(middle)
        val connectMiddle = inMiddle.deckOnly.single { it.skill.name == "コネクト" }
        assertTrue(connectMiddle.reasons.first().contains("デッキ"))
        assertTrue(connectMiddle.reasons.any { it.contains("ネオユニヴァース") }, "わけが添えられていない")
        val inOther = listGreenSpeedSkills(other)
        val connectOther = inOther.excluded.single { it.skill.name == "コネクト" }
        assertTrue(connectOther.reasons.single().contains("中距離のときだけ対象"))
        // シンパシーも同じ距離の決まり
        assertTrue(inMiddle.askUser.any { it.skill.name == "シンパシー" })
        assertTrue(inOther.excluded.any { it.skill.name == "シンパシー" })
    }

    // 同じ入力なら同じ結果
    @Test
    fun testDeterministic() {
        val a = listGreenSpeedSkills(spec())
        val b = listGreenSpeedSkills(spec())
        assertEquals(a.defaults.map { it.skill.id to it.speed }, b.defaults.map { it.skill.id to it.speed })
        assertEquals(a.askUser.map { it.skill.id to it.speed }, b.askUser.map { it.skill.id to it.speed })
    }

    // 結果の control_skills_for_measure を measure_skill_strength の control_skills にそのまま渡せる
    @Test
    fun testControlSkillsForMeasure() {
        val list = listGreenSpeedSkills(spec())
        val ids = (list.toJson(emptyMap())["control_skills_for_measure"] as JsonArray).map { (it as JsonPrimitive).content }
        assertEquals(list.defaults.map { it.skill.id }, ids)
        val text = """
            {
              "course": {"racecourse": "中山", "surface": "芝", "distance": 2500},
              "uma": {"speed": 1600, "stamina": 1100, "power": 1100, "guts": 800, "wisdom": 1100,
                      "style": "差し", "distance_fit": "S", "surface_fit": "A", "style_fit": "A"},
              "control_skills": ${ids.joinToString(",", "[", "]") { "\"$it\"" }},
              "target_skills": ["直線巧者"],
              "position_keep": {"mode": "APPROXIMATE"}
            }
        """.trimIndent()
        val measure = parseMeasureRequest(Json.parseToJsonElement(text).jsonObject)
        assertEquals(ids, measure.controlSkills.map { it.id })
    }

    // course と uma が無ければエラー
    @Test
    fun testInputRequired() {
        loaded
        assertFailsWith<InputException> { parseGreenSpeedRequest(Json.parseToJsonElement("{}").jsonObject) }
        assertFailsWith<InputException> {
            parseGreenSpeedRequest(Json.parseToJsonElement("""{"course": {"course_id": 10506}}""").jsonObject)
        }
    }
}
