# -*- coding: utf-8 -*-
"""scripts/uma_checker_csv.py のテスト。

見本の CSV は、2026-12-15 に確かめた「CSV保存」の列の形に合わせて、このテストのために作った数行（名前は架空）。
実行: リポジトリの直下で  python -m unittest
"""

import contextlib
import io
import os
import sys
import json
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import uma_checker_csv  # noqa: E402
import uma_data  # noqa: E402


SAMPLE = "﻿" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","kiremono","",""," ",""',
    '"setting","character","900101","[試験服]サンプルウマ","","",""',
    '"setting","course","tokyo","東京","","",""',
    '"support","30001","slot1","[試験服]サンプルウマ","","",""',
    '"support","slot2","30002","[試験服]テストウマ","","",""',
    '"skill","900002","1:5:","テスト末脚","[試験服]サンプルウマ","5","65"',
    '"skill","900001","0:1:","テスト末脚","[試験服]サンプルウマ / シナリオ","1","104"',
    '"skill","900004","1:1:factor","テスト因子スキル","","1","120"',
    '"skill","inheritance-unique-1","1:0:","継承の固有","","0",""',
    '"skill","900005","0:0:","取らないスキル","","0","150"',
]) + "\n"

SKILLS = [
    {"id": "900001", "name": "テスト末脚"},
    {"id": "900002", "name": "テスト末脚◎"},
    {"id": "900004", "name": "テスト因子スキル"},
]


