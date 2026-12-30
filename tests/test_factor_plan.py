# -*- coding: utf-8 -*-
"""scripts/factor_plan.py のテスト。

因子一覧シートの CSV・自分の因子・要件・サポカは、このテストのために手で作った見本（名前は架空）。ネットには出ない。
実行: リポジトリの直下で  python -m unittest
"""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import factor_plan  # noqa: E402


def sheet_csv(title_rows=0):
    """因子一覧シートのタブの見本。title_rows で見出しの前に余分な行を足せる（行番号を決め打ちしないことの確かめ）。"""
    rows = [["因子一覧（テスト）", "", "", "", ""]] * title_rows
    rows += [
        ["見分け名", "キャラ｜登録者｜青・赤", "A｜ゆう｜速3芝2", "B｜みな｜賢3芝3", "C｜ゆう｜速1", "D｜みな｜根2"],
        ["キャラ", "", "テストウマA", "テストウマB", "テストウマC", "テストウマD"],
        ["登録者", "", "ゆう", "みな", "ゆう", "みな"],
        ["フレンドID", "", "111", "222", "333", "444"],
        ["確認日", "", "2026-12-10", "2026-10-01", "2026-12-14", ""],
        ["脚質", "", "先行", "先行", "差し", "先行"],
        ["青因子", "", "スピード★3", "賢さ★3", "スピード★1", "根性★2"],
        ["赤因子", "", "芝★2", "芝★3", "", ""],
        ["親1", "見分け名", "C｜ゆう｜速1", "", "", ""],
        ["親2", "見分け名", "D｜みな｜根2", "無い個体", "", ""],
        ["レンタル", "", "TRUE", "", "FALSE", "TRUE"],
        ["リンク", "", "", "", "", ""],
        ["メモ", "", "", "", "", ""],
        ["リストに無い因子", "自由記入", "", "テスト新スキル★2", "", ""],
        ["━ 緑・白因子", "", "", "", "", ""],
        ["テスト固有", "緑", "2", "", "", ""],
        ["テスト末脚", "白（スキル）", "3", "1", "2", ""],
        ["テスト直線", "白（スキル）", "", "", "", "3"],
        ["テストシナリオ", "白（シナリオなど）", "1", "", "", ""],
        ["テスト記念", "レース", "", "2", "", ""],
    ]
    out = io.StringIO()
    import csv
    csv.writer(out).writerows(rows)
    return out.getvalue()


INVENTORY = "\n".join([
    "個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ",
    "me-1,テストウマM,本人,,白,テスト直線,2,自分,,,,2026-12-01,,",
    "me-1,テストウマM,親1,テストウマX,白,テスト末脚,1,自分,,,,2026-12-01,,",
    "me-1,テストウマM,親2,テストウマY,緑,テスト固有,3,自分,,,,2026-12-01,,",
    "me-2,テストウマN,本人,,白,テスト新スキル,3,自分,,,,2026-12-02,,",
]) + "\n"

CARDS = [
    {"id": 30001, "name": "[試験服]テストカード1", "type": "スピード", "rarity_label": "SSR",
     "levels": [{"limit_break": 0, "hint_skills": ["テスト末脚"]},
                {"limit_break": 4, "hint_skills": ["テスト末脚", "テスト直線"]}]},
    {"id": 30002, "name": "[試験服]テストカード2", "type": "賢さ", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト新スキル", "関係ないスキル"]}]},
    {"id": 30003, "name": "[試験服]テストカード3", "type": "根性", "rarity_label": "SR",
     "levels": [{"limit_break": 4, "hint_skills": ["関係ないスキル"]}]},
]


class FormulaTest(unittest.TestCase):
    """継承の式。"""

    def test_entity_probability(self):
        p, capped = factor_plan.entity_probability("白", 3, 0, False)
        self.assertAlmostEqual(p, 0.09)
        self.assertFalse(capped)
        # 相性値 50 と相性アビリティ（+10）で (100 + 10 + 50) / 100 倍
        p, _ = factor_plan.entity_probability("緑", 2, 50, True)
        self.assertAlmostEqual(p, 0.10 * 1.6)
        # シナリオ因子は白と同じ値、遺伝子は赤と同じ値
        self.assertAlmostEqual(factor_plan.entity_probability("シナリオ", 1, 0, False)[0], 0.03)
        self.assertAlmostEqual(factor_plan.entity_probability("遺伝子", 3, 0, False)[0], 0.05)
        # 表に無い種類は計算しない
        self.assertEqual(factor_plan.entity_probability("青", 3, 0, False), (None, False))

    def test_probability_capped_at_one(self):
        p, capped = factor_plan.entity_probability("緑", 3, 700, False)
        self.assertEqual(p, 1.0)
        self.assertTrue(capped)

    def test_miss_probability_two_times_independent(self):
        slots = {s: [] for s in factor_plan.SLOTS}
        slots["親1"] = [factor_plan.make_factor("テスト末脚", "白", 3)]
        slots["祖2"] = [factor_plan.make_factor("テスト末脚", "白", 1)]
        aff = {"親1": 20, "祖2": 10}
        res = factor_plan.skill_inheritance(slots, factor_plan.skill_key("テスト末脚"), aff, set())
        p1 = 0.09 * 1.2
        p2 = 0.03 * 1.1
        self.assertAlmostEqual(res["p_miss"], (1 - p1) ** 2 * (1 - p2) ** 2)
        self.assertAlmostEqual(res["p_any"], 1 - res["p_miss"])
        self.assertEqual([g["slot"] for g in res["givers"]], ["親1", "祖2"])

    def test_skill_not_in_factors_is_one(self):
        slots = {s: [] for s in factor_plan.SLOTS}
        res = factor_plan.skill_inheritance(slots, "なにか", {}, set())
        self.assertEqual(res["p_miss"], 1.0)

    def test_skill_key_matches_inherit_label(self):
        self.assertEqual(factor_plan.skill_key("テスト固有（継承）"), factor_plan.skill_key("テスト固有"))
        self.assertEqual(factor_plan.skill_key("ﾃｽﾄ 末脚"), factor_plan.skill_key("テスト末脚"))

    def test_expected_hint_level(self):
        self.assertAlmostEqual(factor_plan.expected_hint_level({"counts": {"1": 1, "3": 1}}), 2.0)
        self.assertIsNone(factor_plan.expected_hint_level(None))


class SheetTest(unittest.TestCase):
    """因子一覧シートの CSV の読み方。"""

    def test_parse_and_parent_lookup(self):
        inds = {i["label"]: i for i in factor_plan.parse_sheet_text(sheet_csv(), "tab")}
        a = inds["A｜ゆう｜速3芝2"]
        self.assertEqual(a["chara"], "テストウマA")
        self.assertTrue(a["rental"])
        names = {(f["name"], f["type"], f["stars"]) for f in a["own"]}
        self.assertIn(("テスト固有", "緑", 2), names)
        self.assertIn(("テスト末脚", "白", 3), names)
        self.assertIn(("テストシナリオ", "シナリオ", 1), names)
        self.assertIn(("スピード", "青", 3), names)
        self.assertIn(("芝", "赤", 2), names)
        # 親1・親2 は同じタブの見分け名の列の本人の因子
        self.assertEqual([(f["name"], f["stars"]) for f in a["parents"][0] if f["type"] == "白"], [("テスト末脚", 2)])
        self.assertEqual([(f["name"], f["stars"]) for f in a["parents"][1] if f["type"] == "白"], [("テスト直線", 3)])
        self.assertEqual(a["parent_note"], "")

    def test_missing_parent_and_free_text(self):
        inds = {i["label"]: i for i in factor_plan.parse_sheet_text(sheet_csv(), "tab")}
        b = inds["B｜みな｜賢3芝3"]
        self.assertIsNone(b["rental"])
        self.assertIn("親1 が空欄", b["parent_note"])
        self.assertIn("無い個体", b["parent_note"])
        free = [f for f in b["own"] if f["name"] == "テスト新スキル"]
        self.assertEqual(len(free), 1)
        self.assertEqual((free[0]["type"], free[0]["stars"]), ("白", 2))
        self.assertIn(("テスト記念", "レース", 2), {(f["name"], f["type"], f["stars"]) for f in b["own"]})
        self.assertFalse(inds["C｜ゆう｜速1"]["rental"])

    def test_extra_title_rows(self):
        plain = factor_plan.parse_sheet_text(sheet_csv(), "tab")
        shifted = factor_plan.parse_sheet_text(sheet_csv(title_rows=3), "tab")
        self.assertEqual([(i["label"], len(i["own"])) for i in plain], [(i["label"], len(i["own"])) for i in shifted])

    def test_not_a_sheet_stops(self):
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.parse_sheet_text("a,b,c\n1,2,3\n", "tab")

    def test_export_url(self):
        url = factor_plan.export_url("https://docs.google.com/spreadsheets/d/AbC-123_x/edit#gid=456")
        self.assertEqual(url, "https://docs.google.com/spreadsheets/d/AbC-123_x/export?format=csv&gid=456")
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.export_url("https://docs.google.com/spreadsheets/d/AbC/edit")
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.export_url("https://example.com/")

    def test_fetch_sheet_uses_local_config_and_fetcher(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, factor_plan.SHEET_CONFIG), "w", encoding="utf-8") as f:
                json.dump({"tabs": [{"name": "チャンミ 先行", "url": "https://docs.google.com/spreadsheets/d/X/edit#gid=1"}]}, f)
            asked = []
            info = factor_plan.cmd_fetch_sheet(root, fetcher=lambda u: asked.append(u) or sheet_csv(), today=date(2026, 12, 15))
            self.assertEqual(asked, ["https://docs.google.com/spreadsheets/d/X/export?format=csv&gid=1"])
            self.assertEqual(info["tabs"][0]["individuals"], 4)
            self.assertTrue(os.path.exists(os.path.join(root, factor_plan.SHEET_DIR, "チャンミ_先行.csv")))

    def test_stale_note(self):
        today = date(2026, 12, 15)
        self.assertEqual(factor_plan.stale_note("2026-12-10", today, 30), "")
        self.assertIn("古い", factor_plan.stale_note("2026-10-01", today, 30))
        self.assertEqual(factor_plan.stale_note("", today, 30), "確認日なし")


