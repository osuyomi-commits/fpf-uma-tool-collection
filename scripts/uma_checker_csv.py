#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""uma-checker の「CSV保存」（uma-skill-plan.csv）を読み、取れるスキルの一覧と前提を取り出す。

使い方（リポジトリの直下で実行する）:
    python scripts/uma_checker_csv.py <CSVのパス>            取得にしたスキルの一覧と前提を Markdown で出す
    python scripts/uma_checker_csv.py <CSVのパス> --deck     出どころのあるスキル（デッキで取れるもの）を全部出す
    python scripts/uma_checker_csv.py <CSVのパス> --all      全スキルの行を出す（多いので確かめるときだけ）
    python scripts/uma_checker_csv.py <CSVのパス> --json     表の代わりに JSON で出す
    python scripts/uma_checker_csv.py <CSVのパス> --inherit セイリオス:3   継承固有の必要 SP（見込み）を別の表で出す
    python scripts/uma_checker_csv.py <CSVのパス> --alt <金の選択だけを替えたCSV>   選択式の金の候補を並べる（何回でも）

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
    選択式の金（2026-12-19 に足したこと）:
    - goldChoice の行には、グループの名前（サイトの中の名前）と値が1つずつしか無く、候補の金の一覧は CSV に無い。
      値はスキルの ID のことも、イベントの選択肢の ID のこともある（2026-12-19 に実物の CSV で確かめた。下の「選択式の金」）。
    - そこで、uma-checker でその金の選択だけを替えて保存した CSV を --alt で渡してもらい、選択肢ごとの選んだ金を
      CSV どうしの差から推定して並べる（名前・ヒント Lv・必要 SP はその CSV の行のまま）。替えたことで変わった行も並べる。
    - --alt が無いときは、そのサポカの金のヒント Lv から推定するだけにし、同じサポカのほかの金を「候補かは未確認」として並べる。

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
# 決め（2026-12-16 ユーザー）:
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
                # umasim のデータでの区分（rare＝金 など。apply_skill_names で決める。見つからなければ None）
                "rarity": None,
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
                skill["rarity"] = found.get("rarity")
                _add_note(skill, "umasim のデータに無い ID（サイトの仮の ID と見られる）。名前で umasim の ID %s に合わせた" % found["id"])
            else:
                _add_note(skill, "データに見つからない（ID でも名前でも。%s。CSV の名前のまま）" % why)
            continue
        if found is None:
            _add_note(skill, "データに無い ID（CSV の名前のまま）")
            continue
        skill["name"] = found["name"]
        skill["umasim_id"] = found["id"]
        skill["rarity"] = found.get("rarity")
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


# 選択式の金 ----------------------------------------------------------------------------------
# 2026-12-19 に uma-checker の実物の CSV（金の選択だけを替えた3通り）で確かめたこと:
#   - goldChoice の value は、スキルの ID のこともあれば、イベントの選択肢の ID（例 1381）のこともある。
#     グループの名前が support-<サポカの ID>-… なら、どのサポカの選択かが分かる。
#   - 選ばなかった金も skill の行に「未取得（0:）・出どころ＝そのサポカ」で出る。選んだ金は「取得（1:）・ヒント Lv がひとつ高い」。
#   - 選択によっては、候補の金の行の出どころが空になる（uma-checker が候補として出していない）。
#   - 選んだ金の行が「未取得・出どころが空」で出ることがある（例 マヤノトップガンの機転、フォーエバーヤングのコール&レスポンス／
#     イノベーション）。uma-checker がその選択肢を候補として扱っていない可能性がある。
#   - 選択と関係なく取れる金（全部の CSV で取得）も同じサポカの出どころに並ぶ（例 マヤノトップガンの英俊豪傑）。選択肢ではない。
# だから、選んだ金は goldChoice の値だけで決めず、CSV どうしの差から「推定」して、根拠と一緒に並べる。

# グループの名前からサポカの ID を取る（例 support-30304-event-1390 → 30304）
SUPPORT_GROUP_RE = re.compile(r"^support-(\d+)-")

# 出どころが空の行につける印
EMPTY_SOURCE_NOTE = "出どころが空（uma-checker が候補として出していない可能性）"


def _skill_brief(skill, origin, basis=""):
    """選択式の金の表に出す、skill の行の要点。origin はどの CSV の行か、basis はその行を選んだ金とした根拠（表示用）。"""
    return {"skill_id": skill["id"], "name": skill["name"], "acquired": skill["acquired"],
            "hint_level": skill["hint_level"], "required_sp": skill["required_sp"],
            "sources": list(skill["sources"]), "rarity": skill.get("rarity"), "origin": origin, "basis": basis}


