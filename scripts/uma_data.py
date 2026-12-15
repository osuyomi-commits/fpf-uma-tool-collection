#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""umasim のデータを各自の PC に取ってきて、変換・検索するスクリプト。

使い方（リポジトリの直下で実行する）:
    python scripts/uma_data.py fetch                  データを GitHub から取ってくる（更新したいときだけ）
    python scripts/uma_data.py convert                取ってきたデータを扱いやすい JSON に変換する
    python scripts/uma_data.py search skill 末脚       スキルを名前で引く
    python scripts/uma_data.py search card ナイスネイチャ  サポカを名前で引く
    python scripts/uma_data.py search chara ハルウララ    育成ウマ娘を名前で引く
    python scripts/uma_data.py cards-with 末脚         そのスキルのヒントを持つサポカと凸を引く

条件:
    - Python 3.9 以上、標準ライブラリだけ（pip は要らない）。
    - データの出どころは mee1080/umasim（AGPL-3.0）の data/ 。このスクリプトはデータファイルの
      形式を見て自分で書いたもので、今のところ umasim のコードは含まない。
    - このリポジトリ全体が AGPL-3.0（2026-12-11 から）。umasim のデータ・コードを入れたり呼んだりしてよい。
    - 取ってきたデータと変換したデータは、今は各自が取ってくる形で .gitignore で外してある（同梱は検討中）。
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

# 取得元。コミットが分かるときは main の代わりにそのコミットの SHA を URL に入れる。
REPO = "mee1080/umasim"
RAW_URL = "https://raw.githubusercontent.com/" + REPO + "/{ref}/data/{name}"
COMMIT_API_URL = "https://api.github.com/repos/" + REPO + "/commits/main"
COMMIT_FEED_URL = "https://github.com/" + REPO + "/commits/main.atom"

# 取ってくるファイル（足したいときはここに足し、PARSERS にも読み方を足す）
FILES = ["support_card.txt", "skill_data.txt", "chara.txt", "team_member.txt"]

# 変換後の形式の版。変換の中身を変えたら上げる（古い変換済みデータを検索で弾くため）
FORMAT_VERSION = 1

# サポカの「基本」「固有」の2つのブロックは、同じ26項目が並んでいる（キー名は自分で付けた英名）
SUPPORT_FIELDS = [
    "friend", "motivation",
    "speed_bonus", "stamina_bonus", "power_bonus", "guts_bonus", "wisdom_bonus",
    "training",
    "initial_speed", "initial_stamina", "initial_power", "initial_guts", "initial_wisdom",
    "initial_relation",
    "race", "fan",
    "hint_level", "hint_frequency",
    "specialty_rate",
    "event_recovery", "event_effect",
    "failure_rate", "hp_cost",
    "skill_pt_bonus", "wisdom_friend_recovery",
    "initial_skill_pt",
]

# 上のキーの日本語の呼び名（検索の表示用）
SUPPORT_FIELD_JA = {
    "friend": "友情ボーナス",
    "motivation": "やる気効果",
    "speed_bonus": "スピードボーナス",
    "stamina_bonus": "スタミナボーナス",
    "power_bonus": "パワーボーナス",
    "guts_bonus": "根性ボーナス",
    "wisdom_bonus": "賢さボーナス",
    "training": "トレーニング効果",
    "initial_speed": "初期スピード",
    "initial_stamina": "初期スタミナ",
    "initial_power": "初期パワー",
    "initial_guts": "初期根性",
    "initial_wisdom": "初期賢さ",
    "initial_relation": "初期絆",
    "race": "レースボーナス",
    "fan": "ファン数ボーナス",
    "hint_level": "ヒントLv",
    "hint_frequency": "ヒント発生率",
    "specialty_rate": "得意率",
    "event_recovery": "イベント回復量",
    "event_effect": "イベント効果",
    "failure_rate": "失敗率ダウン",
    "hp_cost": "体力消費",
    "skill_pt_bonus": "スキルPtボーナス",
    "wisdom_friend_recovery": "賢さ友情回復量",
    "initial_skill_pt": "初期スキルPt",
}

STATUS_KEYS = ["speed", "stamina", "power", "guts", "wisdom"]
STATUS_JA = {"speed": "スピード", "stamina": "スタミナ", "power": "パワー", "guts": "根性", "wisdom": "賢さ"}

# サポカのレア度の数字（1/2/3）と ID の先頭の数字が一致し、最大レベルも R40・SR45・SSR50 と並ぶ
CARD_RARITY_LABEL = {1: "R", 2: "SR", 3: "SSR"}

# スキルの rarity 欄の呼び名（special だけは意味を確かめていないので、そのまま出す）
SKILL_RARITY_JA = {
    "normal": "通常(白)",
    "rare": "レア(金)",
    "unique": "固有",
    "inherit": "継承固有",
    "evo": "進化",
    "minus": "マイナス",
    "scenario": "シナリオ",
    "special": "special",
}

