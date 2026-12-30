# -*- coding: utf-8 -*-
"""scripts/skill_loop.py のテスト。

候補の表は、このテストのために手で作った数行（スキル名・SP・点数は架空）。ネットにも umasim にも出ない。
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

import skill_loop  # noqa: E402


def cand(name, sp, score, **kw):
    """候補1つ（表の1行の dict）。"""
    row = {"スキル名": name, "必要SP": sp, "点数": score, "CI95下": (score or 0) - 0.01, "CI95上": (score or 0) + 0.01}
    row.update(kw)
    return row


def build(rows):
    return skill_loop.normalize_candidates(rows)


def names(result):
    return [s["name"] for s in result["selected"]]


class SelectTest(unittest.TestCase):
    """取り方。"""

    def test_greedy_skips_what_does_not_fit_and_continues(self):
        cands = build([cand("大", 300, 0.30), cand("中", 250, 0.25), cand("小", 100, 0.10), cand("極小", 50, 0.05)])
        r = skill_loop.select(cands, 400)
        # 大(300) → 中(250)は入らず飛ばす → 小(100) → 残り0で極小は入らない
        self.assertEqual(names(r), ["大", "小"])
        self.assertEqual(r["total_sp"], 400)
        self.assertEqual(r["remaining"], 0)
        self.assertAlmostEqual(r["score_sum"], 0.40)
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("予算に入らない", reasons["中"])
        self.assertIn("予算に入らない", reasons["極小"])

    def test_zero_or_negative_or_missing_score_not_taken(self):
        cands = build([cand("正", 10, 0.1), cand("零", 10, 0.0), cand("負", 10, -0.2), cand("未", 10, None)])
        r = skill_loop.select(cands, 1000)
        self.assertEqual(names(r), ["正"])
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("0 以下", reasons["零"])
        self.assertIn("0 以下", reasons["負"])
        self.assertIn("未計測", reasons["未"])

    def test_must_goes_first_even_when_negative(self):
        cands = build([cand("高", 100, 0.5), cand("危険回避", 90, -0.01), cand("ほか", 10, 0.01)])
        r = skill_loop.select(cands, 150)
        # 危険回避は決まりで先に入る（90）→ 残り60 → 高(100)は入らず、ほか(10)が入る
        self.assertEqual(names(r), ["ほか", "危険回避"])
        must = [s for s in r["selected"] if s["name"] == "危険回避"][0]
        self.assertTrue(must["must"])
        self.assertIn("決まり", must["must_reason"])
        self.assertEqual(r["forced"], ["危険回避"])

    def test_fixed_names_are_only_for_nige(self):
        rows = [cand("高", 100, 0.5), cand("アオハル点火・賢", 90, 0.04)]
        for style, expected in (("逃げ", ["アオハル点火・賢", "高"]), ("先行", ["高"]), ("追込", ["高"]), (None, ["アオハル点火・賢", "高"])):
            r = skill_loop.select(skill_loop.limit_forced_to_nige(build(rows), style), 1000)
            self.assertEqual(sorted(names(r)), expected, style)
        # 本人が「入れる」にした行は、逃げでなくても残す
        r = skill_loop.select(skill_loop.limit_forced_to_nige(build([cand("危険回避", 90, -0.01, 入れる=1)]), "先行"), 1000)
        self.assertEqual(names(r), ["危険回避"])

    def test_all_four_fixed_names_are_forced(self):
        rows = [cand(n, 10, 0.0) for n in skill_loop.FORCED_NAMES]
        r = skill_loop.select(build(rows), 100)
        self.assertEqual(sorted(names(r)), sorted(skill_loop.FORCED_NAMES))

    def test_never_used_names_count_as_zero(self):
        # おひとり様など使わない決まりのスキルは、測った点数が高くても 0 として扱い、取らない
        cands = build([cand("おひとり様◎", 10, 0.9), cand("おひとり様○", 10, 0.8), cand("ふつう", 10, 0.1)])
        r = skill_loop.select(cands, 1000)
        self.assertEqual(names(r), ["ふつう"])
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("使わない決まり", reasons["おひとり様◎"])
        self.assertIn("使わない決まり", reasons["おひとり様○"])
        score = dict((n["name"], n["score"]) for n in r["not_taken"])
        self.assertEqual(score["おひとり様◎"], 0.0)

    def test_never_used_name_kept_when_user_marks_must(self):
        cands = build([cand("おひとり様◎", 10, 0.9, **{"入れる": "1"})])
        r = skill_loop.select(cands, 100)
        self.assertEqual(names(r), ["おひとり様◎"])

    def test_user_must_flag(self):
        cands = build([cand("A", 100, 0.2), cand("B", 100, 0.1, **{"入れる": "1"})])
        r = skill_loop.select(cands, 150)
        self.assertEqual(names(r), ["B"])
        self.assertIn("本人", r["selected"][0]["must_reason"])

    def test_forced_over_budget_warns(self):
        r = skill_loop.select(build([cand("ポジションセンス", 200, 0.0)]), 100)
        self.assertEqual(names(r), ["ポジションセンス"])
        self.assertTrue(any("予算" in w for w in r["warnings"]))
        self.assertEqual(r["remaining"], -100)


class FamilyTest(unittest.TestCase):
    """上位と下位。"""

    def rows(self, gold_score=0.30, white_score=0.12):
        return [cand("白", 100, white_score, 系統="F", 段="下位"), cand("金", 150, gold_score, 系統="F", 段="上位", レア=1)]

    def test_upper_pays_lower_sp_and_lower_not_held(self):
        r = skill_loop.select(build(self.rows()), 1000)
        self.assertEqual(names(r), ["金"])
        gold = r["selected"][0]
        self.assertEqual(gold["sp_paid"], 250)
        self.assertEqual(gold["lower_paid"], "白")
        self.assertEqual(r["total_sp"], 250)
        # 白は「持たない」側に出る。取らなかったスキル（次の回で測る対象）には出ない
        self.assertEqual([n["name"] for n in r["not_held"]], ["白"])
        self.assertEqual(r["not_taken"], [])

    def test_gold_pays_white_plus_gold_but_double_circle_pays_row_only(self):
        # 金（レア）: 行の値は金だけ → 白＋金。◎（レアでない）: 行の値が ○＋◎ の合計 → ◎の行だけ
        gold = skill_loop.select(build(self.rows()), 1000)
        self.assertEqual(gold["total_sp"], 250)
        rows = [cand("○", 100, 0.1, 系統="C", 段="下位"), cand("◎", 130, 0.3, 系統="C", 段="上位")]
        double = skill_loop.select(build(rows), 1000)
        self.assertEqual(names(double), ["◎"])
        self.assertEqual(double["total_sp"], 130)
        self.assertEqual(double["selected"][0]["lower_paid"], "○")

    def test_includes_lower_column_overrides(self):
        rows = self.rows()
        rows[1]["下位を含む"] = 1  # 金でも、表の値が下位を含むと分かっているとき
        self.assertEqual(skill_loop.select(build(rows), 1000)["total_sp"], 150)
        rows2 = [cand("○", 100, 0.1, 系統="C", 段="下位"), cand("◎", 130, 0.3, 系統="C", 段="上位", 下位を含む=0)]
        self.assertEqual(skill_loop.select(build(rows2), 1000)["total_sp"], 230)

    def test_double_circle_upgrade_from_lower_pays_difference(self):
        # ○が先に入り、◎に替えるとき、足すのは 130-100 = 30
        rows = [cand("○", 100, 0.5, 系統="C", 段="下位"), cand("◎", 130, 0.3, 系統="C", 段="上位")]
        r = skill_loop.select(build(rows), 130)
        self.assertEqual(names(r), ["◎"])
        self.assertEqual(r["total_sp"], 130)

    def test_only_one_per_family_and_budget_decides(self):
        # 金は 250 払うので予算 200 には入らない → 白だけ
        r = skill_loop.select(build(self.rows()), 200)
        self.assertEqual(names(r), ["白"])
        n = r["not_taken"][0]
        self.assertEqual(n["name"], "金")
        self.assertEqual(n["measure_case"], "下位を上位に替えた場合")
        self.assertEqual(n["replaces"], "白")

    def test_lower_first_then_upgrade_pays_only_upper(self):
        # 白が先に入り（点数が高い）、金は上位に替える扱いで、足す SP は金の分だけ
        r = skill_loop.select(build(self.rows(gold_score=0.05, white_score=0.12)), 260)
        self.assertEqual(names(r), ["金"])
        self.assertEqual(r["total_sp"], 250)

    def test_both_forced_takes_upper_once(self):
        rows = [cand("アオハル点火・賢", 100, 0.04, 系統="A", 段="下位"),
                cand("アオハル燃焼・賢", 150, 0.03, 系統="A", 段="上位", レア=1)]
        r = skill_loop.select(build(rows), 1000)
        self.assertEqual(names(r), ["アオハル燃焼・賢"])
        self.assertEqual(r["total_sp"], 250)

    def test_marks_work(self):
        rows = [cand("○", 50, 0.1, 系統="C", 段="○"), cand("◎", 70, 0.2, 系統="C", 段="◎")]
        r = skill_loop.select(build(rows), 1000)
        self.assertEqual(names(r), ["◎"])
        self.assertEqual(r["total_sp"], 70)  # ◎の行の値は ○ を含む

    def test_bad_family_raises(self):
        with self.assertRaises(skill_loop.LoopError):
            build([cand("a", 1, 0.1, 系統="X", 段="上位"), cand("b", 1, 0.1, 系統="X", 段="上位")])
        with self.assertRaises(skill_loop.LoopError):
            build([cand("a", 1, 0.1, 系統="X", 段="上位"), cand("b", 1, 0.1, 系統="X", 段="下位"), cand("c", 1, 0.1, 系統="X", 段="下位")])


class InheritTest(unittest.TestCase):
    """継承固有の上限。"""

    def test_limit_six_including_must(self):
        rows = [cand("継承%d（継承）" % i, 10, 1.0 - i * 0.1) for i in range(8)]
        rows[7]["入れる"] = 1  # 点数は最低だが入れる扱い
        r = skill_loop.select(build(rows), 10000)
        self.assertEqual(r["inherit_count"], 6)
        self.assertIn("継承7（継承）", names(r))
        # 7番目の点数の高い順に5個＋入れる1個
        self.assertEqual(sorted(names(r)), sorted(["継承%d（継承）" % i for i in range(5)] + ["継承7（継承）"]))
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("継承固有は 6 個まで", reasons["継承5（継承）"])

    def test_inherit_flag_from_suffix_and_mcp_name(self):
        c = build([cand("セイリオス（継承）", 10, 0.1)])[0]
        self.assertTrue(c["inherit"])
        self.assertEqual(skill_loop.mcp_name(c), "セイリオス|inherit")
        c2 = build([cand("X", 10, 0.1, MCP名="X|rare")])[0]
        self.assertEqual(skill_loop.mcp_name(c2), "X|rare")

    def test_inherit_evo_one_of_two_and_parent_limit(self):
        # 継承進化固有: 親に置いたときだけ取れる。同じ名前の継承固有とどちらか1つ・親2人の分の2個まで
        rows = [cand("A（継承進化）", 200, 0.9), cand("A（継承）", 200, 0.5),
                cand("B（継承進化）", 200, 0.8), cand("C（継承進化）", 200, 0.7), cand("C（継承）", 200, 0.3)]
        cands = build(rows)
        self.assertTrue(cands[0]["inherit"] and cands[0]["inherit_evo"])
        self.assertEqual(skill_loop.mcp_name(cands[0]), "A|special")
        r = skill_loop.select(cands, 10000)
        self.assertEqual(sorted(names(r)), sorted(["A（継承進化）", "B（継承進化）", "C（継承）"]))
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("同じ名前の A（継承進化）", reasons["A（継承）"])
        self.assertIn("親2人の分の 2 個まで", reasons["C（継承進化）"])
        self.assertEqual(r["inherit_count"], 3)


class RequestsTest(unittest.TestCase):
    """次の回の測り方の入力。"""

    def setUp(self):
        rows = [
            cand("白", 100, 0.12, 系統="F", 段="下位"),
            cand("金", 400, 0.30, 系統="F", 段="上位", レア=1),
            cand("B", 100, 0.25),
            cand("継（継承）", 50, 0.20),
            cand("C金", 900, 0.15, レア=1),
            cand("D", 100, 0.05),
        ]
        self.result = skill_loop.run(build(rows), 300, ["左回り◎", "固有|unique"],
                                     {"course": {"racecourse": "東京"}, "seeds": 3, "target_skills": ["x"], "hp_consumption": False})

    def test_selection(self):
        # 予算300: B(100) 継(50) 白(100) → 金は替えると +400 で入らない
        self.assertEqual(names(self.result), ["B", "継（継承）", "白"])

    def by_label(self, label):
        return [m for m in self.result["measure_requests"] if m["label"] == label][0]["request"]

    def test_in_set_requests_remove_one_each(self):
        req = self.by_label("組の中_B")
        self.assertEqual(req["target_skills"], ["B"])
        self.assertEqual(req["control_skills"], ["左回り◎", "固有|unique", "継|inherit", "白"])
        self.assertTrue(req["hp_consumption"])
        self.assertNotIn("exclude_rarities", req)
        self.assertEqual(req["course"], {"racecourse": "東京"})
        self.assertEqual(req["seeds"], 3)

    def test_outside_requests(self):
        req = self.by_label("組の外_まとめ")
        self.assertEqual(req["control_skills"], ["左回り◎", "固有|unique", "B", "継|inherit", "白"])
        self.assertNotIn("target_skills", req)
        self.assertIn("rare", req["exclude_rarities"])
        gold = self.by_label("組の外_金")
        self.assertEqual(gold["target_skills"], ["C金"])
        self.assertNotIn("exclude_rarities", gold)

    def test_replace_request_removes_lower(self):
        req = self.by_label("上位に替えた場合_金")
        self.assertEqual(req["target_skills"], ["金"])
        self.assertNotIn("白", req["control_skills"])
        self.assertIn("B", req["control_skills"])

    def test_stack_requests_add_one_by_one(self):
        labels = [m["label"] for m in self.result["measure_requests"] if m["label"].startswith("積み上げ")]
        self.assertEqual(len(labels), 3)
        k3 = self.by_label(labels[2])
        # 点数の大きい順 B(0.25)・継(0.20)・白(0.12)。3番目は最初の2つを対照に足す
        self.assertEqual(k3["control_skills"], ["左回り◎", "固有|unique", "B", "継|inherit"])
        self.assertEqual(k3["target_skills"], ["白"])
        k1 = self.by_label(labels[0])
        self.assertEqual(k1["control_skills"], ["左回り◎", "固有|unique"])


class CompareAndCliTest(unittest.TestCase):
    """前の回との比較と、コマンド。"""

    def test_compare_prev(self):
        rows = [cand("A", 100, 0.3), cand("B", 100, 0.2)]
        first = skill_loop.run(build(rows), 100, [])
        self.assertEqual(first["round"], 1)
        again = skill_loop.run(build(rows), 100, [], prev=first)
        self.assertEqual(again["round"], 2)
        self.assertFalse(again["compare"]["changed"])
        rows2 = [cand("A", 100, 0.1), cand("B", 100, 0.2)]
        changed = skill_loop.run(build(rows2), 100, [], prev=first)
        self.assertTrue(changed["compare"]["changed"])
        self.assertEqual(changed["compare"]["added"], ["B"])
        self.assertEqual(changed["compare"]["removed"], ["A"])
        text = skill_loop.render_markdown(changed)
        self.assertIn("組が変わりました", text)

    def test_cli_csv_json_out_and_measure_dir(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "候補.csv")
            with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write("スキル名,必要SP,点数,CI95下,CI95上,区分,系統,段,継承固有,入れる,レア\n"
                        "白,100,0.12,0.1,0.14,段階0の一覧,F,下位,,,\n"
                        "金,150,0.30,0.28,0.32,段階0の一覧,F,上位,,,1\n"
                        "セイ（継承）,40,0.2,0.19,0.21,継承固有,,,1,,\n"
                        "危険回避,60,-0.01,-0.02,0.0,段階0の一覧,,,,,\n")
            base = os.path.join(d, "入力.json")
            with io.open(base, "w", encoding="utf-8") as f:
                json.dump({"course": {"racecourse": "東京"}, "control_skills": ["左回り◎"]}, f, ensure_ascii=False)
            out = os.path.join(d, "結果", "r1.json")
            mdir = os.path.join(d, "測る")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = skill_loop.main([path, "--budget", "400", "--base-request", base, "--out", out, "--measure-dir", mdir])
            self.assertEqual(code, 0)
            text = buf.getvalue()
            self.assertIn("取るスキルの組（第 1 回）", text)
            self.assertIn("危険回避", text)
            with io.open(out, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(sorted(names(data)), ["セイ（継承）", "危険回避", "金"])
            self.assertEqual(data["total_sp"], 250 + 40 + 60)
            self.assertEqual(data["control_skills"], ["左回り◎"])
            files = os.listdir(mdir)
            self.assertTrue(any(n.endswith("_一覧.json") for n in files))
            self.assertEqual(len(files), len(data["measure_requests"]) + 1)
            # 2 回目: --prev に 1 回目の出力を渡す
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                code = skill_loop.main([path, "--budget", "400", "--prev", out, "--json"])
            self.assertEqual(code, 0)
            second = json.loads(buf2.getvalue())
            self.assertEqual(second["round"], 2)
            self.assertFalse(second["compare"]["changed"])

    def test_cli_errors(self):
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_loop.main([os.path.join(d, "無い.csv"), "--budget", "10"]), 1)
            self.assertIn("エラー", err.getvalue())
            path = os.path.join(d, "c.json")
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump({"candidates": [{"スキル名": "A", "必要SP": 10, "点数": 0.1}]}, f, ensure_ascii=False)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_loop.main([path]), 1)  # 予算が無い
            self.assertIn("予算", err.getvalue())
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump({"budget": 50, "candidates": [{"スキル名": "A", "必要SP": 10, "点数": 0.1}]}, f, ensure_ascii=False)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(skill_loop.main([path]), 0)  # JSON の budget を使う


class ChoiceTest(unittest.TestCase):
    """選択式の金（サポカのイベントで金を候補から1つ選ぶもの）は、1 つのグループから 1 つの選択肢だけ（2026-12-19）。"""

    def test_only_one_option_per_group(self):
        cands = build([cand("金A", 200, 0.30, レア=1, 選択="G1"), cand("金B", 150, 0.20, レア=1, 選択="G1"),
                       cand("白", 100, 0.10)])
        r = skill_loop.select(cands, 1000)
        self.assertEqual(names(r), ["金A", "白"])
        reasons = dict((n["name"], n["reason"]) for n in r["not_taken"])
        self.assertIn("選択式の金", reasons["金B"])
        self.assertEqual(r["choice_held"], [{"group": "G1", "held": ["金A"]}])

    def test_tied_rows_follow_option(self):
        # 「グループ:選択肢」でそろえた白は、同じ選択肢の金と一緒に持てるが、別の選択肢の金とは持てない
        cands = build([cand("金A", 200, 0.30, レア=1, 選択="G1:A"), cand("白A", 100, 0.05, 選択="G1:A"),
                       cand("金B", 150, 0.20, レア=1, 選択="G1:B")])
        r = skill_loop.select(cands, 1000)
        self.assertEqual(names(r), ["金A", "白A"])

    def test_compare_choices_reselects_per_option(self):
        # 金A は点数が高いが SP が重く、金B を選ぶとほかのスキルも入って和が大きくなる
        cands = build([cand("金A", 300, 0.30, レア=1, 選択="G1"), cand("金B", 100, 0.20, レア=1, 選択="G1"),
                       cand("白X", 200, 0.15)])
        greedy = skill_loop.select(cands, 300)
        self.assertEqual(names(greedy), ["金A"])
        cmp_ = skill_loop.compare_choices(cands, 300)
        self.assertEqual(len(cmp_), 1)
        rows = dict(("・".join(o["names"]), o) for o in cmp_[0]["options"])
        self.assertAlmostEqual(rows["金A"]["score_sum"], 0.30)
        self.assertAlmostEqual(rows["金B"]["score_sum"], 0.35)
        self.assertEqual(rows["金B"]["taken"], ["金B"])
        self.assertEqual(cmp_[0]["best"], "金B")
        text = skill_loop.render_choice_compare(cmp_)
        self.assertIn("決めるのは本人", text)

    def test_single_option_warns(self):
        cmp_ = skill_loop.compare_choices(build([cand("金A", 100, 0.3, レア=1, 選択="G1")]), 500)
        self.assertTrue(cmp_[0]["warnings"])

    def test_forced_conflict_warns(self):
        cands = build([cand("金A", 100, 0.3, レア=1, 選択="G1", 入れる=1), cand("金B", 100, 0.2, レア=1, 選択="G1", 入れる=1)])
        r = skill_loop.select(cands, 500)
        self.assertEqual(names(r), ["金A"])
        self.assertTrue(any("両方は取れません" in w for w in r["warnings"]))

    def test_swap_request_removes_held_option(self):
        cands = build([cand("金A", 200, 0.30, レア=1, 選択="G1"), cand("金B", 150, 0.20, レア=1, 選択="G1"),
                       cand("白", 100, 0.10)])
        r = skill_loop.run(cands, 1000, ["緑"])
        nb = next(n for n in r["not_taken"] if n["name"] == "金B")
        self.assertEqual(nb["measure_case"], "選択を替えた場合")
        req = next(m for m in r["measure_requests"] if m["label"] == "選択を替えた場合_金B")
        self.assertEqual(req["request"]["control_skills"], ["緑", "白"])
        self.assertEqual(req["request"]["target_skills"], ["金B"])
        # 取らなかった金をまとめて測る入力には、選択を替える金を入れない（組の金と両方は持てないため）
        golds = [m for m in r["measure_requests"] if m["label"] == "組の外_金"]
        self.assertEqual(golds, [])
        self.assertTrue(r["choice_compare"])

    def test_bad_choice_raises(self):
        with self.assertRaises(skill_loop.LoopError):
            build([cand("金A", 100, 0.3, 選択="G1:")])


class PremiseTest(unittest.TestCase):
    """前提の進化スキルの元の金: SP だけ先に払い、点数は 0、測り方の入力には入れない。"""

    def test_premise_pays_sp_only(self):
        cands = build([cand("元の金", 180, 0.5, 前提で取る=1, レア=1), cand("大", 300, 0.30), cand("小", 100, 0.10)])
        r = skill_loop.run(cands, 400, ["緑", "進化スキル"])
        self.assertEqual(sorted(names(r)), ["元の金", "小"])
        self.assertEqual(r["premise_sp"], 180)
        self.assertAlmostEqual(r["score_sum"], 0.10)
        premise = next(s for s in r["selected"] if s["name"] == "元の金")
        self.assertTrue(premise["must"])
        self.assertIn("元の金", premise["must_reason"])
        for m in r["measure_requests"]:
            self.assertNotIn("元の金", m["request"]["control_skills"])
            self.assertNotIn("元の金", m["request"].get("target_skills", []))
        self.assertIn("前提の進化スキルの元の金の SP 180", skill_loop.render_markdown(r))


if __name__ == "__main__":
    unittest.main()