def _source_owner(source):
    """出どころの文字（例「メイショウドトウ [その執念は怒濤が如く]」）から、持ち主の名前（「メイショウドトウ」）を取る。"""
    return (source or "").split(" [")[0].strip()


def _owned_by(skill_sources, card_name):
    """出どころのどれかが、そのサポカ（持ち主の名前）か。"""
    return bool(card_name) and any(_source_owner(s) == card_name for s in skill_sources)


def _maybe_gold(skill):
    """金かもしれない行か（umasim の区分が rare か、区分が分からない行）。白（normal など）と分かる行は外す。"""
    return skill.get("rarity") in ("rare", None)


def _card_of_group(csvs, group):
    """グループがどのサポカの選択か。(持ち主の名前, 根拠) を返す。分からなければ ("", "")。

    1. グループの名前が support-<ID>-… なら、その ID のサポカの行の名前。
    2. そうでなければ、goldChoice の値がスキルの ID で、その行に出どころがあれば、その持ち主（どの CSV でも1つに決まるとき）。
    """
    m = SUPPORT_GROUP_RE.match(group)
    if m:
        for _label, p in csvs:
            for card in p["supports"]:
                if card["card_id"] == m.group(1) and card["name"]:
                    return card["name"], "グループの名前のサポカの ID %s" % m.group(1)
    owners = set()
    for _label, p in csvs:
        by_id = {s["id"]: s for s in p["skills"]}
        for choice in p.get("gold_choices", []):
            row = by_id.get(choice["skill_id"]) if choice["group"] == group else None
            if row is not None:
                owners.update(_source_owner(s) for s in row["sources"])
    owners.discard("")
    if len(owners) == 1:
        return owners.pop(), "選んだ金の行の出どころ"
    return "", ""


def _row_states(csvs):
    """スキルの ID → CSV ごとの行（無ければ None）の並び。並びは最初に出てきた順。"""
    order, states = [], {}
    for k, (_label, p) in enumerate(csvs):
        for s in p["skills"]:
            if s["id"] not in states:
                order.append(s["id"])
                states[s["id"]] = [None] * len(csvs)
            states[s["id"]][k] = s
    return order, states


def _bumped(rows, k):
    """CSV k で、その行が「選んだ側」に見えるか: ほかの CSV より取得になっているか、ヒント Lv が高いか。

    行が無い CSV は「未取得・ヒント Lv 0」とみなす（出どころもヒントも無い未取得の行は、抜いて保存されることがあるため）。
    """
    def acq(r):
        return bool(r and r["acquired"])

    def hint(r):
        return (r["hint_level"] or 0) if r else 0

    me = rows[k]
    if me is None:
        return False
    others = [r for j, r in enumerate(rows) if j != k]
    return any(acq(me) and not acq(o) for o in others) or hint(me) > min(hint(o) for o in others)


def _guess_from_hint(parsed, card_name):
    """CSV が1つだけのときの推定: そのサポカの金のうち、取得で、未取得の金よりヒント Lv がひとつ高いもの。"""
    golds = [s for s in parsed["skills"] if s.get("rarity") == "rare" and _owned_by(s["sources"], card_name)]
    lows = [s["hint_level"] or 0 for s in golds if not s["acquired"]]
    if not lows:
        return []
    base = min(lows)
    return [s for s in golds if s["acquired"] and (s["hint_level"] or 0) == base + 1]


