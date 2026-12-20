#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""技能試験の「1 SP あたりの点数（効率）」で、スキルの値と取る組を計算する（exam-score・factor-plan スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/exam_efficiency.py table <全スキルの点.csv> [--hint <Lv>] [--knowledge <切れ者など>]
        [--base-skill <名前>] [--base-hint <Lv>] [--config <設定.json>] [--sort value|points] [--out <書く.csv>]
        全スキルの技能試験の点に、消費 SP・効率・基準との差×SP（値）を並べる（育成の前。因子の点数の元）
    python scripts/exam_efficiency.py pick <候補.csv> --sp <使えるSP> [--objective value|points] [その他は table と同じ]
        使える SP の中で、値（または技能試験の点）の合計が最大になる取り方を選ぶ（育成の後の下調べ）

方式（2026-12-19 ユーザー「技能試験の方は、1sp当たりの点数が重要な指針になります。基準とするスキルとヒントlvを決めて、
そこからどれだけ効率の差×使えるspがあるかの方式にした方が良い」）:
    - 効率 = 技能試験の点 ÷ 消費 SP
    - 基準の効率 = 基準のスキルの技能試験の点 ÷ 基準のスキルを基準のヒント Lv で取る消費 SP
    - 値 = (効率 − 基準の効率) × 消費 SP = 技能試験の点 − 基準の効率 × 消費 SP
      同じ SP を基準の効率のスキルに使ったときより、何点多いか。0 以下なら、基準のスキルに SP を回す方がよい。
    - 消費 SP = 素の SP × 割引の百分率 // 100（割引はヒント Lv と切れ者／勉強家で決まる。uma_checker_csv.py の表と同じ）
      素の SP は umasim のデータ（uma_data.py）の sp。CSV に「必要SP」の列があれば、その数字（消費 SP そのもの）を優先する。
    - 使える SP: 値の合計が最大になる取り方を、使える SP の中で選ぶ（0/1 ナップサック。同じ「系統」からは1つ）。
      残りの SP を基準の効率で使ったときの見込み = 値の合計 + 基準の効率 × 使える SP（= 点の合計 + 基準の効率 × 残りの SP）。
    - 因子（factor_plan.py の入力の exam_efficiency）: 因子で付くヒント Lv（factor_hint_level）で取ったときの値を、
      そのスキルの点数として使う。値が 0 以下のスキルは因子の点数にしない。

決まり:
    - 技能試験の点は見る用さんのシートの値（本人のコピーから読んだ CSV）をそのまま使う。点の式はここで作らない。
    - 基準・切れ者／勉強家・因子のヒント Lv は設定で変えられる（既定は scripts/exam_efficiency.default.json。仮の既定）。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import copy
import csv
import io
import json
import os
import re
import sys
import unicodedata
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py
import uma_checker_csv  # noqa: E402  割引の表（INHERIT_DISCOUNT）を使う

# 既定の設定ファイル
DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exam_efficiency.default.json")

# 切れ者／勉強家の書き方 → uma_checker_csv.INHERIT_DISCOUNT のキー
KNOWLEDGE_ALIASES = {
    "none": "none", "normal": "none", "なし": "none", "無": "none", "切れ者無": "none", "": "none",
    "kiremono": "kiremono", "切れ者": "kiremono", "切れ者有": "kiremono", "有": "kiremono",
    "benkyo": "benkyo", "benkyoka": "benkyo", "勉強家": "benkyo",
}

# 全スキルの点の CSV で、点数を持たないシナリオ因子の行（factor_plan.py の SCENARIO_ROW と同じ名前）
SCENARIO_ROW = "シナリオ因子"

# 並べ方
SORT_KEYS = ("value", "points")
OBJECTIVES = ("value", "points")


class ExamError(Exception):
    """入力や設定の問題（日本語で知らせる）。"""


# ---------------------------------------------------------------------------
# 設定と基本の計算
# ---------------------------------------------------------------------------