class InventoryAndRequirementTest(unittest.TestCase):
    """自分の因子と要件の読み方。"""

    def test_inventory_groups_positions(self):
        inds = factor_plan.parse_inventory_text(INVENTORY, "my.csv")
        self.assertEqual([i["key"] for i in inds], ["my.csv:me-1", "my.csv:me-2"])
        me1 = inds[0]
        self.assertEqual([f["name"] for f in me1["own"]], ["テスト直線"])
        self.assertEqual([f["name"] for f in me1["parents"][0]], ["テスト末脚"])
        self.assertEqual(me1["parents"][1][0]["type"], "緑")
        self.assertIn("親1 の行が無い", inds[1]["parent_note"])

    def test_requirements_md_prefers_added_seconds(self):
        md = "\n".join([
            "# 因子化要件", "",
            "| スキル名 | Pt | 点数 | 組に足したときに縮む秒数 | 区分 |",
            "|---|---|---|---|---|",
            "| テスト末脚 | 120 | 0.20 | 0.15 | デッキの一覧に無い |",
            "| テスト直線 |  | 0.10 |  | 予算に入らなかった |",
            "| テスト未計測 |  | 未計測 |  |  |",
            "",
        ])
        reqs = factor_plan.parse_requirements_md(md)
        self.assertEqual([(r["skill"], r["score"]) for r in reqs],
                         [("テスト末脚", 0.15), ("テスト直線", 0.10), ("テスト未計測", None)])

    def test_requirements_csv(self):
        reqs = factor_plan.parse_requirements_csv("スキル,点数\nテスト末脚,0.2\n")
        self.assertEqual(reqs[0]["score"], 0.2)
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.parse_requirements_csv("名前,値\na,1\n")
        # 「育成で取れる」の列が無い CSV では、印のキーを持たない（deck_csv だけで決まる）
        self.assertNotIn("own_source", reqs[0])

    def test_requirements_csv_deck_column(self):
        # 技能試験の全スキルの点（見る用さんのシートの「技能試験」の点）。前提の編成（サポカ6枚・育成ウマ娘・シナリオ）で取れるものに ○
        text = ("スキル,点数,点数の出どころ,育成で取れる\n"
                "テスト末脚,120,見る用さんのシート（技能試験）,\n"
                "テスト直線,95,見る用さんのシート（技能試験）,○\n"
                "テスト未計測,,見る用さんのシート（技能試験）,×\n")
        reqs = factor_plan.parse_requirements_csv(text)
        self.assertEqual([(r["skill"], r["score"], r["own_source"]) for r in reqs],
                         [("テスト末脚", 120.0, False), ("テスト直線", 95.0, True), ("テスト未計測", None, False)])
        # 前の列の名前「デッキ」も読む
        old = factor_plan.parse_requirements_csv("スキル,点数,デッキ\nテスト直線,95,○\n")
        self.assertTrue(old[0]["own_source"])


