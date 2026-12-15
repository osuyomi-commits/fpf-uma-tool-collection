# -*- coding: utf-8 -*-
"""scripts/uma_checker_csv.py のテスト。

見本の CSV は、2026-12-15 に確かめた「CSV保存」の列の形に合わせて、このテストのために作った数行（名前は架空）。
実行: リポジトリの直下で  python -m unittest
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import uma_checker_csv  # noqa: E402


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
        self.assertIn("データに無い ID", rows["inheritance-unique-1"]["name_note"])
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


if __name__ == "__main__":
    unittest.main()