def gold_choice_report(parsed, alts=None):
    """選択式の金（goldChoice の行）の候補をまとめる。

    alts は [(表示名, 金の選択だけを替えた CSV を読んだもの), ...]。グループごとに goldChoice の値（選択肢）を集め、
    選択肢ごとに「選んだ金」を次の順で決める（根拠を basis に書く）。
      1. CSV どうしの差: そのサポカが出どころの行で、その CSV だけ取得か、ヒント Lv が高い行（推定）。
      2. goldChoice の値がスキルの ID なら、その行。
      3. 出どころが空で、その CSV だけ増えた・ヒント Lv が高い行は、その CSV でほかに選んだ金が決まらない
         グループが1つだけなら、そのグループのもの（推定・出どころが空）。
      4. CSV が1つだけで 1・2 が無いとき: そのサポカの金のうち、取得で、未取得の金よりヒント Lv がひとつ高いもの（推定）。
    umasim のデータで白と分かる行は、選んだ金に入れない（変わった行の一覧には出る）。
    戻り値は {"groups": [...], "alt_files": [...], "unassigned": [...], "warnings": [...]}。
    """
    csvs = [("この CSV", parsed)] + list(alts or [])
    warnings = []
    order, states = _row_states(csvs)
    sources_any = dict((i, [src for r in states[i] if r for src in r["sources"]]) for i in order)
    group_names = []
    for _label, p in csvs:
        for choice in p.get("gold_choices", []):
            if choice["group"] not in group_names:
                group_names.append(choice["group"])
    value_of = dict(((k, c["group"]), c["skill_id"]) for k, (_l, p) in enumerate(csvs) for c in p.get("gold_choices", []))
    cards = dict((g, _card_of_group(csvs, g)) for g in group_names)

    # 1・2: CSV ごと・グループごとの選んだ金
    picked = {}
    for k, (label, p) in enumerate(csvs):
        by_id = {s["id"]: s for s in p["skills"]}
        for g in group_names:
            if (k, g) not in value_of:
                continue
            card_name = cards[g][0]
            rows = []
            if len(csvs) > 1 and card_name:
                rows = [_skill_brief(states[i][k], label, "推定（CSV の差。%s が出どころ）" % card_name)
                        for i in order if _bumped(states[i], k) and _owned_by(sources_any[i], card_name)
                        and _maybe_gold(states[i][k])]
            value_row = by_id.get(value_of[(k, g)])
            if value_row is not None and value_row["id"] not in [r["skill_id"] for r in rows]:
                rows.insert(0, _skill_brief(value_row, label, "goldChoice の値（スキルの ID）"))
                if not value_row["acquired"] or not value_row["sources"]:
                    warnings.append("%s の %s: 選んだ金の行（%s）が%s。uma-checker がこの選択肢を候補として扱っていない"
                                    "可能性があるので、段階1では名前を挙げて測り、必要 SP は CSV の値を仮とする。" % (
                                        label, g, value_row["name"],
                                        "・".join(x for x in ("未取得" if not value_row["acquired"] else "",
                                                              "出どころが空" if not value_row["sources"] else "") if x)))
            picked[(k, g)] = rows

    # 3: 出どころが空で、その CSV だけ増えた・ヒント Lv が高い行
    unassigned = []
    if len(csvs) > 1:
        for k, (label, p) in enumerate(csvs):
            loose = [i for i in order if _bumped(states[i], k) and not sources_any[i]]
            if not loose:
                continue
            golds = [i for i in loose if _maybe_gold(states[i][k])]
            varying = [g for g in group_names if (k, g) in value_of and not picked[(k, g)]
                       and len(set(value_of.get((j, g)) for j in range(len(csvs)))) > 1]
            if golds and len(varying) == 1:
                picked[(k, varying[0])] = [_skill_brief(states[i][k], label, "推定（CSV の差・%s）" % EMPTY_SOURCE_NOTE)
                                           for i in golds]
            else:
                unassigned += [_skill_brief(states[i][k], label, "どの選択のものか決められない（%s）" % EMPTY_SOURCE_NOTE)
                               for i in golds]

    # 4: CSV が1つだけのときの推定
    for (k, g), rows in picked.items():
        if not rows and cards[g][0]:
            picked[(k, g)] = [_skill_brief(s, csvs[k][0], "推定（取得で、未取得の金よりヒント Lv がひとつ高い）")
                              for s in _guess_from_hint(csvs[k][1], cards[g][0])]

    groups = []
    for g in group_names:
        options = []
        for k, (label, _p) in enumerate(csvs):
            if (k, g) not in value_of:
                continue
            value = value_of[(k, g)]
            opt = next((o for o in options if o["value"] == value), None)
            if opt is None:
                opt = {"value": value, "csvs": [], "golds": []}
                options.append(opt)
            opt["csvs"].append(label)
            for r in picked[(k, g)]:
                if r["skill_id"] not in [x["skill_id"] for x in opt["golds"]]:
                    opt["golds"].append(r)
        card_name = cards[g][0]
        chosen_ids = set(r["skill_id"] for o in options for r in o["golds"])
        same_source, always = [], []
        for s in parsed["skills"]:
            if s["id"] in chosen_ids or s.get("rarity") != "rare" or not _owned_by(s["sources"], card_name):
                continue
            # 全部の CSV で取得になっている金は、選択と関係なく取れる金と見て、候補から外す（替えた CSV があるときだけ分かる）
            if len(csvs) > 1 and all(r is not None and r["acquired"] for r in states[s["id"]]):
                always.append(_skill_brief(s, "全部の CSV"))
            else:
                same_source.append(_skill_brief(s, "この CSV"))
        groups.append({"group": g, "card": card_name, "card_basis": cards[g][1], "options": options,
                       "confirmed": len(options) >= 2, "same_source_golds": same_source, "always_golds": always})

    alt_files = []
    for label, alt in csvs[1:]:
        # 金の選択のほかが同じか（育成ウマ娘・シナリオ・切れ者／勉強家・サポカ）。違えば比べにならないので知らせる
        for key in ("character", "scenario", "knowledge"):
            a = (parsed["settings"].get(key) or {}).get("value")
            b = (alt["settings"].get(key) or {}).get("value")
            if a != b:
                warnings.append("%s は %s が違います（%s と %s）。金の選択だけを替えて保存し直してもらってください。"
                                % (label, SETTING_JA.get(key, key), a, b))
        if sorted(c["card_id"] for c in parsed["supports"]) != sorted(c["card_id"] for c in alt["supports"]):
            warnings.append("%s はサポカが違います。金の選択だけを替えて保存し直してもらってください。" % label)
        main_groups = set(c["group"] for c in parsed.get("gold_choices", []))
        extra = [c["group"] for c in alt.get("gold_choices", []) if c["group"] not in main_groups]
        if extra:
            warnings.append("%s にだけある金の選択のグループがあります（%s）。" % (label, "、".join(extra)))
        alt_files.append({"file": label, "differences": alt_differences(parsed, alt)})
    return {"groups": groups, "alt_files": alt_files, "unassigned": unassigned, "warnings": warnings}