class RunTest(unittest.TestCase):
    """サポカの点数とレンタルの差分（run を通して）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.root = self.tmp.name
        os.makedirs(os.path.join(root, "inventory", "server-sheet"))
        with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
            f.write(INVENTORY)
        with io.open(os.path.join(root, "inventory", "server-sheet", "tab.csv"), "w", encoding="utf-8") as f:
            f.write(sheet_csv())
        # デッキで取れるスキル（出どころのある行）に「テスト固有」を入れておき、サポカ提案の点数からだけ外れることを確かめる
        with io.open(os.path.join(root, "deck.csv"), "w", encoding="utf-8") as f:
            f.write('"kind","id","value","name","source","hintLevel","requiredSp"\n'
                    '"support","30003","slot1","[試験服]テストカード3","","",""\n'
                    '"skill","1","1:3:","テスト固有","シナリオ","3","100"\n')
        self.config = {
            "requirements": [{"skill": "テスト末脚", "score": 0.3}, {"skill": "テスト直線", "score": 0.2},
                             {"skill": "テスト新スキル", "score": 0.1}, {"skill": "テスト固有", "score": 0.5},
                             {"skill": "テスト未計測", "score": None}],
            "deck_csv": "deck.csv",
            "inventory": ["inventory/my.csv"],
            "server_sheets": ["inventory/server-sheet/tab.csv"],
            "parent_a": "my.csv:me-1",
            "owned_cards": {"30001": 0},
            "today": "2026-12-15",
            # 式の確かめは相性アビリティなし（既定は全枠あり。既定の動きは AbilityDefaultTest）
            "ability": False,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def _me1(self, result):
        """1人目の親（me-1）の個体。"""
        prep = factor_plan.prepare(self.config, self.root, cards=CARDS)
        return prep["parent_a"]

    def test_card_scores(self):
        result = factor_plan.run(self.config, self.root, cards=CARDS)
        sres = result["scenarios"][0]
        skipped = {s["skill"]: s["reason"] for s in result["skipped"]}
        # デッキで取れる（予算外）スキルは外さず、印を付けて継承率の表に入れる
        self.assertNotIn("テスト固有", skipped)
        deck_flags = {r["skill"]: r["deck"] for r in result["requirements"]}
        self.assertTrue(deck_flags["テスト固有"])
        self.assertFalse(deck_flags["テスト末脚"])
        self.assertIn(factor_plan.skill_key("テスト固有"), sres["table"])
        self.assertIn("未計測", skipped["テスト未計測"])
        table = sres["table"]
        # 今の組（me-1 だけ）: テスト末脚は祖1 白★1、テスト直線は親1 白★2、テスト新スキルは無し
        miss_a = (1 - 0.03) ** 2
        miss_b = (1 - 0.06) ** 2
        self.assertAlmostEqual(table[factor_plan.skill_key("テスト末脚")]["p_miss"], miss_a)
        self.assertAlmostEqual(table[factor_plan.skill_key("テスト直線")]["p_miss"], miss_b)
        self.assertEqual(table[factor_plan.skill_key("テスト新スキル")]["p_miss"], 1.0)
        cards = {c["card_id"]: c for c in sres["cards"]}
        # 持っているカード1は凸0（テスト末脚だけ）で数える
        self.assertEqual(cards["30001"]["limit_break"], 0)
        self.assertTrue(cards["30001"]["owned"])
        self.assertAlmostEqual(cards["30001"]["score"], miss_a * 0.3)
        self.assertAlmostEqual(cards["30002"]["score"], 1.0 * 0.1)
        self.assertNotIn("30003", cards)
        self.assertEqual([c["card_id"] for c in sres["cards"]], ["30001", "30002"])

    def test_rental_gain(self):
        config = dict(self.config, scenarios=[{"name": "仮", "affinity": {"親2": 100}}])
        result = factor_plan.run(config, self.root, cards=CARDS)
        sres = result["scenarios"][0]
        groups = {r["candidate"]["label"]: r["group"] for r in sres["rentals"]}
        self.assertEqual(groups["A｜ゆう｜速3芝2"], "貸せる")
        self.assertEqual(groups["B｜みな｜賢3芝3"], "貸せるか未確認")
        self.assertEqual(groups["my.csv:me-2".split(":")[1]], "自分の因子")
        self.assertNotIn("C｜ゆう｜速1", groups)  # レンタル FALSE は出さない
        self.assertNotIn("me-1", groups)  # 1人目の親そのものは出さない
        by_label = {r["candidate"]["label"]: r for r in sres["rentals"]}
        a = by_label["A｜ゆう｜速3芝2"]
        # A を入れると: テスト末脚に 親2 白★3（相性 100 で 0.18）と 祖3 白★2（0.06）が加わる。
        # テスト直線に 祖4 白★3（0.09）が加わる。
        before_a = (1 - 0.03) ** 2
        after_a = before_a * (1 - 0.18) ** 2 * (1 - 0.06) ** 2
        before_b = (1 - 0.06) ** 2
        after_b = before_b * (1 - 0.09) ** 2
        expected = 0.3 * (before_a - after_a) + 0.2 * (before_b - after_b)
        # デッキで取れる（予算外）「テスト固有」も、レンタルの点数に入る
        reqs = result["requirements"]
        ra = a["candidate"]
        now = factor_plan.inheritance_table(factor_plan.pair_slots(self._me1(result), None), reqs,
                                            {**{s: 0.0 for s in factor_plan.SLOTS}, "親2": 100.0}, set())
        new = factor_plan.inheritance_table(factor_plan.pair_slots(self._me1(result), ra), reqs,
                                            {**{s: 0.0 for s in factor_plan.SLOTS}, "親2": 100.0}, set())
        k = factor_plan.skill_key("テスト固有")
        expected += 0.5 * (now[k]["p_miss"] - new[k]["p_miss"])
        self.assertAlmostEqual(a["gain"], expected)
        self.assertEqual(a["stale"], "")
        self.assertIn("古い", by_label["B｜みな｜賢3芝3"]["stale"])
        # 候補ごとの相性値を入れると、その候補だけ値が変わる
        config["candidate_affinity"] = {"tab:A｜ゆう｜速3芝2": {"親2": 0}}
        result2 = factor_plan.run(config, self.root, cards=CARDS)
        a2 = {r["candidate"]["label"]: r for r in result2["scenarios"][0]["rentals"]}["A｜ゆう｜速3芝2"]
        self.assertLess(a2["gain"], a["gain"])
        self.assertTrue(a2["affinity_from_candidate"])

    def test_outputs_and_markdown(self):
        config = dict(self.config, hint_level_distribution={"source": "見本", "counts": {"1": 1, "2": 1}})
        result = factor_plan.run(config, self.root, cards=CARDS)
        base = os.path.join(self.root, "out")
        factor_plan.write_outputs(result, base)
        for suffix in (".継承率.csv", ".サポカ.csv", ".レンタル.csv", ".result.json"):
            self.assertTrue(os.path.exists(base + suffix), suffix)
        text = factor_plan.render_markdown(result, config)
        self.assertIn("控えめな値", text)
        self.assertIn("今の組の継承率", text)
        self.assertIn("1.50", text)  # ヒント Lv の期待値
        self.assertLess(text.index("### 今の組の継承率"), text.index("### おすすめのサポカ"))
        self.assertLess(text.index("### おすすめのサポカ"), text.index("### レンタルのおすすめ"))
        self.assertIn("の組の継承率", text)
        # 個体は「○行目」でなく「自分のキャラ名（○○因子）」の形で出る（古い言い方の「在庫」も出ない）
        self.assertNotIn("在庫", text)
        self.assertIn("値が無く 0 にした枠", text)

    def test_unknown_parent_key_stops(self):
        config = dict(self.config, parent_a="my.csv:nobody")
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.run(config, self.root, cards=CARDS)


class ConfirmedGreenTest(unittest.TestCase):
    """親の本人の枠（親1・親2）の緑因子（継承固有）は開始時に確定。祖の緑は抽選のまま。"""

    def slots(self, **placed):
        slots = {s: [] for s in factor_plan.SLOTS}
        for slot, factor in placed.items():
            slots[slot] = [factor]
        return slots

    def test_parent_green_is_confirmed(self):
        key = factor_plan.skill_key("テスト固有")
        for slot in ("親1", "親2"):
            # 相性値が 0 でも、相性アビリティが無くても、確定（p = 1）
            res = factor_plan.skill_inheritance(
                self.slots(**{slot: factor_plan.make_factor("テスト固有", "緑", 3)}), key, {}, set())
            self.assertEqual(res["p_miss"], 0.0)
            self.assertEqual(res["p_any"], 1.0)
            giver = res["givers"][0]
            self.assertTrue(giver["confirmed"])
            self.assertEqual(giver["p"], 1.0)
            self.assertFalse(giver["capped"])

    def test_confirmed_even_with_one_star(self):
        res = factor_plan.skill_inheritance(
            self.slots(親1=factor_plan.make_factor("テスト固有", "緑", 1)), factor_plan.skill_key("テスト固有"), {}, set())
        self.assertEqual(res["p_miss"], 0.0)

    def test_ancestor_green_stays_lottery(self):
        key = factor_plan.skill_key("テスト固有")
        for slot, aff in (("祖1", 10), ("祖2", 0), ("祖3", 0), ("祖4", 20)):
            res = factor_plan.skill_inheritance(
                self.slots(**{slot: factor_plan.make_factor("テスト固有", "緑", 2)}), key, {slot: aff}, set())
            p = 0.10 * (100 + aff) / 100
            self.assertAlmostEqual(res["p_miss"], (1 - p) ** 2, msg=slot)
            self.assertFalse(res["givers"][0]["confirmed"])

    def test_parent_non_green_stays_lottery(self):
        # 親の枠でも白・赤は抽選のまま
        res = factor_plan.skill_inheritance(
            self.slots(親2=factor_plan.make_factor("テスト末脚", "白", 3)), factor_plan.skill_key("テスト末脚"), {"親2": 10}, set())
        self.assertAlmostEqual(res["p_miss"], (1 - 0.09 * 1.1) ** 2)
        self.assertFalse(res["givers"][0]["confirmed"])

    def test_confirmed_plus_ancestor_gives_certain(self):
        # 親1 の緑が確定なら、祖の緑が重なっても継承できない確率は 0
        slots = self.slots(親1=factor_plan.make_factor("テスト固有", "緑", 2))
        slots["祖3"] = [factor_plan.make_factor("テスト固有", "緑", 3)]
        res = factor_plan.skill_inheritance(slots, factor_plan.skill_key("テスト固有"), {}, set())
        self.assertEqual(res["p_miss"], 0.0)
        self.assertEqual([g["confirmed"] for g in res["givers"]], [True, False])

    def test_givers_text_marks_confirmed(self):
        res = factor_plan.skill_inheritance(
            self.slots(親1=factor_plan.make_factor("テスト固有", "緑", 3)), factor_plan.skill_key("テスト固有"), {}, set())
        text = factor_plan._givers_text(res["givers"])
        self.assertIn("親1 緑★3", text)
        self.assertIn("開始時に確定", text)
        ancestor = factor_plan.skill_inheritance(
            self.slots(祖1=factor_plan.make_factor("テスト固有", "緑", 3)), factor_plan.skill_key("テスト固有"), {}, set())
        self.assertNotIn("確定", factor_plan._givers_text(ancestor["givers"]))

    def test_inherit_requirement_matches_green_inventory_key(self):
        # 因子化要件の「（継承）」付き（全角括弧・半角括弧）と、自分の因子の緑因子の名前が同じキーになる
        green = factor_plan.skill_key("テスト固有")
        for req in ("テスト固有（継承）", "テスト固有(継承)", "テスト固有 （継承）", "テスト固有"):
            self.assertEqual(factor_plan.skill_key(req), green, req)
        # 実際に要件→継承率の表に結びつく
        slots = self.slots(親2=factor_plan.make_factor("テスト固有", "緑", 2))
        table = factor_plan.inheritance_table(slots, [{"key": factor_plan.skill_key("テスト固有（継承）")}], {}, set())
        self.assertEqual(table[green]["p_miss"], 0.0)

    def test_run_and_markdown_show_confirmed(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(INVENTORY)
            config = {
                "requirements": [{"skill": "テスト固有（継承）", "score": 0.5}, {"skill": "テスト末脚", "score": 0.3}],
                "inventory": ["inventory/my.csv"], "parent_a": "my.csv:me-1", "suggest_cards": False,
                "hint_level_distribution": {"counts": {"1": 1, "2": 1}}, "today": "2026-12-16",
                "ability": False,
            }
            # me-1 の親2 の位置の緑（テスト固有★3）は me-1 の親（＝祖枠）なので抽選のまま
            result = factor_plan.run(config, root, cards=[])
            sres = result["scenarios"][0]
            k = factor_plan.skill_key("テスト固有")
            self.assertAlmostEqual(sres["table"][k]["p_miss"], (1 - 0.15) ** 2)
            # me-2 を2人目の親にして、本人の因子を緑★3 に差し替えると確定になる
            inds = factor_plan.parse_inventory_text(INVENTORY, "my.csv")
            me1, me2 = inds[0], inds[1]
            me2["own"] = [factor_plan.make_factor("テスト固有", "緑", 3)]
            table = factor_plan.inheritance_table(factor_plan.pair_slots(me1, me2), result["requirements"], {}, set())
            self.assertEqual(table[k]["p_miss"], 0.0)
            # 表示: 冒頭の説明と、与える実体の欄
            result["scenarios"][0]["table"] = table
            text = factor_plan.render_markdown(result, config)
            self.assertIn("緑（継承固有）は抽選でなく育成開始時に確定", text)
            self.assertIn("親2 緑★3（開始時に確定・ヒント Lv3）", text)
            self.assertIn("親の緑は開始時に Lv＝★で確定", text)
            base = os.path.join(root, "out")
            factor_plan.write_outputs(result, base)
            with io.open(base + ".継承率.csv", encoding="utf-8") as f:
                self.assertIn("開始時に確定", f.read())


class InheritEvoTest(unittest.TestCase):
    """継承進化固有: 持ち主の衣装を親（育成ウマ娘の直下の2人）に置けば取れ、祖なら継承固有。"""

    def slots(self, **placed):
        slots = {s: [] for s in factor_plan.SLOTS}
        for slot, factor in placed.items():
            slots[slot] = [factor]
        return slots

    def test_skill_key_separates_evo_row(self):
        self.assertEqual(factor_plan.skill_key("テスト固有（継承進化）"), "テスト固有" + factor_plan.INHERIT_EVO_KEY)
        self.assertEqual(factor_plan.skill_key("テスト固有(継承進化)"), "テスト固有" + factor_plan.INHERIT_EVO_KEY)
        self.assertEqual(factor_plan.skill_key("テスト固有（継承）"), "テスト固有")

    def test_parent_gives_evo_not_inherit(self):
        slots = self.slots(親2=factor_plan.make_factor("テスト固有", "緑", 2))
        reqs = [{"key": factor_plan.skill_key("テスト固有（継承）"), "evo_on_parent": True},
                {"key": factor_plan.skill_key("テスト固有（継承進化）")}]
        table = factor_plan.inheritance_table(slots, reqs, {}, set())
        evo = table[reqs[1]["key"]]
        inh = table[reqs[0]["key"]]
        self.assertEqual(evo["p_any"], 1.0)
        self.assertTrue(evo["givers"][0]["evo"])
        # 親からは継承固有は来ない（どちらか1つ）
        self.assertEqual(inh["p_any"], 0.0)
        self.assertIn("継承進化固有の方になる", factor_plan._givers_text(inh["givers"]))
        self.assertIn("継承進化固有", factor_plan._givers_text(evo["givers"]))

    def test_ancestor_gives_inherit_by_lottery(self):
        slots = self.slots(祖3=factor_plan.make_factor("テスト固有", "緑", 3))
        reqs = [{"key": factor_plan.skill_key("テスト固有（継承）"), "evo_on_parent": True},
                {"key": factor_plan.skill_key("テスト固有（継承進化）")}]
        table = factor_plan.inheritance_table(slots, reqs, {}, set())
        self.assertAlmostEqual(table[reqs[0]["key"]]["p_miss"], (1 - 0.15) ** 2)
        self.assertEqual(table[reqs[1]["key"]]["p_any"], 0.0)
        self.assertEqual(table[reqs[1]["key"]]["givers"], [])

    def test_without_evo_parent_green_stays_inherit(self):
        # 継承進化固有が無いスキルは、親の緑のまま継承固有（確定）
        slots = self.slots(親1=factor_plan.make_factor("テスト固有", "緑", 1))
        table = factor_plan.inheritance_table(slots, [{"key": factor_plan.skill_key("テスト固有（継承）")}], {}, set())
        self.assertEqual(table["テスト固有"]["p_any"], 1.0)

    def test_run_marks_evo_from_config(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(INVENTORY)
            config = {"requirements": [{"skill": "テスト固有（継承）", "score": 0.5},
                                       {"skill": "テスト固有（継承進化）", "score": 0.9}],
                      "inventory": ["inventory/my.csv"], "parent_a": "my.csv:me-1", "suggest_cards": False,
                      "inherit_evo_names": ["テスト固有"], "today": "2026-12-19"}
            result = factor_plan.run(config, root, cards=[])
            req = [r for r in result["requirements"] if r["key"] == "テスト固有"][0]
            self.assertTrue(req["evo_on_parent"])
            # me-1 の位置「親2」の緑は、組では祖4（祖）なので継承固有の抽選のまま・継承進化固有は来ない
            t = result["scenarios"][0]["table"]
            self.assertLess(t["テスト固有"]["p_miss"], 1.0)
            self.assertEqual(t["テスト固有" + factor_plan.INHERIT_EVO_KEY]["p_any"], 0.0)

    def test_run_without_data_notes(self):
        with tempfile.TemporaryDirectory() as root:
            config = {"requirements": [{"skill": "テスト末脚", "score": 0.3}], "suggest_cards": False, "today": "2026-12-19"}
            result = factor_plan.run(config, root, cards=[])
            self.assertIn("継承進化固有がある緑因子を見分けていない", result["evo_note"])


class AptitudeInPlanTest(unittest.TestCase):
    """factor_plan の入力の aptitude で、組のまま適性（S になる確率）を出す。"""

    def test_run_with_aptitude(self):
        inv = "\n".join([
            "個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ",
            "a,テストウマA,本人,,赤,長距離,3,自分,,,,2026-12-19,,",
            "a,テストウマA,親1,テストウマX,赤,長距離,3,自分,,,,2026-12-19,,",
            "a,テストウマA,親2,テストウマY,遺伝子,長距離,2,自分,,,,2026-12-19,,",
        ]) + "\n"
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(inv)
            config = {"requirements": [{"skill": "テスト末脚", "score": 0.3}], "inventory": ["inventory/my.csv"],
                      "parent_a": "my.csv:a", "suggest_cards": False, "today": "2026-12-19", "inherit_evo_names": [],
                      "ability": False, "aptitude": {"initial": {"長距離": "B", "芝": "A"}, "values": {"長距離": 0.4}}}
            result = factor_plan.run(config, root, cards=[])
            ap = result["scenarios"][0]["aptitude"]
            r = ap["outcome"]["categories"]["長距離"]
            # 赤★6 → B から 2 段で A（確定）。親1 赤★3（5%）・祖1 赤★3（5%）・祖2 遺伝子★2（3%）が各回に発動しうる
            self.assertEqual(r["after_stars"], "A")
            miss = (1 - 0.05) * (1 - 0.05) * (1 - 0.03)
            self.assertAlmostEqual(r["p_s"], 1 - miss ** 2)
            self.assertAlmostEqual(ap["values"][0]["expected"], 0.4 * r["p_s"])
            text = factor_plan.render_markdown(result, config)
            self.assertIn("今の組の適性", text)
            self.assertIn("S になる確率", text)



class ExamAllSkillsTest(unittest.TestCase):
    """技能試験: 全スキルの点の CSV だけで、親なしの個体の点数が出る。育成で取れるスキルは点数にしない（2026-12-17）。"""

    def test_deck_column_and_individual_scores(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(INVENTORY)
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト末脚,120,見る用さんのシート（技能試験）,\n"
                        "テスト直線,95,見る用さんのシート（技能試験）,○\n")
            config = {"requirements": "exam.csv", "inventory": ["inventory/my.csv"],
                      "suggest_cards": False, "today": "2026-12-17", "ability": False}
            result = factor_plan.run(config, root, cards=[])
            # 育成で取れる「テスト直線」は点数にせず、外した理由つきで残す
            self.assertEqual([r["skill"] for r in result["requirements"]], ["テスト末脚"])
            skipped = {s["skill"]: s["reason"] for s in result["skipped"]}
            self.assertEqual(skipped["テスト直線"], factor_plan.OWN_SOURCE_REASON)
            sres = result["scenarios"][0]
            # 親を決めないと、レンタルの欄が「その個体だけを親にしたときの点数」になる
            self.assertEqual(sres["cards"], [])
            gains = {r["candidate"]["key"]: r["gain"] for r in sres["rentals"]}
            self.assertIn("my.csv:me-1", gains)
            # me-1 は テスト末脚を祖1 白★1（0.03）で持つ（相性値0）。テスト直線（親1 白★2）は点数に入らない
            expected = 120 * (1 - (1 - 0.03) ** 2)
            self.assertAlmostEqual(gains["my.csv:me-1"], expected)


# 金と下位の白（umasim の skill_data と同じく、同じ group で ◎＝末尾1・○＝末尾2・金＝末尾1 か 4）
GOLD_SKILLS = [
    {"id": "900331", "name": "テスト金", "rarity": "rare", "group": 90033},
    {"id": "900332", "name": "テスト末脚", "rarity": "normal", "group": 90033},
    {"id": "900011", "name": "テスト直線◎", "rarity": "normal", "group": 90001},
    {"id": "900012", "name": "テスト直線", "rarity": "normal", "group": 90001},
    {"id": "900014", "name": "テスト直線の鬼", "rarity": "rare", "group": 90001},
    {"id": "900051", "name": "テスト下位なし金", "rarity": "rare", "group": 90005},
]
GOLD_CARDS = [
    {"id": 31001, "name": "[試験服]金カード", "type": "スピード", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト金"]}]},
    {"id": 31002, "name": "[試験服]金と下位カード", "type": "賢さ", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト金", "テスト末脚"]}]},
    {"id": 31003, "name": "[試験服]鬼カード", "type": "根性", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト直線の鬼", "テスト下位なし金"]}]},
]


class GoldLowerCardTest(unittest.TestCase):
    """サポカ提案: 金のヒントは直接の下位の白として数える。金の行は因子の点数にしない（2026-12-17）。"""

    def test_gold_lower_map(self):
        lower = factor_plan.gold_lower_map(GOLD_SKILLS)
        # ◎ があれば ◎（id がいちばん小さい白）、下位の白が無い金は入れない
        self.assertEqual(lower, {"テスト金": "テスト末脚", "テスト直線の鬼": "テスト直線◎"})

    def _run(self, extra):
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト末脚,120,見る用さんのシート（技能試験）,\n"
                        "テスト金,500,見る用さんのシート（技能試験）,\n"
                        "テスト直線,95,見る用さんのシート（技能試験）,○\n")
            config = dict({"requirements": "exam.csv", "today": "2026-12-17"}, **extra)
            return factor_plan.run(config, root, cards=GOLD_CARDS, skills=GOLD_SKILLS)

    def test_exam_card_suggestion(self):
        result = self._run({"top": 10})
        # 金の行は継承できないので点数にしない。前提の編成で取れる行（○）も外す
        self.assertEqual([r["skill"] for r in result["requirements"]], ["テスト末脚"])
        skipped = {s["skill"]: s["reason"] for s in result["skipped"]}
        self.assertEqual(skipped["テスト金"], factor_plan.GOLD_REASON)
        cards = {c["name"]: c for c in result["scenarios"][0]["cards"]}
        # 親なしなので P_miss = 1。金カードは下位「テスト末脚」の分（120）
        self.assertAlmostEqual(cards["[試験服]金カード"]["score"], 120)
        self.assertEqual(cards["[試験服]金カード"]["matched"][0]["via"], "テスト金")
        # 金と下位を両方持つカードは1回だけ数え、下位そのものを残す
        both = cards["[試験服]金と下位カード"]
        self.assertAlmostEqual(both["score"], 120)
        self.assertEqual([(m["skill"], m["via"]) for m in both["matched"]], [("テスト末脚", "")])
        # 鬼カードの下位（テスト直線◎）は要件に無いので並ばない
        self.assertNotIn("[試験服]鬼カード", cards)
        md = factor_plan.render_markdown(result, {})
        self.assertIn("テスト金→テスト末脚（120）", md)

    def test_weight_and_type_filter(self):
        result = self._run({"gold_lower_weight": 2, "card_types": ["スピード"]})
        cards = result["scenarios"][0]["cards"]
        # タイプで絞ると、スピードの金カードだけ。重み 2 で 240
        self.assertEqual([c["name"] for c in cards], ["[試験服]金カード"])
        self.assertAlmostEqual(cards[0]["score"], 240)


class StarScoreTest(unittest.TestCase):
    """因子（個体）の点数 = Σ 点数 × ★（ユーザーの因子 Bot と同じ式。2026-12-17）。"""

    def test_star_scores(self):
        inventory = INVENTORY + "me-3,テストウマO,本人,,シナリオ,テストシナリオ,3,自分,,,,2026-12-03,,\n"
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(inventory)
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト直線,120,見る用さんのシート（技能試験）,\n"
                        "テスト末脚,80,見る用さんのシート（技能試験）,\n"
                        "テスト固有,500,見る用さんのシート（技能試験）,\n"
                        "テスト新スキル,60,見る用さんのシート（技能試験）,○\n"
                        "テストシナリオ,288,見る用さんのシート（技能試験）,\n")
            config = {"requirements": "exam.csv", "inventory": ["inventory/my.csv"], "suggest_cards": False,
                      "today": "2026-12-17"}
            result = factor_plan.run(config, root, cards=[])
            scores = {r["candidate"]["key"]: r for r in result["star_scores"]}
            # me-1: 本人 テスト直線★2（240）＋祖 テスト末脚★1（80）。祖の緑（テスト固有）は数えない
            self.assertAlmostEqual(scores["my.csv:me-1"]["score"], 320)
            self.assertAlmostEqual(scores["my.csv:me-1"]["own_score"], 240)
            # me-2: 前提の編成で取れる（○）テスト新スキルは点数にしない
            self.assertAlmostEqual(scores["my.csv:me-2"]["score"], 0)
            # me-3: シナリオ因子の★3は4として数える（288 × 4）
            self.assertAlmostEqual(scores["my.csv:me-3"]["score"], 1152)
            self.assertEqual(result["star_scores"][0]["candidate"]["key"], "my.csv:me-3")
            md = factor_plan.render_markdown(result, config)
            self.assertIn("因子（個体）の点数（★で数える）", md)
            base = os.path.join(root, "out")
            factor_plan.write_outputs(result, base)
            with io.open(base + ".因子の点数.csv", encoding="utf-8") as f:
                self.assertIn("本人 テストシナリオ★3=1152", f.read())


class ScenarioRowTest(unittest.TestCase):
    """CSV の「シナリオ因子」の行は、名前ごとの行が無いシナリオ因子の点数になる。"""

    def test_scenario_row(self):
        inventory = INVENTORY + ("me-3,テストウマO,本人,,シナリオ,テスト別シナリオ,3,自分,,,,2026-12-03,,\n"
                                 "me-3,テストウマO,親1,テストウマX,シナリオ,テスト別シナリオ,1,自分,,,,2026-12-03,,\n")
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(inventory)
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト直線,120,見る用さんのシート（技能試験）,\n"
                        "シナリオ因子,288,因子 Bot の表と同じ,\n")
            config = {"requirements": "exam.csv", "inventory": ["inventory/my.csv"], "suggest_cards": False,
                      "today": "2026-12-17"}
            result = factor_plan.run(config, root, cards=[])
            # 「シナリオ因子」の行は要件（継承率の表）には入らない
            self.assertEqual([r["skill"] for r in result["requirements"]], ["テスト直線"])
            scores = {r["candidate"]["key"]: r for r in result["star_scores"]}
            # 本人★3 → 288 × 4、祖★1 → 288 × 1
            self.assertAlmostEqual(scores["my.csv:me-3"]["score"], 288 * 5)
            self.assertAlmostEqual(scores["my.csv:me-3"]["own_score"], 288 * 4)
            self.assertIn("シナリオ因子は 288 点", factor_plan.render_markdown(result, config))


FARM_CARDS = [
    {"id": 32001, "name": "[試験服]周回A", "type": "スピード", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト末脚", "テスト直線"]}]},
    {"id": 32002, "name": "[試験服]周回B", "type": "賢さ", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト末脚", "テスト新スキル"]}]},
    {"id": 32003, "name": "[試験服]周回C", "type": "根性", "rarity_label": "SR",
     "levels": [{"limit_break": 4, "hint_skills": ["テスト金"]}]},
    {"id": 32004, "name": "[試験服]周回D", "type": "パワー", "rarity_label": "SSR",
     "levels": [{"limit_break": 4, "hint_skills": ["関係ないスキル"]}]},
]
FARM_CHARAS = [
    {"name": "[テスト]ウマP", "variants": [{"rarity": 3, "rank": 1, "skills": ["テスト末脚"]},
                                           {"rarity": 3, "rank": 5, "skills": ["テスト末脚", "テスト新スキル"]}]},
    {"name": "[テスト]ウマQ", "variants": [{"rarity": 3, "rank": 5, "skills": ["テスト末脚"]}]},
]


class FarmPlanTest(unittest.TestCase):
    """因子周回の使えそうなサポカ（1枚ずつの値の上位）と育成ウマ娘の案。白因子が付く確率は ○20%・◎25%・金40%、親祖1人につき ×1.1（2026-12-17）。"""

    def _run(self, farm, cards=FARM_CARDS, inventory=False):
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト末脚,100,見る用さんのシート（技能試験）,\n"
                        "テスト直線,30,見る用さんのシート（技能試験）,\n"
                        "テスト新スキル,50,見る用さんのシート（技能試験）,\n")
            config = {"requirements": "exam.csv", "suggest_cards": False, "farm": farm, "today": "2026-12-17"}
            if inventory:
                os.makedirs(os.path.join(root, "inventory"))
                with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                    f.write(INVENTORY)
                config["inventory"] = ["inventory/my.csv"]
            return factor_plan.run(config, root, cards=cards, skills=GOLD_SKILLS, charas=FARM_CHARAS)

    def test_lineage_map(self):
        lineage = factor_plan.lineage_map(GOLD_SKILLS)
        self.assertEqual(lineage["テスト直線◎"], ("テスト直線", "◎"))
        self.assertEqual(lineage["テスト直線"], ("テスト直線", "白"))
        self.assertEqual(lineage["テスト直線の鬼"], ("テスト直線", "金"))
        self.assertEqual(lineage["テスト金"], ("テスト末脚", "金"))
        self.assertNotIn("テスト下位なし金", lineage)

    def test_cards_ranked_by_value_alone(self):
        result = self._run({"top": 10})
        farm = result["scenarios"][0]["farm"]
        # 親なしなので値 = 点数 × 因子が付く確率。1枚ずつの値:
        #   A: 末脚 100×20% ＋ 直線（◎のある系統）30×25% ＝ 27.5、C: 金で末脚の系統 100×40% ＝ 40、B: 末脚 20 ＋ 新スキル 50×20% ＝ 30。D は点数の付く系統なし
        self.assertEqual([e["name"] for e in farm["cards"]], ["[試験服]周回C", "[試験服]周回B", "[試験服]周回A"])
        self.assertEqual([round(e["value"], 9) for e in farm["cards"]], [40, 30, 27.5])
        self.assertEqual(farm["cards"][0]["new"][0]["via"], "テスト金")
        self.assertNotIn("picks", farm)

    def test_cards_top_limit_and_owned_only(self):
        farm = self._run({"top_cards": 2})["scenarios"][0]["farm"]
        self.assertEqual(len(farm["cards"]), 2)
        self.assertEqual(farm["cards_total"], 3)
        self.assertEqual(farm["top_cards"], 2)
        # 古い入力の size・fixed は無視する（止まらない）
        farm = self._run({"size": 6, "fixed": ["[試験服]周回A"]})["scenarios"][0]["farm"]
        self.assertEqual(len(farm["cards"]), 3)

    def test_default_is_top_30(self):
        cards = [{"id": 33000 + i, "name": "[試験服]多数%02d" % i, "type": "賢さ", "rarity_label": "SSR",
                  "levels": [{"limit_break": 4, "hint_skills": ["テスト末脚"]}]} for i in range(40)]
        farm = self._run({"top": 10}, cards=cards)["scenarios"][0]["farm"]
        self.assertEqual(len(farm["cards"]), 30)
        self.assertEqual(farm["cards_total"], 40)

    def test_chara_value_alone(self):
        farm = self._run({"top": 10})["scenarios"][0]["farm"]
        # ウマP は覚醒Lv5 の所持スキル（末脚＋新スキル）だけで 100×20% ＋ 50×20% ＝ 30、ウマQ は末脚だけで 20
        self.assertEqual([(c["name"], round(c["gain"], 9)) for c in farm["charas"]],
                         [("[テスト]ウマP", 30), ("[テスト]ウマQ", 20)])

    def test_double_circle_needs_base(self):
        cards = FARM_CARDS + [{"id": 32005, "name": "[試験服]周回E", "type": "スタミナ", "rarity_label": "SSR",
                               "levels": [{"limit_break": 4, "hint_skills": ["テスト直線◎"]}]},
                              {"id": 32006, "name": "[試験服]周回F", "type": "スタミナ", "rarity_label": "SSR",
                               "levels": [{"limit_break": 4, "hint_skills": ["テスト直線", "テスト直線◎"]}]}]
        farm = self._run({"top": 10}, cards=cards)["scenarios"][0]["farm"]
        names = [e["name"] for e in farm["cards"]]
        # ◎だけでは取れない（○が要る）ので E は値 0 で出ない。○と◎を両方持つ F は直線の系統が 25%（30×25%＝7.5）
        self.assertNotIn("[試験服]周回E", names)
        self.assertAlmostEqual(dict((e["name"], e["value"]) for e in farm["cards"])["[試験服]周回F"], 30 * 0.25)

    def test_ancestor_bonus(self):
        # 周回の親に me-1（本人 テスト直線・祖 テスト末脚）を入れると、両方の系統が ×1.1
        result = self._run({"parents": ["my.csv:me-1"]}, inventory=True)
        farm = result["scenarios"][0]["farm"]
        a = [e for e in farm["cards"] if e["name"] == "[試験服]周回A"][0]
        self.assertAlmostEqual(a["value"], (100 * 0.2 + 30 * 0.25) * 1.1)
        self.assertTrue(farm["ancestors_used"])

    def test_markdown_is_top_cards_table_without_id(self):
        result = self._run({"top": 10})
        text = factor_plan.render_markdown(result, {})
        self.assertIn("因子周回で使えそうなサポカ", text)
        self.assertIn("| サポカ | タイプ | 値 | 取れる狙いのヒント |", text)
        self.assertNotIn("因子周回のデッキの案", text)
        for cid in ("32001", "32002", "32003"):
            self.assertNotIn(cid, text)  # 人が見る Markdown にサポカの ID は出さない
        # 表の行の数 ＝ 値の出るカード（A・B・C）
        table = [l for l in text.splitlines() if l.startswith("| [試験服]周回")]
        self.assertEqual(len(table), 3)

    def test_csv_keeps_machine_columns(self):
        with tempfile.TemporaryDirectory() as root:
            result = self._run({"top": 10})
            base = os.path.join(root, "x")
            factor_plan.write_outputs(result, base)
            with io.open(base + ".周回.csv", encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0][:7], ["相性値の前提", "欄", "順", "サポカID・育成ウマ娘", "名前", "タイプ", "値"])
            self.assertEqual(rows[1][3], "32003")  # 機械向けの列には ID を残す


class FarmFirstTest(unittest.TestCase):
    """周回のサポカは因子要件だけで最初に出し（farm コマンド）、親の組を決めたらその組に合わせて出し直す（2026-12-20）。"""

    def _run(self, config):
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト末脚,100,見る用さんのシート（技能試験）,\n"
                        "テスト直線,30,見る用さんのシート（技能試験）,\n"
                        "テスト新スキル,50,見る用さんのシート（技能試験）,\n")
            if config.get("inventory"):
                os.makedirs(os.path.join(root, "inventory"))
                with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                    f.write(INVENTORY)
            config = dict({"requirements": "exam.csv", "today": "2026-12-20"}, **config)
            return factor_plan.run(factor_plan.farm_config(config), root, cards=FARM_CARDS, skills=GOLD_SKILLS,
                                   charas=FARM_CHARAS)

    def test_farm_config_without_inventory(self):
        conf = factor_plan.farm_config({"requirements": "x.csv", "suggest_cards": True,
                                        "scenarios": [{"name": "甲", "affinity": {}}, {"name": "乙", "affinity": {}}]})
        self.assertTrue(conf["farm"])
        self.assertFalse(conf["suggest_cards"])
        self.assertEqual(conf["inventory"], [])
        # 親が無いと相性値の前提によらないので、前提は1つだけ
        self.assertEqual([s["name"] for s in conf["scenarios"]], ["甲"])
        # 周回の指定は残す
        self.assertEqual(factor_plan.farm_config({"farm": {"top_cards": 5}})["farm"], {"top_cards": 5})

    def test_first_output_before_parents(self):
        result = self._run({})
        self.assertEqual(len(result["scenarios"]), 1)
        farm = result["scenarios"][0]["farm"]
        self.assertEqual([round(e["value"], 9) for e in farm["cards"]], [40, 30, 27.5])
        self.assertEqual(result["scenarios"][0]["cards"], [])
        text = factor_plan.render_farm_markdown(result)
        self.assertIn("親の組を決める前の案", text)
        self.assertIn("| サポカ | タイプ | 値 | 取れる狙いのヒント |", text)
        self.assertNotIn("継承率", text.replace("因子を貼ってもらって", ""))
        self.assertNotIn("32003", text)

    def test_values_follow_the_parent_pair(self):
        before = dict((e["name"], e["value"]) for e in self._run({})["scenarios"][0]["farm"]["cards"])
        result = self._run({"inventory": ["inventory/my.csv"], "parent_a": "my.csv:me-1"})
        after = dict((e["name"], e["value"]) for e in result["scenarios"][0]["farm"]["cards"])
        # me-1 は本人 直線★2・祖1 末脚★1。継承できる分だけ、末脚・直線を取れるカードの値が下がる
        miss_line = (1 - 0.06 * 1.1) ** 2
        miss_kick = (1 - 0.03 * 1.1) ** 2
        self.assertAlmostEqual(after["[試験服]周回A"], 100 * 0.2 * miss_kick + 30 * 0.25 * miss_line)
        self.assertLess(after["[試験服]周回C"], before["[試験服]周回C"])
        text = factor_plan.render_farm_markdown(result)
        self.assertIn("1人目の親", text)
        self.assertIn("2人目の親を決めたら出し直す", text)
        # run の報告の周回の節にも、どの組に合わせた値かが出る
        self.assertIn("1人目の親", factor_plan.render_markdown(result, {}))


class CardExtraSkillsTest(unittest.TestCase):
    """umasim のスキル欄に無い金（連続イベントなど）を、本人の入力 card_extra_skills で足す（2026-12-17）。"""

    def test_extra_gold_counts_in_farm(self):
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\nテスト直線,30,見る用さんのシート（技能試験）,\n")
            config = {"requirements": "exam.csv", "suggest_cards": False, "today": "2026-12-17",
                      "farm": {"top": 10},
                      "card_extra_skills": {"32004": ["テスト直線の鬼", "テスト直線"]}}
            result = factor_plan.run(config, root, cards=FARM_CARDS, skills=GOLD_SKILLS, charas=[])
            pick = result["scenarios"][0]["farm"]["cards"][0]
            self.assertEqual(pick["name"], "[試験服]周回D")
            # 周回D に足した金（直線の鬼）で、直線の系統が 40%
            self.assertAlmostEqual(pick["value"], 30 * 0.4)
            self.assertEqual(pick["new"][0]["via"], "テスト直線の鬼")
            # 元のデータは変えない
            self.assertEqual(FARM_CARDS[3]["levels"][0]["hint_skills"], ["関係ないスキル"])

    def test_unknown_card(self):
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.add_card_extra_skills(FARM_CARDS, {"無いカード": ["テスト金"]})


class AbilityDefaultTest(unittest.TestCase):
    """相性アビリティは既定で全枠あり（+10）。外すのは入力の ability だけ。"""

    def test_default_is_all_slots(self):
        sc = factor_plan.scenarios_of({})[0]
        self.assertEqual(sc["ability"], set(factor_plan.SLOTS))
        sc = factor_plan.scenarios_of({"scenarios": [{"name": "x", "affinity": {}}]})[0]
        self.assertEqual(sc["ability"], set(factor_plan.SLOTS))

    def test_switch_off(self):
        self.assertEqual(factor_plan.scenarios_of({"ability": False})[0]["ability"], set())
        self.assertEqual(factor_plan.scenarios_of({"ability": "なし"})[0]["ability"], set())
        # 前提ごとの指定が、入力全体の指定より優先される
        config = {"ability": False, "scenarios": [{"name": "a", "ability": True}, {"name": "b"}]}
        out = factor_plan.scenarios_of(config)
        self.assertEqual(out[0]["ability"], set(factor_plan.SLOTS))
        self.assertEqual(out[1]["ability"], set())

    def test_slot_list_and_unknown(self):
        self.assertEqual(factor_plan.scenarios_of({"scenarios": [{"affinity": {}, "ability": ["親1"]}]})[0]["ability"], {"親1"})
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.scenarios_of({"ability": ["親3"]})

    def test_probability_uses_plus_ten_by_default(self):
        slots = {s: [] for s in factor_plan.SLOTS}
        slots["親1"] = [factor_plan.make_factor("テスト末脚", "白", 3)]
        key = factor_plan.skill_key("テスト末脚")
        on = factor_plan.scenarios_of({})[0]
        off = factor_plan.scenarios_of({"ability": False})[0]
        p_on = factor_plan.inheritance_table(slots, [{"key": key}], on["affinity"], on["ability"])[key]["givers"][0]["p"]
        p_off = factor_plan.inheritance_table(slots, [{"key": key}], off["affinity"], off["ability"])[key]["givers"][0]["p"]
        self.assertAlmostEqual(p_on, 0.09 * 1.1)
        self.assertAlmostEqual(p_off, 0.09)

    def test_markdown_says_ability(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write(INVENTORY)
            config = {"requirements": [{"skill": "テスト末脚", "score": 0.3}], "inventory": ["inventory/my.csv"],
                      "parent_a": "my.csv:me-1", "suggest_cards": False, "today": "2026-12-19"}
            text = factor_plan.render_markdown(factor_plan.run(config, root, cards=[]), config)
            self.assertIn("相性アビリティ: 全枠あり（+10。既定）", text)
            config["ability"] = False
            text = factor_plan.render_markdown(factor_plan.run(config, root, cards=[]), config)
            self.assertIn("相性アビリティ: なし（本人の指定。+0）", text)


# 呼び方の見本: 自分の因子（赤あり／なし／同じ呼び方が複数）と、Discord で共有された因子
NAMING_INVENTORY = "\n".join([
    "個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ",
    "n-1,[テスト衣装]テストウマP,本人,,青,スピード,3,自分,,,,2026-12-01,,",
    "n-1,[テスト衣装]テストウマP,本人,,赤,長距離,2,自分,,,,2026-12-01,,",
    "n-1,[テスト衣装]テストウマP,本人,,白,テスト末脚,3,自分,,,,2026-12-01,,",
    "n-2,テストウマQ,本人,,青,スピード,2,自分,,,,2026-12-01,,",
    "n-2,テストウマQ,本人,,赤,長距離,2,自分,,,,2026-12-01,,",
    "n-3,テストウマR,本人,,青,スピード,2,自分,,,,2026-12-01,,",
    "n-3,テストウマR,本人,,赤,長距離,2,自分,,,,2026-12-01,,",
    "n-4,テストウマS,本人,,白,テスト末脚,3,自分,,,,2026-12-01,,",
    "n-5,テストウマQ,本人,,青,スピード,2,自分,,,,2026-12-01,,",
    "n-5,テストウマQ,本人,,赤,長距離,3,自分,,,,2026-12-01,,",
    "n-6,テストウマQ,本人,,青,スピード,2,自分,,,,2026-12-01,,",
    "n-6,テストウマQ,本人,,赤,長距離,2,自分,,,,2026-12-01,,",
]) + "\n"

NAMING_SHARED = "\n".join([
    "個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ",
    "s-1,テストウマT,本人,,赤,直線,3,メンバー,,,,2026-12-02,利用者03,",
    "s-1,テストウマT,本人,,青,パワー,2,メンバー,,,,2026-12-02,利用者03,",
]) + "\n"


class DisplayNameTest(unittest.TestCase):
    """個体の呼び方: 「自分のキャラA（長距離因子）」「利用者03さんのキャラC（直線因子）」。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "inventory", "server"))
        for name, text in (("my.csv", NAMING_INVENTORY), (os.path.join("server", "share.csv"), NAMING_SHARED)):
            with io.open(os.path.join(self.root, "inventory", name), "w", encoding="utf-8") as f:
                f.write(text)

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, **kw):
        inds = factor_plan.load_individuals(self.root, ["inventory/my.csv", "inventory/server/share.csv"], [], **kw)
        return {i["key"]: i["display"] for i in inds}

    def test_names(self):
        names = self.names()
        # キャラ名（衣装を外す）＋赤因子（★がいちばん多いもの）
        self.assertEqual(names["my.csv:n-1"], "自分のテストウマP（長距離因子）")
        self.assertEqual(names["my.csv:n-2"].startswith("自分のテストウマQ（長距離因子"), True)
        # 赤因子が無い個体はキャラ名だけ
        self.assertEqual(names["my.csv:n-4"], "自分のテストウマS")
        # 共有の因子（inventory/server/）は登録者さん
        self.assertEqual(names["share.csv:s-1"], "利用者03さんのテストウマT（直線因子）")

    def test_collisions(self):
        names = self.names()
        # 同じキャラ・同じ赤因子の3体: まず赤の★を添える（★3 は1体だけなのでそれで決まる）。★2 は2体なので ①②
        self.assertEqual(names["my.csv:n-5"], "自分のテストウマQ（長距離因子★3）")
        self.assertEqual(names["my.csv:n-2"], "自分のテストウマQ（長距離因子★2）①")
        self.assertEqual(names["my.csv:n-6"], "自分のテストウマQ（長距離因子★2）②")
        # 衝突していない個体に★は付かない
        self.assertNotIn("★", names["my.csv:n-1"])

    def test_red_factor_pick(self):
        # 赤が複数: ★がいちばん多いもの、同じ★なら読んだ順
        ind = {"label": "x", "chara": "[衣装]テストウマ", "origin": factor_plan.ORIGIN_MINE, "registrant": "",
               "own": [factor_plan.make_factor("スピード", "青", 3), factor_plan.make_factor("芝", "赤", 2),
                       factor_plan.make_factor("ダート", "赤", 3), factor_plan.make_factor("短距離", "赤", 3)]}
        factor_plan.assign_display_names([ind])
        self.assertEqual(ind["display"], "自分のテストウマ（ダート因子）")

    def test_my_names_and_collision_numbers(self):
        names = self.names(my_names=["利用者03"])
        self.assertEqual(names["share.csv:s-1"], "自分のテストウマT（直線因子）")
        a = {"label": "x", "chara": "同じ", "origin": factor_plan.ORIGIN_MINE, "own": [factor_plan.make_factor("芝", "赤", 3)],
             "registrant": ""}
        inds = [dict(a), dict(a)]
        factor_plan.assign_display_names(inds)
        self.assertEqual([i["display"] for i in inds], ["自分の同じ（芝因子★3）①", "自分の同じ（芝因子★3）②"])

    def test_sheet_owner(self):
        inds = {i["label"]: i for i in factor_plan.parse_sheet_text(sheet_csv(), "tab")}
        factor_plan.assign_display_names(list(inds.values()))
        # キャラ名＋赤因子。赤因子が無い C はキャラ名だけ
        self.assertEqual(inds["A｜ゆう｜速3芝2"]["display"], "ゆうさんのテストウマA（芝因子）")
        self.assertEqual(inds["C｜ゆう｜速1"]["display"], "ゆうさんのテストウマC")
        self.assertEqual(inds["B｜みな｜賢3芝3"]["display"], "みなさんのテストウマB（芝因子）")

    def test_pair_text_in_outputs(self):
        config = {"requirements": [{"skill": "テスト末脚", "score": 0.3}],
                  "inventory": ["inventory/my.csv", "inventory/server/share.csv"], "parent_a": "my.csv:n-1",
                  "suggest_cards": False, "today": "2026-12-19"}
        result = factor_plan.run(config, self.root, cards=[])
        pairs = [r["pair"] for r in result["scenarios"][0]["rentals"]]
        self.assertIn("自分のテストウマP（長距離因子） ＋ 利用者03さんのテストウマT（直線因子）", pairs)
        self.assertEqual(result["parent_a_display"], "自分のテストウマP（長距離因子）")
        text = factor_plan.render_markdown(result, config)
        self.assertIn("自分のテストウマP（長距離因子） ＋ 利用者03さんのテストウマT（直線因子）", text)
        self.assertIn("### 2人目の親のおすすめ: 自分の因子", text)
        self.assertIn("### 2人目の親のおすすめ: 共有の因子", text)
        self.assertNotIn("在庫", text)
        base = os.path.join(self.root, "out")
        factor_plan.write_outputs(result, base)
        with io.open(base + ".レンタル.csv", encoding="utf-8") as f:
            self.assertIn("利用者03さんのテストウマT（直線因子）", f.read())
        listing = factor_plan.render_individuals(factor_plan.load_individuals(self.root, ["inventory/my.csv"], []))
        self.assertIn("呼び方", listing)
        self.assertIn("自分のテストウマP（長距離因子）", listing)


