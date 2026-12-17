#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""uma-checker の「CSV保存」（uma-skill-plan.csv）を読み、取れるスキルの一覧と前提を取り出す。

使い方（リポジトリの直下で実行する）:
    python scripts/uma_checker_csv.py <CSVのパス>            取得にしたスキルの一覧と前提を Markdown で出す
    python scripts/uma_checker_csv.py <CSVのパス> --deck     出どころのあるスキル（デッキで取れるもの）を全部出す
    python scripts/uma_checker_csv.py <CSVのパス> --all      全スキルの行を出す（多いので確かめるときだけ）
    python scripts/uma_checker_csv.py <CSVのパス> --json     表の代わりに JSON で出す
    python scripts/uma_checker_csv.py <CSVのパス> --inherit セイリオス:3   継承固有の必要 SP（見込み）を別の表で出す

CSV の形（2026-12-15 に uma-checker の画面で確かめた範囲）:
    見出しは "kind","id","value","name","source","hintLevel","requiredSp"。
    - kind=setting: 前提（knowledge＝切れ者／勉強家、character、scenario、course、distance など）。
    - kind=support: デッキのサポカ（ID・slot1〜・名前）。id と value のどちらが slot かは決め打ちしない。
    - kind=skill: value が「取得(1/0):ヒントLv:印」。印が factor なら因子要件にしたスキル。
      source は出どころ（複数は " / " 区切り、無ければ空）。requiredSp は必要 SP。
    - name 列は ◎ のスキルでも ○ の名前になっていることがあるので、名前は ID で umasim のデータから引き直す。
    2026-12-16 にサイトのコードで確かめて足したこと:
    - kind=goldChoice: サポカの金の選択（金を2つから1つ選ぶサポカ）。id はサイトの中のグループの名前、value は選んだ金のスキルの ID。
    - kind=scenarioEventChoice: シナリオのイベントの選択（id はグループ、value は選んだもの）。
    - setting の knowledge の値は normal（なし）・kiremono（切れ者）・benkyoka（勉強家）の3つ。
    - 新しいサポカのスキルには、サイトの仮の ID（9100000xx など）が付くことがある。umasim のデータに ID が無いときは、
      CSV の名前で umasim のデータを引き、1つに決まればその ID に合わせる（umasim_id とメモに残す）。

決まり:
    - 必要 SP は CSV の数字をそのまま出すだけで、計算し直さない。取得にした行の requiredSp を足した値は、
      画面の下のバーの総 SP と合わないことがある（上位と下位の数え方が未確認のため）。総 SP は画面の数字を正とする。
    - 継承固有（umasim の rarity が inherit。他キャラの固有スキルを因子で継承した版）は、uma-checker の「CSV保存」では
      `inheritance-unique-1`（継承の固有）の1行にまとめられ、どのキャラのものか・必要 SP が分からない。
      そこで --inherit 名前:Lv で指定したものを、uma-checker の外の別の表に「見込み」として出す（下の INHERIT_* を参照）。
    - Python 3.9 以上、標準ライブラリだけ。umasim（mee1080、AGPL-3.0）のデータは uma_data.py で手元に置いたものを読む。