def key_of(name):
    """スキル名を突き合わせるキー（全角半角・大小・空白をそろえる。○ と ◎ は区別する）。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name or "").casefold().strip())


def knowledge_key(value):
    """切れ者／勉強家の書き方を INHERIT_DISCOUNT のキーにする。読めなければ止める。"""
    text = unicodedata.normalize("NFKC", str(value if value is not None else "")).strip().lower()
    if text in KNOWLEDGE_ALIASES:
        return KNOWLEDGE_ALIASES[text]
    raise ExamError("切れ者／勉強家の値が読めません（値: %s）。none（なし）・kiremono（切れ者）・benkyo（勉強家）の"
                    "どれかにしてください。" % value)


def knowledge_label(value):
    """表示用の呼び名（なし・切れ者・勉強家）。"""
    return uma_checker_csv.INHERIT_DISCOUNT[knowledge_key(value)][0]


def check_hint(level, label):
    """ヒント Lv を 0〜5 の整数にする。"""
    try:
        lv = int(level)
    except (TypeError, ValueError):
        raise ExamError("%s のヒント Lv が読めません（値: %s）。0〜5 の整数にしてください。" % (label, level))
    if not 0 <= lv <= 5:
        raise ExamError("%s のヒント Lv は 0〜5 にしてください（値: %s）。" % (label, level))
    return lv


def consumed_sp(base_sp, hint_level, knowledge):
    """消費 SP = 素の SP × 割引の百分率 // 100（ヒント Lv 0〜5 と切れ者／勉強家の表。uma_checker_csv.py と同じ）。"""
    _label, table = uma_checker_csv.INHERIT_DISCOUNT[knowledge_key(knowledge)]
    return int(base_sp) * table[check_hint(hint_level, "消費 SP")] // 100


