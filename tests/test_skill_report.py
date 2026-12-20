# -*- coding: utf-8 -*-
"""scripts/skill_report.py のテスト。

記録の CSV は、このテストのために手で作った数行（スキル名・値は架空）。実データでの確かめは、records/ があるときだけ行う。
ページの JavaScript は、node があるときだけ構文と動き（検索・並べ替え・区分の絞り込み・使う点の書き出しと読み込み）を確かめる。
実行: リポジトリの直下で  python -m unittest
"""

import contextlib
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import skill_report  # noqa: E402

PREMISE = "形1;スピード=2200;スタミナ=1400(仮・テスト用);距離S;芝A;ポジションキープ=仮想ペースメーカー(逃げ・確率100)"
HEADER_NEW = ["スキル名", "短縮秒数", "CI95下", "CI95上", "発動率", "条件", "入力の前提", "データ", "日付"]
HEADER_OLD = ["スキル名", "短縮秒数", "CI95下", "CI95上", "発動率", "入力の前提", "データ", "日付"]


def write_csv(path, header, rows):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def make_records(root):
    """2 脚質（逃げ＝条件列あり・回あり、差し＝古い形式）と、読まない別の記録を置く。戻り値はレギュレーションのフォルダ。"""
    reg = os.path.join(root, "2099-01_テスト_試験芝2000")
    sd = os.path.join(reg, "skill-strength")
    tail = [PREMISE, "umasim派生版 abcd1234", "2099-01-01"]
    write_csv(os.path.join(sd, "試験芝2000_逃げ_umasim.csv"), HEADER_NEW, [
        ["高点（継承）", "0.4000", "0.3900", "0.4100", "1.000", ""] + tail,
        ["中点", "0.2000", "0.1900", "0.2100", "1.000", ""] + tail,
        ["順位条件の加速", "0.5000", "0.4900", "0.5100", "1.000", "満たしにくい（想定 5位あたり）：順位率65〜70"] + tail,
        ["ぶれる", "0.0100", "-0.0200", "0.0400", "1.000", ""] + tail,
        ["損に見える", "-0.0300", "-0.0400", "-0.0200", "1.000", ""] + tail,
        ["出ない", "0.0000", "0.0000", "0.0000", "0.000", ""] + tail,
        ["危険回避", "-0.0020", "-0.0030", "-0.0010", "1.000", ""] + tail,
        ["<b>タグ</b> & 'quote'", "0.0500", "0.0490", "0.0510", "1.000", ""] + tail,
    ])
    write_csv(os.path.join(sd, "試験芝2000_差し_umasim.csv"), HEADER_OLD, [
        ["差し用", "0.3000", "0.2900", "0.3100", "0.500"] + tail,
        ["中点", "0.1000", "0.0900", "0.1100", "1.000"] + tail,
    ])
    # 読まない別の記録（前提の違う変種・固有と進化）
    write_csv(os.path.join(sd, "試験芝2000_逃げ_形2_umasim.csv"), HEADER_OLD, [["別", "9.0", "9.0", "9.0", "1.0"] + tail])
    write_csv(os.path.join(sd, "試験芝2000_逃げ_固有と進化_umasim.csv"), HEADER_OLD, [["別", "9.0", "9.0", "9.0", "1.0"] + tail])
    header_round = ["回", "区分", "スキル名", "短縮秒数", "CI95下", "CI95上", "発動率", "条件", "入力の前提", "データ", "日付"]
    write_csv(os.path.join(sd, "試験芝2000_逃げ_組の中の点数_umasim.csv"), header_round, [
        ["1", "組の中", "高点（継承）", "0.3500", "0.3400", "0.3600", "1.000", ""] + tail,
        ["1", "組の外", "中点", "0.1500", "0.1400", "0.1600", "1.000", ""] + tail,
        ["2", "組の中", "高点（継承）", "0.3600", "0.3500", "0.3700", "1.000", ""] + tail,
        ["2", "組の中", "中点", "0.1800", "0.1700", "0.1900", "1.000", ""] + tail,
        ["2", "組の外", "出ない", "0.0000", "0.0000", "0.0000", "0.000", ""] + tail,
    ])
    return reg


