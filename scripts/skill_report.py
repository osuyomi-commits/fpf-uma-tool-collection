#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全スキルの点数が読める型 A の HTML のページを作る（skill-strength スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/skill_report.py records/<レギュレーション>
        [--candidates <候補の表.csv か .json>]   段階0の一覧（必要 SP と区分を表に足す。skill_loop.py の入力と同じ形）
        [--file <CSV>]...                        読む記録を直接指定する（段階1の *_umasim.csv と *_組の中の点数_umasim.csv）
        [--use <使う点.json>]                    本人と決めた使う点（既定は records/<レギュレーション>/skill-strength/使う点.json があればそれ）
        [--title <人が読むレギュレーション名>]   題名のかっこの中（例「2027年1月 チャンミ」。既定はフォルダの名前）
        [--date YYYY-MM-DD]                      ファイル名の日付（既定は今日）
        [--out <HTML のパス>]                    書く場所（既定は records/<レギュレーション>/reports/<日付>_skill-strength_<コース>.html）

読む記録（records/<レギュレーション>/skill-strength/）:
    - 段階1: <コース>_<脚質>_umasim.csv（列は スキル名・短縮秒数・CI95下・CI95上・発動率・条件・入力の前提・データ・日付。
      古い記録は「条件」列が無い）。<コース>_<脚質>_固有と進化_umasim.csv などの別の記録は、--file で指定しない限り読まない。
      脚質ごとに、飾りの無い名前の 1 つを使う（無ければ、衣装名の飾りつき［Natural Brilliance］キャラ名 の記録が 1 つだけのとき、
      それも無ければ、ほかに候補が 1 つだけのとき）。同じ脚質に同じ種類の記録が本当に複数あるときだけ止まる（その場合は --file）。
    - 段階2: <コース>_<脚質>[_<育成ウマ娘>]_組の中の点数_umasim.csv（先頭に「回」「区分」列。区分は組の中／組の外）。あれば回を選べる。
    - 適性: <コース>_<脚質>_適性.csv（列は 適性・今の想定・上げた先（下げたときは下げた先）・測った秒数・CI95下・CI95上・測り方 …）。あればタブを出す。
    - ステータス価値: <コース>_<脚質>_ステータス価値.csv（列は ステータス・今の想定・伸ばす量・測った秒数・CI95下・CI95上・測り方 …）。
    - 使う点: 使う点.json（形は .claude/skills/skill-strength/SKILL.md の「使う点.json の形」）。使う点・直した理由を欄に入れる。

ページ（型 A。見本は docs/report-templates/A_skill-strength.html。1 つの HTML で完結し、外のファイル・サイトを読み込まない）:
    - 見出しの帯・前提の帯・開閉できる「測り方の前提」（前提・点数の意味・CI95 の読み方・読むときの注意）。
    - 使う点の帯（直した本数・「使う点を書き出す」＝JSON をクリップボードへ・「AI の点を読み込む」）。
    - 脚質ごとに、速さ／回復／適性／ステータス価値のタブ（記録のあるものだけ）。スキルの表は使う点の大きい順で、
      名前で探す・列で並べ替え・区分で絞り込み・直した点だけ・回の選択つき。「どれが強い」「おすすめ」は書かない。

決まり:
    - ゲームの数値・式は書かない。記録の値を並べ、記録の列から読める印だけを付ける。
    - 記録の「条件」列の長い説明（条件と効果を並べたもの）と、適性・ステータス価値の「測り方」（道具の出力のメモ）は表に出さない
      （印の「満たせる」「満たしにくい」だけ残す。記録の CSV には残り、使う点.json の書き出しにも測り方は入る）。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import csv
import html
import io
import json
import os
import re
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

# 単騎では得が測れないスキル＝横移動のスキル（SKILL.md「守ること」）
SOLO_UNMEASURABLE = ("危険回避", "シックスセンス", "レーンの魔術師", "臨機応変")

# 表の行の列（この順。JS 側の添字と対応する。0〜9 は前の版と同じ並び）
COLUMNS = ("スキル", "点数（秒）", "CI95下", "CI95上", "発動率", "必要 SP", "区分", "組", "条件の印", "メモ",
           "使う点", "直したか", "直した理由", "速さ／回復", "スタミナごとの秒数", "使う点のスタミナ")

KIND_INHERIT = "継承固有"
KIND_NONE = "未区分"

SECTION_SPEED = "速さ"
SECTION_HEAL = "回復"

# 使う点.json の形の名前（SKILL.md「使う点.json の形」）
USE_FORMAT = "fpf-use-points/1"
USE_FILE_NAME = "使う点.json"

# 適性・ステータス価値の記録の列
APTITUDE_COLUMNS = ("適性", "今の想定", "上げた先", "測った秒数", "CI95下", "CI95上")
STATUS_COLUMNS = ("ステータス", "今の想定", "伸ばす量", "測った秒数", "CI95下", "CI95上")

# 段階0の一覧が無いときに、umasim のデータのレア度から付ける区分（2026-12-17。表がほとんど「未区分」になるのを避ける）
RARITY_KIND = {"normal": "白", "rare": "金", "evo": "進化", "unique": "固有", "minus": "マイナス",
               "scenario": "シナリオ", "special": "special"}
_RARITY_MAP = {}  # 正規化した名前 → 区分。make_report が uma_data の変換済みデータから埋める（無ければ空のまま）
_TYPE_MAP = {}  # 正規化した名前 → データの効果の種類（heal なら回復のタブ）。make_report が埋める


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
    text = unicodedata.normalize("NFKC", str(value if value is not None else "")).strip().replace("−", "-")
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


def read_table(path, required):
    """適性・ステータス価値の記録を読む（必要な列が無ければ止める）。"""
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames or []
    missing = [c for c in required if c not in fields]
    if missing:
        raise ReportError("%s に必要な列がありません: %s（見出しは %s）" % (os.path.basename(path), "・".join(missing), "・".join(fields)))
    return rows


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


def is_outfit_label(rest):
    """ファイル名の残りの語が、衣装名の飾りつきのキャラ名（[Natural Brilliance]サトノダイヤモンド など）1 語かどうか。"""
    return len(rest) == 1 and re.match(r"^[\[［【].+[\]］】].+", rest[0]) is not None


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
            named = [(rest, p) for rest, p in cands if rest and not any(t in ("固有と進化",) for t in rest)]
            # 衣装名の飾りつき（[Natural Brilliance]サトノダイヤモンド など）は、育成ウマ娘の記録として 1 つに見分ける。
            # 同じ脚質に飾りつきの記録がちょうど 1 つあるときはそれを使い、ほかの名前つきの記録があっても止めない
            dressed = [(rest, p) for rest, p in named if is_outfit_label(rest)]
            if len(dressed) == 1:
                named = dressed
            if len(named) == 1:
                chosen1[style] = named[0][1]
            elif len(named) > 1:
                raise ReportError("%s の段階1の記録が複数あります（%s）。--file で読むものを指定してください"
                                  % (style, "、".join(os.path.basename(p) for _rest, p in named)))
        rcands = rounds.get(style, [])
        if rcands:
            rest1 = next((rest for rest, p in stage1.get(style, []) if p == chosen1.get(style)), None)
            same = [p for rest, p in rcands if rest == rest1]
            chosen2[style] = (same or [p for rest, p in rcands])[0]
    return chosen1, chosen2