def load_config(path=None, overrides=None):
    """既定の設定に、--config の JSON と overrides（入力の exam_efficiency や引数）を順に重ねる。"""
    try:
        with io.open(DEFAULT_CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ExamError("既定の設定（scripts/exam_efficiency.default.json）が読めません（%s）。" % e)
    layers = []
    if path:
        try:
            with io.open(path, encoding="utf-8-sig") as f:
                layers.append(json.load(f))
        except (OSError, ValueError) as e:
            raise ExamError("設定の JSON（%s）が読めません（%s）。" % (path, e))
    if overrides:
        layers.append(overrides)
    for layer in layers:
        for k, v in layer.items():
            if v is None:
                continue
            if k == "baseline" and isinstance(v, dict):
                # 基準のスキルを替えたら、前の層の点数・SP・効率の直接指定は引き継がない
                base = dict(cfg.get("baseline") or {})
                if "skill" in v and key_of(v["skill"]) != key_of(base.get("skill")):
                    for drop in ("points", "sp", "efficiency"):
                        base.pop(drop, None)
                base.update({bk: bv for bk, bv in v.items() if bv is not None})
                cfg["baseline"] = base
            else:
                cfg[k] = copy.deepcopy(v)
    knowledge_key(cfg.get("knowledge"))
    check_hint(cfg.get("factor_hint_level"), "因子（factor_hint_level）")
    base = cfg.get("baseline") or {}
    if base.get("efficiency") is None and not base.get("skill"):
        raise ExamError("基準（baseline）に skill（基準のスキル）か efficiency（基準の効率）を書いてください。")
    return cfg


def skill_index(skills):
    """umasim のスキルの一覧 → {キー: スキル}。同じ名前が複数あれば、白・金・進化など rarity が inherit 以外の最初のもの。"""
    index = {}
    for s in skills or []:
        k = key_of(s.get("name"))
        if k not in index or (index[k].get("rarity") == "inherit" and s.get("rarity") != "inherit"):
            index[k] = s
    return index


def baseline(cfg, points_by_key, skills_by_key):
    """基準の効率を決める。{"skill","hint_level","knowledge","points","sp","efficiency","source"} を返す。

    efficiency の直接指定 → points と sp の直接指定 → CSV の点 ÷ umasim の素の SP の消費 SP、の順に使う。
    """
    base = cfg.get("baseline") or {}
    know = cfg.get("knowledge")
    if base.get("efficiency") is not None:
        eff = float(base["efficiency"])
        return {"skill": base.get("skill", ""), "hint_level": base.get("hint_level"), "knowledge": knowledge_label(know),
                "points": base.get("points"), "sp": base.get("sp"), "efficiency": eff, "source": "設定の efficiency"}
    name = base["skill"]
    hint = check_hint(base.get("hint_level", 0), "基準のスキル")
    points = base.get("points")
    source = []
    if points is None:
        row = points_by_key.get(key_of(name))
        if row is None or row.get("points") is None:
            raise ExamError("基準のスキル「%s」の技能試験の点が CSV にありません。見る用さんのシートで基準のスキルの点も読んで"
                            "CSV に入れるか、設定の baseline に points（点）を書いてください。" % name)
        points = row["points"]
        source.append("点は CSV")
    else:
        source.append("点は設定")
    sp = base.get("sp")
    if sp is None:
        skill = skills_by_key.get(key_of(name))
        if skill is None or not isinstance(skill.get("sp"), int):
            raise ExamError("基準のスキル「%s」の素の SP が umasim のデータにありません。python scripts/uma_data.py search skill "
                            "で名前を確かめるか、設定の baseline に sp（消費 SP）を書いてください。" % name)
        sp = consumed_sp(skill["sp"], hint, know)
        source.append("消費 SP は umasim の素の SP %d から" % skill["sp"])
    else:
        source.append("消費 SP は設定")
    if not sp or sp <= 0:
        raise ExamError("基準のスキル「%s」の消費 SP が 0 以下です。" % name)
    return {"skill": name, "hint_level": hint, "knowledge": knowledge_label(know), "points": float(points), "sp": int(sp),
            "efficiency": float(points) / int(sp), "source": "・".join(source)}


def value_of(points, sp, base_eff):
    """値 = 技能試験の点 − 基準の効率 × 消費 SP（= (効率 − 基準の効率) × 消費 SP）。"""
    return float(points) - base_eff * sp


# ---------------------------------------------------------------------------
# CSV を読む
# ---------------------------------------------------------------------------

def _num(value):
    """「529」「529点」などを数にする。読めなければ None。"""
    m = re.search(r"-?\d+(?:\.\d+)?", unicodedata.normalize("NFKC", value or ""))
    return float(m.group(0)) if m else None


def _is_mark(value):
    """「育成で取れる」の列の印（○・はい・1 など）を真にする。"""
    v = unicodedata.normalize("NFKC", value or "").strip().lower()
    return v in ("○", "◯", "〇", "o", "はい", "yes", "true", "1")


def read_text(path):
    """UTF-8（BOM あり・なし）の文字列を読む。"""
    try:
        with io.open(path, encoding="utf-8-sig", newline="") as f:
            return f.read()
    except OSError as e:
        raise ExamError("ファイルが読めません（%s）。" % e)
    except UnicodeDecodeError:
        raise ExamError("%s は UTF-8 で読めません。UTF-8 で保存し直してください。" % path)


def parse_rows(text):
    """「スキル,点数[,点数の出どころ][,育成で取れる][,ヒントLv][,必要SP][,系統]」の CSV を読む。

    全スキルの点の CSV（exam-score の A）も、取るスキルの候補の CSV（B）もこの形。ヒントLv が空ならその行は設定の
    ヒント Lv（table は factor_hint_level、pick は 0）で数える。必要SP は消費 SP そのもの（あれば umasim より優先）。
    """
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = [(f or "").strip() for f in (reader.fieldnames or [])]
    name_col = "スキル" if "スキル" in fields else ("スキル名" if "スキル名" in fields else None)
    if name_col is None or "点数" not in fields:
        raise ExamError("CSV には「スキル」（または「スキル名」）と「点数」の列が要ります。")
    hint_col = next((c for c in ("ヒントLv", "ヒント Lv", "ヒントLV") if c in fields), None)
    rows = []
    for raw in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items() if k is not None}
        name = row.get(name_col, "")
        if not name:
            continue
        hint = row.get(hint_col, "") if hint_col else ""
        rows.append({
            "skill": name,
            "points": _num(row.get("点数", "")),
            "points_from": row.get("点数の出どころ", ""),
            "own_source": _is_mark(row.get("育成で取れる", row.get("デッキ", ""))),
            "hint_level": check_hint(hint, name) if hint != "" else None,
            "sp": _num(row.get("必要SP", "")),
            "family": row.get("系統", ""),
        })
    return rows


# ---------------------------------------------------------------------------
# 値の表
# ---------------------------------------------------------------------------