def alt_differences(parsed, alt):
    """金の選択を替えた CSV（alt）で、skill の行がどう変わったかを返す（出どころが空の行も含める）。

    戻り値は {"only_alt": [...], "only_main": [...], "changed": [...]}。changed は取得・必要 SP・ヒント Lv・出どころの
    どれかが違う行。出どころが空の行は、uma-checker が候補として出していない可能性があるので、表示で印を付ける。
    """
    main_rows = {s["id"]: s for s in parsed["skills"]}
    alt_rows = {s["id"]: s for s in alt["skills"]}
    only_alt = [_skill_brief(s, "") for i, s in alt_rows.items() if i not in main_rows]
    only_main = [_skill_brief(s, "") for i, s in main_rows.items() if i not in alt_rows]
    changed = []
    for i, s in main_rows.items():
        t = alt_rows.get(i)
        if t is None:
            continue
        key = lambda r: (r["acquired"], r["required_sp"], r["hint_level"], r["sources"])  # noqa: E731
        if key(s) != key(t):
            changed.append({"skill_id": i, "name": s["name"],
                            "main": _skill_brief(s, ""), "alt": _skill_brief(t, "")})
    return {"only_alt": only_alt, "only_main": only_main, "changed": changed}


GOLD_CHOICE_UNKNOWN_NOTE = ("候補の一覧は CSV に無い。uma-checker でこの金の選択だけを替えて保存した CSV を"
                            " --alt で渡すと、候補が並ぶ")


def _brief_text(s):
    """変わった行の一覧に出す、行の要点の文字。"""
    return "%s・ヒント Lv %s・必要 SP %s・出どころ %s" % (
        "取得" if s["acquired"] else "未取得", s["hint_level"], s["required_sp"],
        " / ".join(s["sources"]) or EMPTY_SOURCE_NOTE)