def _card(cid, name, chara, ctype, hints, rarity="SSR"):
    """テスト用のサポカ（凸4だけ）。"""
    return {"id": cid, "name": name, "chara": chara, "type": ctype, "rarity_label": rarity,
            "levels": [{"limit_break": 4, "hint_skills": list(hints)}]}


# 本育成のデッキ（6枚）と候補。名前は架空。出どころの文字は 2026-12-19 の実物の uma-checker の CSV の形
# （サポカは「<キャラ> [<サポカの名前>]」、育成ウマ娘はキャラ名、シナリオはシナリオ名）をまねる
SWAP_CARDS = [
    _card(31101, "[服1]テストスピA", "テストスピA", "スピード", ["テスト唯一", "テスト共有"]),
    _card(31102, "[服2]テストスピB", "テストスピB", "スピード", ["テスト共有", "テストB唯一"]),
    _card(31103, "[服3]テスト賢C", "テスト賢C", "賢さ", ["テスト賢唯一"]),
    _card(31104, "[服4]テストパワD", "テストパワD", "パワー", []),
    _card(31105, "[服5]テストスタE", "テストスタE", "スタミナ", []),
    _card(31106, "[服6]吾妻", "吾妻", "友人", []),
    # 候補
    _card(32001, "[服X]テストウマT", "テストウマT", "スピード", ["テスト新スキル", "テスト直線"]),  # 育成ウマ娘と同じキャラ
    _card(32002, "[服Y]テストスピF", "テストスピF", "スピード", ["テスト新スキル"]),
    _card(32003, "[服Z]テスト賢G", "テスト賢G", "賢さ", ["テスト新スキル", "テスト直線"]),
    _card(32004, "[服W]テストパワH", "テストパワH", "パワー", ["テスト直線"]),
    _card(32005, "[服V]テスト友人I", "テスト友人I", "友人", ["テスト新スキル"]),
    _card(32006, "[服U]テストスピJ", "テストスピJ", "スピード", ["テスト唯一", "テスト新スキル"]),
]