def evaluate(rows, cfg, skills, default_hint=None):
    """行ごとに 素の SP・消費 SP・効率・値を付ける。基準も返す。(結果の行, 基準)。

    default_hint: 行にヒント Lv が無いときの Lv（省略時は設定の factor_hint_level）。
    """
    know = cfg.get("knowledge")
    hint_default = check_hint(cfg.get("factor_hint_level") if default_hint is None else default_hint, "既定")
    by_key = skill_index(skills)
    points_by_key = {key_of(r["skill"]): r for r in rows}
    base = baseline(cfg, points_by_key, by_key)
    out = []
    for r in rows:
        if key_of(r["skill"]) == key_of(SCENARIO_ROW):
            continue
        hint = r["hint_level"] if r["hint_level"] is not None else hint_default
        skill = by_key.get(key_of(r["skill"]))
        base_sp = skill.get("sp") if skill and isinstance(skill.get("sp"), int) else None
        note = ""
        if r.get("sp") is not None:
            sp = int(r["sp"])
            note = "消費 SP は CSV の必要SP"
        elif base_sp is not None:
            sp = consumed_sp(base_sp, hint, know)
        else:
            sp = None
            note = "umasim のデータに無い（素の SP が分からない）"
        if r["points"] is None:
            eff = value = None
            note = (note + "・" if note else "") + "点が無い（未計測）"
        elif not sp or sp <= 0:
            eff = value = None
            if sp is not None:
                note = (note + "・" if note else "") + "消費 SP が 0"
        else:
            eff = r["points"] / sp
            value = value_of(r["points"], sp, base["efficiency"])
        out.append(dict(r, hint_level=hint, base_sp=base_sp, used_sp=sp, efficiency=eff, value=value,
                        rarity=(skill or {}).get("rarity", ""), note=note))
    return out, base


def sort_rows(rows, by="value"):
    """値（または点）の高い順。数が無い行は最後。"""
    if by not in SORT_KEYS:
        raise ExamError("並べ方は value か points にしてください（値: %s）。" % by)
    field = "value" if by == "value" else "points"
    return sorted(rows, key=lambda r: (r[field] is None, -(r[field] or 0), r["skill"]))


def _fmt(v, digits=2):
    if v is None:
        return "—"
    if isinstance(v, float) and not v.is_integer():
        return ("%." + str(digits) + "f") % v
    return "%d" % v


TABLE_HEADERS = ["スキル", "技能試験の点", "素のSP", "ヒントLv", "消費SP", "効率（点/SP）", "値（基準との差×SP）", "育成で取れる", "メモ"]


def table_rows(rows):
    """表の行（表示用の文字列）。"""
    return [[r["skill"], _fmt(r["points"]), _fmt(r["base_sp"]), _fmt(r["hint_level"]), _fmt(r["used_sp"]),
             _fmt(r["efficiency"], 3), _fmt(r["value"]), "○" if r["own_source"] else "", r["note"]] for r in rows]


def baseline_text(base):
    """基準の説明（1行）。"""
    if base["source"] == "設定の efficiency":
        return "基準の効率 %.4f 点/SP（設定で直接指定）" % base["efficiency"]
    return "基準: %s・ヒント Lv%d・%s → 技能試験の点 %s ÷ 消費 SP %d = %.4f 点/SP（%s）" % (
        base["skill"], base["hint_level"], base["knowledge"], _fmt(base["points"]), base["sp"], base["efficiency"],
        base["source"])


def md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "｜") for c in row) + " |")
    return "\n".join(lines)


def write_table_csv(path, rows, base, sort_by):
    """表を CSV で書く（records/ の中に置く想定）。"""
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(TABLE_HEADERS + ["並べ方", "基準"])
        order = "値の高い順" if sort_by == "value" else "技能試験の点の高い順"
        for row in table_rows(rows):
            w.writerow(row + [order, baseline_text(base)])


# ---------------------------------------------------------------------------
# 使える SP の中で選ぶ（0/1 ナップサック。同じ系統からは1つ）
# ---------------------------------------------------------------------------

def knapsack(items, budget):
    """items: [{"gain","sp","family"}...]。budget 以内で gain の和が最大の組の添字のリストを返す。

    gain が 0 以下の品と消費 SP が予算を超える品は選ばない。系統が同じ品からは1つだけ（空の系統は品ごとに別）。
    """
    budget = int(budget)
    if budget < 0:
        raise ExamError("使える SP は 0 以上にしてください（値: %s）。" % budget)
    groups = {}
    order = []
    for i, it in enumerate(items):
        if it["gain"] is None or it["gain"] <= 0 or it["sp"] is None or it["sp"] > budget or it["sp"] < 0:
            continue
        fam = it.get("family") or ("#%d" % i)
        if fam not in groups:
            groups[fam] = []
            order.append(fam)
        groups[fam].append(i)
    dp = [0.0] * (budget + 1)
    choices = []
    for fam in order:
        new = dp[:]
        choice = array("i", [-1]) * (budget + 1)
        for i in groups[fam]:
            w, g = int(items[i]["sp"]), float(items[i]["gain"])
            for c in range(budget, w - 1, -1):
                cand = dp[c - w] + g
                if cand > new[c] + 1e-9:
                    new[c] = cand
                    choice[c] = i
        dp = new
        choices.append(choice)
    picked = []
    c = budget
    for choice in reversed(choices):
        i = choice[c]
        if i >= 0:
            picked.append(i)
            c -= int(items[i]["sp"])
    return sorted(picked)