# --rarity に日本語でも書けるようにする別名
SKILL_RARITY_ALIAS = {
    "白": "normal", "金": "rare", "固有": "unique", "継承": "inherit", "継承固有": "inherit",
    "進化": "evo", "マイナス": "minus", "シナリオ": "scenario",
}

# サポカのタイプ（support_card.txt に入っている表記のまま）
CARD_TYPES = ["スピード", "スタミナ", "パワー", "根性", "賢さ", "友人", "グループ"]

# 検索結果の既定の表示件数の上限（一覧を丸ごと出さないため）
DEFAULT_LIMIT = 30


# ---------------------------------------------------------------------------
# 場所とエラー
# ---------------------------------------------------------------------------

class DataError(Exception):
    """データが無い・形式が違うなど、利用者に知らせて止めるべきこと。メッセージに次にすることを含める。"""


def default_root():
    """このスクリプトのあるフォルダの1つ上（リポジトリの直下）を返す。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def raw_dir(root):
    """取ってきた生のファイルを置くフォルダ。"""
    return os.path.join(root, "data", "umasim")


def converted_dir(root):
    """変換後の JSON を置くフォルダ。"""
    return os.path.join(root, "data", "converted")


# ---------------------------------------------------------------------------
# 読み取り（生のテキスト → Python の値）。形式が想定と違えば DataError で止める
# ---------------------------------------------------------------------------

def _to_int(value, where):
    """文字列を整数にする。できなければ、どこが読めなかったかを添えて止める。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        raise DataError(
            "%s: 数字のはずの所が %r でした。umasim 側でデータの形式が変わった可能性があります。"
            "fetch をやり直しても直らないときは、このリポジトリの作者に知らせてください。" % (where, value)
        )


def _split_lines(text, name, expected_cols):
    """タブ区切りのテキストを行ごとに分け、列数が想定どおりか確かめる（空行は飛ばす）。"""
    rows = []
    for number, line in enumerate(text.lstrip("﻿").split("\n"), 1):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) != expected_cols:
            raise DataError(
                "%s の %d 行目の列数が %d でした（想定は %d）。umasim 側でデータの形式が変わった可能性があります。"
                "fetch をやり直しても直らないときは、このリポジトリの作者に知らせてください。"
                % (name, number, len(cols), expected_cols)
            )
        rows.append((number, cols))
    if not rows:
        raise DataError("%s が空です。fetch をやり直してください。" % name)
    return rows


def parse_hint_status(value, where):
    """「スピード:1, パワー:1, 根性:6」のような欄を {"スピード": 1, ...} にする。空なら空の辞書。"""
    result = {}
    if not value.strip():
        return result
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise DataError("%s: ヒントで上がるステータスの欄が読めません: %r" % (where, value))
        key, number = part.rsplit(":", 1)
        result[key.strip()] = _to_int(number.strip(), where)
    return result


def parse_special_unique(value, where):
    """12個の数字（6個ずつの2組）を [{"type": 種類, "values": [5個]}] にする。種類が0の組は捨てる。

    種類の数字の意味は確かめていないので、数字のまま残す。
    """
    value = value.strip()
    if not value:
        return []
    numbers = [_to_int(v.strip(), where) for v in value.split(",")]
    if len(numbers) != 12:
        raise DataError("%s: 固有効果の欄の数字が %d 個でした（想定は12個）。形式が変わった可能性があります。" % (where, len(numbers)))
    result = []
    for start in (0, 6):
        if numbers[start] > 0:
            result.append({"type": numbers[start], "values": numbers[start + 1:start + 6]})
    return result


def parse_skill_list(value):
    """「末脚, 栄養補給」のような欄を名前のリストにする。"""
    return [s.strip() for s in value.split(", ") if s.strip()]


def parse_skills(text):
    """skill_data.txt（JSON）を読み、扱いやすい形のリストにする。"""
    try:
        raw = json.loads(text.lstrip("﻿"))
    except ValueError as e:
        raise DataError("skill_data.txt が JSON として読めません（%s）。fetch をやり直してください。" % e)
    if not isinstance(raw, list) or not raw:
        raise DataError("skill_data.txt の形が想定と違います（スキルの配列ではない）。形式が変わった可能性があります。")
    skills = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or not all(k in item for k in ("id", "name", "rarity", "type")):
            raise DataError("skill_data.txt の %d 件目に id・name・rarity・type のどれかがありません。形式が変わった可能性があります。" % (index + 1))
        info = item.get("info") or []
        skills.append({
            "id": str(item["id"]),
            "name": item["name"],
            "rarity": item["rarity"],
            "rarity_ja": SKILL_RARITY_JA.get(item["rarity"], item["rarity"]),
            "group": item.get("group"),
            "type": item["type"],
            # 必要Pt。固有・special は欄が無いので None
            "sp": item.get("sp"),
            # 固有スキルを持つキャラ・衣装の名前（無ければ None）
            "holder": item.get("holder"),
            # info の1行目は効果の説明、2行目以降は発動条件などの説明（日本語）
            "effect_text": info[0] if info else "",
            "condition_texts": list(info[1:]),
            "notes": list(item.get("description") or []),
        })
    return skills


