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
    # 所持スキルの行（必要 SP は CSV のまま）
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

    def test_required_sp_stays_at_csv_value(self):
        # 必要 SP は数え直さない（uma-checker の下のバーの数字が正）。Lv を直しても CSV の値のまま
        _parsed, rows = owned_parsed()
        self.assertEqual(rows["700002"]["required_sp"], 72)
        self.assertEqual(rows["700004"]["required_sp"], 136)
        self.assertNotIn("数え直", rows["700002"]["name_note"])

    def test_pair_is_aligned_to_the_same_lv(self):
        _parsed, rows = owned_parsed()
        # ◎（所持スキルではない）も、同じ group の○（所持スキル）と同じ Lv3。160（Lv1）→ 素の SP 200 → 120
        self.assertEqual(rows["700001"]["hint_level"], rows["700002"]["hint_level"])
        self.assertEqual(rows["700001"]["hint_level"], 3)
        self.assertEqual(rows["700001"]["required_sp"], 160)
        # ◎の出どころは空のまま（所持スキルの行ではないので足さない）
        self.assertEqual(rows["700001"]["sources"], [])
        self.assertEqual(rows["700001"]["owned_kind"], "pair")
        # 逆向き: ◎が Lv3・出どころがキャラ名だけ、○（所持スキル）が Lv1 → 両方 Lv3、◎の出どころも「育成ウマ娘（所持スキル）」
        self.assertEqual((rows["700041"]["hint_level"], rows["700042"]["hint_level"]), (3, 3))
        self.assertEqual(rows["700041"]["sources"], [LABEL])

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
        self.assertEqual(rows["700002"]["required_sp"], 72)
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

    def test_unknown_knowledge_keeps_csv_sp(self):
        text = OWNED_CSV.replace('"setting","knowledge","kiremono","",""," ",""\n', "")
        _parsed, rows = owned_parsed(text)
        self.assertEqual(rows["700002"]["hint_level"], 3)
        self.assertEqual(rows["700002"]["required_sp"], 72)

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
        csv_sum = sum((s["csv_required_sp"] if "csv_required_sp" in s else s["required_sp"]) or 0
                      for s in uma_checker_csv.acquired_skills(parsed))
        self.assertEqual(summary["acquired_required_sp_sum"], csv_sum)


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
        self.assertNotIn("72 → 54", text)
        self.assertIn("CSV の値のまま", text)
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


# テキストの入力（2026-12-22 以降の uma-checker の「取得スキル全て」「因子要件のみ」のコピー＋前提の JSON）-----------------
# 見本の名前・ID・SP は架空。umasim の sp は累積（◎ 200 = ◎ 110 ＋ ○ 90、金 360 = 金 180 ＋ 下位の白 180）。
TEXT_SKILLS = [
    {"id": "600001", "name": "テスト右回り◎", "rarity": "normal", "group": 6000, "sp": 200},
    {"id": "600002", "name": "テスト右回り○", "rarity": "normal", "group": 6000, "sp": 90},
    # × は下位にしない
    {"id": "600003", "name": "テスト右回り×", "rarity": "minus", "group": 6000, "sp": 50},
    {"id": "600004", "name": "テスト右回りの鬼", "rarity": "rare", "group": 6000, "sp": 330},
    {"id": "600011", "name": "テスト金", "rarity": "rare", "group": 6001, "sp": 360},
    {"id": "600012", "name": "テスト白", "rarity": "normal", "group": 6001, "sp": 180},
    # 同じ sp の進化スキルは下位にも上位にもしない
    {"id": "600013", "name": "テスト金の進化", "rarity": "evo", "group": 6001, "sp": 360},
    # 切れ者 Lv2 は 70%。浮動小数点で 170 × (0.8 − 0.1) を掛けると 118 になるが、サイトは 119
    {"id": "600021", "name": "テスト直線", "rarity": "normal", "group": 6002, "sp": 170},
    {"id": "600031", "name": "テスト単独", "rarity": "normal", "group": 6003, "sp": 70},
    {"id": "600041", "name": "テスト所持", "rarity": "normal", "group": 6004, "sp": 150},
    {"id": "600051", "name": "テスト同名", "rarity": "normal", "group": 6005, "sp": 100},
    {"id": "600052", "name": "テスト同名", "rarity": "rare", "group": 6006, "sp": 200},
]

