#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全スキルの点数が読める HTML のページを作る（skill-strength スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/skill_report.py records/<レギュレーション>
        [--candidates <候補の表.csv か .json>]   段階0の一覧（必要 SP と区分を表に足す。skill_loop.py の入力と同じ形）
        [--file <CSV>]...                        読む記録を直接指定する（段階1の *_umasim.csv と *_組の中の点数_umasim.csv）
        [--date YYYY-MM-DD]                      ファイル名の日付（既定は今日）
        [--out <HTML のパス>]                    書く場所（既定は records/<レギュレーション>/reports/<日付>_skill-strength_<コース>.html）

読む記録（records/<レギュレーション>/skill-strength/）:
    - 段階1: <コース>_<脚質>_umasim.csv（列は スキル名・短縮秒数・CI95下・CI95上・発動率・条件・入力の前提・データ・日付。
      古い記録は「条件」列が無い）。<コース>_<脚質>_固有と進化_umasim.csv などの別の記録は、--file で指定しない限り読まない。
      脚質ごとに、飾りの無い名前の 1 つを使う（無ければ、ほかに候補が 1 つだけのとき）。
    - 段階2: <コース>_<脚質>[_<育成ウマ娘>]_組の中の点数_umasim.csv（先頭に「回」「区分」列。区分は組の中／組の外）。あれば回を選べる。

ページ（1 つの HTML で完結し、外のファイル・サイトを読み込まない）:
    - 本文: 前提、点数の意味、CI95 の読み方、読むときの注意。「どれが強い」「おすすめ」は書かない。
    - 表: 測ったスキル全部を、脚質ごとに。点数の大きい順（「満たしにくい」印のものは後ろ）。名前で探す・列で並べ替え・区分で絞り込み。

決まり:
    - ゲームの数値・式は書かない。記録の値を並べ、記録の列から読める印だけを付ける。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import csv
import html
import io
import json
import os
import sys
import unicodedata
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（日本語の引数解析と出力の設定）
import skill_loop  # noqa: E402  同じフォルダの skill_loop.py（候補の表の読み込み）


# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

STYLES = ("逃げ", "先行", "差し", "追込")

# 段階1の記録の列（「条件」だけは古い記録に無い）
REQUIRED_COLUMNS = ("スキル名", "短縮秒数", "CI95下", "CI95上", "発動率")

# 単騎では得が測れないスキル（SKILL.md「守ること」。2026-12-17 ユーザー）
SOLO_UNMEASURABLE = ("危険回避", "シックスセンス", "レーンの魔術師", "臨機応変")

# 表の列（この順。JS 側の添字と対応する）
COLUMNS = ("スキル", "点数（秒）", "CI95下", "CI95上", "発動率", "必要 SP", "区分", "組", "条件の印", "メモ")

KIND_INHERIT = "継承固有"
KIND_NONE = "未区分"

# 段階0の一覧が無いときに、umasim のデータのレア度から付ける区分（2026-12-17。表がほとんど「未区分」になるのを避ける）
RARITY_KIND = {"normal": "白", "rare": "金", "evo": "進化", "unique": "固有", "minus": "マイナス",
               "scenario": "シナリオ", "special": "special"}
_RARITY_MAP = {}  # 正規化した名前 → 区分。make_report が uma_data の変換済みデータから埋める（無ければ空のまま）