def parse_cards(text):
    """support_card.txt（タブ区切り62列）を、サポカごとにまとめたリストにする。

    1行は「サポカ1枚の、ある凸の状態」。同じ ID の行を集めて levels に並べる。
    """
    name = "support_card.txt"
    rows = _split_lines(text, name, 7 + 26 + 26 + 3)
    cards = []
    by_id = {}
    for number, c in rows:
        where = "%s の %d 行目" % (name, number)
        card_id = _to_int(c[0], where)
        rarity = _to_int(c[3], where)
        limit_break = _to_int(c[4], where)
        status = dict(zip(SUPPORT_FIELDS, [_to_int(v, where) for v in c[7:33]]))
        unique = dict(zip(SUPPORT_FIELDS, [_to_int(v, where) for v in c[33:59]]))
        level = {
            "limit_break": limit_break,
            "max_level": _to_int(c[5], where),
            "status": status,
            "unique": unique,
            "hint_skills": parse_skill_list(c[59]),
            "hint_status": parse_hint_status(c[60], where),
            "special_unique": parse_special_unique(c[61], where),
        }
        card = by_id.get(card_id)
        if card is None:
            card = {
                "id": card_id,
                "name": c[1],
                "chara": c[2],
                "rarity": rarity,
                "rarity_label": CARD_RARITY_LABEL.get(rarity, str(rarity)),
                "type": c[6],
                "levels": [],
            }
            by_id[card_id] = card
            cards.append(card)
        elif card["name"] != c[1] or card["rarity"] != rarity or card["type"] != c[6]:
            raise DataError("%s: 同じ ID %d の行で名前・レア度・タイプが食い違っています。形式が変わった可能性があります。" % (where, card_id))
        if any(l["limit_break"] == limit_break for l in card["levels"]):
            raise DataError("%s: ID %d の凸 %d が重複しています。形式が変わった可能性があります。" % (where, card_id, limit_break))
        card["levels"].append(level)
    for card in cards:
        card["levels"].sort(key=lambda l: l["limit_break"])
    return cards


def parse_charas(text):
    """chara.txt（タブ区切り18列）を、衣装ごとにまとめたリストにする。

    1行は「衣装の、あるレアリティ・ランクの状態」。同じ ID の行を variants に並べる。
    """
    name = "chara.txt"
    rows = _split_lines(text, name, 18)
    outfits = []
    by_id = {}
    for number, c in rows:
        where = "%s の %d 行目" % (name, number)
        outfit_id = _to_int(c[0], where)
        variant = {
            "rarity": _to_int(c[4], where),
            "rank": _to_int(c[5], where),
            # ステータスの成長率ボーナス（%）
            "growth": dict(zip(STATUS_KEYS, [_to_int(v, where) for v in c[6:11]])),
            "initial_status": dict(zip(STATUS_KEYS, [_to_int(v, where) for v in c[11:16]])),
            "skills": parse_skill_list(c[16]),
        }
        outfit = by_id.get(outfit_id)
        if outfit is None:
            outfit = {
                "id": outfit_id,
                "name": c[1],
                "chara_id": _to_int(c[2], where),
                "chara_name": c[3],
                "image_color": c[17],
                "variants": [],
            }
            by_id[outfit_id] = outfit
            outfits.append(outfit)
        elif outfit["name"] != c[1]:
            raise DataError("%s: 同じ ID %d の行で名前が食い違っています。形式が変わった可能性があります。" % (where, outfit_id))
        outfit["variants"].append(variant)
    for outfit in outfits:
        outfit["variants"].sort(key=lambda v: (v["rarity"], v["rank"]))
    return outfits


def parse_team_members(text):
    """team_member.txt（タブ区切り24列）を読む。後ろの10列は意味を確かめていないので unknown_列番号 で残す。"""
    name = "team_member.txt"
    rows = _split_lines(text, name, 24)
    members = []
    for number, c in rows:
        where = "%s の %d 行目" % (name, number)
        member = {
            "support_card_id": _to_int(c[0], where),
            "chara_name": c[1],
            "type": c[2],
            "rarity": _to_int(c[3], where),
            "initial_status": dict(zip(STATUS_KEYS, [_to_int(v, where) for v in c[4:9]])),
            "max_status": dict(zip(STATUS_KEYS, [_to_int(v, where) for v in c[9:14]])),
        }
        for i in range(14, 24):
            member["unknown_%d" % i] = _to_int(c[i], where)
        members.append(member)
    return members