TEXT_CHARAS = [
    {"id": 900201, "name": "[試験服]テキストウマ", "chara_id": 9002, "chara_name": "テキストウマ", "image_color": "", "variants": [
        {"rarity": 3, "rank": 5, "skills": ["テスト所持", "テスト白"]},
    ]},
]

TEXT_CARDS = [{"id": 30001, "name": "[甲]テストカード", "chara": "テストカード"}]

# 必要 SP（切れ者）: テスト所持 Lv1 150×80%=120、テスト白 Lv3 180×60%=108、テスト金 Lv5→金は Lv3 まで (360−180)×60%=108、
# テスト直線 Lv2 170×70%=119、テスト右回り◎ Lv5 200×50%=100、テスト単独 Lv5 70×50%=35。和 590 ＋ 継承固有 240 = 830
FULL_TEXT = "\r\n".join([
    "合計スキル数: 8",
    "総SP: 830pt（現在のヒント・割引設定）",
    "",
    "ウマ娘所持スキル（2スキル）",
    "テスト所持（Lv 1）",
    "テスト白（Lv 3）",
    "",
    "シナリオ（1スキル）",
    "テスト金（Lv 5）",
    "",
    "サポカ1：テストカード（1スキル）",
    "テスト直線（Lv 2）",
    "",
    "パッシブ（2スキル）",
    "テスト右回り◎（Lv 5）",
    "テスト単独（Lv 5）",
    "",
    "継承固有（2スキル）",
    "継承固有（Lv 3）",
    "継承固有（Lv 3）",
]) + "\r\n"

# 「因子要件のみ」では ◎ のスキルが ○ の名前で出る。因子要件 Lv3: 200×60%+70×60%=162、Lv5: 100+35=135、取得元 590−135=455
FACTOR_TEXT = "\n".join([
    "合計スキル数: 2",
    "総SP: 830pt（取得スキル全体・現在のヒント・割引設定）",
    "",
    "Tier 未分類（2スキル）",
    "テスト右回り○（Lv 5）",
    "テスト単独（Lv 5）",
    "",
    "因子要件SP（ヒントLv3）: 162pt",
    "因子要件SP（ヒントLv5）: 135pt",
    "育成ウマ娘・サポカ・シナリオから取得するスキルのSP合計: 455pt（現在のヒント設定）",
    "継承固有スキルのSP合計: 240pt",
    "総合計（Lv3因子要件＋取得元＋継承固有）: 857pt",
    "総合計（Lv5因子要件＋取得元＋継承固有）: 830pt",
]) + "\n"

PREMISE = {"character": "[試験服]テキストウマ", "knowledge": "切れ者", "course": "中山", "distance": 2500, "surface": "芝",
           "turn": "右回り", "runningStyle": "差し", "supports": ["[甲]テストカード", "[乙]ほかのカード"]}


def text_parsed_sp(full=FULL_TEXT, factor=FACTOR_TEXT, premise=None, inherit_sp=None, sp=None):
    return uma_checker_csv.parse_text_inputs(full, factor, dict(PREMISE) if premise is None else premise, text_data(), inherit_sp, sp)


def text_data():
    return {"meta": {"fetched_at": "テスト", "commit": "abcdef1234"}, "skills": TEXT_SKILLS + INHERIT_SKILLS,
            "charas": TEXT_CHARAS, "cards": TEXT_CARDS}


def text_parsed(full=FULL_TEXT, factor=FACTOR_TEXT, premise=None, inherit_sp=None):
    return uma_checker_csv.parse_text_inputs(full, factor, dict(PREMISE) if premise is None else premise, text_data(), inherit_sp)


def text_rows(parsed):
    return dict((s["name"], s) for s in parsed["skills"])