def discover_extra(skill_dir, course):
    """適性・ステータス価値の記録（<コース>_<脚質>_適性.csv・_ステータス価値.csv）を脚質ごとに探す。"""
    found = {}
    if not os.path.isdir(skill_dir):
        return found
    for style in STYLES:
        for key, word in (("aptitude", "適性"), ("status", "ステータス価値")):
            path = os.path.join(skill_dir, "%s_%s_%s.csv" % (course, style, word))
            if os.path.exists(path):
                found.setdefault(style, {})[key] = path
    return found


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
    # 2026-12-19: 発動の判定（skill_activate_adjustment）と分位の割り当て方（quantile_mode）も読む（前の記録には quantile_mode が無い）
    info = {k: cond.get(k) for k in ("seeds", "quantiles", "fixed_position_runs", "hp_consumption",
                                     "skill_activate_adjustment", "quantile_mode") if cond.get(k) is not None}
    results = data.get("results") or []
    if results and isinstance(results[0], dict) and results[0].get("n") is not None:
        info["n_example"] = results[0]["n"]
    return info or None


def load_use_points(path):
    """使う点.json を読み、脚質 → {"skills"/"aptitude"/"status_value": {正規化した名前: 項目}} にする。無ければ空。"""
    if not path or not os.path.exists(path):
        return {}
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ReportError("使う点のファイルが JSON として読めません: %s（%s）" % (path, e))
    fmt = str((data or {}).get("format") or "")
    if not fmt.startswith("fpf-use-points/"):
        raise ReportError("使う点のファイルの形が違います（format が %s）: %s。skill-strength の「使う点.json の形」に合わせてください"
                          % (fmt or "無し", path))
    out = {}
    for st in data.get("styles") or []:
        style = st.get("style")
        if not style:
            continue
        entry = {}
        for key in ("skills", "aptitude", "status_value"):
            entry[key] = dict((norm(e.get("name")), e) for e in (st.get(key) or []) if isinstance(e, dict) and e.get("name"))
        out[style] = entry
    return out


# ---------------------------------------------------------------------------
# 行の印とメモ
# ---------------------------------------------------------------------------

def strip_inherit(name):
    """「（継承）」を外した名前（正規化済み）。"""
    base = norm(name)
    for suffix in ("（継承）", "(継承)"):
        if base.endswith(norm(suffix)):
            base = base[:-len(norm(suffix))]
    return base


def is_solo_unmeasurable(name):
    """単騎では得が測れないスキル（横移動のスキル）か。"""
    base = strip_inherit(name)
    return any(base.startswith(norm(n)) for n in SOLO_UNMEASURABLE)


def section_of(name):
    """速さ／回復のどちらのタブに置くか（データの効果の種類が heal なら回復）。"""
    return SECTION_HEAL if _TYPE_MAP.get(strip_inherit(name)) == "heal" else SECTION_SPEED


def short_cond(text):
    """記録の「条件」列を、表に出す短い印にする（2026-12-20）。
    「満たせる（本人の想定 地点 …）: 「順位率40以上…」、加速4000、持続1.5」のような、条件と効果を並べた長い説明は出さない。
    印（満たせる・満たしにくい・この場面はコースに無い）と、かっこの中に「境目」があればそれだけ残す。"""
    text = (text or "").strip()
    if not text:
        return ""
    head, sep, rest = text.partition("（")
    if sep and ("）:" in rest or "）：" in rest):  # 印（本人の想定 …）: 条件と効果 の形
        detail = rest.split("）", 1)[0]
        return head.strip() + ("（境目）" if "境目" in detail else "")
    return text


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


def is_edited(measured, use, flag=None):
    """使う点を直したか。ファイルに edited があればそれ、無ければ測った秒数と違うか。"""
    if isinstance(flag, bool):
        return flag
    if measured is None or use is None:
        return measured != use
    return abs(measured - use) > 1e-9


def build_rows(rows, cand_map, fields, group_from_csv=False, use_map=None):
    """CSV の行を表の行（COLUMNS の順の配列）にする。

    use_map（正規化した名前 → 使う点.json の項目）を渡したときは段階1の表で、使う点・直したか・理由を入れる。
    並びは使う点の大きい順。ただし「満たしにくい」印で使う点をまだ直していないものは後ろ。
    """
    out = []
    for r in rows:
        name = (r.get("スキル名") or "").strip()
        if not name:
            continue
        score, lo, hi = to_float(r.get("短縮秒数")), to_float(r.get("CI95下")), to_float(r.get("CI95上"))
        rate = to_float(r.get("発動率"))
        kind, sp = classify(name, cand_map)
        group = (r.get("区分") or "").strip() if group_from_csv else ""
        cond = short_cond(r.get("条件")) if "条件" in fields else ""
        notes = row_memo(name, score, lo, hi, rate)
        mark = cond
        if is_solo_unmeasurable(name) and "単騎では得が測れない" not in mark:  # 記録の条件列に書いてあれば二重にしない
            mark = (mark + "；" if mark else "") + "単騎では得が測れない"
        use, edited, reason, section, by_stamina, stamina_for_use = None, False, "", section_of(name), None, None
        if use_map is not None:
            e = use_map.get(norm(name))
            use = score
            if e is not None:
                use = to_float(e.get("use")) if e.get("use") is not None else None
                edited = is_edited(score, use, e.get("edited"))
                reason = str(e.get("reason") or "") if edited else ""
                if e.get("section") in (SECTION_SPEED, SECTION_HEAL):
                    section = e["section"]
                if isinstance(e.get("by_stamina"), dict):
                    by_stamina = dict((str(k), to_float(v)) for k, v in e["by_stamina"].items())
                stamina_for_use = to_float(e.get("stamina_for_use"))
        out.append([name, score, lo, hi, rate, sp, kind, group, mark, "。".join(notes),
                    use, edited, reason, section, by_stamina, stamina_for_use])

    def key(row):
        value = row[10] if use_map is not None else row[1]
        hard = 1 if row[8].startswith("満たしにくい") and not row[11] else 0
        return (hard, -(value if value is not None else float("-inf")))
    out.sort(key=key)
    return out


APTITUDE_GRADES = "GFEDCBAS"


def _is_downgrade(current, to):
    """適性を今の想定より下げた行か（距離は S が既定の想定なので、S→A のように下げて測る）。"""
    c, t = (current or "").strip().upper(), (to or "").strip().upper()
    return len(c) == 1 and len(t) == 1 and c in APTITUDE_GRADES and t in APTITUDE_GRADES and \
        APTITUDE_GRADES.index(t) < APTITUDE_GRADES.index(c)


def _as_delay(item):
    """下げた行の測った秒数は「遅れる秒数」（正）で持つ。道具の mean_seconds は縮む秒数なので、負で来たら符号を反転する。"""
    m, lo, hi = item.get("measured"), item.get("lo"), item.get("hi")
    if m is not None and m < 0:
        item["measured"] = -m
        item["lo"], item["hi"] = (-hi if hi is not None else None), (-lo if lo is not None else None)


def build_extra(path, kind, use_entries):
    """適性・ステータス価値の行（dict）。記録の CSV（あれば）と使う点.json の項目を合わせる。"""
    items, seen = [], set()
    if path:
        required = APTITUDE_COLUMNS if kind == "aptitude" else STATUS_COLUMNS
        for r in read_table(path, required):
            name = (r.get(required[0]) or "").strip()
            if not name:
                continue
            item = {"name": name, "current": (r.get("今の想定") or "").strip(),
                    "measured": to_float(r.get("測った秒数")), "lo": to_float(r.get("CI95下")), "hi": to_float(r.get("CI95上")),
                    "method": (r.get("測り方") or "").strip()}
            if kind == "aptitude":
                item["to"] = (r.get("上げた先") or "").strip()
            else:
                item["step"] = to_float(r.get("伸ばす量"))
            items.append(item)
            seen.add(norm(name))
    # 記録に無く、使う点.json にだけある項目（測った値は使う点.json のもの）
    for key, e in (use_entries or {}).items():
        if key in seen:
            continue
        ci = e.get("ci95") or [None, None]
        item = {"name": e.get("name"), "current": e.get("current"), "measured": to_float(e.get("measured")),
                "lo": to_float(ci[0]) if len(ci) > 0 else None, "hi": to_float(ci[1]) if len(ci) > 1 else None,
                "method": str(e.get("method") or "")}
        if kind == "aptitude":
            item["to"] = e.get("to") or ""
        else:
            item["step"] = to_float(e.get("step"))
        items.append(item)
    for item in items:
        if kind == "aptitude" and _is_downgrade(item.get("current"), item.get("to")):
            _as_delay(item)
        e = (use_entries or {}).get(norm(item["name"]))
        use = item["measured"]
        edited, reason = False, ""
        if e is not None:
            use = to_float(e.get("use")) if e.get("use") is not None else None
            edited = is_edited(item["measured"], use, e.get("edited"))
            reason = str(e.get("reason") or "") if edited else ""
        item.update({"use": use, "edited": edited, "reason": reason})
    return items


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