class ParseTest(unittest.TestCase):
    """CSV の読み方。"""

    def setUp(self):
        self.parsed = uma_checker_csv.parse_text(SAMPLE)

    def test_settings_and_supports(self):
        self.assertEqual(self.parsed["settings"]["knowledge"]["value"], "kiremono")
        self.assertEqual(self.parsed["settings"]["character"]["name"], "[試験服]サンプルウマ")
        # slot が value 側でも id 側でも、カードの ID を取り出せる
        self.assertEqual([(s["slot"], s["card_id"]) for s in self.parsed["supports"]],
                         [("slot1", "30001"), ("slot2", "30002")])

    def test_skill_value_and_sources(self):
        rows = {s["id"]: s for s in self.parsed["skills"]}
        self.assertTrue(rows["900002"]["acquired"])
        self.assertEqual(rows["900002"]["hint_level"], 5)
        self.assertEqual(rows["900002"]["required_sp"], 65)
        self.assertFalse(rows["900001"]["acquired"])
        self.assertEqual(rows["900001"]["sources"], ["[試験服]サンプルウマ", "シナリオ"])
        self.assertTrue(rows["900004"]["factor_mark"])
        self.assertEqual(rows["900004"]["sources"], [])
        self.assertIsNone(rows["inheritance-unique-1"]["required_sp"])

    def test_names_are_looked_up_by_id(self):
        uma_checker_csv.apply_skill_names(self.parsed, SKILLS)
        rows = {s["id"]: s for s in self.parsed["skills"]}
        # ◎ の行の name 列が ○ の名前でも、ID で引き直す
        self.assertEqual(rows["900002"]["name"], "テスト末脚◎")
        self.assertIn("テスト末脚", rows["900002"]["name_note"])
        self.assertEqual(rows["inheritance-unique-1"]["name"], "継承の固有")
        # 継承固有の行は、データに無い ID・指定の仕方のメモを付けない（2026-12-20 の指示）
        self.assertEqual(rows["inheritance-unique-1"]["name_note"], "")
        self.assertIn("データに見つからない", rows["900005"]["name_note"])

    def test_summary_and_selections(self):
        summary = uma_checker_csv.summarize(self.parsed)
        self.assertEqual(summary["acquired"], 3)
        self.assertEqual(summary["acquired_factor_mark"], 1)
        self.assertEqual(summary["acquired_no_source"], 2)
        # 取得にした行の requiredSp の足し算（65 + 120。空の行は数えて別に出す）
        self.assertEqual(summary["acquired_required_sp_sum"], 185)
        self.assertEqual(summary["acquired_required_sp_missing"], 1)
        self.assertEqual([s["id"] for s in uma_checker_csv.deck_skills(self.parsed)], ["900002", "900001"])

    def test_wrong_header_stops(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_text('"a","b"\n"1","2"\n')

    def test_unknown_kind_stops(self):
        text = SAMPLE + '"other","x","","","","",""\n'
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_text(text)

    def test_markdown_mentions_screen_total(self):
        uma_checker_csv.apply_skill_names(self.parsed, SKILLS)
        text = uma_checker_csv.render_markdown(self.parsed, uma_checker_csv.acquired_skills(self.parsed), "取得にしたスキル")
        self.assertIn("テスト末脚◎", text)
        self.assertIn("総 SP は画面の数字を正とする", text)
        self.assertIn("（出どころなし）", text)


class MainTest(unittest.TestCase):
    """コマンドの入口（umasim のデータが無いときは CSV の名前のまま）。"""

    def test_main_without_data(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "uma-skill-plan.csv")
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(SAMPLE)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = uma_checker_csv.main([path], root=root)
            self.assertEqual(code, 0)
            self.assertIn("CSV の名前のまま", out.getvalue())
            self.assertIn("テスト因子スキル", out.getvalue())


# 継承固有のテスト用の架空のスキル（rarity inherit が継承固有。同じ名前の固有・継承進化固有があっても引き違えないこと）
INHERIT_SKILLS = [
    {"id": "990001", "name": "テスト継承ア", "rarity": "inherit", "sp": 200},
    {"id": "990002", "name": "テスト継承イ", "rarity": "inherit", "sp": 155},
    {"id": "990003", "name": "テスト継承ア", "rarity": "unique", "sp": None},
    {"id": "990004", "name": "テスト継承ア", "rarity": "special", "sp": None},
    {"id": "990005", "name": "別名の継承", "rarity": "inherit", "sp": None},
]


def csv_with_knowledge(value):
    """SAMPLE の knowledge の行の値だけ差し替えた CSV。value が None なら knowledge の行ごと外す。"""
    lines = SAMPLE.split("\n")
    out = []
    for line in lines:
        if line.startswith('"setting","knowledge"'):
            if value is None:
                continue
            line = '"setting","knowledge","%s","",""," ",""' % value
        out.append(line)
    return "\n".join(out)


class InheritTest(unittest.TestCase):
    """継承固有（--inherit）の見込み。必要 SP = 素の SP × 割引の百分率 // 100。"""

    def parsed(self, knowledge="kiremono"):
        return uma_checker_csv.parse_text(csv_with_knowledge(knowledge))

    def rows(self, specs, knowledge="kiremono"):
        return uma_checker_csv.build_inherit_rows(self.parsed(knowledge), INHERIT_SKILLS, specs)

    def test_discount_kiremono(self):
        # 素 200・切れ者: Lv3 → 120、Lv5 → 100
        by_lv = {r["hint_level"]: r for r in (self.rows(["テスト継承ア:3"]) + self.rows(["テスト継承ア:5"]))}
        self.assertEqual(by_lv[3]["required_sp"], 120)
        self.assertEqual(by_lv[5]["required_sp"], 100)
        self.assertEqual(by_lv[3]["base_sp"], 200)
        self.assertEqual((by_lv[3]["discount"], by_lv[3]["discount_pct"]), ("切れ者", 60))
        self.assertEqual(by_lv[3]["id"], "990001")

    def test_discount_all_tables(self):
        expect = {
            "kiremono": [180, 160, 140, 120, 110, 100],
            "benkyo": [192, 172, 152, 132, 122, 112],
            "": [200, 180, 160, 140, 130, 120],
        }
        for knowledge, sps in expect.items():
            got = [self.rows(["テスト継承ア:%d" % lv], knowledge)[0]["required_sp"] for lv in range(6)]
            self.assertEqual(got, sps, knowledge)
        self.assertEqual(self.rows(["テスト継承ア:0"], "")[0]["discount"], "なし")
        self.assertEqual(self.rows(["テスト継承ア:0"], "benkyo")[0]["discount"], "勉強家")

    def test_floor_division(self):
        # 素 155・勉強家・Lv1 → 155 × 86 // 100 = 133（端数は切り捨て）
        self.assertEqual(self.rows(["テスト継承イ:1"], "benkyo")[0]["required_sp"], 133)

    def test_benkyo_contained_in_value(self):
        self.assertEqual(self.rows(["テスト継承ア:0"], "Benkyo")[0]["discount"], "勉強家")

    def test_unknown_knowledge_stops(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            self.rows(["テスト継承ア:3"], "yuumei")
        self.assertIn("切れ者／勉強家の値が読めません（値: yuumei）", str(cm.exception))
        self.assertIn("どちらかを本人に確かめてください", str(cm.exception))
        # 行そのものが無いときも推測しない
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            self.rows(["テスト継承ア:3"], None)

    def test_no_specs_does_not_need_knowledge(self):
        # --inherit を使わないなら、knowledge が読めない CSV でも止めない
        self.assertEqual(self.rows([], "yuumei"), [])

    def test_find_uses_rarity_inherit_only(self):
        # 同じ名前の固有（990003）・継承進化固有（990004）ではなく、継承固有（990001）を引く
        self.assertEqual(uma_checker_csv.find_inherit_skill(INHERIT_SKILLS, "テスト継承ア")["id"], "990001")

    def test_find_with_or_without_inherit_label(self):
        for query in ("テスト継承ア（継承）", "テスト継承ア(継承)", "テスト継承ア"):
            self.assertEqual(uma_checker_csv.find_inherit_skill(INHERIT_SKILLS, query)["id"], "990001", query)
        # データの名前に「（継承）」が付いていても引ける
        skills = [{"id": "1", "name": "別のテスト（継承）", "rarity": "inherit", "sp": 200}]
        self.assertEqual(uma_checker_csv.find_inherit_skill(skills, "別のテスト")["id"], "1")

    def test_find_partial_unique_and_errors(self):
        # 部分一致が1つに決まればそれ
        self.assertEqual(uma_checker_csv.find_inherit_skill(INHERIT_SKILLS, "継承イ")["id"], "990002")
        # 0件
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            uma_checker_csv.find_inherit_skill(INHERIT_SKILLS, "存在しない名前")
        self.assertIn("見つかりません", str(cm.exception))
        # 複数: 候補を見せて止める
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            uma_checker_csv.find_inherit_skill(INHERIT_SKILLS, "テスト継承")
        self.assertIn("テスト継承ア(ID 990001)", str(cm.exception))
        self.assertIn("テスト継承イ(ID 990002)", str(cm.exception))

    def test_parse_inherit_arg(self):
        self.assertEqual(uma_checker_csv.parse_inherit_arg("テスト継承ア:3"), ("テスト継承ア", 3))
        self.assertEqual(uma_checker_csv.parse_inherit_arg("テスト継承ア：0"), ("テスト継承ア", 0))
        for bad in ("テスト継承ア", "テスト継承ア:6", "テスト継承ア:-1", "テスト継承ア:x", ":3"):
            with self.assertRaises(uma_checker_csv.CheckerCsvError, msg=bad):
                uma_checker_csv.parse_inherit_arg(bad)

    def test_missing_base_sp_and_duplicates_stop(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            self.rows(["別名の継承:3"])
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            self.rows(["テスト継承ア:3", "テスト継承ア（継承）:4"])

    def test_inherit_row_has_no_note(self):
        parsed = self.parsed()
        row = [s for s in parsed["skills"] if s["id"] == "inheritance-unique-1"][0]
        self.assertEqual(row["name_note"], "")
        # データで名前を引き直しても、メモは付かない（ほかの「データに無い ID」の行にはメモが付く）
        uma_checker_csv.apply_skill_names(parsed, SKILLS)
        self.assertEqual(row["name_note"], "")
        text = uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル")
        self.assertNotIn("--inherit で指定する", text)
        self.assertNotIn("データに無い ID", text)

    def test_markdown_table(self):
        parsed = self.parsed()
        rows = uma_checker_csv.build_inherit_rows(parsed, INHERIT_SKILLS, ["テスト継承ア:3"])
        text = uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル", rows)
        self.assertIn("## 継承固有（uma-checker の外・必要 SP は見込み）", text)
        self.assertIn("| スキル（umasim の名前） | ID | ヒント Lv | 必要 SP（見込み） | 素の SP | 割引 | メモ |", text)
        self.assertIn("| テスト継承ア | 990001 | 3 | 120 | 200 | 切れ者 60% |", text)
        self.assertIn("ゲームの画面の数字を正とする", text)
        # 指定が無ければ表を出さない
        plain = uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル")
        self.assertNotIn("継承固有（uma-checker の外", plain)


class InheritMainTest(unittest.TestCase):
    """コマンドの入口の --inherit。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.path = os.path.join(self.root, "uma-skill-plan.csv")
        with io.open(self.path, "w", encoding="utf-8") as f:
            f.write(SAMPLE)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, args, with_data=True):
        out, err = io.StringIO(), io.StringIO()
        data = {"meta": {"fetched_at": "テスト", "commit": "abcdef1234"}, "skills": SKILLS + INHERIT_SKILLS}
        patcher = mock.patch.object(uma_data, "load_converted", return_value=data) if with_data else contextlib.nullcontext()
        with patcher, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = uma_checker_csv.main([self.path] + args, root=self.root)
        return code, out.getvalue(), err.getvalue()

    def test_markdown_with_inherit(self):
        code, out, _err = self.run_main(["--inherit", "テスト継承ア:5", "--inherit", "テスト継承イ:0"])
        self.assertEqual(code, 0)
        self.assertIn("| テスト継承ア | 990001 | 5 | 100 | 200 | 切れ者 50% |", out)
        self.assertIn("| テスト継承イ | 990002 | 0 | 139 | 155 | 切れ者 90% |", out)

    def test_json_has_inherit_uniques(self):
        code, out, _err = self.run_main(["--json", "--inherit", "テスト継承ア:3"])
        self.assertEqual(code, 0)
        rows = json.loads(out)["inherit_uniques"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["id"], rows[0]["hint_level"], rows[0]["required_sp"], rows[0]["base_sp"]),
                         ("990001", 3, 120, 200))
        # 指定が無ければ空のリスト
        code, out, _err = self.run_main(["--json"])
        self.assertEqual(json.loads(out)["inherit_uniques"], [])

    def test_inherit_without_data_stops(self):
        # データが無い環境（空の root）で --inherit を使うと、取ってくるよう案内して止まる
        code, out, err = self.run_main(["--inherit", "テスト継承ア:3"], with_data=False)
        self.assertEqual(code, 1)
        self.assertIn("uma-data", err)
        self.assertEqual(out, "")

    def test_bad_inherit_prints_error(self):
        code, _out, err = self.run_main(["--inherit", "存在しない名前:3"])
        self.assertEqual(code, 1)
        self.assertIn("エラー:", err)


# 2026-12-16 にサイトのコードで確かめた、新しい行（goldChoice・scenarioEventChoice）とサイトの仮の ID の見本（名前は架空）
SAMPLE_NEW = "\ufeff" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","normal"',
    '"goldChoice","test-gold-group","910000001"',
    '"scenarioEventChoice","test-event","choice-a"',
    '"setting","character","900101","[試験服]サンプルウマ","","",""',
    '"skill","910000001","1:3:","テスト新金","[試験服]新サポカ","3","200"',
    '"skill","910000002","1:2:","テスト新白","[試験服]新サポカ","2","120"',
    '"skill","910000003","0:0:","データに無い名前","","0","100"',
]) + "\n"

NEW_SKILLS = [
    {"id": "800001", "name": "テスト新金", "rarity": "rare"},
    {"id": "800002", "name": "テスト新白", "rarity": "normal"},
    # 同じ名前の継承固有は名前で引くときに使わない
    {"id": "800009", "name": "テスト新白", "rarity": "inherit"},
]


class NewCsvTest(unittest.TestCase):
    """goldChoice・scenarioEventChoice の行と、サイトの仮の ID を名前で引き直すこと。"""

    def setUp(self):
        self.parsed = uma_checker_csv.parse_text(SAMPLE_NEW)

    def test_new_kinds_are_read(self):
        self.assertEqual(self.parsed["gold_choices"][0]["group"], "test-gold-group")
        self.assertEqual(self.parsed["gold_choices"][0]["skill_id"], "910000001")
        self.assertEqual(self.parsed["gold_choices"][0]["name"], "テスト新金")
        self.assertEqual(self.parsed["scenario_event_choices"], [{"group": "test-event", "choice": "choice-a", "line": 4}])

    def test_temporary_id_is_matched_by_name(self):
        uma_checker_csv.apply_skill_names(self.parsed, NEW_SKILLS)
        rows = {s["id"]: s for s in self.parsed["skills"]}
        self.assertEqual(rows["910000001"]["umasim_id"], "800001")
        self.assertEqual(rows["910000002"]["umasim_id"], "800002")
        self.assertIn("仮の ID", rows["910000002"]["name_note"])
        self.assertIsNone(rows["910000003"]["umasim_id"])
        self.assertIn("データに見つからない", rows["910000003"]["name_note"])

    def test_knowledge_normal_means_no_discount(self):
        key, label, table = uma_checker_csv.inherit_discount(self.parsed)
        self.assertEqual((key, label), ("none", "なし"))

    def test_markdown_hides_gold_choice_and_event_choice(self):
        # 選択式の金・シナリオのイベントの選択の表は、人が見る一覧に出さない（2026-12-20 の指示）。--json には残る
        uma_checker_csv.apply_skill_names(self.parsed, NEW_SKILLS)
        text = uma_checker_csv.render_markdown(self.parsed, uma_checker_csv.acquired_skills(self.parsed), "取得にしたスキル")
        self.assertNotIn("サポカの金の選択", text)
        self.assertNotIn("シナリオのイベントの選択", text)
        self.assertNotIn("test-gold-group", text)
        self.assertNotIn("test-event", text)
        self.assertNotIn("choice-a", text)
        self.assertEqual(self.parsed["gold_choices"][0]["group"], "test-gold-group")


# 金の選択だけを替えた CSV の見本（名前・ID は架空）。2026-12-19 に uma-checker の実物の CSV で確かめた形をまねる:
#   - goldChoice の値は、イベントの選択肢の ID（support-<サポカの ID>-…）のことも、スキルの ID のこともある。
#   - 選ばなかった金も「未取得・出どころ＝そのサポカ」で出る。選んだ金は「取得・ヒント Lv がひとつ高い」。
#   - 選んだ金が「未取得・出どころが空」で出ることがある。未取得で出どころもヒントも無い行は抜いてある。
#   - 選択と関係なく取れる金（金オ）は、どの CSV でも取得。
SAMPLE_GOLD_MAIN = "﻿" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","kiremono"',
    '"goldChoice","support-30001-event-10","11"',
    '"goldChoice","support-30002-event-20","21"',
    '"goldChoice","announced-test-hei","800031"',
    '"setting","character","900101","サンプルウマ"',
    '"support","30001","slot1","テスト甲"',
    '"support","30002","slot2","テスト乙"',
    '"support","30003","slot3","テスト丙"',
    '"skill","800011","1:2:","テスト金ア","テスト甲 [試験服]","2","126"',
    '"skill","800012","0:1:","テスト金イ","テスト甲 [試験服]","1","144"',
    '"skill","800015","1:2:","テスト金オ","テスト甲 [試験服]","2","140"',
    '"skill","800021","1:2:","テスト金カ","テスト乙 [試験服]","2","126"',
    '"skill","800031","0:2:","テスト金サ","","2","126"',
    '"skill","800032","0:1:","テスト金シ","テスト丙 [試験服]","1","144"',
]) + "\n"

SAMPLE_GOLD_ALT = "﻿" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","kiremono"',
    '"goldChoice","support-30001-event-10","12"',
    '"goldChoice","support-30002-event-20","22"',
    '"goldChoice","announced-test-hei","800032"',
    '"setting","character","900101","サンプルウマ"',
    '"support","30001","slot1","テスト甲"',
    '"support","30002","slot2","テスト乙"',
    '"support","30003","slot3","テスト丙"',
    '"skill","800011","0:1:","テスト金ア","テスト甲 [試験服]","1","144"',
    '"skill","800012","1:2:","テスト金イ","テスト甲 [試験服]","2","126"',
    '"skill","800015","1:2:","テスト金オ","テスト甲 [試験服]","2","140"',
    '"skill","800021","0:1:","テスト金カ","テスト乙 [試験服]","1","144"',
    '"skill","800022","0:2:","テスト金キ","","2","140"',
    '"skill","800023","0:5:","テスト白ク","","5","90"',
    '"skill","800031","0:2:","テスト金サ","","2","126"',
    '"skill","800032","1:2:","テスト金シ","テスト丙 [試験服]","2","126"',
]) + "\n"

GOLD_SKILLS = [
    {"id": "800011", "name": "テスト金ア", "rarity": "rare"},
    {"id": "800012", "name": "テスト金イ", "rarity": "rare"},
    {"id": "800015", "name": "テスト金オ", "rarity": "rare"},
    {"id": "800021", "name": "テスト金カ", "rarity": "rare"},
    {"id": "800022", "name": "テスト金キ", "rarity": "rare"},
    {"id": "800023", "name": "テスト白ク", "rarity": "normal"},
    {"id": "800031", "name": "テスト金サ", "rarity": "rare"},
    {"id": "800032", "name": "テスト金シ", "rarity": "rare"},
]


def _options(report, group):
    """グループの選択肢 → 選んだ金の名前の並び。"""
    g = next(x for x in report["groups"] if x["group"] == group)
    return dict((o["value"], [r["name"] for r in o["golds"]]) for o in g["options"]), g


class GoldChoiceTest(unittest.TestCase):
    """選択式の金: 金の選択だけを替えた CSV（--alt）との差から、選択肢ごとの選んだ金を推定する（2026-12-19）。"""

    def setUp(self):
        self.main = uma_checker_csv.apply_skill_names(uma_checker_csv.parse_text(SAMPLE_GOLD_MAIN), GOLD_SKILLS)
        self.alt = uma_checker_csv.apply_skill_names(uma_checker_csv.parse_text(SAMPLE_GOLD_ALT), GOLD_SKILLS)
        self.report = uma_checker_csv.gold_choice_report(self.main, [("alt.csv", self.alt)])

    def test_event_choice_value_is_inferred_from_diff(self):
        # 値がイベントの選択肢の ID でも、グループの名前のサポカと CSV の差から選んだ金が分かる
        opts, g = _options(self.report, "support-30001-event-10")
        self.assertEqual(g["card"], "テスト甲")
        self.assertEqual(opts, {"11": ["テスト金ア"], "12": ["テスト金イ"]})
        self.assertTrue(g["confirmed"])
        basis = g["options"][0]["golds"][0]["basis"]
        self.assertIn("推定", basis)

    def test_gold_taken_in_every_csv_is_not_an_option(self):
        _opts, g = _options(self.report, "support-30001-event-10")
        self.assertEqual([s["name"] for s in g["always_golds"]], ["テスト金オ"])
        self.assertEqual(g["same_source_golds"], [])

    def test_empty_source_row_goes_to_the_only_open_group(self):
        # 替えた CSV にだけ出た出どころが空の金は、その CSV で選んだ金が決まらないグループが1つならそこへ（推定）。白は入れない
        opts, g = _options(self.report, "support-30002-event-20")
        self.assertEqual(opts, {"21": ["テスト金カ"], "22": ["テスト金キ"]})
        self.assertIn("出どころが空", g["options"][1]["golds"][0]["basis"])
        self.assertEqual(self.report["unassigned"], [])

    def test_value_row_without_source_warns_to_measure_by_name(self):
        opts, g = _options(self.report, "announced-test-hei")
        self.assertEqual(g["card"], "テスト丙")
        self.assertEqual(opts, {"800031": ["テスト金サ"], "800032": ["テスト金シ"]})
        warn = [w for w in self.report["warnings"] if "テスト金サ" in w]
        self.assertEqual(len(warn), 1)
        self.assertIn("候補として扱っていない", warn[0])
        self.assertIn("名前を挙げて測り", warn[0])

    def test_differences_include_rows_without_source(self):
        diff = self.report["alt_files"][0]["differences"]
        self.assertEqual(sorted(s["skill_id"] for s in diff["only_alt"]), ["800022", "800023"])
        self.assertIn("800011", [c["skill_id"] for c in diff["changed"]])
        text = uma_checker_csv.render_gold_choice_markdown(self.report)
        self.assertIn("替えた CSV にだけある: テスト白ク", text)
        self.assertIn(uma_checker_csv.EMPTY_SOURCE_NOTE, text)
        self.assertIn("| support-30001-event-10 | テスト甲 | 12 | テスト金イ | 800012 | ○ | 2 | 126 |", text)

    def test_without_alt_guesses_from_hint_and_is_unconfirmed(self):
        report = uma_checker_csv.gold_choice_report(self.main)
        opts, g = _options(report, "support-30001-event-10")
        self.assertFalse(g["confirmed"])
        # CSV が1つだと、選択と関係ない金（金オ）と見分けられないので、どちらも推定に出る
        self.assertIn("テスト金ア", opts["11"])
        opts, g = _options(report, "support-30002-event-20")
        self.assertEqual(opts, {"21": []})
        self.assertEqual([s["name"] for s in g["same_source_golds"]], ["テスト金カ"])
        self.assertIn("--alt", uma_checker_csv.render_gold_choice_markdown(report))

    def test_alt_with_other_deck_warns(self):
        other = SAMPLE_GOLD_ALT.replace('"30003","slot3"', '"30009","slot3"')
        report = uma_checker_csv.gold_choice_report(self.main, [("other.csv", uma_checker_csv.parse_text(other))])
        self.assertTrue(any("サポカが違います" in w for w in report["warnings"]))


# 育成ウマ娘の所持スキル（2026-12-20）。持ち主の前提: 所持スキルはどれもヒント Lv3 で取れる（覚醒 Lv が 7 まであるキャラは Lv5）。
# ◎と○は同じヒント Lv。見本の ID・名前・SP は架空（割引は切れ者: Lv0〜5 = 90・80・70・60・55・50%）。
OWNED_SKILLS = [
    {"id": "700001", "name": "テスト右回り◎", "rarity": "normal", "group": 7000, "sp": 200},
    {"id": "700002", "name": "テスト右回り○", "rarity": "normal", "group": 7000, "sp": 90},
    {"id": "700004", "name": "テスト右回りの鬼", "rarity": "rare", "group": 7000, "sp": 330},
    {"id": "700011", "name": "テスト覚醒白", "rarity": "normal", "group": 7001, "sp": 150},
    {"id": "700021", "name": "テスト他人の白", "rarity": "normal", "group": 7002, "sp": 150},
    {"id": "700041", "name": "テスト直線◎", "rarity": "normal", "group": 7004, "sp": 210},
    {"id": "700042", "name": "テスト直線○", "rarity": "normal", "group": 7004, "sp": 100},
    {"id": "700051", "name": "テスト割り切れない金", "rarity": "rare", "group": 7005, "sp": 340},
]

OWNED_CHARAS = [
    {"id": 900101, "name": "[試験服]サンプルウマ", "chara_id": 9001, "chara_name": "サンプルウマ", "image_color": "", "variants": [
        {"rarity": 3, "rank": 1, "skills": ["テスト右回り○"]},
        # rank が高い状態にだけ増えるスキル（覚醒スキル）も所持スキル
        {"rarity": 3, "rank": 5, "skills": ["テスト右回り○", "テスト覚醒白", "テスト直線○", "テスト右回りの鬼", "テスト割り切れない金",
                                           "データに無い名前"]},
    ]},
]

OWNED_CSV = "\ufeff" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","kiremono","",""," ",""',
    '"setting","character","900101","[試験服]サンプルウマ","","",""',
    '"support","30304","slot1","テスト甲","","",""',
    '"goldChoice","support-30304-event-1390","1381","","","",""',
    '"scenarioEventChoice","seniorOctLinkChoice","mayano","","","",""',
    # ◎は所持スキルではないが、○（所持スキル）と同じ group。CSV は Lv1・出どころなし
    '"skill","700001","1:1:","テスト右回り○","","1","160"',
    # ○（所持スキル）: CSV は Lv1・出どころなし（持ち主が見せた 右回り○ の形）
    '"skill","700002","1:1:","テスト右回り○","","1","72"',
    # 所持スキルの金。CSV は Lv1・出どころなし
    '"skill","700004","1:1:","テスト右回りの鬼","","1","136"',
    # 所持スキル。CSV のほうが高い Lv（5）なら、そのまま
    '"skill","700011","1:5:","テスト覚醒白","テスト甲 [試験服]","5","75"',
    # 所持スキルではない行は触らない
    '"skill","700021","1:1:","テスト他人の白","","1","120"',
    # ◎の出どころが育成ウマ娘のキャラ名だけ・○（所持スキル）が Lv1 の出どころなし
    '"skill","700041","1:3:","テスト直線○","サンプルウマ","3","126"',
    '"skill","700042","1:1:","テスト直線○","","1","80"',
    # 割り戻せない行（135 × 100 が Lv1 の 80% で割り切れない）
    '"skill","700051","1:1:","テスト割り切れない金","","1","135"',
    '"skill","inheritance-unique-1","1:3:","継承の固有","","3","120"',
]) + "\n"


def owned_data(charas=None):
    return {"meta": {"fetched_at": "テスト", "commit": "abcdef1234"}, "skills": OWNED_SKILLS,
            "charas": OWNED_CHARAS if charas is None else charas}


def owned_parsed(text=OWNED_CSV, awakening_max=5, charas=None):
    parsed = uma_checker_csv.parse_text(text)
    data = owned_data(charas)
    uma_checker_csv.apply_skill_names(parsed, data["skills"])
    uma_checker_csv.apply_owned_skills(parsed, data, awakening_max)
    return parsed, dict((s["id"], s) for s in parsed["skills"])


LABEL = uma_checker_csv.OWNED_SOURCE_LABEL


class OwnedSkillsTest(unittest.TestCase):
    """所持スキルの行は Lv3 と出どころ「育成ウマ娘（所持スキル）」になり、◎と○は同じ Lv になる。"""

    def test_owned_row_becomes_lv3_with_owned_source(self):
        parsed, rows = owned_parsed()
        row = rows["700002"]
        self.assertEqual(row["hint_level"], 3)
        self.assertEqual(row["sources"], [LABEL])
        self.assertTrue(row["owned"])
        # 直す前の値は残す
        self.assertEqual((row["csv_hint_level"], row["csv_required_sp"], row["csv_sources"]), (1, 72, []))
        self.assertIn("所持スキル", row["name_note"])
        self.assertIn("Lv3 で数える", row["name_note"])
        # 覚醒スキル（高い rank にだけある）・金の所持スキルも同じ
        self.assertEqual(rows["700004"]["hint_level"], 3)
        self.assertEqual(rows["700004"]["sources"], [LABEL])
        self.assertTrue(parsed["owned_skills"]["applied"])
        self.assertEqual(parsed["owned_skills"]["outfit"], "[試験服]サンプルウマ")
        self.assertEqual(parsed["owned_skills"]["unresolved"], ["データに無い名前"])

    def test_required_sp_is_recounted_by_the_new_lv(self):
        _parsed, rows = owned_parsed()
        # 72（Lv1・80%）→ 素の SP 90 → Lv3 の 60% で 54
        self.assertEqual(rows["700002"]["required_sp"], 54)
        self.assertIn("72", rows["700002"]["name_note"])
        self.assertIn("54", rows["700002"]["name_note"])
        self.assertIn("uma-checker の画面で確かめる", rows["700002"]["name_note"])
        # 136（Lv1・80%）→ 素の SP 170 → Lv3 で 102
        self.assertEqual(rows["700004"]["required_sp"], 102)

    def test_pair_is_aligned_to_the_same_lv(self):
        _parsed, rows = owned_parsed()
        # ◎（所持スキルではない）も、同じ group の○（所持スキル）と同じ Lv3。160（Lv1）→ 素の SP 200 → 120
        self.assertEqual(rows["700001"]["hint_level"], rows["700002"]["hint_level"])
        self.assertEqual(rows["700001"]["hint_level"], 3)
        self.assertEqual(rows["700001"]["required_sp"], 120)
        # ◎の出どころは空のまま（所持スキルの行ではないので足さない）
        self.assertEqual(rows["700001"]["sources"], [])
        self.assertEqual(rows["700001"]["owned_kind"], "pair")
        # 逆向き: ◎が Lv3・出どころがキャラ名だけ、○（所持スキル）が Lv1 → 両方 Lv3、◎の出どころも「育成ウマ娘（所持スキル）」
        self.assertEqual((rows["700041"]["hint_level"], rows["700042"]["hint_level"]), (3, 3))
        self.assertEqual(rows["700041"]["sources"], [LABEL])
        self.assertEqual(rows["700041"]["required_sp"], 126)
        self.assertEqual(rows["700042"]["required_sp"], 60)

    def test_higher_csv_lv_and_other_rows_are_untouched(self):
        _parsed, rows = owned_parsed()
        # CSV が Lv5 の所持スキルは Lv5 のまま、SP もそのまま。もとの出どころも残し、所持スキルの出どころを足す
        self.assertEqual((rows["700011"]["hint_level"], rows["700011"]["required_sp"]), (5, 75))
        self.assertEqual(rows["700011"]["sources"], [LABEL, "テスト甲 [試験服]"])
        self.assertNotIn("所持スキル", rows["700011"]["name_note"])
        # 所持スキルでも同じ group でもない行は触らない
        other = rows["700021"]
        self.assertEqual((other["hint_level"], other["required_sp"], other["sources"]), (1, 120, []))
        self.assertNotIn("owned", other)

    def test_awakening_max_7_means_lv5(self):
        _parsed, rows = owned_parsed(awakening_max=7)
        self.assertEqual(rows["700002"]["hint_level"], 5)
        self.assertEqual(rows["700001"]["hint_level"], 5)
        # 素の SP 90 の Lv5（50%）
        self.assertEqual(rows["700002"]["required_sp"], 45)
        self.assertEqual(uma_checker_csv.owned_hint_level(5), 3)
        self.assertEqual(uma_checker_csv.owned_hint_level(7), 5)
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.owned_hint_level(6)

    def test_awakening_max_detected_from_owned_skill_count(self):
        # 省くと所持スキルの数で決める: 6 個なら 5（Lv3）、9 個なら 7（Lv5）
        parsed, rows = owned_parsed(awakening_max=None)
        self.assertEqual(parsed["owned_skills"]["awakening_max"], 5)
        self.assertEqual(rows["700002"]["hint_level"], 3)
        self.assertIn("所持スキル 6 個から", parsed["owned_skills"]["awakening_from"])
        nine = [dict(OWNED_CHARAS[0])]
        top = dict(OWNED_CHARAS[0]["variants"][1])
        top["skills"] = top["skills"] + ["増えた1", "増えた2", "増えた3"]
        nine[0]["variants"] = [OWNED_CHARAS[0]["variants"][0], top]
        parsed9, rows9 = owned_parsed(awakening_max=None, charas=nine)
        self.assertEqual(parsed9["owned_skills"]["awakening_max"], 7)
        self.assertEqual(rows9["700002"]["hint_level"], 5)
        self.assertIn("所持スキル 9 個から", uma_checker_csv.render_owned_markdown(parsed9["owned_skills"]))
        # 指定があれば数より指定が先
        parsed_fix, rows_fix = owned_parsed(awakening_max=5, charas=nine)
        self.assertEqual(rows_fix["700002"]["hint_level"], 3)

    def test_unrecountable_sp_stays_at_csv_value_with_a_note(self):
        _parsed, rows = owned_parsed()
        row = rows["700051"]
        self.assertEqual(row["hint_level"], 3)
        self.assertEqual(row["required_sp"], 135)
        self.assertIn("CSV の 135 のまま", row["name_note"])
        self.assertIn("uma-checker の画面で確かめる", row["name_note"])

    def test_unknown_knowledge_keeps_csv_sp(self):
        text = OWNED_CSV.replace('"setting","knowledge","kiremono","",""," ",""\n', "")
        _parsed, rows = owned_parsed(text)
        self.assertEqual(rows["700002"]["hint_level"], 3)
        self.assertEqual(rows["700002"]["required_sp"], 72)
        self.assertIn("uma-checker の画面で確かめる", rows["700002"]["name_note"])

    def test_without_chara_data_nothing_changes(self):
        parsed, rows = owned_parsed(charas=[])
        self.assertFalse(parsed["owned_skills"]["applied"])
        self.assertEqual((rows["700002"]["hint_level"], rows["700002"]["required_sp"], rows["700002"]["sources"]), (1, 72, []))
        text = uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル")
        self.assertIn("所持スキルは CSV のまま", text)

    def test_summary_counts_adjusted_rows_and_keeps_csv_sum(self):
        parsed, _rows = owned_parsed()
        summary = uma_checker_csv.summarize(parsed)
        self.assertGreater(summary["owned_hint_adjusted"], 0)
        self.assertNotEqual(summary["acquired_required_sp_sum"], summary["acquired_required_sp_sum_csv"])


class HumanListTest(unittest.TestCase):
    """人が見る一覧（Markdown）に、サポカの ID・選択式の金のグループ・継承固有のメモを出さない。"""

    def markdown(self):
        parsed, _rows = owned_parsed()
        return parsed, uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル")

    def test_no_support_id_gold_group_or_inherit_note(self):
        parsed, text = self.markdown()
        self.assertIn("| 枠 | 名前 |", text)
        self.assertIn("| slot1 | テスト甲 |", text)
        self.assertNotIn("30304", text)
        self.assertNotIn("support-30304-event-1390", text)
        self.assertNotIn("1381", text)
        self.assertNotIn("seniorOctLinkChoice", text)
        self.assertNotIn("mayano", text)
        self.assertNotIn("サポカの金の選択", text)
        self.assertNotIn("シナリオのイベントの選択", text)
        self.assertNotIn("どの継承固有か", text)
        self.assertNotIn("データに無い ID", text)
        # 継承固有の行そのものは残る
        self.assertIn("inheritance-unique-1", text)

    def test_owned_section_and_source_are_shown(self):
        _parsed, text = self.markdown()
        self.assertIn("## 育成ウマ娘の所持スキル", text)
        self.assertIn("| テスト右回り○ | 1 → 3 |", text)
        self.assertIn("72 → 54", text)
        self.assertIn(LABEL, text)

    def test_json_keeps_machine_columns(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "uma-skill-plan.csv")
            with io.open(path, "w", encoding="utf-8", newline="") as f:
                f.write(OWNED_CSV)
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(uma_data, "load_converted", return_value=owned_data()), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = uma_checker_csv.main([path, "--json", "--awakening-max", "7"], root=root)
                code_md = uma_checker_csv.main([path], root=root)
            self.assertEqual(code, 0)
            self.assertEqual(code_md, 0)
            self.assertEqual(err.getvalue(), "")
            result = json.loads(out.getvalue().split("\n## ")[0])
            # 機械向けの列は残る（サポカの ID・金の選択・イベントの選択）
            self.assertEqual(result["supports"][0]["card_id"], "30304")
            self.assertEqual(result["gold_choices"][0]["group"], "support-30304-event-1390")
            self.assertEqual(result["scenario_event_choices"][0]["group"], "seniorOctLinkChoice")
            self.assertEqual(result["owned_skills"]["hint_level"], 5)
            self.assertTrue(result["owned_skills"]["applied"])
            # --awakening-max は 5 と 7 だけ
            err2 = io.StringIO()
            with mock.patch.object(uma_data, "load_converted", return_value=owned_data()), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err2):
                self.assertEqual(uma_checker_csv.main([path, "--awakening-max", "6"], root=root), 1)
            self.assertIn("--awakening-max", err2.getvalue())


SETTINGS_CSV = "\ufeff" + "\n".join([
    '"kind","id","value","name","source","hintLevel","requiredSp"',
    '"setting","knowledge","kiremono","","","",""',
    '"setting","character","106701","サトノダイヤモンド","","",""',
    '"setting","scenarioChoice","shuntaisai","","","",""',
    '"setting","scenario","shuntaisai","駿大祭シナリオ","","",""',
    '"setting","course","nakayama","中山","","",""',
    '"setting","distance","2500","","","",""',
    '"setting","surface","turf","","","",""',
    '"setting","turn","right","","","",""',
    '"setting","season","winter","冬","","",""',
    '"setting","runningStyle","sashi","差し","","",""',
    '"setting","weather","sunny","","","",""',
    '"setting","groundCondition","good","","","",""',
    '"setting","timeOfDay","day","","","",""',
    '"setting","mystery","zzz_unknown","","","",""',
    '"skill","900004","1:1:","テスト因子スキル","","1","120"',
]) + "\n"


class SettingJapaneseTest(unittest.TestCase):
    """人が見る前提の表は、英語のコードを日本語に読み替える（--json はコードのまま。2026-12-20）。"""

    def setUp(self):
        self.parsed = uma_checker_csv.parse_text(SETTINGS_CSV)
        self.text = uma_checker_csv.render_markdown(self.parsed, [], "取得にしたスキル")

    def row(self, label):
        for line in self.text.splitlines():
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells and cells[0] == label:
                return cells
        self.fail("%s の行がありません" % label)

    def test_codes_are_read_in_japanese(self):
        self.assertEqual(self.row("コース")[1], "中山")
        self.assertEqual(self.row("回り")[1], "右回り")
        self.assertEqual(self.row("脚質")[1], "差し")
        self.assertEqual(self.row("切れ者／勉強家")[1], "切れ者")
        self.assertEqual(self.row("芝／ダート")[1], "芝")
        self.assertEqual(self.row("距離")[1], "2500m")
        self.assertEqual(self.row("季節")[1], "冬")
        self.assertEqual(self.row("天候")[1], "晴")
        self.assertEqual(self.row("バ場")[1], "良")
        self.assertEqual(self.row("時間帯")[1], "昼")
        self.assertEqual(self.row("シナリオ")[1], "駿大祭シナリオ")
        self.assertEqual(self.row("シナリオの選択")[1], "駿大祭シナリオ")

    def test_no_english_code_is_left_for_known_values(self):
        table = self.text.split("## サポカ")[0]
        for code in ("nakayama", "right", "sashi", "kiremono", "scenarioChoice", "shuntaisai", "turf", "winter", "sunny", "good", "day"):
            self.assertNotIn(code, table)

    def test_character_keeps_id_and_name(self):
        self.assertEqual(self.row("育成ウマ娘")[1:3], ["106701", "サトノダイヤモンド"])

    def test_unknown_code_is_not_guessed(self):
        self.assertIn("| mystery | zzz_unknown |", self.text)

    def test_unknown_value_of_known_setting_stays_as_code(self):
        parsed = uma_checker_csv.parse_text(SETTINGS_CSV.replace(",\"turn\",\"right\"", ",\"turn\",\"straight\""))
        shown, _name = uma_checker_csv.setting_value_ja(parsed, "turn")
        self.assertEqual(shown, "straight")

    def test_scenario_choice_without_scenario_row_stays_as_code(self):
        parsed = uma_checker_csv.parse_text(SETTINGS_CSV.replace('"setting","scenario","shuntaisai","駿大祭シナリオ","","",""\n', ""))
        self.assertEqual(uma_checker_csv.setting_value_ja(parsed, "scenarioChoice")[0], "shuntaisai")

    def test_json_values_stay_as_codes(self):
        self.assertEqual(self.parsed["settings"]["course"]["value"], "nakayama")
        self.assertEqual(self.parsed["settings"]["turn"]["value"], "right")
        self.assertEqual(self.parsed["settings"]["knowledge"]["value"], "kiremono")


if __name__ == "__main__":
    unittest.main()