class RequiredSpTest(unittest.TestCase):
    """必要 SP の数え方（素の SP の和 × 割引の千分率 ÷ 1000 の切り捨て）。"""

    def setUp(self):
        self.index = uma_checker_csv._group_index(TEXT_SKILLS)
        self.by_name = dict((s["name"], s) for s in TEXT_SKILLS if s["name"] != "テスト同名")

    def sp(self, name, lv, knowledge="kiremono", shown=None):
        return uma_checker_csv.required_sp(self.by_name[name], self.index, lv, knowledge, shown)

    def test_own_sp_subtracts_the_largest_lower_white(self):
        own = lambda n: uma_checker_csv.own_sp(self.by_name[n], self.index)  # noqa: E731
        self.assertEqual((own("テスト右回り◎"), own("テスト右回り○"), own("テスト右回りの鬼"), own("テスト金")), (110, 90, 130, 180))

    def test_white_with_lower_counts_both_and_gold_counts_itself_only(self):
        self.assertEqual(self.sp("テスト右回り◎", 5), 100)        # (110 + 90) × 50%
        self.assertEqual(self.sp("テスト右回りの鬼", 3), 78)      # 130 × 60%（下位の白を含まない）

    def test_gold_hint_level_is_capped_at_3(self):
        self.assertEqual(self.sp("テスト金", 5), self.sp("テスト金", 3))
        self.assertEqual(self.sp("テスト金", 5), 108)

    def test_integer_floor_matches_the_site(self):
        # 浮動小数点で掛けると 118。サイトは 119
        self.assertEqual(self.sp("テスト直線", 2), 119)

    def test_all_knowledge_tables(self):
        self.assertEqual([self.sp("テスト右回り◎", lv, "benkyoka") for lv in range(6)], [192, 172, 152, 132, 122, 112])
        self.assertEqual([self.sp("テスト右回り◎", lv, "normal") for lv in range(6)], [200, 180, 160, 140, 130, 120])
        # 継承固有の表（INHERIT_DISCOUNT）と同じ割引
        for key, code in (("kiremono", "kiremono"), ("benkyo", "benkyoka"), ("none", "normal")):
            table = uma_checker_csv.INHERIT_DISCOUNT[key][1]
            self.assertEqual([self.sp("テスト右回り◎", lv, code) for lv in range(6)], [200 * pct // 100 for pct in table])

    def test_name_ending_with_circle_counts_the_lower_only(self):
        # 古い CSV では ◎ の ID に ○ の名前が付き、○ の分だけが出ていた
        self.assertEqual(self.sp("テスト右回り◎", 3, shown="テスト右回り○"), 54)


class TextParseTest(unittest.TestCase):
    """テキストの読み方。"""

    def test_sections_and_crlf(self):
        full = uma_checker_csv.parse_checker_text(FULL_TEXT)
        self.assertEqual((full["total_count"], full["total_sp"]), (8, 830))
        self.assertEqual([s["title"] for s in full["sections"]],
                         ["ウマ娘所持スキル", "シナリオ", "サポカ1：テストカード", "パッシブ", "継承固有"])
        self.assertEqual(full["sections"][0]["rows"][0]["name"], "テスト所持")
        self.assertEqual(full["sections"][0]["rows"][0]["hint_level"], 1)

    def test_factor_sums(self):
        factor = uma_checker_csv.parse_checker_text(FACTOR_TEXT, "因子要件のみ")
        self.assertEqual(factor["sums"], {"factor_lv3": 162, "factor_lv5": 135, "source": 455, "inherit": 240,
                                          "total_lv3": 857, "total_lv5": 830})

    def test_cut_copy_stops(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_checker_text(FULL_TEXT.replace("テスト単独（Lv 5）\r\n", ""))
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_checker_text(FULL_TEXT.replace("合計スキル数: 8", "合計スキル数: 9"))
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_checker_text(FULL_TEXT.replace("総SP: 830pt", "そうSP 830"))

    def test_premise_codes_and_unknown_key(self):
        settings, supports, knowledge = uma_checker_csv.parse_premise(PREMISE)
        self.assertEqual(knowledge, "kiremono")
        self.assertEqual(settings["turn"], {"value": "right", "name": "右回り"})
        self.assertEqual(settings["runningStyle"]["value"], "sashi")
        self.assertEqual(settings["distance"]["value"], "2500")
        self.assertEqual([c["slot"] for c in supports], ["slot1", "slot2"])
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_premise(dict(PREMISE, runnigStyle="差し"))
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            uma_checker_csv.parse_premise(dict(PREMISE, knowledge="天才"))


class TextInputTest(unittest.TestCase):
    """必要 SP を数えて総SP と照らすこと。"""

    def test_required_sp_and_totals(self):
        parsed = text_parsed()
        rows = text_rows(parsed)
        self.assertEqual(dict((n, rows[n]["required_sp"]) for n in ("テスト所持", "テスト白", "テスト金", "テスト直線", "テスト右回り◎", "テスト単独")),
                         {"テスト所持": 120, "テスト白": 108, "テスト金": 108, "テスト直線": 119, "テスト右回り◎": 100, "テスト単独": 35})
        check = parsed["text_check"]
        self.assertEqual((check["computed_total_sp"], check["site_total_sp"], check["inherit_sp"]), (830, 830, 240))
        self.assertEqual([(c["computed"], c["site"]) for c in check["checks"]], [(830, 830), (135, 135), (162, 162), (455, 455)])
        self.assertEqual(parsed["settings"]["knowledge"]["value"], "kiremono")
        self.assertEqual(parsed["input_kind"], "text")

    def test_factor_marks_absorb_double_and_single_circle(self):
        rows = text_rows(text_parsed())
        self.assertTrue(rows["テスト右回り◎"]["factor_mark"])
        self.assertTrue(rows["テスト単独"]["factor_mark"])
        self.assertFalse(rows["テスト金"]["factor_mark"])

    def test_sources_from_section_titles(self):
        parsed = text_parsed()
        rows = text_rows(parsed)
        self.assertEqual(rows["テスト所持"]["sources"], [uma_checker_csv.OWNED_SOURCE_LABEL])
        self.assertEqual(rows["テスト金"]["sources"], ["シナリオ"])
        # 前提の同じ枠のサポカの名前と合わせて、CSV と同じ「キャラ [称号]」の形
        self.assertEqual(rows["テスト直線"]["sources"], ["テストカード [甲]"])
        self.assertEqual(rows["テスト右回り◎"]["sources"], [])
        self.assertEqual(parsed["text_check"]["categories"], ["パッシブ"])
        self.assertEqual(parsed["supports"][0]["card_id"], "30001")
        self.assertEqual(parsed["supports"][1]["card_id"], "")

    def test_character_is_like_csv(self):
        # CSV の character の行と同じ形（value＝衣装の ID・name＝衣装の名前）。引けなければ両方に前提の値
        self.assertEqual(text_parsed()["settings"]["character"], {"value": "900201", "name": "[試験服]テキストウマ"})
        other = text_parsed(premise=dict(PREMISE, character="[別服]だれか"))["settings"]["character"]
        self.assertEqual(other, {"value": "[別服]だれか", "name": "[別服]だれか"})

    def test_load_text_with_given_data_and_sp_dict(self):
        with tempfile.TemporaryDirectory() as root:
            paths = []
            for name, body in (("full.txt", FULL_DEBUFF), ("premise.json", json.dumps(PREMISE, ensure_ascii=False))):
                paths.append(os.path.join(root, name))
                with io.open(paths[-1], "w", encoding="utf-8", newline="") as f:
                    f.write(body)
            parsed = uma_checker_csv.load_text(paths[0], None, paths[1], root, inherit_sp=240, sp_args={"テストデバフ": 35},
                                               data=text_data())
        self.assertEqual(text_rows(parsed)["テストデバフ"]["sp_from"], "manual")
        self.assertTrue(parsed["owned_skills"]["applied"])

    def test_inherit_rows_have_no_individual_sp(self):
        parsed = text_parsed()
        inherit = [s for s in parsed["skills"] if s["id"].startswith("inheritance-unique")]
        self.assertEqual([s["id"] for s in inherit], ["inheritance-unique-1", "inheritance-unique-2"])
        self.assertTrue(all(s["required_sp"] is None and s["hint_level"] == 3 for s in inherit))

    def test_knowledge_is_decided_from_total_when_missing(self):
        premise = dict(PREMISE)
        del premise["knowledge"]
        check = text_parsed(premise=premise)["text_check"]
        self.assertEqual((check["knowledge"], check["knowledge_from"]), ("kiremono", "総SP から決めた"))

    def test_knowledge_cannot_be_decided_stops(self):
        premise = dict(PREMISE)
        del premise["knowledge"]
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(full=FULL_TEXT.replace("総SP: 830pt", "総SP: 831pt"), factor=None, premise=premise, inherit_sp=240)
        self.assertIn("本人に聞いて", str(cm.exception))

    def test_wrong_knowledge_stops_with_hint(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(premise=dict(PREMISE, knowledge="勉強家"))
        self.assertIn("切れ者 で数えると合います", str(cm.exception))

    def test_total_mismatch_stops_with_difference(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(full=FULL_TEXT.replace("総SP: 830pt", "総SP: 849pt"), factor=None, inherit_sp=240)
        message = str(cm.exception)
        self.assertIn("数えた和 830・サイト 849・差 -19", message)
        self.assertIn("数え方に仮定が入る行", message)

    def test_factor_sum_mismatch_stops(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(factor=FACTOR_TEXT.replace("因子要件SP（ヒントLv5）: 135pt", "因子要件SP（ヒントLv5）: 136pt"))
        self.assertIn("因子要件SP（ヒントLv5）", str(cm.exception))

    def test_ambiguous_name_stops(self):
        full = FULL_TEXT.replace("テスト単独（Lv 5）", "テスト同名（Lv 5）")
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(full=full, factor=None, inherit_sp=240)
        self.assertIn("同じ名前が 2 件", str(cm.exception))

    def test_inherit_sp_needs_factor_text_or_option(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(factor=None)
        self.assertIn("--inherit-sp", str(cm.exception))
        parsed = text_parsed(factor=None, inherit_sp=240)
        self.assertEqual(parsed["text_check"]["inherit_from"], "--inherit-sp")
        self.assertFalse(any(s["factor_mark"] for s in parsed["skills"]))
        with self.assertRaises(uma_checker_csv.CheckerCsvError):
            text_parsed(inherit_sp=200)

    def test_lower_of_acquired_white_is_not_counted(self):
        # ◎ と ○ を両方取得にすると、○ は総SP に数えない（◎ 100 だけ）。金の下位の白は数える（上の見本のテスト白）
        full = "\n".join(["合計スキル数: 2", "総SP: 100pt（現在のヒント・割引設定）", "", "パッシブ（2スキル）",
                          "テスト右回り◎（Lv 5）", "テスト右回り○（Lv 5）"]) + "\n"
        parsed = text_parsed(full=full, factor=None)
        rows = text_rows(parsed)
        self.assertEqual(rows["テスト右回り○"]["required_sp"], 45)
        self.assertFalse(rows["テスト右回り○"]["counted_in_total"])
        self.assertTrue(rows["テスト右回り◎"]["counted_in_total"])
        self.assertEqual(parsed["text_check"]["computed_total_sp"], 100)

    def test_factor_circle_with_both_acquired_stops(self):
        full = "\n".join(["合計スキル数: 2", "総SP: 100pt（現在のヒント・割引設定）", "", "パッシブ（2スキル）",
                          "テスト右回り◎（Lv 5）", "テスト右回り○（Lv 5）"]) + "\n"
        factor = "\n".join(["合計スキル数: 1", "総SP: 100pt（取得スキル全体）", "", "Tier 未分類（1スキル）", "テスト右回り○（Lv 5）"]) + "\n"
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed(full=full, factor=factor)
        self.assertIn("どちらが因子要件か分かりません", str(cm.exception))

    def test_owned_skill_lv_is_raised_but_sp_stays(self):
        parsed = text_parsed()
        report = uma_checker_csv.apply_owned_skills(parsed, text_data(), 5)
        self.assertTrue(report["applied"])
        row = text_rows(parsed)["テスト所持"]
        self.assertEqual((row["csv_hint_level"], row["hint_level"]), (1, 3))
        # 必要 SP はテキストの Lv（1）で数えて総SP と照らした値のまま
        self.assertEqual(row["required_sp"], 120)
        self.assertIn("必要 SP はテキストの Lv で数えて総SP と照らした値のまま", row["name_note"])
        text = uma_checker_csv.render_markdown(parsed, uma_checker_csv.acquired_skills(parsed), "取得にしたスキル")
        self.assertIn("サイトのテキストの Lv で数えて総SP と照らした値のまま", text)
        self.assertIn("| テスト所持 | 1 → 3 |", text)


class TextMainTest(unittest.TestCase):
    """コマンドの入口の --text。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.paths = {}
        for name, body in (("full.txt", FULL_TEXT), ("factor.txt", FACTOR_TEXT), ("premise.json", json.dumps(PREMISE, ensure_ascii=False)),
                           ("plan.csv", SAMPLE)):
            path = os.path.join(self.root, name)
            with io.open(path, "w", encoding="utf-8", newline="") as f:
                f.write(body)
            self.paths[name] = path

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, args, with_data=True):
        out, err = io.StringIO(), io.StringIO()
        patcher = mock.patch.object(uma_data, "load_converted", return_value=text_data()) if with_data else contextlib.nullcontext()
        with patcher, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = uma_checker_csv.main(args, root=self.root)
        return code, out.getvalue(), err.getvalue()

    def text_args(self):
        return ["--text", self.paths["full.txt"], "--factor-text", self.paths["factor.txt"], "--premise", self.paths["premise.json"]]

    def test_markdown(self):
        code, out, err = self.run_main(self.text_args())
        self.assertEqual(code, 0, err)
        self.assertIn("## サイトの総SP との照合", out)
        self.assertIn("- 総SP: 数えた和 830 ＝ サイト 830", out)
        self.assertIn("| ○ | テスト直線 | 600021 | 2 | 119 | テストカード [甲] |", out)
        self.assertIn("必要 SP（数えた値）", out)
        self.assertIn("## 前提（前提の JSON）", out)
        self.assertIn("| 回り | 右回り |", out)

    def test_json(self):
        code, out, err = self.run_main(self.text_args() + ["--json", "--inherit", "テスト継承ア:3"])
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result["input_kind"], "text")
        self.assertEqual(result["text_check"]["computed_total_sp"], 830)
        self.assertEqual(result["summary"]["computed_total_sp"], 830)
        self.assertEqual(result["gold_choices"], [])
        self.assertEqual(result["inherit_uniques"][0]["required_sp"], 120)
        rows = dict((s["name"], s) for s in result["skills"])
        self.assertEqual(rows["テスト右回り◎"]["mark"], "factor")
        self.assertEqual(rows["テスト右回り◎"]["umasim_id"], "600001")

    def test_option_combinations_stop(self):
        code, _out, err = self.run_main([self.paths["plan.csv"]] + self.text_args())
        self.assertEqual(code, 1)
        self.assertIn("同時に使えません", err)
        code, _out, err = self.run_main(self.text_args() + ["--alt", self.paths["plan.csv"]])
        self.assertEqual(code, 1)
        self.assertIn("--alt", err)
        code, _out, err = self.run_main([self.paths["plan.csv"], "--premise", self.paths["premise.json"]])
        self.assertEqual(code, 1)
        self.assertIn("--text と一緒に使う", err)
        code, _out, err = self.run_main(["--text", self.paths["full.txt"], "--factor-text", self.paths["factor.txt"]])
        self.assertEqual(code, 1)
        self.assertIn("--premise", err)
        code, _out, err = self.run_main([])
        self.assertEqual(code, 1)

    def test_without_data_stops(self):
        code, out, err = self.run_main(self.text_args(), with_data=False)
        self.assertEqual(code, 1)
        self.assertIn("uma-data", err)
        self.assertEqual(out, "")


# umasim のデータに無いスキル（デバフなど）。見本の「テスト単独」（切れ者 Lv5 で 35）を、データに無い名前に替える
UNKNOWN = uma_checker_csv.UNKNOWN_SKILL_NOTE
FULL_DEBUFF = FULL_TEXT.replace("テスト単独（Lv 5）", "テストデバフ（Lv 5）")
FACTOR_DEBUFF = FACTOR_TEXT.replace("テスト単独（Lv 5）", "テストデバフ（Lv 5）")
# データに無いスキルを2つ（テスト単独 35 → テストデバフ、テスト直線 119 → テスト焦り）
FULL_TWO = FULL_DEBUFF.replace("テスト直線（Lv 2）", "テスト焦り（Lv 2）")


class UnknownSkillTest(unittest.TestCase):
    """umasim のデータに無いスキルを、--sp の値か総SP との差で数えること。"""

    def test_single_unknown_is_decided_from_total(self):
        parsed = text_parsed_sp(full=FULL_DEBUFF, factor=FACTOR_DEBUFF)
        row = text_rows(parsed)["テストデバフ"]
        self.assertEqual((row["required_sp"], row["id"], row["umasim_id"], row["sp_from"]), (35, "", None, "diff"))
        self.assertTrue(row["factor_mark"])
        self.assertIn("総SP との差から決めた", row["name_note"])
        self.assertIn(UNKNOWN, row["name_note"])
        check = parsed["text_check"]
        self.assertEqual(check["computed_total_sp"], 830)
        self.assertEqual(check["unknown_skills"], [{"name": "テストデバフ", "hint_level": 5, "sp": 35, "from": "diff"}])
        # 因子要件の Lv5 の和では照らすが、Lv3 の値は分からないので照らさない
        self.assertEqual([c["label"] for c in check["checks"]],
                         ["総SP", "因子要件SP（ヒントLv5）", "育成ウマ娘・サポカ・シナリオから取得するスキルのSP合計"])
        self.assertTrue(any("ヒントLv3" in t for t in check["skipped_checks"]))
        text = uma_checker_csv.render_text_check_markdown(check)
        self.assertIn("- 総SP との差から決めた必要 SP: テストデバフ（Lv5）35（%s）" % UNKNOWN, text)

    def test_single_unknown_without_factor_text(self):
        row = text_rows(text_parsed_sp(full=FULL_DEBUFF, factor=None, inherit_sp=240))["テストデバフ"]
        self.assertEqual(row["required_sp"], 35)

    def test_two_unknowns_stop_with_names(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed_sp(full=FULL_TWO, factor=FACTOR_DEBUFF)
        message = str(cm.exception)
        for text in ("テストデバフ", "テスト焦り", "--sp 名前:値", UNKNOWN):
            self.assertIn(text, message)

    def test_manual_sp_for_each_unknown(self):
        parsed = text_parsed_sp(full=FULL_TWO, factor=FACTOR_DEBUFF, sp=["テストデバフ:35", "テスト焦り：119"])
        rows = text_rows(parsed)
        self.assertEqual((rows["テスト焦り"]["required_sp"], rows["テスト焦り"]["id"], rows["テスト焦り"]["sp_from"]), (119, "", "manual"))
        self.assertIn("画面の値を手で入れた", rows["テスト焦り"]["name_note"])
        self.assertIn(UNKNOWN, rows["テスト焦り"]["name_note"])
        self.assertEqual(parsed["text_check"]["computed_total_sp"], 830)
        # 手で入れた値も照合の和に入るので、違えば止まる
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed_sp(full=FULL_TWO, factor=FACTOR_DEBUFF, sp=["テストデバフ:35", "テスト焦り:120"])
        self.assertIn("差 +1", str(cm.exception))
        self.assertIn("手で入れた", str(cm.exception))

    def test_manual_sp_and_one_left_is_decided_from_total(self):
        row = text_rows(text_parsed_sp(full=FULL_TWO, factor=FACTOR_DEBUFF, sp=["テスト焦り:119"]))["テストデバフ"]
        self.assertEqual((row["required_sp"], row["sp_from"]), (35, "diff"))

    def test_strange_difference_stops(self):
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed_sp(full=FULL_DEBUFF.replace("総SP: 830pt", "総SP: 790pt"), factor=None, inherit_sp=240)
        self.assertIn("= -5", str(cm.exception))
        self.assertIn(UNKNOWN, str(cm.exception))

    def test_difference_against_breakdown_must_agree(self):
        factor = FACTOR_DEBUFF.replace("因子要件SP（ヒントLv5）: 135pt", "因子要件SP（ヒントLv5）: 136pt")
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed_sp(full=FULL_DEBUFF, factor=factor)
        self.assertIn("総SP との差は 35、因子要件SP（ヒントLv5） との差は 36", str(cm.exception))

    def test_difference_needs_knowledge(self):
        premise = dict(PREMISE)
        del premise["knowledge"]
        with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
            text_parsed_sp(full=FULL_DEBUFF, factor=FACTOR_DEBUFF, premise=premise)
        self.assertIn("切れ者／勉強家が要ります", str(cm.exception))
        # --sp で渡せば knowledge は総SP から決まる
        parsed = text_parsed_sp(full=FULL_DEBUFF, factor=FACTOR_DEBUFF, premise=premise, sp=["テストデバフ:35"])
        self.assertEqual(parsed["text_check"]["knowledge_from"], "総SP から決めた")

    def test_sp_option_errors(self):
        for sp, words in ((["テストデバフ"], "名前:値"), (["テストデバフ:0"], "1 以上"), (["テストデバフ:35", "テストデバフ:36"], "2回"),
                          (["無い名前:35"], "取得スキル全てにありません"), (["テスト金:108"], "スクリプトが数えます")):
            with self.assertRaises(uma_checker_csv.CheckerCsvError) as cm:
                text_parsed_sp(full=FULL_DEBUFF, factor=FACTOR_DEBUFF, sp=sp)
            self.assertIn(words, str(cm.exception))

    def test_sp_resolves_ambiguous_name(self):
        full = FULL_TEXT.replace("テスト単独（Lv 5）", "テスト同名（Lv 5）")
        row = text_rows(text_parsed_sp(full=full, factor=None, inherit_sp=240, sp=["テスト同名:35"]))["テスト同名"]
        self.assertEqual((row["required_sp"], row["sp_from"]), (35, "manual"))


class UnknownSkillMainTest(TextMainTest):
    """コマンドの入口の --sp。"""

    def setUp(self):
        super().setUp()
        for name, body in (("full.txt", FULL_TWO), ("factor.txt", FACTOR_DEBUFF)):
            with io.open(self.paths[name], "w", encoding="utf-8", newline="") as f:
                f.write(body)

    def test_markdown(self):
        code, out, err = self.run_main(self.text_args() + ["--sp", "テストデバフ:35", "--sp", "テスト焦り:119"])
        self.assertEqual(code, 0, err)
        self.assertIn("- 手で入れた必要 SP（--sp）: テスト焦り（Lv2）119", out)
        self.assertIn("| ○ | テスト焦り |  | 2 | 119 |", out)

    def test_json(self):
        code, out, err = self.run_main(self.text_args() + ["--json", "--sp", "テスト焦り:119"])
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual([(u["name"], u["from"]) for u in result["text_check"]["unknown_skills"]],
                         [("テスト焦り", "manual"), ("テストデバフ", "diff")])

    def test_option_combinations_stop(self):
        code, _out, err = self.run_main([self.paths["plan.csv"], "--sp", "テスト焦り:119"])
        self.assertEqual(code, 1)
        self.assertIn("--sp は --text と一緒に使う", err)

    def test_without_data_stops(self):
        code, _out, err = self.run_main(self.text_args() + ["--sp", "テスト焦り:119"], with_data=False)
        self.assertEqual(code, 1)
        self.assertIn("uma-data", err)


def _real_data():
    try:
        return uma_data.load_converted(uma_data.default_root())
    except uma_data.DataError:
        return None


class RealDataRequiredSpTest(unittest.TestCase):
    """手元に umasim のデータがあるときだけ: 2026-12-22 にサイトが出した必要 SP（切れ者）の数行と合うこと。"""

    def setUp(self):
        self.data = _real_data()
        if self.data is None:
            self.skipTest("umasim のデータが無い（python scripts/uma_data.py fetch → convert で取ると走る）")

    def test_site_values(self):
        skills = self.data["skills"]
        index = uma_checker_csv._group_index(skills)
        cases = [("唯一無二", 3, 108), ("パラダイムシフト", 3, 114), ("ハヤテ一文字", 2, 119), ("全身全霊", 1, 136),
                 ("右回り◎", 5, 100), ("コーナー巧者○", 5, 90), ("末脚", 3, 102), ("一匹狼", 5, 35)]
        for name, lv, expected in cases:
            skill, why = uma_checker_csv.find_by_name(skills, name)
            if skill is None:
                self.skipTest("データに %s が無い（%s）" % (name, why))
            self.assertEqual(uma_checker_csv.required_sp(skill, index, lv, "kiremono"), expected, name)


if __name__ == "__main__":
    unittest.main()