class ReportError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。メッセージに次にすることを含める。"""


# ---------------------------------------------------------------------------
# 記録の読み込み
# ---------------------------------------------------------------------------

def norm(text):
    """名前の突き合わせ用（全角半角・空白をそろえる）。"""
    return "".join(unicodedata.normalize("NFKC", text or "").split())


def to_float(value):
    """数字を読む。空・読めないときは None。"""
    text = unicodedata.normalize("NFKC", str(value if value is not None else "")).strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_csv_rows(path):
    """記録の CSV を dict の並びで読む（UTF-8、BOM があっても可）。"""
    if not os.path.exists(path):
        raise ReportError("記録が見つかりません: %s" % path)
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames or []
    missing = [c for c in REQUIRED_COLUMNS if c not in fields]
    if missing:
        raise ReportError("%s に必要な列がありません: %s（見出しは %s）" % (os.path.basename(path), "・".join(missing), "・".join(fields)))
    return rows, fields


def parse_name(path):
    """ファイル名から (コース, 脚質, 残りの語, 組の中の点数か) を取る。読めなければ脚質が空になる。"""
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem.endswith("_umasim"):
        stem = stem[:-len("_umasim")]
    tokens = stem.split("_")
    course = tokens[0]
    style = tokens[1] if len(tokens) > 1 and tokens[1] in STYLES else ""
    rest = tokens[2:] if style else tokens[1:]
    is_round = "組の中の点数" in rest
    rest = [t for t in rest if t != "組の中の点数"]
    return course, style, rest, is_round


def discover(skill_dir):
    """skill-strength フォルダから、脚質ごとの (段階1の CSV, 回ごとの CSV) を選ぶ。"""
    if not os.path.isdir(skill_dir):
        raise ReportError("フォルダが見つかりません: %s" % skill_dir)
    stage1, rounds = {}, {}
    for fname in sorted(os.listdir(skill_dir)):
        if not fname.endswith("_umasim.csv"):
            continue
        course, style, rest, is_round = parse_name(fname)
        if not style:
            continue
        path = os.path.join(skill_dir, fname)
        if is_round:
            rounds.setdefault(style, []).append((rest, path))
        else:
            stage1.setdefault(style, []).append((rest, path))
    chosen1, chosen2 = {}, {}
    for style in STYLES:
        cands = stage1.get(style, [])
        plain = [p for rest, p in cands if not rest]
        if plain:
            chosen1[style] = plain[0]
        else:
            # 育成ウマ娘の名前だけが付いたファイルを使う。別の記録（固有と進化など）は除く
            named = [p for rest, p in cands if rest and not any(t in ("固有と進化",) for t in rest)]
            if len(named) == 1:
                chosen1[style] = named[0]
            elif len(named) > 1:
                raise ReportError("%s の段階1の記録が複数あります（%s）。--file で読むものを指定してください"
                                  % (style, "、".join(os.path.basename(p) for p in named)))
        rcands = rounds.get(style, [])
        if rcands:
            rest1 = next((rest for rest, p in stage1.get(style, []) if p == chosen1.get(style)), None)
            same = [p for rest, p in rcands if rest == rest1]
            chosen2[style] = (same or [p for rest, p in rcands])[0]
    return chosen1, chosen2


def split_premise(text):
    """「入力の前提」を「;」で分ける（かっこの中の「;」では分けない）。"""
    items, depth, buf = [], 0, ""
    for ch in text or "":
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(0, depth - 1)
        if ch in ";；" and depth == 0:
            if buf.strip():
                items.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        items.append(buf.strip())
    return items


def read_run_info(csv_path):
    """同じ名前の .result.json があれば、回数の情報を取る（無ければ None）。"""
    stem = csv_path[:-len("_umasim.csv")] if csv_path.endswith("_umasim.csv") else os.path.splitext(csv_path)[0]
    path = stem + ".result.json"
    if not os.path.exists(path):
        return None
    try:
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    cond = data.get("conditions") or {}
    info = {k: cond.get(k) for k in ("seeds", "quantiles", "fixed_position_runs", "hp_consumption") if cond.get(k) is not None}
    results = data.get("results") or []
    if results and isinstance(results[0], dict) and results[0].get("n") is not None:
        info["n_example"] = results[0]["n"]
    return info or None


# ---------------------------------------------------------------------------
# 行の印とメモ
# ---------------------------------------------------------------------------

def is_solo_unmeasurable(name):
    """単騎では得が測れないスキルか。"""
    base = norm(name)
    for suffix in ("（継承）", "(継承)"):
        if base.endswith(norm(suffix)):
            base = base[:-len(norm(suffix))]
    return any(base.startswith(norm(n)) for n in SOLO_UNMEASURABLE)


def row_memo(name, score, lo, hi, rate):
    """メモ（日本語の文のリスト）。"""
    notes = []
    if rate is not None and rate == 0:
        notes.append("この前提では発動しない")
    elif score is not None and ((lo is not None and hi is not None and lo <= 0 <= hi) or score < 0):
        notes.append("差が測れていない／回数が足りないかもしれない")
    if is_solo_unmeasurable(name):
        notes.append("単騎では得が測れない")
    return notes


def classify(name, cand_map):
    """区分と必要 SP。cand_map は 正規化した名前 → 候補（skill_loop の dict）。無ければ cand_map は None。"""
    cand = cand_map.get(norm(name)) if cand_map is not None else None
    if cand is not None:
        kind = KIND_INHERIT if cand["inherit"] and not cand["kind"] else (cand["kind"] or "段階0の一覧")
        return kind, cand["sp"]
    if name.endswith("（継承）") or name.endswith("(継承)"):
        return KIND_INHERIT, None
    if cand_map is not None:
        return "デッキの一覧に無い", None
    return _RARITY_MAP.get(norm(name), KIND_NONE), None  # 段階0の一覧が無いときは、データのレア度で白・金などを付ける


def build_rows(rows, cand_map, fields, group_from_csv=False):
    """CSV の行を表の行（COLUMNS の順の配列）にする。点数の大きい順、「満たしにくい」は後ろ。"""
    out = []
    for r in rows:
        name = (r.get("スキル名") or "").strip()
        if not name:
            continue
        score, lo, hi = to_float(r.get("短縮秒数")), to_float(r.get("CI95下")), to_float(r.get("CI95上"))
        rate = to_float(r.get("発動率"))
        kind, sp = classify(name, cand_map)
        group = (r.get("区分") or "").strip() if group_from_csv else ""
        cond = (r.get("条件") or "").strip() if "条件" in fields else ""
        notes = row_memo(name, score, lo, hi, rate)
        mark = cond
        if is_solo_unmeasurable(name) and "単騎では得が測れない" not in mark:  # 記録の条件列に書いてあれば二重にしない
            mark = (mark + "；" if mark else "") + "単騎では得が測れない"
        out.append([name, score, lo, hi, rate, sp, kind, group, mark, "。".join(notes)])
    out.sort(key=lambda row: (1 if row[8].startswith("満たしにくい") else 0, -(row[1] if row[1] is not None else float("-inf"))))
    return out


def common_and_diff(premises):
    """脚質ごとの前提の項目のリストから、全部に共通の項目と、脚質ごとの差を出す。"""
    if not premises:
        return [], {}
    styles = list(premises)
    common = [it for it in premises[styles[0]] if all(it in premises[s] for s in styles[1:])]
    diff = {s: [it for it in premises[s] if it not in common] for s in styles}
    return common, diff


# ---------------------------------------------------------------------------
# データの組み立て
# ---------------------------------------------------------------------------

def load_style_data(chosen1, chosen2, cand_map):
    """脚質ごとの表データ・前提・記録のパスをまとめる。"""
    styles = {}
    for style in STYLES:
        if style not in chosen1 and style not in chosen2:
            continue
        entry = {"style": style, "views": [], "premise": [], "tool": "", "dates": [], "files": [], "run_info": None}
        if style in chosen1:
            rows, fields = read_csv_rows(chosen1[style])
            if not rows:
                raise ReportError("%s に行がありません" % os.path.basename(chosen1[style]))
            entry["views"].append({"id": "s1", "label": "段階1（単独の点数）", "rows": build_rows(rows, cand_map, fields)})
            entry["premise"] = split_premise(rows[0].get("入力の前提", ""))
            entry["tool"] = (rows[0].get("データ") or "").strip()
            entry["dates"] = sorted(set((r.get("日付") or "").strip() for r in rows if (r.get("日付") or "").strip()))
            entry["files"].append(chosen1[style])
            entry["run_info"] = read_run_info(chosen1[style])
        if style in chosen2:
            rrows, rfields = read_csv_rows(chosen2[style])
            if "回" not in rfields:
                raise ReportError("%s に「回」列がありません" % os.path.basename(chosen2[style]))
            by_round = {}
            for r in rrows:
                key = (r.get("回") or "").strip()
                if key:
                    by_round.setdefault(key, []).append(r)
            for key in sorted(by_round, key=lambda k: (to_float(k) is None, to_float(k) if to_float(k) is not None else 0, k)):
                entry["views"].append({"id": "r" + key, "label": "第%s回（組の中・組の外）" % key,
                                       "rows": build_rows(by_round[key], cand_map, rfields, group_from_csv=True)})
            entry["files"].append(chosen2[style])
            if not entry["premise"] and rrows:
                entry["premise"] = split_premise(rrows[0].get("入力の前提", ""))
                entry["tool"] = (rrows[0].get("データ") or "").strip()
        # 既定の表示: 回があれば最後の回、無ければ段階1
        entry["default_view"] = entry["views"][-1]["id"] if entry["views"] else ""
        styles[style] = entry
    if not styles:
        raise ReportError("読める記録がありません。skill-strength/ に <コース>_<脚質>_umasim.csv があるか確かめてください")
    return styles


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

CSS = """
:root { --bg:#f5f4f0; --panel:#ffffff; --ink:#2b2f33; --sub:#5f666d; --line:#d9d6cd; --accent:#3f5d73; --accent-soft:#e6edf1; --neg:#9b4a45; --hard:#f1ece0; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font-family:"Hiragino Sans","Yu Gothic UI","Meiryo",sans-serif; line-height:1.7; }
main { max-width:1180px; margin:0 auto; padding:24px 20px 64px; }
h1 { font-size:1.5rem; margin:0 0 4px; }
h2 { font-size:1.1rem; margin:28px 0 8px; padding-left:10px; border-left:4px solid var(--accent); }
.lead { color:var(--sub); margin:0 0 16px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 18px; margin:10px 0; }
.card ul { margin:6px 0; padding-left:1.3em; }
details { margin:6px 0; }
summary { cursor:pointer; color:var(--accent); }
.premise-list { columns:2; column-gap:28px; font-size:.88rem; margin:6px 0; padding-left:1.2em; }
.tabs { display:flex; gap:6px; margin:18px 0 0; flex-wrap:wrap; }
.tabs button { border:1px solid var(--line); border-bottom:none; background:#ebe9e2; color:var(--sub); padding:7px 18px; border-radius:8px 8px 0 0; font-size:.95rem; cursor:pointer; }
.tabs button[aria-selected="true"] { background:var(--panel); color:var(--ink); font-weight:600; }
.panel { background:var(--panel); border:1px solid var(--line); border-radius:0 8px 8px 8px; padding:14px 16px 18px; }
.controls { display:flex; flex-wrap:wrap; gap:10px 16px; align-items:center; margin-bottom:10px; font-size:.9rem; }
.controls label { color:var(--sub); }
.controls input, .controls select, .controls button { font:inherit; padding:4px 8px; border:1px solid var(--line); border-radius:5px; background:#fff; color:var(--ink); }
.controls button { cursor:pointer; background:var(--accent-soft); }
.count { color:var(--sub); margin-left:auto; }
.note { font-size:.85rem; color:var(--sub); margin:4px 0 10px; }
.table-wrap { overflow-x:auto; max-height:70vh; overflow-y:auto; border:1px solid var(--line); border-radius:6px; }
table { border-collapse:collapse; width:100%; font-size:.9rem; }
th, td { padding:5px 10px; border-bottom:1px solid #ece9e0; text-align:left; vertical-align:top; }
th { position:sticky; top:0; background:var(--accent-soft); cursor:pointer; white-space:nowrap; user-select:none; z-index:1; }
th .arrow { color:var(--accent); font-size:.8em; }
td.num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
td.neg { color:var(--neg); }
td.memo, td.cond { font-size:.82rem; color:var(--sub); min-width:11em; }
td.kind { white-space:nowrap; }
tr:nth-child(even) td { background:#fbfaf7; }
tr.hard td { background:var(--hard); }
table.nogroup .col-group { display:none; }
footer { margin-top:30px; font-size:.82rem; color:var(--sub); }
code { background:#eceae3; padding:1px 5px; border-radius:3px; font-size:.85em; }
"""

JS = r"""
var SkillReport = (function () {
  var COLS = %(cols)s;
  function normText(s) { return String(s == null ? '' : s).normalize('NFKC').toLowerCase().replace(/\s+/g, ''); }
  function cmp(a, b, dir) {
    var an = (a === null || a === undefined), bn = (b === null || b === undefined);
    if (an && bn) return 0;
    if (an) return 1;
    if (bn) return -1;
    if (typeof a === 'string') return dir * a.localeCompare(b, 'ja');
    return dir * (a - b);
  }
  // st: {q: 検索語, kind: 区分, group: 組, sortCol: 列の番号か null, sortDir: 1 か -1}
  function visibleRows(rows, st) {
    var q = normText(st.q);
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (q && normText(r[0]).indexOf(q) < 0) continue;
      if (st.kind && r[6] !== st.kind) continue;
      if (st.group && r[7] !== st.group) continue;
      out.push({ r: r, i: i });
    }
    if (st.sortCol !== null && st.sortCol !== undefined) {
      out.sort(function (a, b) { return cmp(a.r[st.sortCol], b.r[st.sortCol], st.sortDir) || (a.i - b.i); });
    }
    return out.map(function (x) { return x.r; });
  }
  function distinct(rows, col) {
    var seen = {}, out = [];
    rows.forEach(function (r) { var v = r[col]; if (v && !seen[v]) { seen[v] = true; out.push(v); } });
    return out;
  }
  function fmt(v) { return (v === null || v === undefined) ? '—' : v.toFixed(4); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function init(data) {
    var root = document.getElementById('app');
    var tabs = el('div', 'tabs');
    tabs.setAttribute('role', 'tablist');
    root.appendChild(tabs);
    var panels = {};
    var active = null;
    data.styles.forEach(function (s, idx) {
      var btn = el('button', '', s.style + '（' + s.views[0].rows.length + '）');
      btn.setAttribute('role', 'tab');
      btn.setAttribute('data-style', s.style);
      tabs.appendChild(btn);
      var panel = buildPanel(s);
      panel.hidden = true;
      root.appendChild(panel);
      panels[s.style] = { btn: btn, panel: panel };
      btn.addEventListener('click', function () { show(s.style); });
    });
    function show(name) {
      active = name;
      Object.keys(panels).forEach(function (k) {
        var on = (k === name);
        panels[k].panel.hidden = !on;
        panels[k].btn.setAttribute('aria-selected', on ? 'true' : 'false');
      });
    }
    if (data.styles.length) show(data.styles[0].style);
    return { show: show, active: function () { return active; } };
  }
  function buildPanel(s) {
    var st = { q: '', kind: '', group: '', sortCol: null, sortDir: 1 };
    var view = s.views.filter(function (v) { return v.id === s.default_view; })[0] || s.views[0];
    var panel = el('div', 'panel');
    var controls = el('div', 'controls');
    var search = el('input');
    search.type = 'search';
    search.placeholder = 'スキル名で探す';
    search.setAttribute('aria-label', 'スキル名で探す');
    var lab1 = el('label', '', '探す ');
    lab1.appendChild(search);
    controls.appendChild(lab1);
    var kindSel = el('select');
    var lab2 = el('label', '', '区分 ');
    lab2.appendChild(kindSel);
    controls.appendChild(lab2);
    var groupSel = el('select');
    var lab3 = el('label', 'col-group-ctl', '組 ');
    lab3.appendChild(groupSel);
    controls.appendChild(lab3);
    var viewSel = el('select');
    var lab4 = el('label', '', '表示する回 ');
    lab4.appendChild(viewSel);
    controls.appendChild(lab4);
    s.views.forEach(function (v) {
      var o = el('option', '', v.label);
      o.value = v.id;
      viewSel.appendChild(o);
    });
    viewSel.value = view.id;
    lab4.hidden = s.views.length < 2;
    var reset = el('button', '', '既定の並びに戻す');
    reset.type = 'button';
    controls.appendChild(reset);
    var count = el('span', 'count');
    controls.appendChild(count);
    panel.appendChild(controls);
    var note = el('p', 'note');
    panel.appendChild(note);
    var wrap = el('div', 'table-wrap');
    var table = el('table');
    var thead = el('thead'), tr = el('tr');
    var ths = [];
    COLS.forEach(function (c, i) {
      var th = el('th', i === 7 ? 'col-group' : '', c);
      th.setAttribute('data-col', String(i));
      th.setAttribute('aria-sort', 'none');
      var arrow = el('span', 'arrow', '');
      th.appendChild(arrow);
      th.addEventListener('click', function () {
        if (st.sortCol === i) st.sortDir = -st.sortDir; else { st.sortCol = i; st.sortDir = (i === 1 || i === 4) ? -1 : 1; }
        render();
      });
      ths.push({ th: th, arrow: arrow });
      tr.appendChild(th);
    });
    thead.appendChild(tr);
    table.appendChild(thead);
    var tbody = el('tbody');
    table.appendChild(tbody);
    wrap.appendChild(table);
    panel.appendChild(wrap);
    function fillSelect(sel, values, allLabel) {
      var keep = sel.value;
      sel.textContent = '';
      var o = el('option', '', allLabel); o.value = ''; sel.appendChild(o);
      values.forEach(function (v) { var x = el('option', '', v); x.value = v; sel.appendChild(x); });
      sel.value = values.indexOf(keep) >= 0 ? keep : '';
    }
    function curView() { return s.views.filter(function (v) { return v.id === viewSel.value; })[0] || s.views[0]; }
    function setupSelects() {
      var v = curView();
      fillSelect(kindSel, distinct(v.rows, 6), 'すべて');
      var groups = distinct(v.rows, 7);
      fillSelect(groupSel, groups, 'すべて');
      lab3.hidden = groups.length === 0;
      table.className = groups.length === 0 ? 'nogroup' : '';
      st.kind = kindSel.value; st.group = groupSel.value;
      note.textContent = groups.length
        ? '組の中の点数は「組から抜くと遅れる秒数」、組の外の点数は「組に足したときに縮む秒数」です。意味が違うので、組の中どうし・組の外どうしで読みます。'
        : '点数は、対照のスキルだけのときより縮む秒数です（正の値ほど縮む）。';
    }
    function render() {
      var v = curView();
      var rows = visibleRows(v.rows, st);
      tbody.textContent = '';
      rows.forEach(function (r) {
        var row = el('tr', r[8].indexOf('満たしにくい') === 0 ? 'hard' : '');
        r.forEach(function (val, i) {
          var cls = '';
          if (i >= 1 && i <= 5) cls = 'num';
          if (i === 1 && val !== null && val < 0) cls += ' neg';
          if (i === 6) cls = 'kind';  // 区分は折り返さない
          if (i === 8) cls = 'cond';
          if (i === 9) cls = 'memo';
          if (i === 7) cls = 'col-group';
          var text;
          if (i >= 1 && i <= 3) text = fmt(val);
          else if (i === 4) text = (val === null || val === undefined) ? '—' : val.toFixed(3);
          else if (i === 5) text = (val === null || val === undefined) ? '—' : String(val);
          else text = (val === '' || val === null) ? '' : String(val);
          row.appendChild(el('td', cls.trim(), text));
        });
        tbody.appendChild(row);
      });
      count.textContent = '表示 ' + rows.length + ' / 全 ' + v.rows.length + ' 件';
      ths.forEach(function (t, i) {
        var on = st.sortCol === i;
        t.arrow.textContent = on ? (st.sortDir === 1 ? ' ▲' : ' ▼') : '';
        t.th.setAttribute('aria-sort', on ? (st.sortDir === 1 ? 'ascending' : 'descending') : 'none');
      });
    }
    search.addEventListener('input', function () { st.q = search.value; render(); });
    kindSel.addEventListener('change', function () { st.kind = kindSel.value; render(); });
    groupSel.addEventListener('change', function () { st.group = groupSel.value; render(); });
    viewSel.addEventListener('change', function () { setupSelects(); render(); });
    reset.addEventListener('click', function () { st.sortCol = null; st.sortDir = 1; st.q = ''; search.value = ''; kindSel.value = ''; groupSel.value = ''; st.kind = ''; st.group = ''; render(); });
    setupSelects();
    render();
    return panel;
  }
  return { visibleRows: visibleRows, init: init, normText: normText, cols: COLS };
})();
if (typeof document !== 'undefined' && document.getElementById('app')) {
  SkillReport.init(JSON.parse(document.getElementById('report-data').textContent));
}
"""


def embed_json(data):
    """script の中に安全に埋め込める JSON の文字列。"""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (text.replace("</", "<\\/").replace("<!--", "<\\!--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def esc(text):
    """HTML のエスケープ。"""
    return html.escape(str(text), quote=True)


def premise_html(styles):
    """前提の欄（共通の項目と、脚質ごとの差）。"""
    premises = {name: s["premise"] for name, s in styles.items() if s["premise"]}
    common, diff = common_and_diff(premises)
    out = ['<div class="card">']
    out.append("<p><strong>コース・脚質</strong>: %s ／ 脚質は %s の表に分けています。</p>"
               % (esc("・".join(sorted(set(s["course"] for s in styles.values())))), esc("・".join(styles))))
    if common:
        out.append("<p><strong>共通の前提</strong>（記録の「入力の前提」。想定ステータス・前提のキャラ・ポジションキープなど）</p>")
        out.append('<ul class="premise-list">%s</ul>' % "".join("<li>%s</li>" % esc(it) for it in common))
    else:
        out.append("<p>記録の「入力の前提」を読めませんでした。記録のファイルで確かめてください。</p>")
    if not any(it.startswith("前提のキャラ") for it in sum(premises.values(), [])):
        out.append("<p class=\"note\">前提のキャラ: 記録の入力の前提に書かれていません（記録のファイルで確かめてください）。</p>")
    for name, items in diff.items():
        if items:
            out.append("<details><summary>%s だけの前提</summary><ul class=\"premise-list\">%s</ul></details>"
                       % (esc(name), "".join("<li>%s</li>" % esc(it) for it in items)))
    tools = []
    for name, s in styles.items():
        info = s["run_info"]
        run = ("種の組 %s・分位 %s・位置固定 %s 回" % (info.get("seeds", "?"), info.get("quantiles", "?"), info.get("fixed_position_runs", "?"))
               if info else "回数（種の組の数など）はこの記録の隣に残っていません")
        dates = "・".join(s["dates"]) or "日付なし"
        tools.append("<li>%s: %s（%s、測った日 %s）</li>" % (esc(name), esc(s["tool"] or "データの欄なし"), esc(run), esc(dates)))
    out.append("<p><strong>道具と回数</strong>: umasim（派生版）の measure_skill_strength の記録です。</p><ul>%s</ul>" % "".join(tools))
    out.append("</div>")
    return "\n".join(out)


def render_html(styles, course, today, regulation, cand_note):
    """ページ全体の HTML を作る。"""
    for s in styles.values():
        s["course"] = course
    data = {
        "course": course,
        "styles": [{"style": s["style"], "default_view": s["default_view"], "views": s["views"]} for s in styles.values()],
    }
    total = sum(len(s["views"][0]["rows"]) for s in styles.values())
    files = []
    for s in styles.values():
        for p in s["files"]:
            files.append(os.path.basename(p))
    has_rounds = any(len(s["views"]) > 1 for s in styles.values())
    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="ja"><head><meta charset="utf-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    parts.append("<title>スキルの点数（%s）</title>" % esc(course))
    parts.append("<style>%s</style></head><body><main>" % CSS)
    parts.append("<h1>スキルの点数（%s）</h1>" % esc(course))
    parts.append('<p class="lead">%s ／ 作成 %s ／ 測ったスキル全部を、脚質ごとの表に並べています（%d 行）。</p>'
                 % (esc(regulation), esc(today), total))
    parts.append("<h2>前提</h2>")
    parts.append(premise_html(styles))
    parts.append("<h2>点数の意味</h2>")
    parts.append('<div class="card"><ul>'
                 "<li>点数は、対照のスキルだけで走ったときより、ゴールタイムが何秒縮むかです（単騎の計算。正の値ほど縮み、負の値は遅れます）。</li>"
                 "<li>段階1（単独の点数）は、対照のスキルに<strong>そのスキルを1つ足したとき</strong>に縮む秒数です。</li>"
                 "<li>段階2の回ごとの点数は、取る組を持たせた前提で測り直した値です。<strong>組の中のスキル</strong>は「組からそのスキルを抜くと遅れる秒数」、"
                 "<strong>組の外のスキル</strong>は「組に足したときに縮む秒数」で、意味が違います。組の中どうし・組の外どうしで読みます。</li>"
                 "<li>点数を足し合わせても、組をまとめて持たせたときの秒数にはなりません（同じ区間の加速などの重なりが入らないため）。</li>"
                 "</ul></div>")
    parts.append("<h2>CI95の読み方</h2>")
    parts.append('<div class="card"><ul>'
                 "<li>CI95下・CI95上は、点数が走らせた回数でどのくらいぶれるかを表す、95%の信頼区間の下端と上端です。幅が狭いほど確かな値です。</li>"
                 "<li>CI95が0をまたぐものは、対照との差が測れていません。CI95が0をまたぐ負の点数は、回数が足りないだけかもしれないので、損と読まずに回数を増やして測り直します。CI95全体が負のものは、回数のせいではなく、単騎の測り方やレーン移動などの仕組みで遅くなっていることがあります（「読むときの注意」）。</li>"
                 "<li>点数の差が、CI95の幅より小さいスキルどうしは、どちらが上とも言えません（順番が入れ替わりうる）。</li>"
                 "<li>発動率が低いスキルは、発動した回が少なく、点数がぶれやすくなります。点数と発動率を一緒に見ます。</li>"
                 "</ul></div>")
    parts.append("<h2>読むときの注意</h2>")
    parts.append('<div class="card"><ul>'
                 "<li>順位・人気などの条件があるスキルは、単騎の計算なので条件を満たした扱いの値です。「満たしにくい」の印は、各脚質の表の後ろにまとめています。</li>"
                 "<li>危険回避・シックスセンス・レーンの魔術師・臨機応変は、前のウマ娘がいない単騎の計算では得が測れません。印を付けています。</li>"
                 "<li>発動率が0のものは「この前提では発動しない」と書いています（弱いのではなく、この前提では測れていません）。</li>"
                 "<li>最終コーナーより前で速度スキルが出ると、umasim では 40%% の確率でレーンが外へずれ、コーナーで走る距離が延びます。終盤入りが最終コーナーの手前のコースでは、終盤入りで出る速度スキル（継承固有など）の点数が負になることがあります。</li>"
                 "<li>体力を使うスキルは、スタミナに余裕が無いと追い比べが早く終わり、点数が負になることがあります（体力を減らして測っているため）。</li>"
                 "<li>このページは点数を読むためのもので、順位づけや推薦はしません。%s</li>"
                 "</ul></div>" % esc(cand_note))
    parts.append("<h2>全スキルの点数</h2>")
    if has_rounds:
        parts.append('<p class="note">段階2の記録があるので、「表示する回」で回を選べます（既定は最後の回）。</p>')
    parts.append('<div id="app"></div><noscript><p>表の表示には JavaScript が必要です。</p></noscript>')
    parts.append("<footer><p>記録のファイル（%s）: <code>skill-strength/</code> の %s</p></footer>"
                 % (esc(regulation), esc("、".join(files))))
    parts.append('<script id="report-data" type="application/json">%s</script>' % embed_json(data))
    parts.append("<script>%s</script>" % (JS % {"cols": json.dumps(list(COLUMNS), ensure_ascii=False)}))
    parts.append("</main></body></html>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# 実行
# ---------------------------------------------------------------------------

def resolve(root, path):
    """相対パスは、そのまま見つかればそれを、無ければ root からのパスとして扱う。"""
    if os.path.isabs(path) or os.path.exists(path):
        return os.path.abspath(path)
    return os.path.join(root, path)


def make_report(reg_dir, candidates=None, files=None, today=None, out=None):
    """レギュレーションのフォルダから報告の HTML を作って書く。戻り値は (書いたパス, 脚質の数, 行の数)。"""
    skill_dir = os.path.join(reg_dir, "skill-strength")
    chosen1, chosen2 = {}, {}
    if files:
        for path in files:
            course, style, rest, is_round = parse_name(path)
            if not style:
                raise ReportError("ファイル名から脚質が読めません: %s（<コース>_<脚質>_…_umasim.csv の形にしてください）" % os.path.basename(path))
            (chosen2 if is_round else chosen1)[style] = path
    else:
        chosen1, chosen2 = discover(skill_dir)
    cand_map, cand_note = None, "区分は、段階0の一覧が未指定なので、継承固有とそれ以外だけを分けています。"
    _RARITY_MAP.clear()
    if not candidates:
        try:  # 段階0の一覧が無いときは、uma_data の変換済みデータのレア度で白・金などを付ける
            for s in uma_data.load_converted(uma_data.default_root())["skills"]:
                kind = RARITY_KIND.get(s.get("rarity"))
                if kind and norm(s["name"]) not in _RARITY_MAP:
                    _RARITY_MAP[norm(s["name"])] = kind
            if _RARITY_MAP:
                cand_note = "区分は、段階0の一覧が未指定なので、umasim のデータのレア度（白・金など）と継承固有で分けています。必要 SP は段階0の一覧を渡すと出ます。"
        except uma_data.DataError:
            pass  # データが無ければ、今までどおり継承固有とそれ以外だけ
    if candidates:
        try:
            cands, _extra = skill_loop.load_input(candidates)
        except skill_loop.LoopError as e:
            raise ReportError("候補の表が読めません（%s）" % e)
        cand_map = dict((norm(c["name"]), c) for c in cands)
        cand_note = "区分と必要 SP は、段階0の一覧（候補の表）から引いています。"
    styles = load_style_data(chosen1, chosen2, cand_map)
    any_path = next(iter(list(chosen1.values()) + list(chosen2.values())))
    course = parse_name(any_path)[0]
    today = today or date.today().isoformat()
    regulation = os.path.basename(os.path.normpath(reg_dir))
    html_text = render_html(styles, course, today, regulation, cand_note)
    if not out:
        out = os.path.join(reg_dir, "reports", "%s_skill-strength_%s.html" % (today, course))
    folder = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html_text)
    rows = sum(len(s["views"][0]["rows"]) for s in styles.values())
    return out, len(styles), rows


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    root = root or uma_data.default_root()
    parser = uma_data.JaParser(prog="skill_report.py", description="全スキルの点数が読める HTML のページを作ります。")
    parser.add_argument("regulation", help="レギュレーションのフォルダ（例 records/2027-01_チャンミ_東京芝2400）")
    parser.add_argument("--candidates", help="段階0の一覧（候補の表。skill_loop.py の入力と同じ形）。必要 SP と区分を足す")
    parser.add_argument("--file", action="append", default=[], metavar="CSV", help="読む記録を直接指定する（何回でも）")
    parser.add_argument("--date", help="ファイル名の日付 YYYY-MM-DD（既定は今日）")
    parser.add_argument("--out", help="書く HTML のパス")
    args = parser.parse_args(argv)
    try:
        reg_dir = resolve(root, args.regulation)
        path, n_styles, n_rows = make_report(
            reg_dir,
            resolve(root, args.candidates) if args.candidates else None,
            [resolve(root, p) for p in args.file] or None,
            args.date,
            resolve(root, args.out) if args.out else None,
        )
    except (ReportError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    print("書きました: %s" % path)
    print("脚質 %d・段階1の行の合計 %d。ブラウザで開いて確かめてください（共有するかは本人が決めます）。" % (n_styles, n_rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