def pick(rows, budget, base, objective="value"):
    """値（または技能試験の点）の和が最大になる組を、使える SP の中で選ぶ。結果の辞書を返す。"""
    if objective not in OBJECTIVES:
        raise ExamError("選び方は value か points にしてください（値: %s）。" % objective)
    usable = [r for r in rows if r["used_sp"] is not None and r["points"] is not None]
    items = [{"gain": r["value"] if objective == "value" else r["points"], "sp": r["used_sp"], "family": r["family"]}
             for r in usable]
    chosen = [usable[i] for i in knapsack(items, budget)]
    used = sum(r["used_sp"] for r in chosen)
    total_points = sum(r["points"] for r in chosen)
    total_value = sum(r["value"] for r in chosen)
    return {
        "objective": objective, "budget": int(budget), "baseline": base,
        "chosen": sort_rows(chosen, "value"), "used_sp": used, "left_sp": int(budget) - used,
        "total_points": total_points, "total_value": total_value,
        "estimate": total_points + base["efficiency"] * (int(budget) - used),
        "not_chosen": sort_rows([r for r in rows if r not in chosen], "value"),
    }


def render_pick(result):
    """pick の結果を Markdown にする。"""
    lines = ["# 使える SP の中で取るスキル（技能試験・1 SP あたりの点数の方式）", "",
             "- " + baseline_text(result["baseline"]),
             "- 選び方: %s" % ("値（基準との差×SP）の合計が最大" if result["objective"] == "value"
                             else "技能試験の点の合計が最大"),
             "- 使える SP %d・使う SP %d・残り %d" % (result["budget"], result["used_sp"], result["left_sp"]),
             "- 技能試験の点の合計（スキルの部分・選んだ分だけ） %s・値の合計 %s" % (
                 _fmt(result["total_points"]), _fmt(result["total_value"])),
             "- 残りの SP を基準の効率で使ったときの見込み %s（残りを使えるスキルが本当にあるかは別に確かめる）" % (
                 _fmt(result["estimate"])),
             "", "## 取る", "", md_table(TABLE_HEADERS, table_rows(result["chosen"])), ""]
    if result["not_chosen"]:
        lines += ["## 取らない（値の高い順）", "", md_table(TABLE_HEADERS, table_rows(result["not_chosen"])), ""]
    lines.append("見る用さんのスキル評価点最大値計算機 ver.3（技能試験モード）の結果を正とし、この表は下調べとして使う。")
    return "\n".join(lines)


def render_table(rows, base, sort_by):
    """table の結果を Markdown にする。"""
    head = ["# 技能試験の点と 1 SP あたりの点数（基準との差×SP）", "", "- " + baseline_text(base),
            "- 並べ方: %s" % ("値（基準との差×SP）の高い順" if sort_by == "value" else "技能試験の点の高い順"),
            "- 値が 0 以下のスキルは、同じ SP を基準のスキルに使う方が点が高い。", ""]
    return "\n".join(head) + "\n" + md_table(TABLE_HEADERS, table_rows(rows))


# ---------------------------------------------------------------------------
# factor_plan.py から使う
# ---------------------------------------------------------------------------

def apply_to_requirements(reqs, cfg_in, skills):
    """factor_plan の要件（{"skill","score",...} の並び）の点数を、因子で付くヒント Lv で取ったときの値に置き換える。

    元の点数は exam_points、消費 SP は exam_sp、効率は exam_efficiency に残す。シナリオ因子の行は変えない。
    素の SP が分からない行は点数を None（未計測）にする。(新しい並び, 情報の辞書) を返す。
    """
    cfg = load_config(overrides=cfg_in if isinstance(cfg_in, dict) else None)
    rows = [{"skill": r["skill"], "points": r.get("score"), "points_from": r.get("score_from", ""),
             "own_source": bool(r.get("own_source")), "hint_level": None, "sp": None, "family": ""} for r in reqs]
    evaluated, base = evaluate(rows, cfg, skills)
    by_key = {key_of(e["skill"]): e for e in evaluated}
    out = []
    for r in reqs:
        e = by_key.get(key_of(r["skill"]))
        if e is None:
            out.append(dict(r))
            continue
        new = dict(r, exam_points=r.get("score"), exam_sp=e["used_sp"], exam_efficiency=e["efficiency"],
                   score=None if e["value"] is None else round(e["value"], 2))
        new["score_from"] = "値（基準との差×SP・因子のヒント Lv%d）。元の点 %s（%s）" % (
            e["hint_level"], _fmt(r.get("score")), r.get("score_from", "") or "出どころの記載なし")
        if e["note"]:
            new["score_from"] += "。" + e["note"]
        out.append(new)
    info = {"baseline": base, "baseline_text": baseline_text(base), "knowledge": knowledge_label(cfg.get("knowledge")),
            "factor_hint_level": check_hint(cfg.get("factor_hint_level"), "因子")}
    return out, info