SWAP_DECK_CSV = "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","character","900101","テストウマT"',
    '"setting","scenario","shuntaisai","駿大祭シナリオ"',
    '"support","31101","slot1","テストスピA"',
    '"support","31102","slot2","テストスピB"',
    '"support","31103","slot3","テスト賢C"',
    '"support","31104","slot4","テストパワD"',
    '"support","31105","slot5","テストスタE"',
    '"support","900000001","slot6","吾妻"',  # サイトの仮の ID（umasim に無い）。出どころの名前で umasim のサポカに合わせる
    '"skill","1","1:1:","テスト唯一","テストスピA [服1]","1","100"',
    '"skill","2","1:1:","テスト共有","テストスピA [服1] / テストスピB [服2]","1","100"',
    '"skill","3","1:1:","テスト育成","テストスピB [服2] / テストウマT","1","100"',
    '"skill","4","1:1:","テストシナ","テストスピB [服2] / 駿大祭シナリオ","1","100"',
    '"skill","5","1:1:","テストB唯一","テストスピB [服2]","1","100"',
    '"skill","6","1:1:","テスト点なし","テストスピB [服2]","1","100"',
    '"skill","7","1:1:","テスト賢唯一","テスト賢C [服3]","1","100"',
    '"skill","8","1:1:","テスト吾妻","吾妻 [服6]","1","100"',
]) + "\n"


