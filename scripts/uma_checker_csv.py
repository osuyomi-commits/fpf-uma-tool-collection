#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""uma-checker の「CSV保存」（uma-skill-plan.csv）を読み、取れるスキルの一覧と前提を取り出す。

使い方（リポジトリの直下で実行する）:
    python scripts/uma_checker_csv.py <CSVのパス>            取得にしたスキルの一覧と前提を Markdown で出す
    python scripts/uma_checker_csv.py <CSVのパス> --deck     出どころのあるスキル（デッキで取れるもの）を全部出す
    python scripts/uma_checker_csv.py <CSVのパス> --all      全スキルの行を出す（多いので確かめるときだけ）
    python scripts/uma_checker_csv.py <CSVのパス> --json     表の代わりに JSON で出す

CSV の形（2026-12-15 に uma-checker の画面で確かめた範囲）:
    見出しは "kind","id","value","name","source","hintLevel","requiredSp"。
    - kind=setting: 前提（knowledge＝切れ者／勉強家、character、scenario、course、distance など）。
    - kind=support: デッキのサポカ（ID・slot1〜・名前）。id と value のどちらが slot かは決め打ちしない。
    - kind=skill: value が「取得(1/0):ヒントLv:印」。印が factor なら因子要件にしたスキル。
      source は出どころ（複数は " / " 区切り、無ければ空）。requiredSp は必要 SP。
    - name 列は ◎ のスキルでも ○ の名前になっていることがあるので、名前は ID で umasim のデータから引き直す。

決まり:
    - 必要 SP は CSV の数字をそのまま出すだけで、計算し直さない。取得にした行の requiredSp を足した値は、
      画面の下のバーの総 SP と合わないことがある（上位と下位の数え方が未確認のため）。総 SP は画面の数字を正とする。
    - Python 3.9 以上、標準ライブラリだけ。umasim（mee1080、AGPL-3.0）のデータは uma_data.py で手元に置いたものを読む。
"""

import argparse
import csv
import io
import json
import os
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
                "name_note": "",
                "sources": split_sources(source),
                "required_sp": _to_int_or_none(required_sp),
                "line": number,
            })
        else:
            raise CheckerCsvError("%d 行目の kind が %r でした（setting / support / skill のはず）。" % (number, kind))
    if not skills:
        raise CheckerCsvError("skill の行がありません。uma-checker の「CSV保存」のファイルか確かめてください。")
    return {"settings": settings, "supports": supports, "skills": skills}


def apply_skill_names(parsed, skill_list):
    """スキル名を ID で umasim のデータから引き直す。CSV の名前と違えば name_note に残す。

    skill_list は uma_data の変換後のスキル（{"id","name",...} のリスト）。データに無い ID（継承固有の
    inheritance-unique-1 など）は CSV の名前のまま残す。
    """
    by_id = {s["id"]: s for s in skill_list}
    for skill in parsed["skills"]:
        found = by_id.get(skill["id"])
        if found is None:
            if not skill["id"].isdigit():
                skill["name_note"] = "データに無い ID（CSV の名前のまま）"
            else:
                skill["name_note"] = "データに見つからない（CSV の名前のまま）"
            continue
        skill["name"] = found["name"]
        if found["name"] != skill["csv_name"]:
            skill["name_note"] = "CSV の名前は「%s」" % skill["csv_name"]
    return parsed


def deck_skills(parsed):
    """出どころのあるスキル（ウマ娘・サポカ・シナリオなどで取れるもの）の行。"""
    return [s for s in parsed["skills"] if s["sources"]]


def acquired_skills(parsed):
    """取得にしたスキルの行。"""
    return [s for s in parsed["skills"] if s["acquired"]]


def summarize(parsed):
    """件数と、取得にした行の requiredSp の足し算（画面の総 SP とは別物）を返す。"""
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


def _cell(text):
    """Markdown の表のセルに入れるため、縦棒をエスケープする。"""
    return str(text).replace("|", "\\|")


def render_markdown(parsed, rows, title):
    """前提・サポカ・スキルの表を Markdown にする。"""
    out = ["## 前提（CSV の setting の行）", "", "| 項目 | 値 | 名前 |", "|---|---|---|"]
    keys = [k for k in SETTING_ORDER if k in parsed["settings"]]
    keys += [k for k in parsed["settings"] if k not in keys]
    for key in keys:
        item = parsed["settings"][key]
        out.append("| %s | %s | %s |" % (_cell(SETTING_JA.get(key, key)), _cell(item["value"]), _cell(item["name"])))
    out += ["", "## サポカ（CSV の support の行）", "", "| 枠 | ID | 名前 |", "|---|---|---|"]
    for card in parsed["supports"]:
        out.append("| %s | %s | %s |" % (_cell(card["slot"]), _cell(card["card_id"]), _cell(card["name"])))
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


def load(path, root=None):
    """ファイルを読み、umasim のデータがあればスキル名を引き直して返す。データが無ければ CSV の名前のまま。"""
    parsed = parse_text(read_file(path))
    try:
        data = uma_data.load_converted(root or uma_data.default_root())
        apply_skill_names(parsed, data["skills"])
        parsed["names_from"] = uma_data.footer(data["meta"])
    except uma_data.DataError:
        parsed["names_from"] = "umasim のデータが無いので CSV の名前のまま（uma-data スキルで取得すると ID から引き直せる）"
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
    args = parser.parse_args(argv)
    try:
        parsed = load(args.path, root)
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
                          "summary": summarize(parsed), "names_from": parsed["names_from"]},
                         ensure_ascii=False, indent=2))
        return 0
    print(render_markdown(parsed, rows, title))
    print()
    print("スキル名: %s" % parsed["names_from"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