# ---------------------------------------------------------------------------
# コマンド
# ---------------------------------------------------------------------------

def build_overrides(args, with_hint):
    """引数から設定の上書きを作る。with_hint なら --hint を因子のヒント Lv（factor_hint_level）として渡す。"""
    over = {}
    if args.knowledge is not None:
        over["knowledge"] = args.knowledge
    if with_hint and args.hint is not None:
        over["factor_hint_level"] = args.hint
    base = {}
    if args.base_skill is not None:
        base["skill"] = args.base_skill
    if args.base_hint is not None:
        base["hint_level"] = args.base_hint
    if args.base_efficiency is not None:
        base["efficiency"] = args.base_efficiency
    if base:
        over["baseline"] = base
    return over


def load_skills(root):
    """umasim の変換済みのスキル（無ければ止める）。"""
    return uma_data.load_converted(root)["skills"]


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    parser = uma_data.JaParser(prog="exam_efficiency.py",
                               description="技能試験の点を 1 SP あたりの点数（基準との差×SP）で並べ、使える SP の中で取る組を選びます。")
    sub = parser.add_subparsers(dest="command")
    p_table = sub.add_parser("table", help="全スキルの点に、消費 SP・効率・値を並べる")
    p_pick = sub.add_parser("pick", help="使える SP の中で取る組を選ぶ")
    for p in (p_table, p_pick):
        p.add_argument("csv", help="スキル,点数[,育成で取れる][,ヒントLv][,必要SP][,系統] の CSV")
        p.add_argument("--config", help="設定の JSON（既定は scripts/exam_efficiency.default.json）")
        p.add_argument("--knowledge", help="切れ者／勉強家（none・kiremono・benkyo。既定は設定）")
        p.add_argument("--base-skill", help="基準のスキルの名前（既定は設定）")
        p.add_argument("--base-hint", type=int, help="基準のスキルのヒント Lv（既定は設定）")
        p.add_argument("--base-efficiency", type=float, help="基準の効率（点/SP）を直接指定する")
        p.add_argument("--json", action="store_true", help="表の代わりに JSON を画面に出す")
    p_table.add_argument("--hint", type=int, help="行にヒント Lv が無いときの Lv（既定は設定の factor_hint_level）")
    p_table.add_argument("--sort", default="value", choices=SORT_KEYS, help="並べ方（value＝値・points＝技能試験の点）")
    p_table.add_argument("--out", help="表を CSV で書くパス（records/ の中）")
    p_pick.add_argument("--sp", type=int, required=True, help="使える SP")
    p_pick.add_argument("--hint", type=int, default=0, help="行にヒント Lv が無いときの Lv（既定 0）")
    p_pick.add_argument("--objective", default="value", choices=OBJECTIVES,
                        help="選び方（value＝値の和が最大・points＝技能試験の点の和が最大）")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    root = root or uma_data.default_root()
    try:
        cfg = load_config(args.config, build_overrides(args, args.command == "table"))
        rows = parse_rows(read_text(args.csv))
        skills = load_skills(root)
        if args.command == "table":
            evaluated, base = evaluate(rows, cfg, skills)
            ordered = sort_rows(evaluated, args.sort)
            if args.out:
                write_table_csv(args.out, ordered, base, args.sort)
            if args.json:
                print(json.dumps({"baseline": base, "rows": ordered, "sort": args.sort}, ensure_ascii=False, indent=2))
            else:
                print(render_table(ordered, base, args.sort))
                if args.out:
                    print()
                    print("書いたもの: " + args.out)
        else:
            evaluated, base = evaluate(rows, cfg, skills, default_hint=args.hint)
            result = pick(evaluated, args.sp, base, args.objective)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(render_pick(result))
    except (ExamError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