"""

import argparse
import csv
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（umasim のデータの読み込み）

# CSV の見出し（この順で並ぶ。足りない列があれば止める）
EXPECTED_HEADER = ["kind", "id", "value", "name", "source", "hintLevel", "requiredSp"]

# setting の行の id のうち、記録の前提として見せるもの（並び順も兼ねる）
SETTING_ORDER = [
    "character", "scenario", "knowledge", "course", "distance", "surface", "turn",
    "season", "weather", "groundCondition", "timeOfDay", "runningStyle",
]

# setting の id の日本語の呼び名（表示用）
SETTING_JA = {
    "character": "育成ウマ娘",
    "scenario": "シナリオ",
    "knowledge": "切れ者／勉強家",
    "course": "コース",
    "distance": "距離",
    "surface": "芝／ダート",
    "turn": "回り",
    "season": "季節",
    "weather": "天候",
    "groundCondition": "バ場",
    "timeOfDay": "時間帯",
    "runningStyle": "脚質",
}

# 継承固有（uma-checker の外で見込む）------------------------------------------------------
# 決め（2026-12-16 ユーザー（前の因子プランナーの決めと同じ））:
#   - 親2体の継承固有は、育成開始時に確定でヒントがもらえる。ヒント Lv ＝ その親の緑因子の★（1〜3）。
#     さらに育成中2回の継承の抽選で Lv が足されることがある（上限5）。
#   - 祖4体の継承固有は、2回の継承の抽選で来たときだけ。来なければ取れない。
#   - 素の必要 SP は umasim のデータ（rarity == "inherit" の sp）から読む。決め打ちしない。
#   - 必要 SP = 素の SP × 割引の百分率 // 100。割引はヒント Lv 0〜5 ごと。

# 割引の百分率（ヒント Lv 0〜5）。切れ者・勉強家・なし
INHERIT_DISCOUNT = {
    "kiremono": ("切れ者", (90, 80, 70, 60, 55, 50)),
    "benkyo": ("勉強家", (96, 86, 76, 66, 61, 56)),
    "none": ("なし", (100, 90, 80, 70, 65, 60)),
}

# ヒント Lv の上限
INHERIT_MAX_LV = 5

# CSV の継承固有の行（id が inheritance-unique-…）につけるメモ
INHERIT_PLACEHOLDER_NOTE = "どの継承固有かは uma-checker では指定できない。--inherit で指定する"

# 継承固有の表のメモ
# 候補はいくつでも出す。組に採用できるのは6個まで（親2人＋祖4人。2026-12-16 ユーザー）だが、それは段階2の選び方で守る
INHERIT_ROW_NOTE = "緑の★を Lv にした見込み（親の分は開始時に確定、祖の分は継承の抽選で来たときだけ）。2回の継承で Lv が上がれば安くなる。ゲームの画面の数字を正とする"


class CheckerCsvError(Exception):
    """CSV の形が想定と違うなど、利用者に知らせて止めるべきこと。"""


def _to_int_or_none(value):
    """数字なら整数に、空や数字でなければ None にする。"""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        try:
            return int(float(value))
        except ValueError:
            return None


def parse_skill_value(value):
    """「1:1:factor」の形を (取得したか, ヒントLv, 印) にする。読めない部分は None。"""
    parts = (value or "").split(":")
    acquired = None
    if parts and parts[0].strip() in ("0", "1"):
        acquired = parts[0].strip() == "1"
    hint = _to_int_or_none(parts[1]) if len(parts) > 1 else None
    mark = parts[2].strip() if len(parts) > 2 and parts[2].strip() else ""
    return acquired, hint, mark


def split_sources(source):
    """出どころの欄を " / " で分けてリストにする（空なら空のリスト）。"""
    return [s.strip() for s in (source or "").split(" / ") if s.strip()]


def parse_text(text):
    """CSV の文字列を読み、{"settings", "supports", "skills"} を返す。"""
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    rows = list(reader)
    if not rows:
        raise CheckerCsvError("CSV が空です。uma-checker の「CSV保存」で保存したファイルか確かめてください。")
    header = [h.strip() for h in rows[0]]
    if header[:len(EXPECTED_HEADER)] != EXPECTED_HEADER:
        raise CheckerCsvError(
            "1行目の見出しが想定と違います（%s）。uma-checker の「CSV保存」のファイルか確かめてください。"
            "サイトの形が変わったときは、このスクリプトを直す必要があります。" % ",".join(header))
    settings = {}
    supports = []
    skills = []
    gold_choices = []
    scenario_event_choices = []
    for number, row in enumerate(rows[1:], 2):
        if not any(c.strip() for c in row):
            continue
        row = (row + [""] * len(EXPECTED_HEADER))[:len(EXPECTED_HEADER)]
        kind, ident, value, name, source, hint_level, required_sp = [c.strip() for c in row]
        if kind == "setting":
            settings[ident] = {"value": value, "name": name}
        elif kind == "support":
            # id と value のどちらが slot の番号かは決め打ちしない
            if value.lower().startswith("slot"):
                slot, card_id = value, ident
            elif ident.lower().startswith("slot"):
                slot, card_id = ident, value
            else:
                slot, card_id = "", ident or value
            supports.append({"slot": slot, "card_id": card_id, "name": name, "line": number})
        elif kind == "skill":
            acquired, hint_from_value, mark = parse_skill_value(value)
            hint = _to_int_or_none(hint_level)
            skills.append({
                "id": ident,
                "acquired": acquired,
                "hint_level": hint if hint is not None else hint_from_value,
                "factor_mark": mark == "factor",
                "mark": mark,
                "csv_name": name,
                "name": name,
                "name_note": INHERIT_PLACEHOLDER_NOTE if ident.startswith("inheritance-unique") else "",
                # umasim のデータでの ID（apply_skill_names で決める。見つからなければ None）
                "umasim_id": None,
                "sources": split_sources(source),
                "required_sp": _to_int_or_none(required_sp),
                "line": number,
            })
        elif kind == "goldChoice":
            # サポカの金の選択。id はサイトの中のグループの名前、value は選んだ金のスキルの ID（2026-12-16 に確かめた）
            gold_choices.append({"group": ident, "skill_id": value, "name": "", "line": number})
        elif kind == "scenarioEventChoice":
            # シナリオのイベントの選択。値の意味はサイトの中の名前なので、そのまま残す
            scenario_event_choices.append({"group": ident, "choice": value, "line": number})
        else:
            raise CheckerCsvError(
                "%d 行目の kind が %r でした（setting / support / skill / goldChoice / scenarioEventChoice のはず）。"
                "サイトの形が変わったときは、このスクリプトを直す必要があります。" % (number, kind))
    if not skills:
        raise CheckerCsvError("skill の行がありません。uma-checker の「CSV保存」のファイルか確かめてください。")
    # 金の選択の名前は、同じ CSV の skill の行から引く（あとで apply_skill_names が umasim の名前に置き換える）
    csv_names = {s["id"]: s["csv_name"] for s in skills}
    for choice in gold_choices:
        choice["name"] = csv_names.get(choice["skill_id"], "")
    return {"settings": settings, "supports": supports, "skills": skills,
            "gold_choices": gold_choices, "scenario_event_choices": scenario_event_choices}


def apply_skill_names(parsed, skill_list):
    """スキル名を ID で umasim のデータから引き直す。CSV の名前と違えば name_note に残す。

    skill_list は uma_data の変換後のスキル（{"id","name",...} のリスト）。データに無い ID（継承固有の
    inheritance-unique-1 など）は CSV の名前のまま残す。
    """
    by_id = {s["id"]: s for s in skill_list}
    for skill in parsed["skills"]:
        found = by_id.get(skill["id"])
        if found is None and skill["id"].isdigit():
            # 新しいサポカのスキルはサイトの仮の ID（9100000xx など）のことがあるので、名前で引き直す（2026-12-16）
            found, why = find_by_name(skill_list, skill["csv_name"])
            if found is not None:
                skill["name"] = found["name"]
                skill["umasim_id"] = found["id"]
                _add_note(skill, "umasim のデータに無い ID（サイトの仮の ID と見られる）。名前で umasim の ID %s に合わせた" % found["id"])
            else:
                _add_note(skill, "データに見つからない（ID でも名前でも。%s。CSV の名前のまま）" % why)
            continue
        if found is None:
            _add_note(skill, "データに無い ID（CSV の名前のまま）")
            continue
        skill["name"] = found["name"]
        skill["umasim_id"] = found["id"]
        if found["name"] != skill["csv_name"]:
            _add_note(skill, "CSV の名前は「%s」" % skill["csv_name"])
    names = {s["id"]: s["name"] for s in parsed["skills"]}
    for choice in parsed.get("gold_choices", []):
        choice["name"] = names.get(choice["skill_id"], choice["name"])
    return parsed


# 名前で引くときに外す区分（育成でデッキから取るスキルではないもの。同じ名前の別物と取り違えないため）
NAME_LOOKUP_SKIP_RARITIES = ("inherit", "unique", "special", "evo")


def find_by_name(skill_list, name):
    """CSV の名前で umasim のスキルを1つに決める。(見つかったスキルか None, 見つからないわけ) を返す。

    完全一致（全角半角・大小をそろえて比べる）だけを使い、部分一致はしない。継承固有・固有・進化などは外す。
    """
    key = uma_data.normalize(name or "").strip()
    if not key:
        return None, "CSV の名前が空"
    hits = [s for s in skill_list if s.get("rarity") not in NAME_LOOKUP_SKIP_RARITIES
            and uma_data.normalize(s["name"]).strip() == key]
    if len(hits) == 1:
        return hits[0], ""
    if not hits:
        return None, "同じ名前のスキルが無い"
    return None, "同じ名前が %d 件（%s）" % (len(hits), ", ".join(s["id"] for s in hits))


def _add_note(skill, text):
    """メモ（name_note）に1つ足す。すでにあれば「／」でつなぐ。"""
    skill["name_note"] = "／".join(x for x in (text, skill["name_note"]) if x)


def deck_skills(parsed):
    """出どころのあるスキル（ウマ娘・サポカ・シナリオなどで取れるもの）の行。"""
    return [s for s in parsed["skills"] if s["sources"]]


def acquired_skills(parsed):
    """取得にしたスキルの行。"""
    return [s for s in parsed["skills"] if s["acquired"]]


def summarize(parsed):
    """件数と、取得にした行の requiredSp の足し算（画面の総 SP とは別物）を返す。
    ◎ の行の requiredSp は下位の ○ を含むので、◎ と ○ を両方取得にすると ○ が二重に入る（下のバーは ○ を数えない）。
    """
    acq = acquired_skills(parsed)
    return {
        "skills_total": len(parsed["skills"]),
        "deck_skills": len(deck_skills(parsed)),
        "acquired": len(acq),
        "acquired_factor_mark": sum(1 for s in acq if s["factor_mark"]),
        "acquired_no_source": sum(1 for s in acq if not s["sources"]),
        "acquired_required_sp_sum": sum(s["required_sp"] or 0 for s in acq),
        "acquired_required_sp_missing": sum(1 for s in acq if s["required_sp"] is None),
    }


def inherit_discount(parsed):
    """CSV の setting の knowledge から、継承固有の割引の表 (キー, 呼び名, 百分率6つ) を選ぶ。

    kiremono → 切れ者、benkyo を含む値（サイトの値は benkyoka）→ 勉強家、空か normal → なし。それ以外・行が無い・両方入っている値は推測せず止める。
    """
    item = parsed["settings"].get("knowledge")
    if item is None:
        raise CheckerCsvError(
            "CSV に knowledge（切れ者／勉強家）の行がありません。継承固有の割引が決められないので、"
            "uma-checker で切れ者／勉強家を入れて保存し直すか、どちらかを本人に確かめてください。")
    value = item["value"].strip().lower()
    has_k, has_b = "kiremono" in value, "benkyo" in value
    if has_k and has_b:
        raise CheckerCsvError("切れ者／勉強家の値が読めません（値: %s）。どちらかを本人に確かめてください。" % item["value"])
    if has_k:
        key = "kiremono"
    elif has_b:
        key = "benkyo"
    elif not value or value == "normal":
        # サイトの値は normal / kiremono / benkyoka の3つ（2026-12-16 にサイトのコードで確かめた）
        key = "none"
    else:
        raise CheckerCsvError("切れ者／勉強家の値が読めません（値: %s）。どちらかを本人に確かめてください。" % item["value"])
    label, table = INHERIT_DISCOUNT[key]
    return key, label, table


def parse_inherit_arg(text):
    """「名前:Lv」を (名前, Lv) にする。Lv は 0〜5 の整数。全角のコロンも可。"""
    body = (text or "").replace("：", ":")
    if ":" not in body:
        raise CheckerCsvError("--inherit は「名前:Lv」の形で指定してください（例: --inherit セイリオス:3。値: %s）。" % text)
    name, lv_text = body.rsplit(":", 1)
    name, lv_text = name.strip(), lv_text.strip()
    if not name or not lv_text.isdigit() or not 0 <= int(lv_text) <= INHERIT_MAX_LV:
        raise CheckerCsvError(
            "--inherit の Lv は 0〜%d の整数で指定してください（例: --inherit セイリオス:3。値: %s）。" % (INHERIT_MAX_LV, text))
    return name, int(lv_text)


def _strip_inherit_label(name):
    """名前の後ろの「（継承）」「(継承)」を外して、検索用にそろえる。"""
    return re.sub(r"\(継承\)$", "", uma_data.normalize(name).strip()).strip()


def find_inherit_skill(skill_list, query):
    """継承固有（rarity inherit）を名前で1つに決めて返す。0件・複数は候補を見せて止める。

    本体の固有（unique）や継承進化固有（special）に同じ名前があるので、必ず rarity inherit だけから引く。
    完全一致が1つならそれ、無ければ部分一致が1つのときだけそれ。「（継承）」の有無は問わない。
    """
    q = _strip_inherit_label(query)
    pool = [s for s in skill_list if s.get("rarity") == "inherit"]
    exact = [s for s in pool if _strip_inherit_label(s["name"]) == q]
    hits = exact or [s for s in pool if q and q in _strip_inherit_label(s["name"])]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise CheckerCsvError(
            "継承固有に「%s」が見つかりません。python scripts/uma_data.py search skill %s --rarity inherit で"
            "名前を確かめてください。" % (query, query))
    raise CheckerCsvError(
        "継承固有の「%s」が複数あります（%s）。もっと長い名前で指定してください。" % (
            query, "、".join("%s(ID %s)" % (s["name"], s["id"]) for s in hits[:10])))


def build_inherit_rows(parsed, skill_list, specs):
    """--inherit の指定（「名前:Lv」の文字列のリスト）から、継承固有の見込みの行を作る。

    必要 SP（見込み）= 素の SP × 割引の百分率 // 100（割引はヒント Lv と CSV の切れ者／勉強家で決まる）。
    """
    if not specs:
        return []
    _key, label, table = inherit_discount(parsed)
    rows = []
    seen = set()
    for spec in specs:
        name, lv = parse_inherit_arg(spec)
        skill = find_inherit_skill(skill_list, name)
        if skill["id"] in seen:
            raise CheckerCsvError("継承固有「%s」を --inherit に2回指定しています。1回だけにしてください。" % skill["name"])
        seen.add(skill["id"])
        base = skill.get("sp")
        if not isinstance(base, int):
            raise CheckerCsvError(
                "継承固有「%s」の素の SP がデータにありません。python scripts/uma_data.py fetch と convert でデータを取り直してください。"
                % skill["name"])
        pct = table[lv]
        rows.append({
            "name": skill["name"], "id": skill["id"], "hint_level": lv,
            "required_sp": base * pct // 100, "base_sp": base,
            "discount": label, "discount_pct": pct, "note": INHERIT_ROW_NOTE,
        })
    return rows


def _cell(text):
    """Markdown の表のセルに入れるため、縦棒をエスケープする。"""
    return str(text).replace("|", "\\|")


def render_inherit_markdown(rows):
    """継承固有（uma-checker の外・必要 SP は見込み）の表。"""
    out = ["## 継承固有（uma-checker の外・必要 SP は見込み）", "",
           "| スキル（umasim の名前） | ID | ヒント Lv | 必要 SP（見込み） | 素の SP | 割引 | メモ |",
           "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %d | %d | %d | %s | %s |" % (
            _cell(r["name"]), _cell(r["id"]), r["hint_level"], r["required_sp"], r["base_sp"],
            _cell("%s %d%%" % (r["discount"], r["discount_pct"])), _cell(r["note"])))
    return "\n".join(out)


def render_markdown(parsed, rows, title, inherit=None):
    """前提・サポカ・スキルの表を Markdown にする。inherit があれば継承固有の表を別に足す。"""
    out = ["## 前提（CSV の setting の行）", "", "| 項目 | 値 | 名前 |", "|---|---|---|"]
    keys = [k for k in SETTING_ORDER if k in parsed["settings"]]
    keys += [k for k in parsed["settings"] if k not in keys]
    for key in keys:
        item = parsed["settings"][key]
        out.append("| %s | %s | %s |" % (_cell(SETTING_JA.get(key, key)), _cell(item["value"]), _cell(item["name"])))
    out += ["", "## サポカ（CSV の support の行）", "", "| 枠 | ID | 名前 |", "|---|---|---|"]
    for card in parsed["supports"]:
        out.append("| %s | %s | %s |" % (_cell(card["slot"]), _cell(card["card_id"]), _cell(card["name"])))
    if parsed.get("gold_choices"):
        out += ["", "## サポカの金の選択（CSV の goldChoice の行）", "", "| グループ（サイトの中の名前） | 選んだ金の ID | 名前 |", "|---|---|---|"]
        for choice in parsed["gold_choices"]:
            out.append("| %s | %s | %s |" % (_cell(choice["group"]), _cell(choice["skill_id"]), _cell(choice["name"])))
    if parsed.get("scenario_event_choices"):
        out += ["", "## シナリオのイベントの選択（CSV の scenarioEventChoice の行）", "", "| グループ | 選んだもの |", "|---|---|"]
        for choice in parsed["scenario_event_choices"]:
            out.append("| %s | %s |" % (_cell(choice["group"]), _cell(choice["choice"])))
    out += ["", "## %s" % title, "",
            "| 取得 | スキル | ID | ヒント Lv | 必要 SP（CSV） | 出どころ | 因子要件の印 | メモ |",
            "|---|---|---|---|---|---|---|---|"]
    for s in rows:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            "○" if s["acquired"] else "", _cell(s["name"]), _cell(s["id"]),
            "" if s["hint_level"] is None else s["hint_level"],
            "" if s["required_sp"] is None else s["required_sp"],
            _cell(" / ".join(s["sources"]) or "（出どころなし）"),
            "factor" if s["factor_mark"] else "", _cell(s["name_note"])))
    if inherit:
        out += ["", render_inherit_markdown(inherit)]
    summary = summarize(parsed)
    out += ["", "## 件数と合計", "",
            "- スキルの行: %d（うち出どころのあるもの %d）" % (summary["skills_total"], summary["deck_skills"]),
            "- 取得にした行: %d（因子要件の印 %d・出どころなし %d）" % (
                summary["acquired"], summary["acquired_factor_mark"], summary["acquired_no_source"]),
            "- 取得にした行の requiredSp を足した値: %d（必要 SP の無い行 %d）。"
            "画面の下のバーの総 SP と合わないことがあり、総 SP は画面の数字を正とする。" % (
                summary["acquired_required_sp_sum"], summary["acquired_required_sp_missing"])]
    return "\n".join(out)


def read_file(path):
    """CSV のファイルを UTF-8（BOM 付きも可）で読む。"""
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        raise CheckerCsvError("ファイルが読めません（%s）: %s" % (path, e))
    except UnicodeDecodeError:
        raise CheckerCsvError("UTF-8 として読めません（%s）。uma-checker で保存したままのファイルを使ってください。" % path)


def load(path, root=None, inherit=None):
    """ファイルを読み、umasim のデータがあればスキル名を引き直して返す。データが無ければ CSV の名前のまま。

    inherit（「名前:Lv」のリスト）があれば、継承固有の見込みの行を parsed["inherit"] に入れる。
    継承固有の素の SP はデータから読むので、このときだけデータが無ければ止める。
    """
    parsed = parse_text(read_file(path))
    parsed["inherit"] = []
    try:
        data = uma_data.load_converted(root or uma_data.default_root())
    except uma_data.DataError as e:
        if inherit:
            raise CheckerCsvError(
                "--inherit は素の SP を umasim のデータから読むので、データが要ります。"
                "uma-data スキルでデータを取ってきてください（python scripts/uma_data.py fetch → convert）。（%s）" % e)
        parsed["names_from"] = "umasim のデータが無いので CSV の名前のまま（uma-data スキルで取得すると ID から引き直せる）"
        return parsed
    apply_skill_names(parsed, data["skills"])
    parsed["names_from"] = uma_data.footer(data["meta"])
    parsed["inherit"] = build_inherit_rows(parsed, data["skills"], inherit)
    return parsed


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    parser = uma_data.JaParser(prog="uma_checker_csv.py", description="uma-checker の「CSV保存」のファイルを読みます。")
    parser.add_argument("path", help="CSV のパス（uma-skill-plan.csv）")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--deck", action="store_true", help="出どころのあるスキルを全部出す")
    group.add_argument("--all", action="store_true", help="全スキルの行を出す")
    parser.add_argument("--json", action="store_true", help="表の代わりに JSON で出す")
    parser.add_argument("--inherit", action="append", default=[], metavar="名前:Lv",
                        help="継承固有の必要 SP（見込み）を別の表で出す。例: --inherit セイリオス:3"
                             "（Lv は 0〜5。親の継承固有なら緑の★。何回でも指定できる）")
    args = parser.parse_args(argv)
    try:
        parsed = load(args.path, root, args.inherit)
    except CheckerCsvError as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    if args.all:
        rows, title = parsed["skills"], "全スキル"
    elif args.deck:
        rows, title = deck_skills(parsed), "出どころのあるスキル（デッキで取れるもの）"
    else:
        rows, title = acquired_skills(parsed), "取得にしたスキル"
    if args.json:
        print(json.dumps({"settings": parsed["settings"], "supports": parsed["supports"], "skills": rows,
                          "gold_choices": parsed["gold_choices"], "scenario_event_choices": parsed["scenario_event_choices"],
                          "inherit_uniques": parsed["inherit"], "summary": summarize(parsed),
                          "names_from": parsed["names_from"]},
                         ensure_ascii=False, indent=2))
        return 0
    print(render_markdown(parsed, rows, title, parsed["inherit"]))
    print()
    print("スキル名: %s" % parsed["names_from"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