# ファイル名 → (読み方, 変換後のファイル名)
PARSERS = {
    "skill_data.txt": (parse_skills, "skills.json"),
    "support_card.txt": (parse_cards, "cards.json"),
    "chara.txt": (parse_charas, "charas.json"),
    "team_member.txt": (parse_team_members, "team_members.json"),
}


# ---------------------------------------------------------------------------
# 取得（fetch）
# ---------------------------------------------------------------------------

def http_get(url, accept=None, attempts=3):
    """URL の中身をバイト列で返す。つながらないときは数回やり直し、それでも失敗したら次にすることを添えて止める。"""
    headers = {"User-Agent": "fpf-uma-tool-collection-data-fetch"}
    if accept:
        headers["Accept"] = accept
    request = urllib.request.Request(url, headers=headers)
    last_error = None
    for attempt in range(attempts):
        if attempt:
            time.sleep(2)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            # 404 などはやり直しても変わらないので、すぐ止める
            raise DataError("%s を取れませんでした（HTTP %d）。ファイルの場所が変わった可能性があります。少し待ってもう一度試し、だめなら作者に知らせてください。" % (url, e.code))
        except (urllib.error.URLError, OSError) as e:
            last_error = e
    hint = ""
    if "CERTIFICATE_VERIFY_FAILED" in str(last_error):
        # 古い Python は、サイト側の証明書の構成によって確認に失敗することがある。確認を切る対処は勧めない
        hint = "証明書の確認に失敗しました。時間をおいて試すか、Python を新しい版にしてください。"
    raise DataError("%s を取れませんでした（%s）。%sインターネットにつながっているか確かめて、もう一度 fetch を実行してください。" % (url, last_error, hint))


def _looks_like_sha(value):
    """40桁の16進数か。"""
    return len(value) == 40 and all(ch in "0123456789abcdef" for ch in value)


def latest_commit_sha():
    """main の最新コミットの SHA を取る。取れなければ None（取得そのものは続けられる）。

    まず GitHub API、だめなら main の更新履歴（Atom フィード）の先頭から探す。
    """
    try:
        body = http_get(COMMIT_API_URL, accept="application/vnd.github.sha").decode("ascii", "replace").strip()
        if _looks_like_sha(body):
            return body
    except DataError:
        pass
    try:
        feed = http_get(COMMIT_FEED_URL).decode("utf-8", "replace")
        found = re.search(r"Grit::Commit/([0-9a-f]{40})", feed)
        if found:
            return found.group(1)
    except DataError:
        pass
    print("注意: コミットの SHA を取れませんでした（取得は続けます。記録は「不明」になります）。", file=sys.stderr)
    return None