class SwapCardsTest(unittest.TestCase):
    """本育成のサポカ提案: デッキとの入れ替えの比較（差 = 得る分 − 失う分）と、育成ウマ娘と同じキャラの除外（2026-12-20）。"""

    def _run(self, deck=True, **extra):
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "deck.csv"), "w", encoding="utf-8") as f:
                f.write(SWAP_DECK_CSV)
            config = {"requirements": [{"skill": "テスト新スキル", "score": 0.1}, {"skill": "テスト直線", "score": 0.2},
                                       {"skill": "テストB唯一", "score": 0.05}, {"skill": "テストシナ", "score": 0.3},
                                       {"skill": "テスト育成", "score": 0.3}],
                      "deck_skill_scores": [{"skill": "テスト唯一", "score": 0.4}, {"skill": "テスト賢唯一", "score": 0.5}],
                      "today": "2026-12-20"}
            if deck:
                config["deck_csv"] = "deck.csv"
            else:
                config["trainee"] = "[勝負服]テストウマT"
            config.update(extra)
            result = factor_plan.run(config, root, cards=SWAP_CARDS, skills=[], charas=[])
            md = factor_plan.render_markdown(result, config)
            factor_plan.write_outputs(result, os.path.join(root, "out"))
            with io.open(os.path.join(root, "out.サポカ.csv"), encoding="utf-8") as f:
                card_csv = f.read()
        sres = result["scenarios"][0]
        return {c["name"]: c for c in sres["cards"]}, sres, md, card_csv

    def test_same_chara_card_is_excluded(self):
        cards, sres, md, _ = self._run()
        self.assertNotIn("[服X]テストウマT", cards)
        self.assertEqual(sres["card_info"]["excluded_trainee"], ["[服X]テストウマT"])
        self.assertIn("育成ウマ娘（テストウマT）と同じキャラのサポカは本育成のデッキに入れられない", md)

    def test_sole_source_is_lost(self):
        cards, sres, _, _ = self._run()
        # スピードの候補 F（テスト新スキル 0.1）: A を外すとテスト唯一（0.4）を失う。B を外すとテストB唯一（0.05）と点数の無い1本
        f = cards["[服Y]テストスピF"]
        self.assertAlmostEqual(f["gain"], 0.1)
        self.assertEqual(f["remove"], "[服2]テストスピB")
        self.assertAlmostEqual(f["lose"], 0.05)
        self.assertAlmostEqual(f["score"], 0.05)
        self.assertEqual([m["skill"] for m in f["lost"]], ["テストB唯一"])
        self.assertEqual(f["lost_unscored"], ["テスト点なし"])
        others = {o["name"]: o["diff"] for o in f["others"]}
        self.assertAlmostEqual(others["[服1]テストスピA"], 0.1 - 0.4)
        # 賢さの候補 G: 外せるのは C だけで、組のスキルの点数（deck_skill_scores）のテスト賢唯一 0.5 を失う
        g = cards["[服Z]テスト賢G"]
        self.assertAlmostEqual(g["gain"], 0.3)
        self.assertAlmostEqual(g["lose"], 0.5)
        self.assertEqual(g["lost"][0]["from"], "組のスキルの点数")

    def test_shared_trainee_scenario_and_candidate_skills_are_not_lost(self):
        cards, sres, _, _ = self._run()
        losses = {l["name"]: l for l in sres["card_info"]["losses"]}
        lost_b = [m["skill"] for m in losses["[服2]テストスピB"]["lost"]]
        # テスト共有（A にもある）・テスト育成（育成ウマ娘）・テストシナ（シナリオ）は失わない
        self.assertEqual(lost_b, ["テストB唯一"])
        # 候補 J は A のテスト唯一を自分でも持つので、A を外しても失わない（得る分にも入れない）
        j = cards["[服U]テストスピJ"]
        self.assertEqual(j["remove"], "[服1]テストスピA")
        self.assertAlmostEqual(j["lose"], 0.0)
        self.assertEqual([m["skill"] for m in j["matched"]], ["テスト新スキル"])

    def test_order_by_difference_and_outputs(self):
        cards, sres, md, card_csv = self._run()
        self.assertEqual([c["name"] for c in sres["cards"]],
                         ["[服W]テストパワH", "[服U]テストスピJ", "[服Y]テストスピF", "[服Z]テスト賢G"])
        self.assertIn("入れ替えの比較", md)
        self.assertIn("数えていないもの", md)
        self.assertIn("ヒント Lv の変化", md)
        self.assertIn("外すカード,得る分,失う分,差,得るスキル,失うスキル", card_csv)
        self.assertIn("入れ替え", card_csv)

    def test_fixed_card_is_not_removed(self):
        cards, sres, md, _ = self._run()
        info = sres["card_info"]
        # 駿大祭の吾妻は既定で固定（仮の ID でも出どころの名前で見分ける）。友人の候補は入れ替えの相手が無いので並ばない
        self.assertEqual([f["name"] for f in info["fixed"]], ["[服6]吾妻"])
        self.assertNotIn("[服V]テスト友人I", cards)
        self.assertEqual(info["no_option"], [{"name": "[服V]テスト友人I", "type": "友人"}])
        self.assertIn("固定（外さない）: [服6]吾妻", md)
        # 入力の deck_fixed（キャラ名でもよい）で B を固定すると、F は A を外すしかない
        cards2, _, _, _ = self._run(deck_fixed=["テストスピB"])
        self.assertEqual(cards2["[服Y]テストスピF"]["remove"], "[服1]テストスピA")
        self.assertAlmostEqual(cards2["[服Y]テストスピF"]["score"], 0.1 - 0.4)
        with self.assertRaises(factor_plan.PlanError):
            self._run(deck_fixed=["無いカード"])

    def test_same_type_only_and_switch(self):
        cards, _, _, _ = self._run()
        # 既定では賢さの G は賢さの C としか入れ替えない
        self.assertEqual(cards["[服Z]テスト賢G"]["remove"], "[服3]テスト賢C")
        cards2, sres2, md2, _ = self._run(swap_same_type=False)
        # 外すと、失う分の無いカード（D・E）と入れ替えられる。固定の吾妻は外さないまま
        self.assertIn(cards2["[服Z]テスト賢G"]["remove"], ("[服4]テストパワD", "[服5]テストスタE"))
        self.assertAlmostEqual(cards2["[服Z]テスト賢G"]["score"], 0.3)
        self.assertNotEqual(cards2["[服V]テスト友人I"]["remove"], "[服6]吾妻")
        self.assertIn("タイプを問わない", md2)

    def test_without_deck_stays_addition(self):
        cards, sres, md, card_csv = self._run(deck=False)
        self.assertEqual(sres["card_info"]["mode"], "add")
        self.assertIn("入れ替えの比較ではない（デッキが無い）", md)
        self.assertIn("足し算（デッキが無い。入れ替えの比較ではない）", card_csv)
        # 足し算のまま（外すカードの分は引かない）。育成ウマ娘と同じキャラのカードは外れる
        self.assertNotIn("[服X]テストウマT", cards)
        self.assertAlmostEqual(cards["[服Z]テスト賢G"]["score"], 0.3)
        self.assertAlmostEqual(cards["[服Y]テストスピF"]["score"], 0.1)


    def test_exam_flow_with_deck(self):
        # 技能試験: 「育成で取れる」○ の行は因子の点数にしないが、デッキから取れなくなれば要件の点数ぶん失う
        with tempfile.TemporaryDirectory() as root:
            with io.open(os.path.join(root, "deck.csv"), "w", encoding="utf-8") as f:
                f.write(SWAP_DECK_CSV)
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write("スキル,点数,点数の出どころ,育成で取れる\n"
                        "テスト新スキル,100,見本,\n"
                        "テストB唯一,30,見本,○\n")
            config = {"requirements": "exam.csv", "deck_csv": "deck.csv", "today": "2026-12-20"}
            result = factor_plan.run(config, root, cards=SWAP_CARDS, skills=[], charas=[])
        self.assertEqual([r["skill"] for r in result["requirements"]], ["テスト新スキル"])
        f = {c["name"]: c for c in result["scenarios"][0]["cards"]}["[服Y]テストスピF"]
        # A を外すと何も失わない（テスト唯一は点数が無い）。B を外すとテストB唯一 30 を失う
        self.assertEqual(f["remove"], "[服1]テストスピA")
        self.assertAlmostEqual(f["score"], 100)
        others = {o["name"]: o["diff"] for o in f["others"]}
        self.assertAlmostEqual(others["[服2]テストスピB"], 70)


