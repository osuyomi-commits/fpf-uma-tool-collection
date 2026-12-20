# -*- coding: utf-8 -*-
"""scripts/uma_data.py のテスト。

見本のデータは、このテストのために自分で作った数行（名前も架空）。umasim の実データは使わない。
実行: リポジトリの直下で  python -m unittest
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import uma_data  # noqa: E402


# ---------------------------------------------------------------------------
# 見本データを作る道具
# ---------------------------------------------------------------------------

def skill_json():
    """架空のスキルデータ（skill_data.txt の形式）。"""
    items = [
        {"id": "900001", "name": "テスト末脚", "rarity": "normal", "group": 1, "type": "speed", "sp": 170,
         "invokes": [], "info": ["終盤で速度が少し上がる", "「終盤、順位率50以下」、目標速度1500、持続2.4"]},
        {"id": "900002", "name": "テスト末脚◎", "rarity": "rare", "group": 1, "type": "speed", "sp": 340,
         "invokes": [], "info": ["終盤で速度が上がる"]},
        {"id": "900003", "name": "サンプル固有", "rarity": "unique", "group": 2, "type": "multi",
         "holder": "[試験服]サンプルウマ", "invokes": [], "info": ["固有の説明", "条件の説明"],
         "description": ["補足の説明"]},
    ]
    return json.dumps(items, ensure_ascii=False)


def card_line(card_id, name, chara, rarity, limit_break, max_level, card_type, hint_skills,
              hint_status="スピード:1, 根性:6", special="", status_head=None, unique_head=None):
    """サポカ1行（62列）を作る。status_head / unique_head は先頭から埋める値のリスト。"""
    status = [0] * 26
    unique = [0] * 26
    for i, v in enumerate(status_head or []):
        status[i] = v
    for i, v in enumerate(unique_head or []):
        unique[i] = v
    cols = [str(card_id), name, chara, str(rarity), str(limit_break), str(max_level), card_type]
    cols += [str(v) for v in status] + [str(v) for v in unique]
    cols += [", ".join(hint_skills), hint_status, special]
    assert len(cols) == 62
    return "\t".join(cols)


def cards_text():
    """架空のサポカ3枚ぶん（A は2つの凸、B は友人タイプでヒント欄が空、C は別のスキル）。"""
    lines = [
        card_line(30001, "[試験服]サンプルウマ", "サンプルウマ", 3, 0, 30, "スピード",
                  ["テスト末脚", "テスト別スキル"], status_head=[25, 40], special="101,80,7,2,0,0,0,0,0,0,0,0"),
        card_line(30001, "[試験服]サンプルウマ", "サンプルウマ", 3, 4, 50, "スピード",
                  ["テスト末脚", "テスト別スキル"], status_head=[30, 50]),
        card_line(30002, "[試験服]テストウマ", "テストウマ", 3, 0, 30, "友人", [], hint_status=""),
        card_line(10001, "[練習服]テストウマ", "テストウマ", 1, 0, 20, "根性", ["テスト末脚◎", "テスト別スキル"]),
    ]
    return "\n".join(lines) + "\n"


def chara_text():
    """架空の育成ウマ娘（1衣装、★3 と ★4、ランク1〜2）。18列。"""
    lines = []
    for rarity, base in ((3, 80), (4, 90)):
        for rank, skills in ((1, "テスト末脚"), (2, "テスト末脚, テスト別スキル")):
            cols = ["900101", "[試験服]サンプルウマ", "9001", "サンプルウマ", str(rarity), str(rank),
                    "0", "20", "0", "0", "10",
                    str(base), str(base + 1), str(base + 2), str(base + 3), str(base + 4), skills, "FFFFFF"]
            lines.append("\t".join(cols))
    return "\n".join(lines) + "\n"


def team_member_text():
    """架空のチームメンバー（24列）。"""
    cols = ["30001", "サンプルウマ", "スピード", "3", "100", "101", "102", "103", "104",
            "700", "710", "720", "730", "740"] + [str(i % 7 + 1) for i in range(10)]
    assert len(cols) == 24
    return "\t".join(cols) + "\n"


def write_raw(root, **overrides):
    """root の data/umasim/ に見本の生ファイルを書く。overrides でファイルごとに差し替えられる。"""
    folder = os.path.join(root, "data", "umasim")
    os.makedirs(folder, exist_ok=True)
    texts = {
        "skill_data.txt": skill_json(),
        "support_card.txt": cards_text(),
        "chara.txt": chara_text(),
        "team_member.txt": team_member_text(),
    }
    texts.update(overrides)
    for name, text in texts.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)


def run_main(argv, root):
    """main を呼び、(終了コード, 標準出力, 標準エラー) を返す。"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = uma_data.main(argv, root=root)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# テスト本体