def run_node(script):
    """node で JS を動かす。node が無ければ None。"""
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.js")
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(script)
        return subprocess.run([node, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8")


def extract(html_text):
    """HTML から (データの JSON, 本体の script) を取り出す。"""
    data = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html_text, re.S).group(1)
    scripts = re.findall(r"<script>(.*?)</script>", html_text, re.S)
    return json.loads(data.replace("<\\/", "</")), scripts[0]


class UnitTest(unittest.TestCase):
    """印とメモ。"""

    def test_short_cond_keeps_only_the_mark(self):
        c = skill_report.short_cond
        long_text = ("満たせる（本人の想定 地点 スタート4～7・中盤の入り4～7・終盤の入り4～5・ゴール1番手（チャンミ）。間は距離に比例してつなぎ、"
                     "外側へ丸める。umasim は順位の条件を無視して走るので、条件の順位になる所で遅れて出るなら測った値より小さい可能性）: "
                     "「長距離、差し、ラストスパート、順位率40以上（チャンミ4～/LoH5～）」、加速4000、体力-200、持続1.5")
        self.assertEqual(c(long_text), "満たせる")
        self.assertEqual(c("満たしにくい（本人の想定 地点 …）: 「終盤、コーナー、順位==1」、加速2000、持続2.4"), "満たしにくい")
        self.assertEqual(c("この場面はコースに無い（本人の想定 地点 …）: 「先行、終盤」、加速2000"), "この場面はコースに無い")
        self.assertEqual(c("満たせる（本人の想定 …。境目（小数のまま比べると満たしにくい）。umasim は …）: 「順位率50～70」、加速2000"), "満たせる（境目）")
        self.assertEqual(c("満たしにくい（想定 5位あたり）：順位率65〜70"), "満たしにくい")
        # 短い印・空はそのまま
        self.assertEqual(c("順位<=2 の条件（満たした扱い）"), "順位<=2 の条件（満たした扱い）")
        self.assertEqual(c(""), "")
        self.assertEqual(c(None), "")

    def test_memo_rules(self):
        m = skill_report.row_memo
        self.assertEqual(m("ふつう", 0.2, 0.19, 0.21, 1.0), [])
        self.assertIn("差が測れていない／回数が足りないかもしれない", m("ぶれる", 0.01, -0.02, 0.04, 1.0))
        self.assertIn("差が測れていない／回数が足りないかもしれない", m("負", -0.03, -0.04, -0.02, 1.0))
        self.assertEqual(m("出ない", 0.0, 0.0, 0.0, 0.0), ["この前提では発動しない"])
        for name in ("危険回避", "シックスセンス", "レーンの魔術師", "臨機応変", "臨機応変（継承）"):
            self.assertIn("単騎では得が測れない", m(name, 0.1, 0.09, 0.11, 1.0), name)

    def test_split_premise_respects_parentheses(self):
        self.assertEqual(skill_report.split_premise("a;b(c;d);e"), ["a", "b(c;d)", "e"])

    def test_common_and_diff(self):
        common, diff = skill_report.common_and_diff({"逃げ": ["a", "b"], "差し": ["a", "c"]})
        self.assertEqual(common, ["a"])
        self.assertEqual(diff, {"逃げ": ["b"], "差し": ["c"]})


class ReportTest(unittest.TestCase):
    """見本の記録からページを作る。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.reg = make_records(cls.tmp.name)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cls.code = skill_report.main([cls.reg, "--date", "2099-01-02"], root=cls.tmp.name)
        cls.stdout = buf.getvalue()
        cls.path = os.path.join(cls.reg, "reports", "2099-01-02_skill-strength_試験芝2000.html")
        with io.open(cls.path, encoding="utf-8") as f:
            cls.html = f.read()
        cls.data, cls.script = extract(cls.html)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_written_where_expected(self):
        self.assertEqual(self.code, 0)
        self.assertTrue(os.path.exists(self.path))
        self.assertIn("書きました", self.stdout)

    def test_self_contained(self):
        self.assertNotRegex(self.html, r"(src|href)\s*=\s*[\"']?(https?:)?//")
        self.assertNotIn("url(", self.html)
        self.assertNotRegex(self.html, r"<link\b")
        self.assertNotIn("@import", self.html)
        # 本文に推薦・順位づけの言葉を書かない
        self.assertNotIn("おすすめ", self.html)

    def test_styles_and_rows(self):
        styles = dict((s["style"], s) for s in self.data["styles"])
        self.assertEqual(list(styles), ["逃げ", "差し"])  # 脚質の順。読まない別の記録（形2・固有と進化）は入らない
        escape_rows = styles["逃げ"]["views"][0]["rows"]
        self.assertEqual(len(escape_rows), 8)
        self.assertEqual(len(styles["差し"]["views"][0]["rows"]), 2)
        names = [r[0] for r in escape_rows]
        self.assertNotIn("別", names)

    def test_default_order_hard_last(self):
        rows = [s for s in self.data["styles"] if s["style"] == "逃げ"][0]["views"][0]["rows"]
        scores = [r[1] for r in rows if not r[8].startswith("満たしにくい")]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(rows[-1][8].startswith("満たしにくい"))
        self.assertEqual(rows[-1][0], "順位条件の加速")

    def test_memo_and_kind_in_rows(self):
        rows = dict((r[0], r) for r in [s for s in self.data["styles"] if s["style"] == "逃げ"][0]["views"][0]["rows"])
        self.assertIn("差が測れていない", rows["ぶれる"][9])
        self.assertIn("差が測れていない", rows["損に見える"][9])
        self.assertEqual(rows["出ない"][9], "この前提では発動しない")
        self.assertIn("単騎では得が測れない", rows["危険回避"][9])
        self.assertIn("単騎では得が測れない", rows["危険回避"][8])
        self.assertEqual(rows["高点（継承）"][6], "継承固有")
        self.assertEqual(rows["中点"][6], skill_report.KIND_NONE)
        # 古い形式（条件列なし）でも読める
        old = [s for s in self.data["styles"] if s["style"] == "差し"][0]["views"][0]["rows"]
        self.assertEqual(old[0][0], "差し用")
        self.assertEqual(old[0][8], "")

    def test_rounds_default_stage1(self):
        s = [s for s in self.data["styles"] if s["style"] == "逃げ"][0]
        ids = [v["id"] for v in s["views"]]
        self.assertEqual(ids, ["s1", "r1", "r2"])
        self.assertEqual(s["default_view"], "s1")  # 2026-12-19 から段階1が既定（使う点の欄がある表）
        r2 = [v for v in s["views"] if v["id"] == "r2"][0]["rows"]
        self.assertEqual(sorted(set(r[7] for r in r2)), ["組の中", "組の外"])
        # 差しには回の記録が無い → 段階1が既定
        sashi = [s for s in self.data["styles"] if s["style"] == "差し"][0]
        self.assertEqual(sashi["default_view"], "s1")

    def test_body_text(self):
        for word in ("前提", "点数の意味", "CI95の読み方", "組の中", "組の外", "共通の前提", "単騎では得が測れない", "この前提では発動しない"):
            self.assertIn(word, self.html)
        self.assertIn("スタミナ=1400(仮・テスト用)", self.html)
        self.assertIn("abcd1234", self.html)

    def test_html_escaped_in_data(self):
        # データは JSON として入っていて、タグが本文として解釈されない
        self.assertNotIn("<b>タグ</b>", self.html)
        names = [r[0] for r in [s for s in self.data["styles"] if s["style"] == "逃げ"][0]["views"][0]["rows"]]
        self.assertIn("<b>タグ</b> & 'quote'", names)

    def test_element_ids_exist(self):
        for ident in re.findall(r"getElementById\('([^']+)'\)", self.script):
            self.assertRegex(self.html, r'id="%s"' % re.escape(ident))

    def test_javascript_runs(self):
        syntax = run_node("")
        if syntax is None:
            self.skipTest("node が無いので、JavaScript の確かめを飛ばします")
        with tempfile.TemporaryDirectory() as d:
            js_path = os.path.join(d, "page.js")
            with io.open(js_path, "w", encoding="utf-8") as f:
                f.write(self.script)
            check = subprocess.run([shutil.which("node"), "--check", js_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   universal_newlines=True, encoding="utf-8")
            self.assertEqual(check.returncode, 0, check.stderr)
        driver = r"""
const vm = require('vm');
const script = %s, data = %s;
const ctx = {}; vm.createContext(ctx); vm.runInContext(script, ctx);
const SR = vm.runInContext('SkillReport', ctx);
const rows = data.styles[0].views[0].rows;
const out = {};
out.all = SR.visibleRows(rows, {q:'', kind:'', group:'', sortCol:null, sortDir:1}).length;
out.search = SR.visibleRows(rows, {q:'ＺＺ中点', kind:'', group:'', sortCol:null, sortDir:1}).map(r=>r[0]);
out.searchHit = SR.visibleRows(rows, {q:' 中点 ', kind:'', group:'', sortCol:null, sortDir:1}).map(r=>r[0]);
out.kind = SR.visibleRows(rows, {q:'', kind:'継承固有', group:'', sortCol:null, sortDir:1}).map(r=>r[0]);
out.asc = SR.visibleRows(rows, {q:'', kind:'', group:'', sortCol:1, sortDir:1}).map(r=>r[1]);
out.desc = SR.visibleRows(rows, {q:'', kind:'', group:'', sortCol:1, sortDir:-1}).map(r=>r[1]);
out.byName = SR.visibleRows(rows, {q:'', kind:'', group:'', sortCol:0, sortDir:1}).length;
const r2 = data.styles[0].views[2].rows;
out.group = SR.visibleRows(r2, {q:'', kind:'', group:'組の外', sortCol:null, sortDir:1}).map(r=>r[0]);
console.log(JSON.stringify(out));
""" % (json.dumps(self.script), json.dumps(self.data, ensure_ascii=False))
        res = run_node(driver)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out["all"], 8)
        self.assertEqual(out["search"], [])
        self.assertEqual(out["searchHit"], ["中点"])
        self.assertEqual(out["kind"], ["高点（継承）"])
        self.assertEqual(out["asc"], sorted(out["asc"]))
        self.assertEqual(out["desc"], sorted(out["desc"], reverse=True))
        self.assertEqual(out["byName"], 8)
        self.assertEqual(out["group"], ["出ない"])


def write_use_points(reg, styles):
    """使う点.json を書く（形は SKILL.md の「使う点.json の形」）。"""
    path = os.path.join(reg, "skill-strength", "使う点.json")
    data = {"format": "fpf-use-points/1", "regulation": os.path.basename(reg), "course": "試験芝2000", "unit": "秒",
            "updated": "2099-01-03", "styles": styles}
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


# 適性・ステータス価値の記録の「測り方」の見本（2026-12-19 から measure_skill_strength で測る）
METHOD = "measure_skill_strength の適性・ステータスの比べ（種の組 8・各 100 回）"


class UsePointsTest(unittest.TestCase):
    """使う点.json・適性・ステータス価値の記録を読む（型 A の使う点の列）。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.reg = make_records(cls.tmp.name)
        sd = os.path.join(cls.reg, "skill-strength")
        # 測り方は measure_skill_strength の適性・ステータスの比べ（2026-12-19 から。SKILL.md「適性とステータス価値を測る」の 5）
        tail = [PREMISE, METHOD, "umasim派生版 abcd1234", "2099-01-01"]
        write_csv(os.path.join(sd, "試験芝2000_逃げ_適性.csv"),
                  ["適性", "今の想定", "上げた先", "測った秒数", "CI95下", "CI95上", "入力の前提", "測り方", "データ", "日付"],
                  [["距離（中距離）", "A", "S", "0.4700", "0.4500", "0.4900"] + tail,
                   # 距離は S が既定の想定なので S→A に下げて測る。道具の mean_seconds は負（遅れる）で来る
                   ["距離（長距離）", "S", "A", "-0.4700", "-0.4900", "-0.4500"] + tail])
        write_use_points(cls.reg, [{
            "style": "逃げ", "premise": PREMISE, "source": [],
            "skills": [
                {"name": "順位条件の加速", "measured": 0.5, "ci95": [0.49, 0.51], "use": 0.3, "edited": True, "reason": "1位は 6 割と見た"},
                {"name": "中点", "section": "回復", "measured": 0.2, "ci95": [0.19, 0.21], "use": 0.2, "edited": False, "reason": "",
                 "stamina_for_use": 1400, "by_stamina": {"1200": 0.5, "1400": 0.2}},
                {"name": "危険回避", "measured": -0.002, "ci95": [-0.003, -0.001], "use": None, "edited": True, "reason": ""},
            ],
            "aptitude": [{"name": "距離（中距離）", "current": "A", "to": "S", "measured": 0.47, "ci95": [0.45, 0.49], "use": 0.4,
                          "edited": True, "reason": "S は因子次第"}],
            "status_value": [{"name": "スピード", "current": 2200, "step": 100, "measured": 0.21, "ci95": [0.19, 0.23], "use": 0.21,
                              "edited": False, "reason": "", "method": METHOD}],
        }])
        out = os.path.join(cls.tmp.name, "u.html")
        skill_report.make_report(cls.reg, today="2099-01-02", out=out, title="2099年1月 テスト")
        with io.open(out, encoding="utf-8") as f:
            cls.html = f.read()
        cls.data, cls.script = extract(cls.html)
        cls.nige = [s for s in cls.data["styles"] if s["style"] == "逃げ"][0]
        cls.rows = dict((r[0], r) for r in cls.nige["views"][0]["rows"])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_title(self):
        self.assertIn("<title>スキルの点数（2099年1月 テスト）</title>", self.html)
        self.assertIn("スキルの点数（2099年1月 テスト）</h1>", self.html)

    def test_use_columns(self):
        r = self.rows["順位条件の加速"]
        self.assertEqual((r[10], r[11], r[12]), (0.3, True, "1位は 6 割と見た"))
        r = self.rows["中点"]
        self.assertEqual((r[10], r[11], r[13]), (0.2, False, "回復"))
        self.assertEqual(r[14], {"1200": 0.5, "1400": 0.2})
        self.assertEqual(r[15], 1400)
        self.assertIsNone(self.rows["危険回避"][10])  # 未決定
        self.assertTrue(self.rows["危険回避"][11])
        # 使う点.json に無いスキルは、測った秒数のまま・直していない
        r = self.rows["高点（継承）"]
        self.assertEqual((r[10], r[11], r[12], r[13]), (0.4, False, "", "速さ"))
        self.assertEqual(self.nige["stamina_keys"], ["1200", "1400"])
        # 回の表（段階2）には使う点を入れない
        self.assertTrue(all(row[10] is None for row in self.nige["views"][2]["rows"]))

    def test_order_by_use(self):
        names = [r[0] for r in self.nige["views"][0]["rows"]]
        # 使う点を決めた「満たしにくい」は後ろに回さず、使う点の位置に入る。未決定（None）は最後
        self.assertEqual(names[:3], ["高点（継承）", "順位条件の加速", "中点"])
        self.assertEqual(names[-1], "危険回避")

    def test_aptitude_and_status(self):
        apt = self.nige["aptitude"]
        self.assertEqual(len(apt), 2)
        self.assertEqual((apt[0]["name"], apt[0]["current"], apt[0]["to"]), ("距離（中距離）", "A", "S"))
        # 下げた行（S→A）の測った秒数は「遅れる秒数」（正）で持つ。CI95 の上下も入れ替える
        down = apt[1]
        self.assertEqual((down["name"], down["current"], down["to"]), ("距離（長距離）", "S", "A"))
        self.assertEqual((down["measured"], down["lo"], down["hi"], down["use"]), (0.47, 0.45, 0.49, 0.47))
        self.assertIn("今の想定 → 変えた先", self.script)
        self.assertNotIn("今の想定 → 上げた先", self.script)
        self.assertEqual((apt[0]["measured"], apt[0]["lo"], apt[0]["hi"]), (0.47, 0.45, 0.49))
        self.assertEqual((apt[0]["use"], apt[0]["edited"], apt[0]["reason"]), (0.4, True, "S は因子次第"))
        st = self.nige["status"]  # 記録の CSV が無く、使う点.json にだけある項目
        self.assertEqual((st[0]["name"], st[0]["step"], st[0]["use"], st[0]["edited"]), ("スピード", 100, 0.21, False))
        sashi = [s for s in self.data["styles"] if s["style"] == "差し"][0]
        self.assertEqual((sashi["aptitude"], sashi["status"]), ([], []))
        self.assertIn("skill-strength/試験芝2000_逃げ_適性.csv", self.nige["source"])
        # 測り方は記録の CSV・使う点.json の文字のまま表に出る（道具の名前を変えても読み方は同じ）
        self.assertEqual((apt[0]["method"], st[0]["method"]), (METHOD, METHOD))

    def test_tool_memo_not_shown_in_tables(self):
        # 適性・ステータス価値の表に「測り方」の列を出さない（道具の出力のメモ。データと書き出しには残る）
        self.assertNotIn("測り方のメモ", self.script)
        self.assertNotIn("['測り方'", self.script)
        self.assertNotIn("el('td', 'sub', o.method", self.script)
        self.assertNotIn(METHOD, self.script)
        self.assertEqual(self.nige["status"][0]["method"], METHOD)

    def test_buttons_and_self_contained(self):
        for ident in ("btn-export", "btn-import", "btn-apply", "io-box", "edited-count"):
            self.assertIn('id="%s"' % ident, self.html)
        self.assertNotIn("おすすめ", self.html)
        self.assertNotIn("url(", self.html)
        self.assertNotRegex(self.html, r"(src|href)\s*=\s*[\"']?(https?:)?//")

    def test_javascript_collect_and_apply(self):
        if run_node("") is None:
            self.skipTest("node が無いので、JavaScript の確かめを飛ばします")
        driver = r"""
const vm = require('vm');
const script = %s, data = %s;
const ctx = {}; vm.createContext(ctx); vm.runInContext(script, ctx);
const SR = vm.runInContext('SkillReport', ctx);
const out = {};
out.edited = SR.editedCount(data);
const c = SR.collect(data);
out.format = c.format; out.styles = c.styles.map(s => s.style);
const nige = c.styles[0];
out.skill = nige.skills.filter(e => e.name === '順位条件の加速')[0];
out.heal = nige.skills.filter(e => e.name === '中点')[0];
out.apt = nige.aptitude[0]; out.status = nige.status_value[0];
out.rows = data.styles[0].views[0].rows;
out.section = SR.visibleRows(out.rows, {q:'', kind:'', group:'', edited:false, section:'回復', sortCol:null, sortDir:1}).map(r => r[0]);
out.onlyEdited = SR.visibleRows(out.rows, {q:'', kind:'', group:'', edited:true, section:'', sortCol:null, sortDir:1}).map(r => r[0]);
// AI の点を読み込む: 中点を 0.15 に直し、順位条件の加速を測った秒数に戻す
const res = SR.applyPoints(data, JSON.stringify({format:'fpf-use-points/1', styles:[{style:'逃げ', skills:[
  {name:'中点', use:0.15, reason:'回復は半分と見た'}, {name:'順位条件の加速', use:0.5}, {name:'無いスキル', use:1}],
  aptitude:[{name:'距離（中距離）', use:0.47}]}]}));
out.res = res;
const rows2 = {}; data.styles[0].views[0].rows.forEach(r => { rows2[r[0]] = [r[10], r[11], r[12]]; });
out.after = rows2; out.aptAfter = [data.styles[0].aptitude[0].use, data.styles[0].aptitude[0].edited];
out.bad = SR.applyPoints(data, '{"format":"other"}').error !== '';
out.broken = SR.applyPoints(data, '{').error !== '';
delete out.rows;
console.log(JSON.stringify(out));
""" % (json.dumps(self.script), json.dumps(self.data, ensure_ascii=False))
        res = run_node(driver)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out["edited"], 3)  # 順位条件の加速・危険回避・距離（中距離）
        self.assertEqual(out["format"], "fpf-use-points/1")
        self.assertEqual(out["styles"], ["逃げ", "差し"])
        self.assertEqual((out["skill"]["use"], out["skill"]["edited"], out["skill"]["reason"]), (0.3, True, "1位は 6 割と見た"))
        self.assertEqual(out["skill"]["ci95"], [0.49, 0.51])
        self.assertEqual(out["skill"]["note"], "満たしにくい")  # 条件と効果を並べた長い説明は出さない・書き出さない
        self.assertEqual((out["heal"]["section"], out["heal"]["by_stamina"], out["heal"]["stamina_for_use"]), ("回復", {"1200": 0.5, "1400": 0.2}, 1400))
        self.assertEqual((out["apt"]["use"], out["apt"]["edited"], out["apt"]["to"]), (0.4, True, "S"))
        self.assertEqual((out["status"]["current"], out["status"]["step"]), (2200, 100))
        self.assertEqual(out["section"], ["中点"])
        self.assertEqual(sorted(out["onlyEdited"]), ["危険回避", "順位条件の加速"])
        self.assertEqual(out["res"]["hit"], 3)
        self.assertEqual(out["res"]["miss"], ["無いスキル"])
        self.assertEqual(out["after"]["中点"], [0.15, True, "回復は半分と見た"])
        self.assertEqual(out["after"]["順位条件の加速"], [0.5, False, ""])
        self.assertEqual(out["aptAfter"], [0.47, False])
        self.assertTrue(out["bad"])
        self.assertTrue(out["broken"])

    def test_bad_use_file(self):
        with tempfile.TemporaryDirectory() as d:
            reg = make_records(d)
            bad = os.path.join(d, "bad.json")
            with io.open(bad, "w", encoding="utf-8") as f:
                f.write('{"format": "other/1"}')
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_report.main([reg, "--use", bad], root=d), 1)
            self.assertIn("使う点のファイルの形が違います", err.getvalue())
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_report.main([reg, "--use", os.path.join(d, "無い.json")], root=d), 1)
            self.assertIn("使う点のファイルが見つかりません", err.getvalue())