# deck_text: 今の uma-checker のテキストのコピー（取得スキル全て・因子要件のみ）＋前提の JSON。名前は架空。
# 必要 SP は umasim のデータから数えるので、スキルのデータ（白・sp 100・系統なし）も渡す。知識なし・Lv0 で 1 本 100。
TEXT_DECK_SKILLS = [{"id": str(700 + i), "name": n, "rarity": "normal", "group": 7000 + i, "sp": 100} for i, n in enumerate(
    ["テスト唯一", "テスト共有", "テストB唯一", "テスト点なし", "テスト賢唯一", "テスト育成", "テストシナ", "テスト吾妻", "テスト因子"])]
TEXT_DECK_CHARAS = [{"id": 900101, "name": "[勝負服]テストウマT", "chara_id": 9001, "chara_name": "テストウマT", "image_color": "",
                     "variants": [{"rarity": 3, "rank": 5, "skills": []}]}]
# スキルは1つの節にしか出ない（テスト共有は A と B の両方で取れるが、テキストには A だけ）。テストデバフは umasim のデータに無い（sp で渡す）
TEXT_DECK_FULL = "\r\n".join([
    "合計スキル数: 10", "総SP: 950pt（現在のヒント・割引設定）", "",
    "育成イベント（1スキル）", "テスト育成（Lv 0）", "",
    "シナリオ（1スキル）", "テストシナ（Lv 0）", "",
    "サポカ1：テストスピA（2スキル）", "テスト唯一（Lv 0）", "テスト共有（Lv 0）", "",
    "サポカ2：テストスピB（2スキル）", "テストB唯一（Lv 0）", "テスト点なし（Lv 0）", "",
    "サポカ3：テスト賢C（1スキル）", "テスト賢唯一（Lv 0）", "",
    "サポカ6：吾妻（1スキル）", "テスト吾妻（Lv 0）", "",
    "汎用速度スキル（2スキル）", "テスト因子（Lv 0）", "テストデバフ（Lv 0）",
]) + "\r\n"
TEXT_DECK_FACTOR = "\n".join([
    "合計スキル数: 1", "総SP: 950pt（取得スキル全体・現在のヒント・割引設定）", "", "Tier 未分類（1スキル）", "テスト因子（Lv 0）", "",
    "継承固有スキルのSP合計: 0pt",
]) + "\n"
TEXT_DECK_PREMISE = {"character": "[勝負服]テストウマT", "knowledge": "なし", "scenario": "駿大祭",
                     "supports": ["[服1]テストスピA", "[服2]テストスピB", "[服3]テスト賢C", "[服4]テストパワD", "[服5]テストスタE", "[服6]吾妻"]}