def load_style_data(chosen1, chosen2, cand_map, use_points=None, extra=None, reg_dir=None):
    """脚質ごとの表データ・前提・記録のパスをまとめる。"""
    use_points = use_points or {}
    extra = extra or {}
    styles = {}
    for style in STYLES:
        ex = extra.get(style, {})
        up = use_points.get(style, {})
        if style not in chosen1 and style not in chosen2 and not ex and not (up.get("aptitude") or up.get("status_value")):
            continue
        entry = {"style": style, "views": [], "premise": [], "tool": "", "dates": [], "files": [], "run_info": None}
        if style in chosen1:
            rows, fields = read_csv_rows(chosen1[style])
            if not rows:
                raise ReportError("%s に行がありません" % os.path.basename(chosen1[style]))
            entry["views"].append({"id": "s1", "label": "段階1（単独の点数）",
                                   "rows": build_rows(rows, cand_map, fields, use_map=up.get("skills", {}))})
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
        entry["aptitude"] = build_extra(ex.get("aptitude"), "aptitude", up.get("aptitude"))
        entry["status"] = build_extra(ex.get("status"), "status", up.get("status_value"))
        entry["files"].extend(p for p in (ex.get("aptitude"), ex.get("status")) if p)
        # 書き出しの source（レギュレーションのフォルダからの相対パス）
        entry["source"] = [os.path.relpath(p, reg_dir).replace(os.sep, "/") if reg_dir else os.path.basename(p) for p in entry["files"]]
        # 回復のスタミナの値（使う点.json の by_stamina があるときだけ列を出す）
        keys = set()
        for v in entry["views"][:1]:
            for r in v["rows"]:
                if r[13] == SECTION_HEAL and r[14]:
                    keys.update(r[14].keys())
        entry["stamina_keys"] = sorted(keys, key=lambda k: (to_float(k) is None, to_float(k) or 0, k))
        # 既定の表示: 段階1（使う点の欄がある表。2026-12-19 の型 A から。前は最後の回）
        entry["default_view"] = entry["views"][0]["id"] if entry["views"] else ""
        styles[style] = entry
    if not styles:
        raise ReportError("読める記録がありません。skill-strength/ に <コース>_<脚質>_umasim.csv があるか確かめてください")
    return styles


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

# 見た目は型 A の見本（docs/report-templates/A_skill-strength.html）と同じ「記録紙」の系統
CSS = """
body{margin:0;background:#eceef1}
.page{font-family:'BIZ UDPGothic','Yu Gothic UI','Meiryo',sans-serif;color:#1b1f24;padding:32px 20px;box-sizing:border-box}
.paper{max-width:1120px;margin:0 auto;background:#fff;border:1px solid #d9dde2;border-radius:6px;padding:32px 36px;box-sizing:border-box;display:flex;flex-direction:column;gap:24px}
.head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:flex-end;border-bottom:2px solid #1b1f24;padding-bottom:14px}
h1{margin:0;font-size:28px;line-height:1.3}
h2{margin:0;font-size:18px}
.sub{font-size:12px;color:#5b6470}
.dim{color:#8a929c}
.strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid #d9dde2;border-radius:4px;font-size:13px}
.strip>div{padding:10px 14px;border-right:1px solid #e3e6ea}
.strip>div:last-child{border-right:none}
.strip .lab{font-size:11px;color:#5b6470}
.strip .val{margin-top:3px}
details.pre{border:1px solid #d9dde2;border-radius:4px;padding:10px 16px;font-size:13px;line-height:1.8;color:#3b424b}
details.pre summary{cursor:pointer;font-size:14px;color:#1b1f24}
details.pre h3{font-size:13px;margin:12px 0 2px;color:#1b1f24}
details.pre ul{margin:2px 0;padding-left:1.3em}
.premise-list{columns:2;column-gap:28px}
.usebar{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:20px;align-items:center;border:1px solid #d9dde2;border-radius:4px;padding:14px 16px;background:#f7f8fa}
.usebar .steps{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:12px;color:#5b6470;margin-top:6px}
.btn{height:38px;padding:0 14px;border:1px solid #b9c0c8;border-radius:4px;background:#fff;font:inherit;font-size:13px;color:#1b1f24;cursor:pointer}
.btn.dark{background:#1b1f24;color:#fff;border-color:#1b1f24}
.io{border:1px solid #d9dde2;border-radius:4px;padding:12px 16px;display:flex;flex-direction:column;gap:8px}
.io textarea{width:100%;box-sizing:border-box;font-family:Consolas,'BIZ UDGothic',monospace;font-size:12px;border:1px solid #b9c0c8;border-radius:4px;padding:8px}
.seg{display:flex;border:1px solid #b9c0c8;border-radius:4px;overflow:hidden;width:max-content}
.seg button{height:36px;padding:0 14px;border:none;border-left:1px solid #b9c0c8;background:#fff;font:inherit;font-size:13px;cursor:pointer;color:#1b1f24}
.seg button:first-child{border-left:none}
.seg button[aria-pressed="true"]{background:#1b1f24;color:#fff}
.tabs{display:flex;gap:0;border-bottom:1px solid #cfd4da;margin-top:8px}
.tab{height:42px;padding:0 18px;border:none;border-bottom:3px solid transparent;background:none;font:inherit;font-size:14px;color:#5b6470;cursor:pointer}
.tab[aria-selected="true"]{border-bottom-color:#1b1f24;font-weight:700;color:#1b1f24}
.sec{display:flex;flex-direction:column;gap:10px;margin-top:16px}
.controls{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center;font-size:13px}
.controls input[type=search]{width:220px;height:38px;box-sizing:border-box;border:1px solid #b9c0c8;border-radius:4px;padding:0 12px;font:inherit;font-size:14px}
.controls select{height:36px;border:1px solid #b9c0c8;border-radius:4px;font:inherit;font-size:13px;background:#fff;color:#1b1f24}
.controls label{color:#5b6470}
.count{margin-left:auto;font-size:12px;color:#5b6470}
.lead{font-size:14px;line-height:1.7;color:#3b424b}
.table-wrap{overflow-x:auto}
.t{width:100%;border-collapse:separate;border-spacing:0;font-size:14px}
.t th,.t td{padding:9px 10px;border-bottom:1px solid #e3e6ea;text-align:left;vertical-align:middle}
.t thead th{font-size:12px;color:#5b6470;font-weight:700;background:#f7f8fa;border-bottom:1px solid #cfd4da;vertical-align:bottom;position:sticky;top:0;z-index:1}
.t thead th.sortable{cursor:pointer;user-select:none}
.t tbody tr:last-child td,.t tbody tr:last-child th{border-bottom:none}
.t .num,.num{text-align:right;font-variant-numeric:tabular-nums}
.t tbody th{font-weight:700}
.t td.neg{color:#9b4a45}
.k{font-size:12px}
.ci{display:block;font-size:11px;color:#5b6470;font-variant-numeric:tabular-nums;font-weight:400;margin-top:3px;line-height:1.3}
.cond{font-size:11px;color:#5b6470;font-weight:400;margin-top:2px}
.cond.warn{color:#8a4b00}
.in{width:70px;height:32px;box-sizing:border-box;border:1px solid #b9c0c8;border-radius:4px;padding:0 6px;font:inherit;font-size:14px;text-align:right;font-variant-numeric:tabular-nums;color:#1b1f24;background:#fff}
.in.ed{border:2px solid #c98a2b;background:#fffaf0;font-weight:700}
.why-in{display:block;width:100%;max-width:220px;margin:4px 0 0 auto;box-sizing:border-box;border:none;border-bottom:1px dashed #e0b97a;background:transparent;font:inherit;font-size:11px;color:#8a4b00;text-align:right;line-height:1.4;padding:1px 0}
.foot{border-top:1px solid #e3e6ea;padding-top:14px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;font-size:12px;color:#5b6470;line-height:1.8}
.foot b{color:#1b1f24}
code{background:#f1f3f5;padding:1px 5px;border-radius:3px;font-size:.92em}
[hidden]{display:none !important}
.paper,.paper>*{min-width:0}
details.pre li,details.pre p,.usebar,.foot>div,.lead,.sub,.strip .val{overflow-wrap:anywhere}
.controls>*{min-width:0}
.controls select{max-width:100%}
@media (max-width:720px){
.page{padding:12px 8px}
.paper{padding:18px 14px;gap:18px}
h1{font-size:22px}
.strip{grid-template-columns:minmax(0,1fr)}
.strip>div{border-right:none;border-bottom:1px solid #e3e6ea}
.strip>div:last-child{border-bottom:none}
.premise-list{columns:1}
.usebar{grid-template-columns:minmax(0,1fr)}
.foot{grid-template-columns:minmax(0,1fr)}
.tabs{flex-wrap:wrap}
.tab{padding:0 12px}
.controls input[type=search]{width:100%}
.count{margin-left:0}
.why-in{max-width:100%}
}
"""