# ---------------------------------------------------------------------------

class ParseTest(unittest.TestCase):
    """生のテキストを読む処理のテスト。"""

    def test_parse_skills(self):
        skills = uma_data.parse_skills(skill_json())
        self.assertEqual(len(skills), 3)
        first = skills[0]
        self.assertEqual((first["name"], first["rarity_ja"], first["sp"]), ("テスト末脚", "通常(白)", 170))
        self.assertEqual(first["effect_text"], "終盤で速度が少し上がる")
        self.assertEqual(first["condition_texts"], ["「終盤、順位率50以下」、目標速度1500、持続2.4"])
        self.assertIsNone(skills[2]["sp"])
        self.assertEqual(skills[2]["holder"], "[試験服]サンプルウマ")
        self.assertEqual(skills[2]["notes"], ["補足の説明"])

    def test_parse_cards_groups_levels(self):
        cards = uma_data.parse_cards(cards_text())
        self.assertEqual([c["id"] for c in cards], [30001, 30002, 10001])
        a = cards[0]
        self.assertEqual(a["rarity_label"], "SSR")
        self.assertEqual([l["limit_break"] for l in a["levels"]], [0, 4])
        self.assertEqual(a["levels"][0]["status"]["friend"], 25)
        self.assertEqual(a["levels"][0]["status"]["motivation"], 40)
        self.assertEqual(a["levels"][1]["max_level"], 50)
        self.assertEqual(a["levels"][0]["hint_status"], {"スピード": 1, "根性": 6})
        self.assertEqual(a["levels"][0]["special_unique"], [{"type": 101, "values": [80, 7, 2, 0, 0]}])
        self.assertEqual(a["levels"][1]["special_unique"], [])
        self.assertEqual(cards[1]["levels"][0]["hint_skills"], [])
        self.assertEqual(cards[1]["levels"][0]["hint_status"], {})
        self.assertEqual(cards[2]["rarity_label"], "R")

    def test_parse_charas(self):
        outfits = uma_data.parse_charas(chara_text())
        self.assertEqual(len(outfits), 1)
        o = outfits[0]
        self.assertEqual(o["chara_name"], "サンプルウマ")
        self.assertEqual([(v["rarity"], v["rank"]) for v in o["variants"]], [(3, 1), (3, 2), (4, 1), (4, 2)])
        self.assertEqual(o["variants"][0]["growth"]["stamina"], 20)
        self.assertEqual(o["variants"][3]["initial_status"]["speed"], 90)
        self.assertEqual(o["variants"][1]["skills"], ["テスト末脚", "テスト別スキル"])

    def test_parse_team_members_keeps_unknown_columns(self):
        members = uma_data.parse_team_members(team_member_text())
        self.assertEqual(len(members), 1)
        m = members[0]
        self.assertEqual(m["support_card_id"], 30001)
        self.assertEqual(m["max_status"]["wisdom"], 740)
        self.assertEqual(sorted(k for k in m if k.startswith("unknown_")), sorted("unknown_%d" % i for i in range(14, 24)))

    def test_wrong_column_count_stops_with_message(self):
        broken = cards_text().replace("\n", "\textra\n", 1)
        with self.assertRaises(uma_data.DataError) as cm:
            uma_data.parse_cards(broken)
        self.assertIn("列数", str(cm.exception))
        self.assertIn("1 行目", str(cm.exception))

    def test_non_number_stops_with_message(self):
        lines = chara_text().split("\n")
        cols = lines[0].split("\t")
        cols[7] = "あ"
        lines[0] = "\t".join(cols)
        with self.assertRaises(uma_data.DataError) as cm:
            uma_data.parse_charas("\n".join(lines))
        self.assertIn("数字", str(cm.exception))

    def test_bad_skill_json_stops(self):
        with self.assertRaises(uma_data.DataError):
            uma_data.parse_skills("これは JSON ではない")
        with self.assertRaises(uma_data.DataError):
            uma_data.parse_skills(json.dumps([{"id": "1", "name": "名前だけ"}]))

    def test_bom_and_crlf_are_accepted(self):
        text = "﻿" + cards_text().replace("\n", "\r\n")
        self.assertEqual(len(uma_data.parse_cards(text)), 3)