class DeckTextTest(unittest.TestCase):
    """入力の deck_text（テキストのコピー＋前提の JSON）でも、deck_csv と同じようにデッキを使うこと。"""

    def _run(self, **extra):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "plan"))
            for name, body in (("full.txt", TEXT_DECK_FULL), ("factor.txt", TEXT_DECK_FACTOR),
                               ("premise.json", json.dumps(TEXT_DECK_PREMISE, ensure_ascii=False)), ("deck.csv", SWAP_DECK_CSV)):
                with io.open(os.path.join(root, "plan", name), "w", encoding="utf-8", newline="") as f:
                    f.write(body)
            config = {"requirements": [{"skill": "テスト新スキル", "score": 0.1}, {"skill": "テスト直線", "score": 0.2},
                                       {"skill": "テストB唯一", "score": 0.05}, {"skill": "テストシナ", "score": 0.3},
                                       {"skill": "テスト育成", "score": 0.3}],
                      "deck_skill_scores": [{"skill": "テスト唯一", "score": 0.4}, {"skill": "テスト賢唯一", "score": 0.5}],
                      "deck_text": {"text": "plan/full.txt", "factor_text": "plan/factor.txt", "premise": "plan/premise.json",
                                    "sp": {"テストデバフ": 50}},
                      "today": "2026-12-22"}
            config.update(extra)
            result = factor_plan.run(config, root, cards=SWAP_CARDS, skills=TEXT_DECK_SKILLS, charas=TEXT_DECK_CHARAS)
            md = factor_plan.render_markdown(result, config)
        self.result = result
        sres = result["scenarios"][0]
        return {c["name"]: c for c in sres["cards"]}, sres, md

    def test_deck_trainee_and_fixed_card(self):
        cards, sres, md = self._run()
        info = sres["card_info"]
        self.assertEqual(info["mode"], "swap")
        # 育成ウマ娘は前提の JSON の character（衣装の名前）から引く
        self.assertEqual(info["trainee_chara"], "テストウマT")
        self.assertEqual(info["trainee_from"], "uma-checker のテキストの前提の育成ウマ娘")
        self.assertNotIn("[服X]テストウマT", cards)
        # シナリオ（前提の scenario: 駿大祭）で吾妻を固定にする
        self.assertEqual([f["name"] for f in info["fixed"]], ["[服6]吾妻"])
        self.assertIn("固定（外さない）: [服6]吾妻", md)

    def test_swap_uses_sources_from_section_titles(self):
        cards, sres, _md = self._run()
        # B を外すとテストB唯一（0.05）と点数の無いテスト点なしを失う。育成イベント・シナリオの行は失わない
        f = cards["[服Y]テストスピF"]
        self.assertEqual(f["remove"], "[服2]テストスピB")
        self.assertAlmostEqual(f["lose"], 0.05)
        self.assertEqual(f["lost_unscored"], ["テスト点なし"])
        self.assertAlmostEqual(cards["[服Z]テスト賢G"]["lose"], 0.5)
        losses = {l["name"]: l for l in sres["card_info"]["losses"]}
        self.assertEqual([m["skill"] for m in losses["[服2]テストスピB"]["lost"]], ["テストB唯一"])

    def test_second_card_source_is_filled_from_card_data(self):
        # テキストの出どころは最初の1枚だけ。デッキのほかのサポカのスキル欄にもあれば、そのサポカも出どころに足す
        def card(cid, name, hints):
            return {"id": cid, "name": name, "type": "スピード", "levels": [{"limit_break": 4, "hint_skills": hints}]}
        cards = [card(1, "[服1]テストA", ["テスト共通", "テストA唯一"]), card(2, "[服2]テストB", ["テスト共通", "テストに無い"])]
        rows = [{"name": n, "id": n, "acquired": True, "sources": ["テストA [服1]"]} for n in ("テスト共通", "テストA唯一")]
        parsed = {"input_kind": "text", "settings": {}, "skills": rows,
                  "supports": [{"card_id": "1", "name": "テストA"}, {"card_id": "2", "name": "テストB"}]}
        got = {p["name"]: p["cards"] for p in factor_plan.build_deck(parsed, cards)["providers"].values()}
        self.assertEqual(got, {"テスト共通": {0, 1}, "テストA唯一": {0}})
        # CSV は出どころが全部入っているので足さない
        got = {p["name"]: p["cards"] for p in factor_plan.build_deck(dict(parsed, input_kind="csv"), cards)["providers"].values()}
        self.assertEqual(got["テスト共通"], {0})

    def test_deck_skills_are_marked(self):
        self._run(requirements=[{"skill": "テストシナ", "score": 0.3}, {"skill": "テスト因子", "score": 0.2}])
        # 出どころのある行（デッキで取れる）だけが deck の印。カテゴリの節の行（因子要件など）は印なし
        flags = {r["skill"]: r["deck"] for r in self.result["requirements"]}
        self.assertEqual(flags, {"テストシナ": True, "テスト因子": False})

    def test_input_errors(self):
        with self.assertRaises(factor_plan.PlanError):
            self._run(deck_csv="plan/deck.csv")
        with self.assertRaises(factor_plan.PlanError):
            self._run(deck_text={"text": "plan/full.txt"})
        with self.assertRaises(factor_plan.PlanError):
            self._run(deck_text={"text": "plan/full.txt", "premise": "plan/premise.json", "unknown": 1})
        with self.assertRaises(factor_plan.PlanError):
            self._run(deck_text={"text": "plan/full.txt", "premise": "plan/premise.json", "sp": ["テストデバフ:50"]})
        # sp が無いと、データに無いスキルを総SP との差から決める（50）。合わなければ uma_checker_csv が止める
        cards, _sres, _md = self._run(deck_text={"text": "plan/full.txt", "factor_text": "plan/factor.txt", "premise": "plan/premise.json"})
        self.assertIn("[服Y]テストスピF", cards)
        with self.assertRaises(factor_plan.uma_checker_csv.CheckerCsvError):
            self._run(deck_text={"text": "plan/full.txt", "factor_text": "plan/factor.txt", "premise": "plan/premise.json",
                                 "sp": {"テストデバフ": 51}})


if __name__ == "__main__":
    unittest.main()