def cmd_fetch(root, fetcher=http_get, sha_getter=latest_commit_sha):
    """FILES を GitHub から取り、形式を確かめてから data/umasim/ に保存する。

    先に全部取って読めることを確かめる。1つでも読めなければ何も書かず、手元の古いデータを守る。
    fetcher と sha_getter はテスト用に差し替えられる。
    """
    sha = sha_getter()
    ref = sha or "main"
    downloaded = {}
    for name in FILES:
        url = RAW_URL.format(ref=ref, name=name)
        print("取得中: %s" % name)
        body = fetcher(url)
        text = body.decode("utf-8-sig", "replace")
        # 形式が想定と違うデータで、手元の使えるデータを上書きしないよう、保存の前に読んでみる
        PARSERS[name][0](text)
        downloaded[name] = body
    folder = raw_dir(root)
    os.makedirs(folder, exist_ok=True)
    info_files = {}
    for name, body in downloaded.items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(body)
        info_files[name] = {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    info = {
        "fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "commit": sha,
        "source": "https://github.com/%s （data/ の下のファイル）" % REPO,
        "files": info_files,
    }
    with open(os.path.join(folder, "_fetched.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("保存しました: %s（%d ファイル）" % (folder, len(downloaded)))
    print("取得日時: %s  コミット: %s" % (info["fetched_at"], sha or "不明"))
    print("次にすること: python scripts/uma_data.py convert")
    return info


# ---------------------------------------------------------------------------
# 変換（convert）
# ---------------------------------------------------------------------------

def _write_json_list(path, items):
    """リストを「1件1行」の JSON で書く（grep しやすく、容量も抑えられる）。"""
    lines = [json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in items]
    with open(path, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(lines) + "\n]\n")


def read_fetched_info(root):
    """data/umasim/_fetched.json を読む。無ければ None。"""
    path = os.path.join(raw_dir(root), "_fetched.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError:
        return None


def cmd_convert(root):
    """data/umasim/ の生のファイルを読み、data/converted/ に JSON を書く。"""
    source = raw_dir(root)
    results = {}
    for name in FILES:
        path = os.path.join(source, name)
        if not os.path.exists(path):
            raise DataError("%s がありません。先に python scripts/uma_data.py fetch を実行してください。" % path)
        with open(path, "rb") as f:
            text = f.read().decode("utf-8-sig", "replace")
        results[name] = PARSERS[name][0](text)
    target = converted_dir(root)
    os.makedirs(target, exist_ok=True)
    counts = {}
    for name, items in results.items():
        out_name = PARSERS[name][1]
        _write_json_list(os.path.join(target, out_name), items)
        counts[out_name] = len(items)
    fetched = read_fetched_info(root) or {}
    meta = {
        "format_version": FORMAT_VERSION,
        "converted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "fetched_at": fetched.get("fetched_at"),
        "commit": fetched.get("commit"),
        "counts": counts,
    }
    with open(os.path.join(target, "_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("変換しました: %s" % target)
    for out_name, count in counts.items():
        print("  %s: %d 件" % (out_name, count))
    print("次にすること: python scripts/uma_data.py search skill 末脚  のように引けます")
    return meta


# ---------------------------------------------------------------------------
# 検索の下回り
# ---------------------------------------------------------------------------

def load_converted(root):
    """変換済みの JSON を読んで辞書で返す。無い・古い・壊れているときは、次にすることを添えて止める。"""
    folder = converted_dir(root)
    meta_path = os.path.join(folder, "_meta.json")
    if not os.path.exists(meta_path):
        raise DataError(
            "変換済みのデータがありません（%s）。次の順に実行してください。\n"
            "  python scripts/uma_data.py fetch\n  python scripts/uma_data.py convert" % folder
        )
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("format_version") != FORMAT_VERSION:
            raise DataError("変換済みデータの形式が古いです。python scripts/uma_data.py convert をやり直してください。")
        data = {"meta": meta}
        for _name, (_parser, out_name) in PARSERS.items():
            with open(os.path.join(folder, out_name), encoding="utf-8") as f:
                data[out_name[:-5]] = json.load(f)
    except DataError:
        raise
    except (OSError, ValueError):
        raise DataError("変換済みのデータが読めません（欠けているか壊れています）。python scripts/uma_data.py convert をやり直してください。")
    return data


def normalize(text):
    """検索用に、全角・半角や大小文字の違いをそろえる。"""
    return unicodedata.normalize("NFKC", text or "").casefold()


def display_width(text):
    """端末での表示幅（全角は2、半角は1）。表の桁をそろえるのに使う。"""
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def format_table(headers, rows):
    """見出しと行から、桁をそろえた表の文字列を作る。"""
    cells = [[str(c) for c in headers]] + [[str(c) for c in row] for row in rows]
    widths = [max(display_width(r[i]) for r in cells) for i in range(len(headers))]
    lines = []
    for index, row in enumerate(cells):
        lines.append("  ".join(c + " " * (widths[i] - display_width(c)) for i, c in enumerate(row)).rstrip())
        if index == 0:
            lines.append("  ".join("-" * w for w in widths))
    return "\n".join(lines)


def compress_ranges(numbers):
    """[0,1,2,4] を「0-2,4」の形にする。"""
    numbers = sorted(set(numbers))
    parts = []
    start = prev = None
    for n in numbers:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            parts.append(str(start) if start == prev else "%d-%d" % (start, prev))
            start = prev = n
    if start is not None:
        parts.append(str(start) if start == prev else "%d-%d" % (start, prev))
    return ",".join(parts)


def match_rank(query_norm, *fields):
    """検索語との一致の強さ。0=完全一致、1=前方一致、2=部分一致、None=一致しない。"""
    best = None
    for field in fields:
        value = normalize(field)
        if not value:
            continue
        if value == query_norm:
            rank = 0
        elif value.startswith(query_norm):
            rank = 1
        elif query_norm in value:
            rank = 2
        else:
            continue
        if best is None or rank < best:
            best = rank
    return best


def footer(meta):
    """検索結果の最後に付ける、データの取得日時の一行。"""
    return "データ: %s 取得 / コミット %s（出典: umasim、AGPL-3.0）" % (
        meta.get("fetched_at") or "不明", (meta.get("commit") or "不明")[:7])


# ---------------------------------------------------------------------------
# 検索
# ---------------------------------------------------------------------------

def search_skills(skills, query, rarity=None):
    """スキルを名前（と持ち主）で引く。一致の強い順、同じなら元の順。"""
    q = normalize(query)
    hits = []
    for order, skill in enumerate(skills):
        if rarity and skill["rarity"] != rarity:
            continue
        rank = match_rank(q, skill["name"])
        if rank is None:
            # 名前に当たらなければ持ち主（固有スキルのキャラ名）に当たるものを後ろに並べる
            holder_rank = match_rank(q, skill.get("holder") or "")
            if holder_rank is None:
                continue
            rank = 10 + holder_rank
        hits.append((rank, order, skill))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]


def search_cards(cards, query, card_type=None, rarity_label=None):
    """サポカをカード名・キャラ名で引く。"""
    q = normalize(query)
    hits = []
    for order, card in enumerate(cards):
        if card_type and card["type"] != card_type:
            continue
        if rarity_label and card["rarity_label"] != rarity_label:
            continue
        rank = match_rank(q, card["name"], card["chara"])
        if rank is None:
            continue
        hits.append((rank, order, card))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]


def search_charas(outfits, query):
    """育成ウマ娘を衣装つきの名前・キャラ名で引く。"""
    q = normalize(query)
    hits = []
    for order, outfit in enumerate(outfits):
        rank = match_rank(q, outfit["name"], outfit["chara_name"])
        if rank is None:
            continue
        hits.append((rank, order, outfit))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]


def cards_with_skill(cards, query):
    """そのスキルをヒントに持つサポカと凸を探す。

    スキル名が完全に一致するものがあればそれだけ、無ければ名前の一部が合うものすべてを対象にする。
    戻り値は [{"card": カード, "skill": スキル名, "limit_breaks": [凸...]}]（カードごと・スキルごと）。
    """
    q = normalize(query)
    names = []
    for card in cards:
        for level in card["levels"]:
            for skill in level["hint_skills"]:
                if skill not in names:
                    names.append(skill)
    exact = [n for n in names if normalize(n) == q]
    targets = exact or [n for n in names if q in normalize(n)]
    results = []
    for card in cards:
        for skill in targets:
            lbs = [l["limit_break"] for l in card["levels"] if skill in l["hint_skills"]]
            if lbs:
                results.append({"card": card, "skill": skill, "limit_breaks": lbs})
    return results


# ---------------------------------------------------------------------------
# 表示
# ---------------------------------------------------------------------------

def _truncate_note(total, shown, limit):
    """表示件数の上限で切ったときの案内。切っていなければ空文字。"""
    if total > shown:
        return "（%d 件中 %d 件を表示。--limit で増やせます。条件を足して絞るほうがおすすめです）" % (total, shown)
    return ""


def render_skills(hits, limit, detail):
    """スキルの検索結果を表の文字列にする。"""
    shown = hits[:limit]
    rows = [[s["id"], s["name"], s["rarity_ja"], "" if s["sp"] is None else s["sp"], s["type"], s.get("holder") or ""] for s in shown]
    out = [format_table(["ID", "名前", "区分", "必要Pt", "種類", "持ち主"], rows)]
    if detail or len(shown) == 1:
        for s in shown:
            out.append("")
            out.append("■ %s（%s%s）" % (s["name"], s["rarity_ja"], "" if s["sp"] is None else "・必要Pt %s" % s["sp"]))
            out.append("  効果: %s" % (s["effect_text"] or "（記載なし）"))
            for text in s["condition_texts"]:
                out.append("  条件: %s" % text)
            for text in s["notes"]:
                out.append("  補足: %s" % text)
    note = _truncate_note(len(hits), len(shown), limit)
    if note:
        out.append("")
        out.append(note)
    return "\n".join(out)


def _pick_level(card, limit_break):
    """カードの levels から指定の凸を返す（None なら最大の凸）。無ければ None。"""
    if limit_break is None:
        return card["levels"][-1] if card["levels"] else None
    for level in card["levels"]:
        if level["limit_break"] == limit_break:
            return level
    return None


def render_cards(hits, limit, detail, limit_break):
    """サポカの検索結果を表の文字列にする。"""
    shown = hits[:limit]
    rows = []
    for c in shown:
        level = _pick_level(c, None)
        rows.append([c["id"], c["name"], c["type"], c["rarity_label"], len(level["hint_skills"]) if level else 0])
    out = [format_table(["ID", "名前", "タイプ", "レア", "ヒントスキル数"], rows)]
    if detail or len(shown) == 1:
        for c in shown:
            level = _pick_level(c, limit_break)
            out.append("")
            if level is None:
                out.append("■ %s: 凸 %s のデータはありません" % (c["name"], limit_break))
                continue
            out.append("■ %s（%s・%s・%d凸・最大Lv%d）" % (c["name"], c["rarity_label"], c["type"], level["limit_break"], level["max_level"]))
            out.append("  ヒントスキル: %s" % (", ".join(level["hint_skills"]) or "なし"))
            hint_status = ", ".join("%s+%d" % (k, v) for k, v in level["hint_status"].items())
            out.append("  ヒントで上がるステータス・Pt: %s" % (hint_status or "なし"))
            base = ["%s %d" % (SUPPORT_FIELD_JA[k], v) for k, v in level["status"].items() if v]
            out.append("  ボーナス（基本）: %s" % (", ".join(base) or "なし"))
            unique = ["%s %d" % (SUPPORT_FIELD_JA[k], v) for k, v in level["unique"].items() if v]
            if unique:
                out.append("  ボーナス（固有欄）: %s" % ", ".join(unique))
            if level["special_unique"]:
                out.append("  固有効果（数字のまま。意味は未確認）: %s" % json.dumps(level["special_unique"], ensure_ascii=False))
    note = _truncate_note(len(hits), len(shown), limit)
    if note:
        out.append("")
        out.append(note)
    return "\n".join(out)


def _pick_variant(outfit, rarity, rank):
    """衣装の variants から指定のレアリティ・ランクを返す（None なら最大）。無ければ None。"""
    candidates = [v for v in outfit["variants"] if (rarity is None or v["rarity"] == rarity) and (rank is None or v["rank"] == rank)]
    if not candidates:
        return None
    return max(candidates, key=lambda v: (v["rarity"], v["rank"]))


def render_charas(hits, limit, detail, rarity, rank):
    """育成ウマ娘の検索結果を表の文字列にする。"""
    shown = hits[:limit]
    rows = []
    for o in shown:
        rarities = sorted(set(v["rarity"] for v in o["variants"]))
        rows.append([o["id"], o["name"], o["chara_name"], compress_ranges(rarities)])
    out = [format_table(["ID", "名前", "ウマ娘", "レアリティ"], rows)]
    if detail or len(shown) == 1:
        for o in shown:
            variant = _pick_variant(o, rarity, rank)
            out.append("")
            if variant is None:
                out.append("■ %s: 指定のレアリティ・ランクのデータはありません" % o["name"])
                continue
            out.append("■ %s（レアリティ %d・ランク %d）" % (o["name"], variant["rarity"], variant["rank"]))
            out.append("  初期ステータス: %s" % ", ".join("%s %d" % (STATUS_JA[k], v) for k, v in variant["initial_status"].items()))
            out.append("  成長率ボーナス(%%): %s" % ", ".join("%s %d" % (STATUS_JA[k], v) for k, v in variant["growth"].items()))
            out.append("  所持スキル: %s" % (", ".join(variant["skills"]) or "なし"))
    note = _truncate_note(len(hits), len(shown), limit)
    if note:
        out.append("")
        out.append(note)
    return "\n".join(out)


def render_cards_with(results, limit):
    """cards-with の結果を表の文字列にする。"""
    shown = results[:limit]
    rows = []
    for r in shown:
        c = r["card"]
        rows.append([c["id"], c["name"], c["type"], c["rarity_label"], r["skill"], compress_ranges(r["limit_breaks"])])
    out = [format_table(["ID", "サポカ", "タイプ", "レア", "ヒントスキル", "持つ凸"], rows)]
    note = _truncate_note(len(results), len(shown), limit)
    if note:
        out.append("")
        out.append(note)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# コマンドの入口
# ---------------------------------------------------------------------------

def _emit(text_or_obj, as_json):
    """--json のときは JSON、そうでなければ文字列をそのまま標準出力に書く。"""
    if as_json:
        print(json.dumps(text_or_obj, ensure_ascii=False, indent=2))
    else:
        print(text_or_obj)


def cmd_search(root, args):
    """search サブコマンド（skill / card / chara）。"""
    data = load_converted(root)
    meta = data["meta"]
    query = " ".join(args.query)
    kind = args.kind
    if kind == "skill":
        rarity = SKILL_RARITY_ALIAS.get(args.rarity, args.rarity) if args.rarity else None
        if rarity and rarity not in SKILL_RARITY_JA:
            raise DataError("--rarity は %s のどれかで指定してください。" % " / ".join(list(SKILL_RARITY_JA) + list(SKILL_RARITY_ALIAS)))
        hits = search_skills(data["skills"], query, rarity)
        if args.json:
            _emit(hits[:args.limit], True)
            return
        if not hits:
            print("「%s」に合うスキルはありません。名前の一部を短くして試してください。" % query)
            return
        print(render_skills(hits, args.limit, args.detail))
    elif kind == "card":
        if args.type and args.type not in CARD_TYPES:
            raise DataError("--type は %s のどれかで指定してください。" % " / ".join(CARD_TYPES))
        label = args.rarity.upper() if args.rarity else None
        if label and label not in ("R", "SR", "SSR"):
            raise DataError("--rarity は R / SR / SSR のどれかで指定してください。")
        hits = search_cards(data["cards"], query, args.type, label)
        if args.json:
            _emit(hits[:args.limit], True)
            return
        if not hits:
            print("「%s」に合うサポカはありません。名前の一部を短くして試してください。" % query)
            return
        print(render_cards(hits, args.limit, args.detail, args.lb))
    else:
        hits = search_charas(data["charas"], query)
        if args.json:
            _emit(hits[:args.limit], True)
            return
        if not hits:
            print("「%s」に合う育成ウマ娘はありません。名前の一部を短くして試してください。" % query)
            return
        print(render_charas(hits, args.limit, args.detail, args.rarity, args.rank))
    print()
    print(footer(meta))


def cmd_cards_with(root, args):
    """cards-with サブコマンド。"""
    data = load_converted(root)
    query = " ".join(args.query)
    results = cards_with_skill(data["cards"], query)
    if args.json:
        _emit([{"card_id": r["card"]["id"], "card_name": r["card"]["name"], "type": r["card"]["type"],
                "rarity": r["card"]["rarity_label"], "skill": r["skill"], "limit_breaks": r["limit_breaks"]}
               for r in results[:args.limit]], True)
        return
    if not results:
        print("「%s」をヒントに持つサポカは見つかりませんでした。スキル名は search skill で確かめられます。" % query)
        return
    print(render_cards_with(results, args.limit))
    print()
    print("注意: サポカの「スキル」欄の一覧です。練習で出るヒントのほかにイベントで得るスキルが混ざるかは未確認です。")
    print(footer(data["meta"]))


class JaFormatter(argparse.HelpFormatter):
    """ヘルプの「usage:」を日本語にする。"""

    def add_usage(self, usage, actions, groups, prefix=None):
        if prefix is None:
            prefix = "使い方: "
        return super(JaFormatter, self).add_usage(usage, actions, groups, prefix)


class JaParser(argparse.ArgumentParser):
    """エラーの出し方を日本語にする ArgumentParser。"""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("formatter_class", JaFormatter)
        kwargs["add_help"] = False
        super(JaParser, self).__init__(*args, **kwargs)
        self.add_argument("-h", "--help", action="help", help="このヘルプを表示して終わる")
        # 見出しも日本語にする（内部の属性だが、3.9 以降で変わっていない）
        try:
            self._positionals.title = "引数"
            self._optionals.title = "オプション"
        except AttributeError:
            pass

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("エラー: 引数が正しくありません（%s）。-h で使い方を見られます。\n" % message)
        sys.exit(2)


def build_parser():
    """コマンドラインの定義を作る。"""
    parser = JaParser(
        prog="uma_data.py",
        description="umasim のデータを手元に取ってきて、変換・検索します。",
        epilog="例: python scripts/uma_data.py fetch → convert → search skill 末脚",
    )
    sub = parser.add_subparsers(dest="command", metavar="コマンド", parser_class=JaParser)
    sub.required = True

    sub.add_parser("fetch", help="umasim のデータを GitHub から取ってくる（更新したいときだけ）")
    sub.add_parser("convert", help="取ってきたデータを扱いやすい JSON に変換する")

    search = sub.add_parser("search", help="変換済みデータを引く（skill / card / chara）")
    kinds = search.add_subparsers(dest="kind", metavar="種類", parser_class=JaParser)
    kinds.required = True

    def common(p):
        """検索コマンド共通のオプション。"""
        p.add_argument("query", nargs="+", help="名前の一部（全角・半角や大小文字は区別しない）")
        p.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="表示する件数の上限（既定 %d）" % DEFAULT_LIMIT)
        p.add_argument("--detail", action="store_true", help="1件ごとの詳しい内容も出す（1件だけ当たったときは自動）")
        p.add_argument("--json", action="store_true", help="表の代わりに JSON で出す")

    p_skill = kinds.add_parser("skill", help="スキルを名前で引く")
    common(p_skill)
    p_skill.add_argument("--rarity", help="区分で絞る: normal rare unique inherit evo minus scenario special（白・金・固有・継承・進化も可）")

    p_card = kinds.add_parser("card", help="サポカをカード名・キャラ名で引く")
    common(p_card)
    p_card.add_argument("--type", help="タイプで絞る: " + " ".join(CARD_TYPES))
    p_card.add_argument("--rarity", help="レア度で絞る: R SR SSR")
    p_card.add_argument("--lb", type=int, help="詳細で出す凸の数（0〜4。既定は最大の凸）")

    p_chara = kinds.add_parser("chara", help="育成ウマ娘を名前で引く")
    common(p_chara)
    p_chara.add_argument("--rarity", type=int, help="詳細で出すレアリティ（既定は最大）")
    p_chara.add_argument("--rank", type=int, help="詳細で出すランク（既定は最大）")

    p_with = sub.add_parser("cards-with", help="そのスキルをヒントに持つサポカと凸を引く")
    p_with.add_argument("query", nargs="+", help="スキル名（完全に一致するものがあればそれだけ、無ければ一部一致）")
    p_with.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="表示する件数の上限（既定 %d）" % DEFAULT_LIMIT)
    p_with.add_argument("--json", action="store_true", help="表の代わりに JSON で出す")
    return parser


def setup_output():
    """Windows のコンソール（cp932）でも日本語が化けないよう、出力を UTF-8 にする。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。データの問題は日本語で知らせて 1 を返す。"""
    setup_output()
    args = build_parser().parse_args(argv)
    root = root or default_root()
    try:
        if args.command == "fetch":
            cmd_fetch(root)
        elif args.command == "convert":
            cmd_convert(root)
        elif args.command == "search":
            cmd_search(root, args)
        else:
            cmd_cards_with(root, args)
    except DataError as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