JS = r"""
var SkillReport = (function () {
  'use strict';
  var FORMAT = 'fpf-use-points/1';
  // 行の列: 0 名前 1 測った秒数 2 CI95下 3 CI95上 4 発動率 5 必要SP 6 区分 7 組 8 条件の印 9 メモ
  //         10 使う点 11 直したか 12 直した理由 13 速さ／回復 14 スタミナごとの秒数 15 使う点のスタミナ
  function normText(s) { return String(s == null ? '' : s).normalize('NFKC').toLowerCase().replace(/\s+/g, ''); }
  function num(v) {
    var t = String(v == null ? '' : v).normalize('NFKC').replace('−', '-').trim();
    if (t === '') return null;
    var x = Number(t);
    return isFinite(x) ? x : null;
  }
  function cmp(a, b, dir) {
    var an = (a === null || a === undefined), bn = (b === null || b === undefined);
    if (an && bn) return 0;
    if (an) return 1;
    if (bn) return -1;
    if (typeof a === 'string') return dir * a.localeCompare(b, 'ja');
    return dir * (a - b);
  }
  // st: {q: 検索語, kind: 区分, group: 組, edited: 直した点だけ, section: 速さ／回復, sortCol: 列の番号か null, sortDir: 1 か -1}
  function visibleRows(rows, st) {
    var q = normText(st.q);
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (q && normText(r[0]).indexOf(q) < 0) continue;
      if (st.kind && r[6] !== st.kind) continue;
      if (st.group && r[7] !== st.group) continue;
      if (st.edited && !r[11]) continue;
      if (st.section && r[13] !== st.section) continue;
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
  function f3(v) { return (v === null || v === undefined) ? '—' : v.toFixed(3); }
  function pct(v) { return (v === null || v === undefined) ? '—' : Math.round(v * 100) + '%'; }
  function ciText(lo, hi) { return (lo === null || lo === undefined || hi === null || hi === undefined) ? '' : f3(lo) + '〜' + f3(hi); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  // 測った秒数と同じか（表示が 3 桁なので、0.0005 未満の違いは同じとみなす）
  function sameAs(u, m) {
    if (u === null || m === null || u === undefined || m === undefined) return u === m;
    return Math.abs(u - m) < 0.0005;
  }
  function kindColor(kind) {
    if (!kind) return '';
    if (kind.indexOf('継承') >= 0) return '#2c7a4b';
    if (kind.indexOf('無い') >= 0) return '#2457a6';
    if (kind.indexOf('金') >= 0) return '#7a5a00';
    return '';
  }
  function today() {
    var d = new Date();
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }
  // 行（配列）と適性・ステータス価値（オブジェクト）を同じ形で扱う
  function rowItem(r) {
    return { measured: function () { return r[1]; }, use: function () { return r[10]; }, edited: function () { return !!r[11]; },
             reason: function () { return r[12] || ''; }, set: function (u, e) { r[10] = u; r[11] = e; }, setReason: function (x) { r[12] = x; } };
  }
  function objItem(o) {
    return { measured: function () { return o.measured; }, use: function () { return o.use; }, edited: function () { return !!o.edited; },
             reason: function () { return o.reason || ''; }, set: function (u, e) { o.use = u; o.edited = e; }, setReason: function (x) { o.reason = x; } };
  }
  // 使う点の欄（入力・橙の枠・理由の欄）
  function useCell(item, label, onChange) {
    var td = el('td', 'num');
    var inp = el('input', 'in');
    inp.type = 'text';
    inp.setAttribute('inputmode', 'decimal');
    inp.setAttribute('aria-label', label + 'の使う点');
    var m = item.measured(), u = item.use();
    inp.value = item.edited() ? (u === null || u === undefined ? '' : String(u)) : (m === null || m === undefined ? '' : m.toFixed(3));
    var why = el('input', 'why-in');
    why.placeholder = '直した理由';
    why.setAttribute('aria-label', label + 'を直した理由');
    why.value = item.reason();
    function sync() { var ed = item.edited(); inp.classList.toggle('ed', ed); why.hidden = !ed; }
    inp.addEventListener('input', function () {
      var v = num(inp.value), mm = item.measured();
      if (sameAs(v, mm)) item.set(mm, false); else item.set(v, true);
      sync();
      onChange();
    });
    why.addEventListener('input', function () { item.setReason(why.value); });
    td.appendChild(inp);
    td.appendChild(why);
    sync();
    return td;
  }
  function editedCount(data) {
    var n = 0;
    data.styles.forEach(function (s) {
      s.views.forEach(function (v) { if (v.id === 's1') v.rows.forEach(function (r) { if (r[11]) n++; }); });
      s.aptitude.concat(s.status).forEach(function (o) { if (o.edited) n++; });
    });
    return n;
  }
  // 書き出す JSON（使う点.json と同じ形。ページの脚質全部）
  function collect(data) {
    return {
      format: FORMAT, regulation: data.regulation, course: data.course, unit: '秒', updated: today(),
      styles: data.styles.map(function (s) {
        var s1 = s.views.filter(function (v) { return v.id === 's1'; })[0];
        var ci = function (o) { return [o.lo === undefined ? null : o.lo, o.hi === undefined ? null : o.hi]; };
        return {
          style: s.style, premise: s.premise_text, source: s.source,
          skills: s1 ? s1.rows.map(function (r) {
            var e = { name: r[0], section: r[13], kind: r[6], measured: r[1], ci95: [r[2], r[3]], activated_rate: r[4], sp: r[5],
                      use: r[10], edited: !!r[11], reason: r[11] ? (r[12] || '').trim() : '' };
            if (r[8]) e.note = r[8];
            if (r[14]) e.by_stamina = r[14];
            if (r[15] !== null && r[15] !== undefined) e.stamina_for_use = r[15];
            return e;
          }) : [],
          aptitude: s.aptitude.map(function (o) {
            return { name: o.name, current: o.current, to: o.to, measured: o.measured, ci95: ci(o), use: o.use,
                     edited: !!o.edited, reason: o.edited ? (o.reason || '').trim() : '', method: o.method || '' };
          }),
          status_value: s.status.map(function (o) {
            return { name: o.name, current: num(o.current), step: o.step, measured: o.measured, ci95: ci(o), use: o.use,
                     edited: !!o.edited, reason: o.edited ? (o.reason || '').trim() : '', method: o.method || '' };
          })
        };
      })
    };
  }
  // AI が渡した JSON（使う点.json の形）をデータに入れる。戻り値は {hit, miss, error}
  function applyPoints(data, json) {
    var src;
    try { src = typeof json === 'string' ? JSON.parse(json) : json; } catch (e) { return { hit: 0, miss: [], error: 'JSON として読めませんでした' }; }
    if (!src || String(src.format || '').indexOf('fpf-use-points/') !== 0) return { hit: 0, miss: [], error: '使う点の形（format が fpf-use-points/…）ではありません' };
    var hit = 0, miss = [];
    (src.styles || []).forEach(function (st) {
      var s = data.styles.filter(function (x) { return x.style === st.style; })[0];
      if (!s) { (st.skills || []).forEach(function (e) { miss.push(st.style + '：' + e.name); }); return; }
      var s1 = s.views.filter(function (v) { return v.id === 's1'; })[0];
      (st.skills || []).forEach(function (e) {
        var r = s1 ? s1.rows.filter(function (x) { return normText(x[0]) === normText(e.name); })[0] : null;
        if (!r) { miss.push(e.name); return; }
        var u = (e.use === null || e.use === undefined) ? null : num(e.use);
        if (sameAs(u, r[1])) { r[10] = r[1]; r[11] = false; r[12] = ''; } else { r[10] = u; r[11] = true; r[12] = e.reason || ''; }
        hit++;
      });
      [['aptitude', s.aptitude], ['status_value', s.status]].forEach(function (pair) {
        (st[pair[0]] || []).forEach(function (e) {
          var o = pair[1].filter(function (x) { return normText(x.name) === normText(e.name); })[0];
          if (!o) { miss.push(e.name); return; }
          var u = (e.use === null || e.use === undefined) ? null : num(e.use);
          if (sameAs(u, o.measured)) { o.use = o.measured; o.edited = false; o.reason = ''; } else { o.use = u; o.edited = true; o.reason = e.reason || ''; }
          hit++;
        });
      });
    });
    return { hit: hit, miss: miss, error: '' };
  }
  // スキルの表（速さ／回復）
  function skillSection(s, section, onChange) {
    var st = { q: '', kind: '', group: '', edited: false, section: section, sortCol: null, sortDir: 1 };
    var box = el('div', 'sec');
    var controls = el('div', 'controls');
    var search = el('input');
    search.type = 'search';
    search.placeholder = 'スキル名で探す';
    search.setAttribute('aria-label', 'スキル名で探す');
    controls.appendChild(search);
    var kindSel = el('select');
    kindSel.setAttribute('aria-label', '区分で絞り込む');
    controls.appendChild(kindSel);
    var groupSel = el('select');
    groupSel.setAttribute('aria-label', '組で絞り込む');
    controls.appendChild(groupSel);
    var viewSel = el('select');
    viewSel.setAttribute('aria-label', '表示する回');
    s.views.forEach(function (v) { var o = el('option', '', v.label); o.value = v.id; viewSel.appendChild(o); });
    viewSel.value = s.default_view;
    viewSel.hidden = s.views.length < 2;
    controls.appendChild(viewSel);
    var edLab = el('label');
    var edBox = el('input');
    edBox.type = 'checkbox';
    edLab.appendChild(edBox);
    edLab.appendChild(document.createTextNode(' 直した点だけ'));
    controls.appendChild(edLab);
    var reset = el('button', 'btn', '既定の並びに戻す');
    reset.type = 'button';
    controls.appendChild(reset);
    var count = el('span', 'count');
    controls.appendChild(count);
    box.appendChild(controls);
    var note = el('div', 'sub');
    box.appendChild(note);
    var wrap = el('div', 'table-wrap');
    var table = el('table', 't');
    var thead = el('thead'), tbody = el('tbody');
    table.appendChild(thead);
    table.appendChild(tbody);
    wrap.appendChild(table);
    box.appendChild(wrap);
    function curView() { return s.views.filter(function (v) { return v.id === viewSel.value; })[0] || s.views[0]; }
    function columns(isS1) {
      var cols = [['順位', null, 'num'], ['スキル', 0, ''], ['区分', 6, '']];
      if (!isS1) cols.push(['組', 7, '']);
      cols.push(['測った秒数', 1, 'num', 'CI95']);
      if (isS1 && section === '回復') s.stamina_keys.forEach(function (k) { cols.push(['スタミナ ' + k, null, 'num']); });
      if (isS1) cols.push(['使う点（秒）', 10, 'num']);
      cols.push(['発動率', 4, 'num'], ['必要SP', 5, 'num']);
      if (isS1) cols.push(['点/100SP', null, 'num']);
      return cols;
    }
    function fill(sel, values, allLabel) {
      var keep = sel.value;
      sel.textContent = '';
      var o = el('option', '', allLabel); o.value = ''; sel.appendChild(o);
      values.forEach(function (v) { var x = el('option', '', v); x.value = v; sel.appendChild(x); });
      sel.value = values.indexOf(keep) >= 0 ? keep : '';
    }
    function setup() {
      var v = curView();
      var rows = v.rows.filter(function (r) { return r[13] === section; });
      fill(kindSel, distinct(rows, 6), '区分：すべて');
      var groups = distinct(rows, 7);
      fill(groupSel, groups, '組：すべて');
      groupSel.hidden = groups.length === 0;
      edLab.hidden = v.id !== 's1';
      st.kind = kindSel.value; st.group = groupSel.value;
      if (v.id !== 's1') st.edited = false;
      note.textContent = v.id === 's1'
        ? '順位は使う点の大きい順（使う点を決めていない「満たしにくい」ものは後ろ）。橙の枠は本人が直した点で、理由を添えて書き出します。'
        : '組の中の点数は「組から抜くと遅れる秒数」、組の外の点数は「組に足したときに縮む秒数」です。意味が違うので、組の中どうし・組の外どうしで読みます。使う点は段階1の表で決めます。';
    }
    function per100(r) { return (r[10] === null || r[10] === undefined || !r[5]) ? '—' : (r[10] / r[5] * 100).toFixed(3); }
    function render() {
      var v = curView(), isS1 = v.id === 's1';
      var cols = columns(isS1);
      thead.textContent = '';
      var tr = el('tr');
      cols.forEach(function (c) {
        var th = el('th', (c[2] || '') + (c[1] !== null ? ' sortable' : ''), c[0]);
        th.setAttribute('scope', 'col');
        if (c[3]) th.appendChild(el('span', 'ci', c[3]));
        if (c[1] !== null) {
          var on = st.sortCol === c[1];
          th.setAttribute('aria-sort', on ? (st.sortDir === 1 ? 'ascending' : 'descending') : 'none');
          if (on) th.appendChild(document.createTextNode(st.sortDir === 1 ? ' ▲' : ' ▼'));
          th.addEventListener('click', function () {
            if (st.sortCol === c[1]) st.sortDir = -st.sortDir; else { st.sortCol = c[1]; st.sortDir = (c[1] === 0 || c[1] === 6 || c[1] === 7) ? 1 : -1; }
            render();
          });
        }
        tr.appendChild(th);
      });
      thead.appendChild(tr);
      var all = v.rows.filter(function (r) { return r[13] === section; });
      var rank = new Map();
      all.forEach(function (r, i) { rank.set(r, i + 1); });
      var rows = visibleRows(v.rows, st);
      tbody.textContent = '';
      rows.forEach(function (r) {
        var row = el('tr');
        row.appendChild(el('td', 'num', String(rank.get(r) || '')));
        var th = el('th', '', r[0]);
        th.setAttribute('scope', 'row');
        // 条件の印とメモで同じ文を二度出さない（横移動のスキルは両方に「単騎では得が測れない」が入る）
        var notes = [r[8]].concat(String(r[9] || '').split('。').filter(function (x) { return x && String(r[8] || '').indexOf(x) < 0; })).filter(function (x) { return x; });
        if (notes.length) th.appendChild(el('div', 'cond', notes.join('。')));
        if (isS1 && r[8].indexOf('満たしにくい') === 0 && !r[11]) th.appendChild(el('div', 'cond warn', '条件つき：使う点はまだ本人と決めていない'));
        row.appendChild(th);
        var kd = el('td', 'k', r[6] || '');
        var color = kindColor(r[6]);
        if (color) kd.style.color = color; else kd.classList.add('sub');
        row.appendChild(kd);
        if (!isS1) row.appendChild(el('td', 'k', r[7] || ''));
        var ms = el('td', 'num' + (r[1] !== null && r[1] < 0 ? ' neg' : ''), f3(r[1]));
        ms.appendChild(el('span', 'ci', ciText(r[2], r[3])));
        row.appendChild(ms);
        if (isS1 && section === '回復') s.stamina_keys.forEach(function (k) {
          var v2 = r[14] ? r[14][k] : null;
          row.appendChild(el('td', 'num', f3(v2 === undefined ? null : v2)));
        });
        var p100 = el('td', 'num', per100(r));
        if (isS1) row.appendChild(useCell(rowItem(r), r[0], function () { p100.textContent = per100(r); onChange(); }));
        row.appendChild(el('td', 'num', pct(r[4])));
        row.appendChild(el('td', 'num' + (r[5] ? '' : ' dim'), r[5] ? String(r[5]) : '—'));
        if (isS1) row.appendChild(p100);
        tbody.appendChild(row);
      });
      count.textContent = '表示 ' + rows.length + ' / 全 ' + all.length + ' 本';
    }
    search.addEventListener('input', function () { st.q = search.value; render(); });
    kindSel.addEventListener('change', function () { st.kind = kindSel.value; render(); });
    groupSel.addEventListener('change', function () { st.group = groupSel.value; render(); });
    edBox.addEventListener('change', function () { st.edited = edBox.checked; render(); });
    viewSel.addEventListener('change', function () { setup(); render(); });
    reset.addEventListener('click', function () {
      st.sortCol = null; st.sortDir = 1; st.q = ''; search.value = ''; kindSel.value = ''; groupSel.value = ''; st.kind = ''; st.group = '';
      st.edited = false; edBox.checked = false; render();
    });
    setup();
    render();
    return box;
  }
  // 適性・ステータス価値の表
  function extraSection(items, kind, onChange) {
    var box = el('div', 'sec');
    box.appendChild(el('div', 'lead', kind === 'aptitude'
      ? '今の想定から上げたときに縮む秒数です。今の想定が S の適性（距離）は、A に下げたときに遅れる秒数です（因子で S を取れなかったときの損）。因子の設計（段階4）と、キャラの評価に使います。'
      : '今の想定から各ステータスを伸ばしたときに縮む秒数です。'));
    var table = el('table', 't');
    var thead = el('thead'), tr = el('tr');
    var heads = kind === 'aptitude'
      ? [['適性', ''], ['今の想定 → 変えた先', ''], ['測った秒数（上げて縮む／下げて遅れる）', 'num', 'CI95'], ['使う点（秒）', 'num']]
      : [['ステータス', ''], ['今の想定', 'num'], ['伸ばしたときに縮む秒数', 'num', 'CI95'], ['使う点（秒）', 'num']];
    heads.forEach(function (h) { var th = el('th', h[1], h[0]); th.setAttribute('scope', 'col'); if (h[2]) th.appendChild(el('span', 'ci', h[2])); tr.appendChild(th); });
    thead.appendChild(tr);
    table.appendChild(thead);
    var tbody = el('tbody');
    items.forEach(function (o) {
      var row = el('tr');
      var th = el('th', '', o.name);
      th.setAttribute('scope', 'row');
      row.appendChild(th);
      if (kind === 'aptitude') row.appendChild(el('td', '', (o.current || '?') + ' → ' + (o.to || '?')));
      else row.appendChild(el('td', 'num', (o.current || '?') + (o.step ? '（+' + o.step + '）' : '')));
      var ms = el('td', 'num', f3(o.measured));
      ms.appendChild(el('span', 'ci', ciText(o.lo, o.hi)));
      row.appendChild(ms);
      row.appendChild(useCell(objItem(o), o.name, onChange));
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    var wrap = el('div', 'table-wrap');
    wrap.appendChild(table);
    box.appendChild(wrap);
    return box;
  }
  function stylePanel(s, onChange) {
    var panel = el('div');
    var tabs = el('div', 'tabs');
    tabs.setAttribute('role', 'tablist');
    panel.appendChild(tabs);
    var secs = [];
    var heal = s.views.length && s.views[0].rows.some(function (r) { return r[13] === '回復'; });
    var speedRows = s.views.length ? s.views[0].rows.filter(function (r) { return r[13] === '速さ'; }).length : 0;
    if (s.views.length) secs.push({ id: 'speed', label: (s.has_types ? '速さのスキル ' : 'スキル ') + speedRows, make: function () { return skillSection(s, '速さ', onChange); } });
    if (heal) secs.push({ id: 'heal', label: '回復スキル ' + s.views[0].rows.filter(function (r) { return r[13] === '回復'; }).length, make: function () { return skillSection(s, '回復', onChange); } });
    if (s.aptitude.length) secs.push({ id: 'apt', label: '適性 ' + s.aptitude.length, make: function () { return extraSection(s.aptitude, 'aptitude', onChange); } });
    if (s.status.length) secs.push({ id: 'status', label: 'ステータス価値 ' + s.status.length, make: function () { return extraSection(s.status, 'status', onChange); } });
    secs.forEach(function (sec, i) {
      var b = el('button', 'tab', sec.label);
      b.type = 'button';
      b.setAttribute('role', 'tab');
      tabs.appendChild(b);
      var body = sec.make();
      body.hidden = i !== 0;
      b.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
      panel.appendChild(body);
      sec.btn = b; sec.body = body;
      b.addEventListener('click', function () {
        secs.forEach(function (x) { x.body.hidden = x !== sec; x.btn.setAttribute('aria-selected', x === sec ? 'true' : 'false'); });
      });
    });
    return panel;
  }
  function init(data) {
    var root = document.getElementById('app');
    var active = data.styles.length ? data.styles[0].style : '';
    function onChange() { var c = document.getElementById('edited-count'); if (c) c.textContent = String(editedCount(data)); }
    function build() {
      root.textContent = '';
      var seg = el('div', 'seg');
      seg.setAttribute('aria-label', '脚質');
      if (data.styles.length > 1) root.appendChild(seg);
      var panels = {};
      data.styles.forEach(function (s) {
        var b = el('button', '', s.style);
        b.type = 'button';
        seg.appendChild(b);
        var p = stylePanel(s, onChange);
        root.appendChild(p);
        panels[s.style] = { b: b, p: p };
        b.addEventListener('click', function () { show(s.style); });
      });
      function show(name) {
        active = name;
        Object.keys(panels).forEach(function (k) { panels[k].p.hidden = k !== name; panels[k].b.setAttribute('aria-pressed', k === name ? 'true' : 'false'); });
      }
      if (active) show(active);
      onChange();
    }
    build();
    var panel = document.getElementById('io-panel'), box = document.getElementById('io-box');
    var msg = document.getElementById('io-msg'), applyBtn = document.getElementById('btn-apply');
    function open(text, message, importing) { panel.hidden = false; box.value = text; msg.textContent = message; applyBtn.hidden = !importing; }
    document.getElementById('btn-export').addEventListener('click', function () {
      var out = collect(data);
      var empty = 0;
      out.styles.forEach(function (s) { s.skills.concat(s.aptitude, s.status_value).forEach(function (e) { if (e.edited && !e.reason) empty++; }); });
      var tail = empty ? '（直した理由が空の欄が ' + empty + ' 本あります。書いてから書き出すと、AI が理由も記録できます）' : '';
      var text = JSON.stringify(out, null, 1);
      open(text, '', false);
      function fallback() {
        box.focus(); box.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
        msg.textContent = (ok ? 'コピーしました。AI との会話に貼ってください。' : 'コピーできませんでした。下の枠の中身を全部選んでコピーし、AI との会話に貼ってください。') + tail;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { msg.textContent = 'コピーしました。AI との会話に貼ってください。' + tail; }, fallback);
      } else { fallback(); }
    });
    document.getElementById('btn-import').addEventListener('click', function () {
      open('', 'AI が渡した「使う点」の JSON を下の枠に貼って、「この中身を入れる」を押してください。', true);
      box.focus();
    });
    applyBtn.addEventListener('click', function () {
      var res = applyPoints(data, box.value);
      if (res.error) { msg.textContent = res.error + '。AI が渡した中身を、そのまま全部貼ってください。'; return; }
      build();
      msg.textContent = res.hit + ' 本の点を入れました。' + (res.miss.length ? 'このページに無い名前: ' + res.miss.join('、') : '');
    });
    document.getElementById('btn-close').addEventListener('click', function () { panel.hidden = true; });
  }
  return { visibleRows: visibleRows, init: init, normText: normText, collect: collect, applyPoints: applyPoints, editedCount: editedCount };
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


def adjustment_label(value):
    """発動の判定（skill_activate_adjustment）の表示。2026-12-19 から measure_skill_strength の既定は NONE。"""
    if value == "NONE":
        return "発動の判定あり（賢さの発動率・区間の速度の乱数などを毎回引く）"
    if value == "ALL":
        return "発動の判定なし（全乱数固定・必ず発動する前提。2026-12-18 までの既定）"
    if value == "YES":
        return "発動の判定なし（確定発動）"
    return "発動の判定は記録に無し"


def quantile_mode_label(info):
    """発動位置の分位の割り当て方（quantile_mode）の表示。前の記録には無い（全スキルに同じ分位）。"""
    value = info.get("quantile_mode")
    if value == "INDEPENDENT":
        return "発動位置はスキルごとに独立"
    if value == "SHARED" or value is None:
        return "発動位置は全スキルで同じ分位"
    return "発動位置の割り当て方 %s" % value


def run_label(info):
    """回数の短い表示。"""
    if not info:
        return "回数（種の組の数など）はこの記録の隣に残っていません"
    return "種の組 %s・分位 %s・位置固定 %s 回・%s・%s" % (
        info.get("seeds", "?"), info.get("quantiles", "?"), info.get("fixed_position_runs", "?"),
        adjustment_label(info.get("skill_activate_adjustment")), quantile_mode_label(info))


def strip_html(styles, course):
    """前提の帯（4 つの升）。"""
    premises = {name: s["premise"] for name, s in styles.items() if s["premise"]}
    common, _diff = common_and_diff(premises)
    chara = next((it for it in common if it.startswith("前提のキャラ")), "記録の入力の前提に書かれていません")
    first = next(iter(styles.values()))
    dates = sorted(set(d for s in styles.values() for d in s["dates"]))
    cells = [
        ("コース・脚質", "%s・%s" % (course, "・".join(styles))),
        ("前提のキャラ", chara),
        ("道具と回数", "umasim（派生版）の measure_skill_strength・" + (
            ("種の組 %s" % first["run_info"].get("seeds", "?")) if first["run_info"] else "回数は記録に無し")),
        ("測った日", "・".join(dates) or "日付なし"),
    ]
    return '<div class="strip">%s</div>' % "".join(
        '<div><div class="lab">%s</div><div class="val">%s</div></div>' % (esc(a), esc(b)) for a, b in cells)


def premise_details(styles, cand_note):
    """開閉できる「測り方の前提」（前提・点数の意味・CI95 の読み方・読むときの注意）。"""
    premises = {name: s["premise"] for name, s in styles.items() if s["premise"]}
    common, diff = common_and_diff(premises)
    out = ['<details class="pre"><summary><b>測り方の前提</b>　1人で走らせ、スキルを足したときと足さないときのタイムの差を、同じ乱数で比べた値</summary>']
    out.append("<h3>前提</h3>")
    if common:
        out.append("<p>共通の前提（記録の「入力の前提」。想定ステータス・前提のキャラ・ポジションキープなど）</p>")
        out.append('<ul class="premise-list">%s</ul>' % "".join("<li>%s</li>" % esc(it) for it in common))
    else:
        out.append("<p>記録の「入力の前提」を読めませんでした。記録のファイルで確かめてください。</p>")
    for name, items in diff.items():
        if items:
            out.append("<p>%s だけの前提</p><ul class=\"premise-list\">%s</ul>" % (esc(name), "".join("<li>%s</li>" % esc(it) for it in items)))
    out.append("<p>道具と回数（umasim（派生版）の measure_skill_strength の記録）</p><ul>%s</ul>" % "".join(
        "<li>%s: %s（%s、測った日 %s）</li>" % (esc(name), esc(s["tool"] or "データの欄なし"), esc(run_label(s["run_info"])),
                                          esc("・".join(s["dates"]) or "日付なし"))
        for name, s in styles.items()))
    out.append("<h3>点数の意味</h3><ul>"
               "<li>測った秒数は、対照のスキルだけで走ったときより、ゴールタイムが何秒縮むかです（単騎の計算。正の値ほど縮み、負の値は遅れます）。</li>"
               "<li>使う点は、測った秒数を本人が実戦に合わせて直した点です（直していなければ測った秒数のまま）。キャラの評価と段階2の選び方はこの点で計算します。</li>"
               "<li>段階2の回ごとの点数は、取る組を持たせた前提で測り直した値です。<strong>組の中のスキル</strong>は「組からそのスキルを抜くと遅れる秒数」、"
               "<strong>組の外のスキル</strong>は「組に足したときに縮む秒数」で、意味が違います。</li>"
               "<li>点数を足し合わせても、組をまとめて持たせたときの秒数にはなりません（同じ区間の加速などの重なりが入らないため）。</li>"
               "<li>「発動の判定あり」の記録は、賢さの発動率どおりに発動しなかった回（差 0）も平均に入れた値です。「発動の判定なし」の記録（2026-12-18 までの既定）とは混ぜて比べません。</li>"
               "</ul>")
    out.append("<h3>CI95の読み方</h3><ul>"
               "<li>測った秒数の下の小さな数字は、走らせた回数でどのくらいぶれるかを表す 95% の信頼区間です。幅が狭いほど確かな値です。</li>"
               "<li>CI95 が 0 をまたぐものは、対照との差が測れていません。負の値は、回数が足りないだけかもしれません。</li>"
               "<li>点数の差が CI95 の幅より小さいスキルどうしは、どちらが上とも言えません。</li>"
               "</ul>")
    out.append("<h3>読むときの注意</h3><ul>"
               "<li>順位・人気などの条件があるスキルは、単騎の計算なので条件を満たした扱いの値です。使う点を本人と決めます。</li>"
               "<li>危険回避・シックスセンス・レーンの魔術師・臨機応変（横移動のスキル）は、前のウマ娘がいない単騎の計算では得が測れません。使う点は相手がいる前提で本人が決めます。</li>"
               "<li>発動率が 0 のものは「この前提では発動しない」と書いています（弱いのではなく、この前提では測れていません）。</li>"
               "<li>最終コーナーより前で速度スキルが出ると、umasim では一定の確率でレーンが外へずれ、走る距離が延びます。終盤入りが最終コーナーの手前のコースでは、終盤入りで出る速度スキルの点数が負になることがあります。</li>"
               "<li>このページは点数を読むためのもので、順位づけや推薦はしません。%s</li>"
               "</ul></details>" % esc(cand_note))
    return "\n".join(out)


def render_html(styles, course, today, regulation, cand_note, title=None):
    """ページ全体の HTML を作る。"""
    title = title or regulation
    data = {
        "regulation": regulation,
        "course": course,
        "styles": [{"style": s["style"], "default_view": s["default_view"], "views": s["views"],
                    "aptitude": s["aptitude"], "status": s["status"], "stamina_keys": s["stamina_keys"],
                    "source": s["source"], "premise_text": ";".join(s["premise"]),
                    "has_types": bool(_TYPE_MAP)} for s in styles.values()],
    }
    files = [os.path.basename(p) for s in styles.values() for p in s["files"]]
    has_rounds = any(len(s["views"]) > 1 for s in styles.values())
    parts = ["<!DOCTYPE html>",
             '<html lang="ja"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             "<title>スキルの点数（%s）</title>" % esc(title),
             "<style>%s</style></head><body>" % CSS,
             '<div class="page"><div class="paper">',
             '<div class="head"><div style="display:flex;flex-direction:column;gap:6px">'
             '<div class="sub" style="font-size:13px">段階1・2　スキルの強さ ／ %s・%s ／ 作成 %s</div>'
             "<h1>スキルの点数（%s）</h1></div></div>" % (esc(course), esc("・".join(styles)), esc(today), esc(title)),
             strip_html(styles, course),
             premise_details(styles, cand_note),
             '<div class="usebar"><div><div style="font-size:14px"><b>使う点</b>は、測った秒数をそのまま入れてあります。実戦に合わないものは直してください。'
             '<b>直した点 <span id="edited-count">0</span> 本</b></div>'
             '<div class="steps"><span>1. 測った秒数が「使う点」に入る</span><span>2. ここで直す（AI に聞かれて答えても、ここに入る）</span>'
             '<span>3. 書き出して AI に渡す → AI が記録に持ち、キャラの評価に使う</span></div></div>'
             '<div style="display:flex;gap:8px"><button class="btn" type="button" id="btn-import">AI の点を読み込む</button>'
             '<button class="btn dark" type="button" id="btn-export">使う点を書き出す</button></div></div>',
             '<div class="io" id="io-panel" hidden><div id="io-msg" style="font-size:13px"></div>'
             '<textarea id="io-box" rows="8" aria-label="使う点の JSON"></textarea>'
             '<div style="display:flex;gap:8px"><button class="btn" type="button" id="btn-apply" hidden>この中身を入れる</button>'
             '<button class="btn" type="button" id="btn-close">閉じる</button></div></div>']
    if has_rounds:
        parts.append('<div class="sub">段階2の記録があるので、スキルの表の「表示する回」で回を選べます（既定は段階1）。使う点は段階1の表で決めます。</div>')
    parts.append('<div id="app"></div><noscript><p>表の表示には JavaScript が必要です。</p></noscript>')
    parts.append('<div class="foot"><div><b>書き出す中身</b>　スキル・適性・ステータス価値ごとに、測った秒数・CI95・使う点・直した理由。'
                 "AI はこれを <code>records/%s/skill-strength/%s</code> に持ち、キャラの評価（E）はこの点で計算します。</div>"
                 "<div><b>次にすること</b>　予算の中で取るスキルを選ぶ（段階2）。選ぶときも使う点で比べます。<br>"
                 "記録のファイル: <code>skill-strength/</code> の %s</div></div>"
                 % (esc(regulation), esc(USE_FILE_NAME), esc("、".join(files))))
    parts.append("</div></div>")
    parts.append('<script id="report-data" type="application/json">%s</script>' % embed_json(data))
    parts.append("<script>%s</script>" % JS)
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# 実行
# ---------------------------------------------------------------------------

def resolve(root, path):
    """相対パスは、そのまま見つかればそれを、無ければ root からのパスとして扱う。"""
    if os.path.isabs(path) or os.path.exists(path):
        return os.path.abspath(path)
    return os.path.join(root, path)


def make_report(reg_dir, candidates=None, files=None, today=None, out=None, use_file=None, title=None):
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
    _TYPE_MAP.clear()
    try:  # 速さ／回復の分け方（データの効果の種類）と、段階0の一覧が無いときの区分（レア度）
        for s in uma_data.load_converted(uma_data.default_root())["skills"]:
            key = norm(s["name"])
            if key not in _TYPE_MAP:
                _TYPE_MAP[key] = s.get("type")
            kind = RARITY_KIND.get(s.get("rarity"))
            if not candidates and kind and key not in _RARITY_MAP:
                _RARITY_MAP[key] = kind
        if _RARITY_MAP:
            cand_note = "区分は、段階0の一覧が未指定なので、umasim のデータのレア度（白・金など）と継承固有で分けています。必要 SP は段階0の一覧を渡すと出ます。"
    except uma_data.DataError:
        pass  # データが無ければ、今までどおり継承固有とそれ以外だけ・回復のタブは出さない
    if candidates:
        try:
            cands, _extra = skill_loop.load_input(candidates)
        except skill_loop.LoopError as e:
            raise ReportError("候補の表が読めません（%s）" % e)
        cand_map = dict((norm(c["name"]), c) for c in cands)
        cand_note = "区分と必要 SP は、段階0の一覧（候補の表）から引いています。"
    if use_file is None:
        default_use = os.path.join(skill_dir, USE_FILE_NAME)
        use_file = default_use if os.path.exists(default_use) else None
    elif not os.path.exists(use_file):
        raise ReportError("使う点のファイルが見つかりません: %s" % use_file)
    use_points = load_use_points(use_file)
    paths = list(chosen1.values()) + list(chosen2.values())
    if not paths:
        raise ReportError("読める記録がありません。skill-strength/ に <コース>_<脚質>_umasim.csv があるか確かめてください")
    course = parse_name(paths[0])[0]
    extra = discover_extra(skill_dir, course)
    styles = load_style_data(chosen1, chosen2, cand_map, use_points, extra, reg_dir)
    today = today or date.today().isoformat()
    regulation = os.path.basename(os.path.normpath(reg_dir))
    html_text = render_html(styles, course, today, regulation, cand_note, title)
    if not out:
        out = os.path.join(reg_dir, "reports", "%s_skill-strength_%s.html" % (today, course))
    folder = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html_text)
    rows = sum(len(s["views"][0]["rows"]) for s in styles.values() if s["views"])
    return out, len(styles), rows


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    root = root or uma_data.default_root()
    parser = uma_data.JaParser(prog="skill_report.py", description="全スキルの点数が読める型 A の HTML のページを作ります。")
    parser.add_argument("regulation", help="レギュレーションのフォルダ（例 records/2027-01_チャンミ_東京芝2400）")
    parser.add_argument("--candidates", help="段階0の一覧（候補の表。skill_loop.py の入力と同じ形）。必要 SP と区分を足す")
    parser.add_argument("--file", action="append", default=[], metavar="CSV", help="読む記録を直接指定する（何回でも）")
    parser.add_argument("--use", help="使う点のファイル（既定は skill-strength/使う点.json があればそれ）")
    parser.add_argument("--title", help="題名のかっこの中（例「2027年1月 チャンミ」。既定はフォルダの名前）")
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
            resolve(root, args.use) if args.use else None,
            args.title,
        )
    except (ReportError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    print("書きました: %s" % path)
    print("脚質 %d・段階1の行の合計 %d。ブラウザで開いて確かめてください（共有するかは本人が決めます）。" % (n_styles, n_rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