def render_gold_choice_markdown(report):
    """選択式の金の表（選択肢ごとの選んだ金・同じサポカのほかの金・替えて変わった行・注意）。"""
    out = ["## サポカの金の選択（goldChoice。選択式の金は候補のうち1つしか取れない）", "",
           "| グループ（サイトの中の名前） | サポカ | 選択肢（goldChoice の値） | 選んだ金 | ID | 取得 | ヒント Lv | 必要 SP（CSV） | 出どころ | 根拠 | どの CSV |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in report["groups"]:
        for o in g["options"]:
            golds = o["golds"] or [None]
            for r in golds:
                if r is None:
                    out.append("| %s | %s | %s | （決められない） |  |  |  |  |  |  | %s |" % (
                        _cell(g["group"]), _cell(g["card"] or "不明"), _cell(o["value"]), _cell("・".join(o["csvs"]))))
                    continue
                out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    _cell(g["group"]), _cell(g["card"] or "不明"), _cell(o["value"]), _cell(r["name"]), _cell(r["skill_id"]),
                    "○" if r["acquired"] else "", "" if r["hint_level"] is None else r["hint_level"],
                    "" if r["required_sp"] is None else r["required_sp"],
                    _cell(" / ".join(r["sources"]) or "（空）"), _cell(r["basis"]), _cell("・".join(o["csvs"]))))
    notes = []
    for g in report["groups"]:
        if not g["confirmed"]:
            notes.append("- %s: %s。" % (_cell(g["group"]), GOLD_CHOICE_UNKNOWN_NOTE))
        if g["same_source_golds"]:
            notes.append("- %s: 同じサポカのほかの金（この CSV の行。選択の候補かは未確認。本人と確かめる）: %s" % (
                _cell(g["group"]), "、".join("%s（ID %s・%s）" % (
                    s["name"], s["skill_id"], "取得" if s["acquired"] else "未取得") for s in g["same_source_golds"])))
        if g.get("always_golds"):
            notes.append("- %s: 全部の CSV で取得になっている同じサポカの金（選択と関係なく取れると見て、選択肢から外した）: %s" % (
                _cell(g["group"]), "、".join("%s（ID %s）" % (s["name"], s["skill_id"]) for s in g["always_golds"])))
    for s in report.get("unassigned", []):
        notes.append("- %s で増えた・ヒント Lv が上がった行: %s（ID %s）。%s" % (
            _cell(s["origin"]), _cell(s["name"]), s["skill_id"], s["basis"]))
    if any("推定" in r["basis"] for g in report["groups"] for o in g["options"] for r in o["golds"]):
        notes.append("- 「推定」は CSV の行から推し量ったもの。uma-checker の画面で確かめる。")
    if notes:
        out += [""] + notes
    for f in report["alt_files"]:
        d = f["differences"]
        out += ["", "### %s で変わった行" % _cell(f["file"]), ""]
        if not (d["only_alt"] or d["only_main"] or d["changed"]):
            out.append("（金の選択のほかに変わった行はありません）")
            continue
        for label, rows in (("替えた CSV にだけある", d["only_alt"]), ("元の CSV にだけある", d["only_main"])):
            for s in rows:
                out.append("- %s: %s（ID %s・%s）" % (label, s["name"], s["skill_id"], _brief_text(s)))
        for c in d["changed"]:
            out.append("- 値が違う: %s（ID %s）元 %s → 替えた CSV %s" % (
                c["name"], c["skill_id"], _brief_text(c["main"]), _brief_text(c["alt"])))
    if report["warnings"] and out[-1].startswith("|"):
        out.append("")
    for w in report["warnings"]:
        out.append("- 注意: " + w)
    return "\n".join(out)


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


def render_markdown(parsed, rows, title, inherit=None, gold_report=None):
    """前提・サポカ・スキルの表を Markdown にする。inherit があれば継承固有の表を別に足す。
    gold_report（gold_choice_report の戻り値）があれば、選択式の金の表にそれを使う（無ければ --alt なしで作る）。"""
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
        out += ["", render_gold_choice_markdown(gold_report or gold_choice_report(parsed))]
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
    parser.add_argument("--alt", action="append", default=[], metavar="CSVのパス",
                        help="uma-checker で金の選択だけを替えて保存した CSV。選択式の金の候補を並べる（何回でも指定できる）")
    args = parser.parse_args(argv)
    try:
        parsed = load(args.path, root, args.inherit)
        # 金の選択だけを替えた CSV（継承固有の見込みは要らないので inherit なしで読む）
        alts = [(os.path.basename(p), load(p, root)) for p in args.alt]
        gold_report = gold_choice_report(parsed, alts)
        if alts and not parsed.get("gold_choices"):
            gold_report["warnings"].append("元の CSV に goldChoice の行がありません（選択式の金を持つサポカが無いか、古い CSV）。")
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
                          "gold_choice_report": gold_report,
                          "inherit_uniques": parsed["inherit"], "summary": summarize(parsed),
                          "names_from": parsed["names_from"]},
                         ensure_ascii=False, indent=2))
        return 0
    print(render_markdown(parsed, rows, title, parsed["inherit"], gold_report))
    if gold_report["warnings"] and not parsed.get("gold_choices"):
        print("\n".join("- 注意: " + w for w in gold_report["warnings"]))
    print()
    print("スキル名: %s" % parsed["names_from"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