class CandidatesTest(unittest.TestCase):
    """段階0の一覧（候補の表）を渡したときの必要 SP と区分。"""

    def test_candidates_add_sp_and_kind(self):
        with tempfile.TemporaryDirectory() as d:
            reg = make_records(d)
            cpath = os.path.join(d, "候補.csv")
            with io.open(cpath, "w", encoding="utf-8-sig", newline="") as f:
                f.write("スキル名,必要SP,点数,区分,継承固有\n中点,120,0.2,段階0の一覧,\n高点（継承）,40,0.4,継承固有,1\n")
            out = os.path.join(d, "出力", "p.html")
            path, n_styles, n_rows = skill_report.make_report(reg, candidates=cpath, today="2099-01-02", out=out)
            self.assertEqual(path, out)
            self.assertEqual(n_styles, 2)
            with io.open(out, encoding="utf-8") as f:
                data, _ = extract(f.read())
            rows = dict((r[0], r) for r in data["styles"][0]["views"][0]["rows"])
            self.assertEqual(rows["中点"][5], 120)
            self.assertEqual(rows["中点"][6], "段階0の一覧")
            self.assertEqual(rows["高点（継承）"][5], 40)
            self.assertEqual(rows["ぶれる"][6], "デッキの一覧に無い")
            self.assertIsNone(rows["ぶれる"][5])

    def test_errors(self):
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_report.main([os.path.join(d, "無い")], root=d), 1)
            self.assertIn("エラー", err.getvalue())
            os.makedirs(os.path.join(d, "空", "skill-strength"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_report.main([os.path.join(d, "空")], root=d), 1)
            self.assertIn("読める記録がありません", err.getvalue())
            write_csv(os.path.join(d, "悪", "skill-strength", "試験_逃げ_umasim.csv"), ["列A", "列B"], [["1", "2"]])
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(skill_report.main([os.path.join(d, "悪")], root=d), 1)
            self.assertIn("必要な列がありません", err.getvalue())


class RealRecordsTest(unittest.TestCase):
    """実データ（records/ があるときだけ）。records/ はリポジトリに入らないので、無ければ飛ばす。"""

    REG = os.path.join(ROOT, "records", "2027-01_チャンミ_東京芝2400")

    def test_real_course(self):
        sd = os.path.join(self.REG, "skill-strength")
        needed = [os.path.join(sd, "東京芝2400_%s_umasim.csv" % s) for s in skill_report.STYLES]
        if not all(os.path.exists(p) for p in needed):
            self.skipTest("実データの記録が手元に無いので飛ばします")
        expected_rows = {}
        for p in needed:
            with io.open(p, encoding="utf-8-sig", newline="") as f:
                expected_rows[os.path.basename(p).split("_")[1]] = len(list(csv.DictReader(f)))
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            skill_report.make_report(self.REG, today="2099-01-02", out=out)
            with io.open(out, encoding="utf-8") as f:
                text = f.read()
        data, script = extract(text)
        self.assertEqual([s["style"] for s in data["styles"]], list(skill_report.STYLES))
        for s in data["styles"]:
            self.assertEqual(len(s["views"][0]["rows"]), expected_rows[s["style"]], s["style"])
        self.assertNotRegex(text, r"(src|href)\s*=\s*[\"']?(https?:)?//")
        check = run_node("")
        if check is not None:
            with tempfile.TemporaryDirectory() as d:
                js_path = os.path.join(d, "page.js")
                with io.open(js_path, "w", encoding="utf-8") as f:
                    f.write(script)
                res = subprocess.run([shutil.which("node"), "--check", js_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     universal_newlines=True, encoding="utf-8")
                self.assertEqual(res.returncode, 0, res.stderr)


class DressedNameTest(unittest.TestCase):
    """衣装名の飾りつきの記録名（[Natural Brilliance]サトノダイヤモンド）を、1つの記録として見分ける（2026-12-20）。"""

    TAIL = [PREMISE, "umasim派生版 abcd1234", "2099-01-01"]

    def make(self, root, names):
        sd = os.path.join(root, "2099-01_テスト_試験芝2000", "skill-strength")
        for name in names:
            write_csv(os.path.join(sd, name), HEADER_OLD, [["点", "0.3000", "0.2900", "0.3100", "1.000"] + self.TAIL])
        return sd

    def test_dressed_name_is_chosen_even_with_other_named_records(self):
        with tempfile.TemporaryDirectory() as root:
            sd = self.make(root, ["試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv",
                                  "試験芝2000_差し_サトノの進化を比べる_umasim.csv",
                                  "試験芝2000_差し_継承固有_土台の上_umasim.csv"])
            chosen1, _ = skill_report.discover(sd)
            self.assertEqual(os.path.basename(chosen1["差し"]), "試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv")

    def test_round_file_with_same_dressed_name_is_paired(self):
        with tempfile.TemporaryDirectory() as root:
            sd = self.make(root, ["試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv",
                                  "試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_組の中の点数_umasim.csv",
                                  "試験芝2000_差し_サトノの進化を比べる_umasim.csv"])
            chosen1, chosen2 = skill_report.discover(sd)
            self.assertIn("[Natural Brilliance]サトノダイヤモンド_組の中の点数", chosen2["差し"])

    def test_plain_name_still_wins(self):
        with tempfile.TemporaryDirectory() as root:
            sd = self.make(root, ["試験芝2000_差し_umasim.csv", "試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv"])
            chosen1, _ = skill_report.discover(sd)
            self.assertEqual(os.path.basename(chosen1["差し"]), "試験芝2000_差し_umasim.csv")

    def test_two_dressed_records_for_the_same_style_stop(self):
        with tempfile.TemporaryDirectory() as root:
            sd = self.make(root, ["試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv",
                                  "試験芝2000_差し_[Dream Journey]サトノダイヤモンド_umasim.csv"])
            with self.assertRaises(skill_report.ReportError) as cm:
                skill_report.discover(sd)
            self.assertIn("複数", str(cm.exception))
            self.assertIn("--file", str(cm.exception))

    def test_two_plain_named_records_still_stop(self):
        with tempfile.TemporaryDirectory() as root:
            sd = self.make(root, ["試験芝2000_差し_比べるA_umasim.csv", "試験芝2000_差し_比べるB_umasim.csv"])
            with self.assertRaises(skill_report.ReportError):
                skill_report.discover(sd)

    def test_report_is_made_without_file_option(self):
        with tempfile.TemporaryDirectory() as root:
            self.make(root, ["試験芝2000_差し_[Natural Brilliance]サトノダイヤモンド_umasim.csv",
                             "試験芝2000_差し_サトノの進化を比べる_umasim.csv"])
            reg = os.path.join(root, "2099-01_テスト_試験芝2000")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = skill_report.main([reg, "--date", "2099-01-02"], root=root)
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(os.path.join(reg, "reports", "2099-01-02_skill-strength_試験芝2000.html")))


class PhoneWidthTest(unittest.TestCase):
    """幅 390px のスマホ幅で枠からはみ出さない（2026-12-20）。"""

    def test_css_collapses_and_wraps_on_a_phone(self):
        css = skill_report.CSS
        self.assertIn("@media (max-width:720px)", css)
        media = css.split("@media (max-width:720px)")[1]
        self.assertIn(".strip{grid-template-columns:minmax(0,1fr)}", media)
        self.assertIn(".premise-list{columns:1}", media)
        self.assertIn(".usebar{grid-template-columns:minmax(0,1fr)}", media)
        self.assertIn(".tabs{flex-wrap:wrap}", media)
        # 長い語は折り返す
        self.assertRegex(css, r"details\.pre li[^{]*\{overflow-wrap:anywhere\}")
        self.assertIn(".controls select{max-width:100%}", css)


if __name__ == "__main__":
    unittest.main()