class ConvertTest(unittest.TestCase):
    """変換（convert）のテスト。"""

    def test_convert_writes_files(self):
        with tempfile.TemporaryDirectory() as root:
            write_raw(root)
            code, out, err = run_main(["convert"], root)
            self.assertEqual(code, 0, err)
            folder = os.path.join(root, "data", "converted")
            for name in ("skills.json", "cards.json", "charas.json", "team_members.json", "_meta.json"):
                self.assertTrue(os.path.exists(os.path.join(folder, name)), name)
            with open(os.path.join(folder, "cards.json"), encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 3)
            with open(os.path.join(folder, "_meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(meta["counts"]["skills.json"], 3)
            self.assertEqual(meta["format_version"], uma_data.FORMAT_VERSION)

    def test_convert_without_raw_data_tells_next_step(self):
        with tempfile.TemporaryDirectory() as root:
            code, out, err = run_main(["convert"], root)
            self.assertEqual(code, 1)
            self.assertIn("fetch", err)

    def test_convert_stops_on_changed_format(self):
        with tempfile.TemporaryDirectory() as root:
            write_raw(root, **{"chara.txt": "1\t2\t3\n"})
            code, out, err = run_main(["convert"], root)
            self.assertEqual(code, 1)
            self.assertIn("chara.txt", err)
            self.assertIn("形式が変わった", err)


class FetchTest(unittest.TestCase):
    """取得（fetch）のテスト。ネットワークには出ず、取得の関数を差し替える。"""

    @staticmethod
    def fake_fetcher(url):
        """URL の末尾のファイル名に応じて見本データを返す。"""
        name = url.rsplit("/", 1)[1]
        text = {"skill_data.txt": skill_json(), "support_card.txt": cards_text(),
                "chara.txt": chara_text(), "team_member.txt": team_member_text()}[name]
        return text.encode("utf-8")

    def test_fetch_saves_files_and_record(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        urls = []

        def fetcher(url):
            urls.append(url)
            return self.fake_fetcher(url)

        with tempfile.TemporaryDirectory() as root:
            with contextlib.redirect_stdout(io.StringIO()):
                uma_data.cmd_fetch(root, fetcher=fetcher, sha_getter=lambda: sha)
            folder = os.path.join(root, "data", "umasim")
            for name in uma_data.FILES:
                self.assertTrue(os.path.exists(os.path.join(folder, name)), name)
            with open(os.path.join(folder, "_fetched.json"), encoding="utf-8") as f:
                info = json.load(f)
            self.assertEqual(info["commit"], sha)
            self.assertIn("fetched_at", info)
            self.assertEqual(set(info["files"]), set(uma_data.FILES))
            # コミットが分かるときは、そのコミットのファイルを取る
            self.assertTrue(all(sha in u for u in urls))

    def test_fetch_without_sha_uses_main_and_records_null(self):
        with tempfile.TemporaryDirectory() as root:
            with contextlib.redirect_stdout(io.StringIO()):
                info = uma_data.cmd_fetch(root, fetcher=self.fake_fetcher, sha_getter=lambda: None)
            self.assertIsNone(info["commit"])

    def test_fetch_does_not_overwrite_when_new_format_unreadable(self):
        def fetcher(url):
            if url.endswith("chara.txt"):
                return "形式が変わった\n".encode("utf-8")
            return self.fake_fetcher(url)

        with tempfile.TemporaryDirectory() as root:
            write_raw(root)
            target = os.path.join(root, "data", "umasim", "support_card.txt")
            with open(target, encoding="utf-8") as f:
                before = f.read()
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(uma_data.DataError):
                    uma_data.cmd_fetch(root, fetcher=fetcher, sha_getter=lambda: None)
            with open(target, encoding="utf-8") as f:
                after = f.read()
            self.assertEqual(before, after)
            self.assertFalse(os.path.exists(os.path.join(root, "data", "umasim", "_fetched.json")))


class SearchTest(unittest.TestCase):
    """検索（search / cards-with）のテスト。見本データを変換して引く。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = cls.tmp.name
        write_raw(cls.root)
        with contextlib.redirect_stdout(io.StringIO()):
            uma_data.cmd_convert(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_search_skill_orders_exact_first(self):
        code, out, err = run_main(["search", "skill", "テスト末脚"], self.root)
        self.assertEqual(code, 0, err)
        self.assertLess(out.index("通常(白)"), out.index("レア(金)"))
        self.assertIn("170", out)

    def test_search_skill_single_hit_shows_detail(self):
        code, out, err = run_main(["search", "skill", "◎"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("効果: 終盤で速度が上がる", out)

    def test_search_skill_by_holder_and_rarity_alias(self):
        code, out, err = run_main(["search", "skill", "サンプルウマ", "--rarity", "固有"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("サンプル固有", out)
        self.assertIn("補足: 補足の説明", out)

    def test_search_normalizes_width(self):
        # 全角・半角の違いは区別しない（見本にある「◎」は全角記号。NFKC でそろう英数字で確かめる）
        skills = uma_data.parse_skills(json.dumps([{"id": "1", "name": "ＡＢＣ", "rarity": "normal", "type": "speed", "info": []}]))
        self.assertEqual(len(uma_data.search_skills(skills, "abc")), 1)

    def test_search_skill_json(self):
        code, out, err = run_main(["search", "skill", "テスト末脚", "--json", "--limit", "1"], self.root)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "テスト末脚")

    def test_search_skill_no_hit(self):
        code, out, err = run_main(["search", "skill", "存在しない名前"], self.root)
        self.assertEqual(code, 0)
        self.assertIn("合うスキルはありません", out)

    def test_search_limit_notice(self):
        code, out, err = run_main(["search", "skill", "テスト", "--limit", "1"], self.root)
        self.assertIn("件中 1 件を表示", out)

    def test_search_card_filters(self):
        code, out, err = run_main(["search", "card", "テストウマ", "--rarity", "ssr"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("30002", out)
        self.assertNotIn("10001", out)
        code, out, err = run_main(["search", "card", "ウマ", "--type", "根性"], self.root)
        self.assertIn("10001", out)
        self.assertNotIn("30001", out)

    def test_search_card_detail_for_lb(self):
        code, out, err = run_main(["search", "card", "サンプルウマ", "--lb", "0"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("0凸・最大Lv30", out)
        self.assertIn("友情ボーナス 25", out)
        self.assertIn("ヒントスキル: テスト末脚, テスト別スキル", out)
        code, out, err = run_main(["search", "card", "サンプルウマ"], self.root)
        self.assertIn("4凸・最大Lv50", out)

    def test_search_chara_detail(self):
        code, out, err = run_main(["search", "chara", "サンプル", "--rarity", "3", "--rank", "1"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("レアリティ 3・ランク 1", out)
        self.assertIn("スピード 80", out)
        self.assertIn("所持スキル: テスト末脚", out)

    def test_cards_with_exact_match_only(self):
        # 「テスト末脚」は完全一致があるので「テスト末脚◎」のカードは出さない
        code, out, err = run_main(["cards-with", "テスト末脚"], self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("30001", out)
        self.assertNotIn("10001", out)
        self.assertIn("0,4", out)

    def test_cards_with_partial_match(self):
        code, out, err = run_main(["cards-with", "末脚◎"], self.root)
        self.assertIn("10001", out)
        self.assertIn("テスト末脚◎", out)

    def test_cards_with_json_and_no_hit(self):
        code, out, err = run_main(["cards-with", "テスト別スキル", "--json"], self.root)
        data = json.loads(out)
        self.assertEqual(sorted(d["card_id"] for d in data), [10001, 30001])
        code, out, err = run_main(["cards-with", "存在しない"], self.root)
        self.assertEqual(code, 0)
        self.assertIn("見つかりませんでした", out)

    def test_footer_shows_source(self):
        code, out, err = run_main(["search", "skill", "テスト末脚"], self.root)
        self.assertIn("AGPL-3.0", out)


class NoDataTest(unittest.TestCase):
    """データが無い・古いときに、次にすることを出して止まるか。"""

    def test_search_without_converted_data(self):
        with tempfile.TemporaryDirectory() as root:
            code, out, err = run_main(["search", "skill", "何か"], root)
            self.assertEqual(code, 1)
            self.assertIn("変換済みのデータがありません", err)
            self.assertIn("fetch", err)
            self.assertIn("convert", err)

    def test_old_format_version_asks_for_convert(self):
        with tempfile.TemporaryDirectory() as root:
            write_raw(root)
            with contextlib.redirect_stdout(io.StringIO()):
                uma_data.cmd_convert(root)
            meta_path = os.path.join(root, "data", "converted", "_meta.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            meta["format_version"] = 0
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            code, out, err = run_main(["search", "skill", "テスト"], root)
            self.assertEqual(code, 1)
            self.assertIn("convert", err)

    def test_broken_converted_file(self):
        with tempfile.TemporaryDirectory() as root:
            write_raw(root)
            with contextlib.redirect_stdout(io.StringIO()):
                uma_data.cmd_convert(root)
            with open(os.path.join(root, "data", "converted", "skills.json"), "w", encoding="utf-8") as f:
                f.write("{壊れた")
            code, out, err = run_main(["search", "skill", "テスト"], root)
            self.assertEqual(code, 1)
            self.assertIn("convert", err)


class HelperTest(unittest.TestCase):
    """表示まわりの小さな道具のテスト。"""

    def test_compress_ranges(self):
        self.assertEqual(uma_data.compress_ranges([0, 1, 2, 3, 4]), "0-4")
        self.assertEqual(uma_data.compress_ranges([0, 4]), "0,4")
        self.assertEqual(uma_data.compress_ranges([2, 3, 4]), "2-4")
        self.assertEqual(uma_data.compress_ranges([]), "")

    def test_format_table_aligns_wide_characters(self):
        table = uma_data.format_table(["名前", "Pt"], [["末脚", 170], ["abc", 5]])
        lines = table.split("\n")
        # 全角2文字の行と半角3文字の行で、2列目が始まる表示位置（幅）がそろう
        def width_before(line, text):
            return uma_data.display_width(line[:line.index(text)])
        self.assertEqual(width_before(lines[2], "170"), width_before(lines[3], "5"))


class EvoTest(unittest.TestCase):
    """進化スキルの組: 同じ元スキル（group）から進化する候補は1つだけ（2026-12-19）。見本は架空。"""

    SKILLS = [
        {"id": "900101", "name": "テスト白", "rarity": "normal", "group": 50},
        {"id": "900102", "name": "テスト金", "rarity": "rare", "group": 50},
        {"id": "900201", "name": "テスト回り○", "rarity": "normal", "group": 60},
        {"id": "900301", "name": "テスト直線", "rarity": "normal", "group": 70},
        {"id": "199901111", "name": "進化甲", "rarity": "evo", "group": 50, "holder": "[試験服]サンプルウマ"},
        {"id": "199901121", "name": "進化乙", "rarity": "evo", "group": 50, "holder": "[試験服]サンプルウマ"},
        {"id": "199901211", "name": "進化丙", "rarity": "evo", "group": 60, "holder": "[試験服]サンプルウマ"},
        {"id": "199901311", "name": "進化丁", "rarity": "evo", "group": 70, "holder": "[試験服]サンプルウマ"},
        {"id": "199902111", "name": "別人の進化", "rarity": "evo", "group": 50, "holder": "[別衣装]サンプルウマ"},
    ]
    OUTFITS = [
        {"id": 199901, "name": "[試験服]サンプルウマ", "chara_name": "サンプルウマ",
         "variants": [{"skills": ["テスト白", "テスト回り○"]}, {"skills": ["テスト白", "テスト回り○", "テスト金"]}]},
        {"id": 199902, "name": "[別衣装]サンプルウマ", "chara_name": "サンプルウマ", "variants": []},
    ]

    def setUp(self):
        self.outfit = uma_data.find_one_chara(self.OUTFITS, "199901")
        self.groups = uma_data.evo_groups(self.SKILLS, self.outfit)

    def test_groups_by_base_skill(self):
        self.assertEqual([[s["name"] for s in g["evos"]] for g in self.groups], [["進化甲", "進化乙"], ["進化丙"], ["進化丁"]])
        self.assertEqual(self.groups[0]["bases"], ["テスト白", "テスト金"])
        # 元の金（進化はこれを取ったうえで起きる。SP は予算から払う）
        self.assertEqual(self.groups[0]["base_golds"], ["テスト金"])
        self.assertEqual(self.groups[1]["base_golds"], [])
        # 所持スキルに同じ group が無ければ、データの同じ group の白・金を元スキルとして出す
        self.assertEqual(self.groups[2]["bases"], ["テスト直線"])

    def test_combos_never_pair_same_base(self):
        combos = [[s["name"] for s in c] for c in uma_data.evo_combos(self.groups, 2)]
        self.assertEqual(len(combos), 5)
        self.assertNotIn(["進化甲", "進化乙"], combos)
        self.assertIn(["進化甲", "進化丙"], combos)
        self.assertIn(["進化丙", "進化丁"], combos)

    def test_check_rejects_same_base(self):
        ok, reasons = uma_data.check_evo_combo(self.groups, ["進化甲", "進化乙"])
        self.assertFalse(ok)
        self.assertIn("同じ元スキル", reasons[0])
        ok, reasons = uma_data.check_evo_combo(self.groups, ["進化乙", "進化丁"])
        self.assertTrue(ok)
        self.assertEqual(reasons, [])
        with self.assertRaises(uma_data.DataError):
            uma_data.check_evo_combo(self.groups, ["別人の進化"])

    def test_find_one_chara_needs_unique(self):
        with self.assertRaises(uma_data.DataError):
            uma_data.find_one_chara(self.OUTFITS, "サンプルウマ")
        self.assertEqual(uma_data.find_one_chara(self.OUTFITS, "[別衣装]サンプルウマ")["id"], 199902)


class InheritEvoTest(unittest.TestCase):
    """継承進化固有: rarity special で group が継承固有と同じもの（2026-12-19）。見本は架空。"""

    RAW = json.dumps([
        {"id": "900501", "name": "テスト継承", "rarity": "inherit", "group": 905, "type": "speed", "sp": 200,
         "info": ["説明", "目標速度500、持続3.6"]},
        {"id": "91900501", "name": "テスト継承", "rarity": "special", "group": 905, "type": "speed",
         "info": ["説明", "目標速度1500、持続3.6"]},
        {"id": "1900001", "name": "テストのシナリオ固有", "rarity": "special", "group": 1900, "type": "speed", "info": []},
        {"id": "100501", "name": "テスト継承", "rarity": "unique", "group": 905, "type": "speed",
         "holder": "[テスト衣装]テストウマ娘", "info": ["説明", "目標速度2500、持続6.0"]},
    ], ensure_ascii=False)

    def setUp(self):
        self.skills = uma_data.parse_skills(self.RAW)

    def test_marks_only_special_with_inherit_group(self):
        by_id = {x["id"]: x for x in self.skills}
        self.assertTrue(by_id["91900501"]["inherit_evo"])
        self.assertEqual(by_id["91900501"]["rarity_ja"], "継承進化固有")
        self.assertEqual(by_id["91900501"]["inherit_pair_id"], "900501")
        self.assertFalse(by_id["1900001"]["inherit_evo"])
        self.assertEqual(by_id["1900001"]["rarity_ja"], "special")
        self.assertFalse(by_id["900501"]["inherit_evo"])

    def test_search_by_alias(self):
        hits = uma_data.search_skills(self.skills, "テスト", uma_data.SKILL_RARITY_ALIAS["継承進化固有"])
        self.assertEqual([h["id"] for h in hits], ["91900501"])

    def test_rows_and_render(self):
        rows = uma_data.inherit_evo_rows(self.skills)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["inherit_sp"], 200)
        self.assertIsNone(rows[0]["sp"])
        text = uma_data.render_inherit_evo(rows)
        self.assertIn("91900501", text)
        # 取る条件は本人が確かめた（親に置けば取れる・祖なら継承固有）。必要 SP は見込みのまま
        self.assertIn("親（育成ウマ娘の直下の2人のどちらか）に置けば取れる", text)
        self.assertIn("ゲームでの値は未確認", text)
        self.assertEqual(rows[0]["holder"], "[テスト衣装]テストウマ娘")
        self.assertIn("[テスト衣装]テストウマ娘", text)

    def test_holder_and_names(self):
        by_id = {x["id"]: x for x in self.skills}
        self.assertEqual(by_id["91900501"]["inherit_evo_holder"], "[テスト衣装]テストウマ娘")
        self.assertEqual(uma_data.inherit_evo_names(self.skills), {"テスト継承"})


if __name__ == "__main__":
    unittest.main()
