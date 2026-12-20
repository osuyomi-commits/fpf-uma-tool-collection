#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stamina-check の報告（型 C）の「遅れの散らばり」の図を作る。

使い方（リポジトリの直下で実行する）:
    python scripts/stamina_loss.py <結果.stamina.html>
        [--stamina <値>] [--debuff <%>]     スタミナ・デバフの合計が複数あるとき、図にする1つを選ぶ（組だけが違う並びを読む）
        [--current <組の名前>]              最初に開く組（既定は先頭の組）。組の名前の全部でも、ボタンの短い名前（L3 など）でもよい
        [--out <断片.html>]                 書く場所（既定は画面に出す）

出力は、報告の HTML にそのまま貼れる断片（組を選ぶボタン＋組ごとの図＋切り替えの小さなスクリプト）。
外のファイル・サイトを読み込まない。

決まり（2026-12-20。docs/report-templates/README.md の型 C）:
    - 横軸は遅れ（秒）を 0.05 秒きざみにする。縦軸は、その箱に入った回の割合。
    - 回復の組ごとに、ボタンで切り替える（全部の組で縦横の目盛りは同じ）。
      ボタンの文字は短い名前（名前の頭の「(L1)」の L1。「元の組」は、ほかが L の番号なら L0）にして、組の中身は
      ボタンの title と、図の上の1行に出す（長い名前をボタンに入れると狭い欄で何段にも折れる）。
    - 元の分布は .stamina.html の DATA（cases[].loss。道具の箱の幅は DATA.histogram_width＝0.02 秒）にある。
      0.05 秒は 0.02 秒の整数倍でないので、元の箱の中は均一とみなし、重なる長さの割合で配る（rebin）。
      そのため、0.1 秒ごとの境目の外では細かい山の形は少しなまる。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import argparse
import html
import io
import json
import re
import sys
from fractions import Fraction

# 組の名前の頭の「(L1) 」「（L1）」（ボタンの短い名前になる）
CODE_RE = re.compile(r"^[(（]([^()（）\s]{1,6})[)）]\s*")
ORIGINAL_NAME = "元の組"

STEP = Fraction(5, 100)  # 横軸の箱の幅（秒）


class LossError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。"""


def _frac(value):
    return Fraction(str(value))


def rebin(hist, width, step=STEP):
    """元の分布を step 秒きざみにまとめ直す。

    hist: [[箱の番号, 回数], ...]。箱 b は [b×width, (b+1)×width) 秒。
    戻り値: {step 箱の番号: 割合}（割合の合計は 1）。箱の中は均一とみなして、重なる長さの割合で配る。"""
    w, step = _frac(width), _frac(step)
    total = sum(c for _, c in hist)
    if total <= 0:
        return {}
    out = {}
    for b, count in hist:
        lo = b * w
        hi = lo + w
        first = int((lo / step).__floor__())
        last = int((hi / step).__ceil__()) - 1
        for i in range(first, last + 1):
            overlap = min(hi, (i + 1) * step) - max(lo, i * step)
            if overlap > 0:
                out[i] = out.get(i, 0) + Fraction(count) * overlap / w
    return dict((i, float(v / total)) for i, v in sorted(out.items()))


def load_cases(path):
    """.stamina.html の DATA（histogram_width・conditions・cases）を読む。"""
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"const DATA\s*=\s*", text)
    if not m:
        raise LossError("%s に DATA が見つかりません。umasim の check_stamina が書いた .stamina.html を渡してください" % path)
    try:
        data, _ = json.JSONDecoder().raw_decode(text, m.end())
    except ValueError:
        raise LossError("%s の DATA を JSON として読めませんでした" % path)
    if "cases" not in data or "histogram_width" not in data:
        raise LossError("%s の DATA に cases / histogram_width がありません" % path)
    return data


def _nice_ymax(top):
    for v in (0.04, 0.08, 0.12, 0.2, 0.4, 0.6, 0.8, 1.0):  # 4 等分した目盛りが 1・2・2.5・5・10 %刻みになる値
        if top <= v + 1e-9:
            return v
    return 1.0


def split_name(name):
    """組の名前を (頭の記号, 残り) に分ける。「(L1) ＋深呼吸（回復 +1.5%）」→ ("L1", "＋深呼吸（回復 +1.5%）")。記号が無ければ ("", 名前)。"""
    m = CODE_RE.match(name)
    if not m:
        return "", name
    return m.group(1), name[m.end():].strip()


def short_names(names):
    """ボタンに出す短い名前を組ごとに返す。頭の記号があればそれ。「元の組」は、ほかが同じ文字の番号（L1・L2…）なら L0。
    記号が無い名前は、8 文字までならそのまま、長ければ「組N」。同じ名前が重なったら「組N」にする。"""
    codes = [split_name(n)[0] for n in names]
    letters = set()
    for c in codes:
        m = re.match(r"^([A-Za-z])\d+$", c)
        if c and not m:
            letters = None
            break
        if m:
            letters.add(m.group(1))
    out = []
    for i, (n, c) in enumerate(zip(names, codes)):
        if c:
            out.append(c)
        elif n == ORIGINAL_NAME and letters and len(letters) == 1:
            out.append(next(iter(letters)) + "0")
        elif len(n) <= 8:
            out.append(n)
        else:
            out.append("組%d" % (i + 1))
    if len(set(out)) != len(out):
        out = ["組%d" % (i + 1) for i in range(len(names))]
    return out


def find_current(names, shorts, current):
    """--current で指した組の位置。組の名前の全部・頭の記号を外した名前・短い名前（大小文字は問わない）のどれでもよい。無ければ 0。"""
    if current is None:
        return 0
    key = str(current).strip()
    for i, (n, sh) in enumerate(zip(names, shorts)):
        if key in (n, sh, split_name(n)[1]) or key.lower() == sh.lower():
            return i
    return 0


def _fmt_sec(v):
    text = ("%.2f" % v).rstrip("0").rstrip(".")
    return text or "0"


def render_panels(cases, width, current=None, with_script=True):
    """組ごとの図（ボタンで切り替え）の HTML 断片。cases は同じスタミナ・デバフの組だけを渡す。"""
    if not cases:
        raise LossError("図にする組がありません")
    step = float(STEP)
    binned = [rebin(c["loss"], width) for c in cases]
    lo_i = min([0] + [min(b) for b in binned if b])
    hi_i = max([4] + [max(b) for b in binned if b])
    # 横軸は 0.25 秒（5 箱）の区切りまで。全部の組で同じ
    start = (lo_i // 5) * 5
    end = ((hi_i + 1 + 4) // 5) * 5
    n = end - start
    top = max([v for b in binned for v in b.values()] + [0.0])
    ymax = _nice_ymax(top)
    left, right, y0, y1 = 44.0, 450.0, 186.0, 16.0
    slot = (right - left) / n
    gap = 1.0 if slot >= 6 else 0.5
    font = "BIZ UDPGothic, Yu Gothic UI, Meiryo, sans-serif"
    names = [c.get("set") or "組%d" % (i + 1) for i, c in enumerate(cases)]
    shorts = short_names(names)
    cur = find_current(names, shorts, current)

    parts = ['<style>.lossgrp .seg{display:flex;flex-wrap:wrap;border:1px solid #b9c0c8;border-radius:4px;overflow:hidden;box-sizing:border-box;width:max-content;max-width:100%}'
             '.lossgrp .seg button{height:34px;padding:0 12px;border:none;border-left:1px solid #b9c0c8;background:#fff;font:inherit;font-size:13px;cursor:pointer;color:#1b1f24;white-space:nowrap}'
             '.lossgrp .seg button:first-child{border-left:none}'
             '.lossgrp .seg button[aria-pressed="true"]{background:#1b1f24;color:#fff}</style>',
             '<div class="lossgrp" data-lossgrp style="display:flex;flex-direction:column;gap:8px">',
             '<div class="seg" role="group" aria-label="回復の組を選ぶ">']
    for i, name in enumerate(names):
        parts.append('<button type="button" data-i="%d" aria-pressed="%s" title="%s">%s</button>'
                     % (i, "true" if i == cur else "false", html.escape(name, quote=True), html.escape(shorts[i])))
    parts.append("</div>")
    for i, (case, bins) in enumerate(zip(cases, binned)):
        loss = case.get("time_loss") or {}
        q90 = (case.get("loss_quantiles_seconds") or {}).get("p90")
        caption = []
        if loss.get("mean_seconds") is not None:
            caption.append("平均 %s 秒" % _fmt_sec(loss["mean_seconds"]))
        if q90 is not None:
            caption.append("9 割の回は %s 秒以内" % _fmt_sec(q90))
        parts.append('<div data-panel="%d"%s>' % (i, "" if i == cur else " hidden"))
        rest = split_name(names[i])[1]
        parts.append('<div style="font-size:14px;margin-bottom:4px;overflow-wrap:anywhere"><b>%s</b>%s</div>'
                     % (html.escape(shorts[i]), "" if rest == shorts[i] else "　" + html.escape(rest)))
        if caption:
            parts.append('<div style="font-size:13px;color:#5b6470;margin-bottom:4px">%s</div>' % "・".join(caption))
        g = ['<svg viewBox="0 0 470 232" style="width:100%%;height:auto;display:block" role="img" aria-label="%s の遅れの分布（0.05 秒きざみ）">'
             % html.escape(names[i]),
             '<g fill="#5b6470" font-size="11" font-family="%s">' % font]
        for k in range(5):
            v = ymax * k / 4
            y = y0 - (y0 - y1) * k / 4
            g.append('<line x1="%g" y1="%.1f" x2="%g" y2="%.1f" stroke="#e3e6ea"/><text x="38" y="%.1f" text-anchor="end">%s%%</text>'
                     % (left, y, right, y, y + 4, _fmt_sec(v * 100)))
        for j in range(0, n + 1):
            x = left + slot * j
            if j % 5 == 0:
                g.append('<line x1="%.1f" y1="%g" x2="%.1f" y2="%g" stroke="#9aa1a9"/><text x="%.1f" y="204" text-anchor="middle">%s</text>'
                         % (x, y0, x, y0 + 4, x, _fmt_sec((start + j) * step)))
            else:
                g.append('<line x1="%.1f" y1="%g" x2="%.1f" y2="%g" stroke="#9aa1a9"/>' % (x, y0, x, y0 + 2))
        g.append('<text x="%g" y="224" text-anchor="middle">遅れ（秒。0.05 秒きざみ）</text></g>' % ((left + right) / 2))
        g.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#9aa1a9"/><line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#9aa1a9"/>'
                 % (left, y1, left, y0, left, y0, right, y0))
        g.append('<g font-family="%s">' % font)
        peak = max(bins, key=lambda k: bins[k]) if bins else None
        for idx, v in sorted(bins.items()):
            h = v / ymax * (y0 - y1)
            x = left + slot * (idx - start) + gap / 2
            g.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#2457a6"><title>%s〜%s 秒　%.1f%%</title></rect>'
                     % (x, y0 - h, max(slot - gap, 0.5), h, _fmt_sec(idx * step), _fmt_sec((idx + 1) * step), v * 100))
            if idx == peak:
                g.append('<text x="%.1f" y="%.1f" font-size="11" fill="#1b1f24">%.0f%%</text>' % (x + 2, y0 - h - 4, v * 100))
        g.append("</g></svg>")
        parts.append("".join(g))
        parts.append("</div>")
    parts.append("</div>")
    if with_script:
        parts.append("<script>(function(){var gs=document.querySelectorAll('[data-lossgrp]');"
                     "Array.prototype.forEach.call(gs,function(g){var bs=g.querySelectorAll('[data-i]'),ps=g.querySelectorAll('[data-panel]');"
                     "Array.prototype.forEach.call(bs,function(b){b.addEventListener('click',function(){"
                     "Array.prototype.forEach.call(bs,function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});"
                     "Array.prototype.forEach.call(ps,function(p){p.hidden=p.getAttribute('data-panel')!==b.getAttribute('data-i');});"
                     "});});});})();</script>")
    return "\n".join(parts)


def pick_cases(data, stamina=None, debuff=None):
    """スタミナ・デバフの合計が同じ組だけを選ぶ。複数の並びがあるのに指定が無いときは止める。"""
    cases = data["cases"]
    combos = []
    for c in cases:
        key = (c.get("stamina"), c.get("debuff_percent"))
        if key not in combos:
            combos.append(key)
    if stamina is not None:
        combos = [k for k in combos if str(k[0]) == str(stamina)]
    if debuff is not None:
        combos = [k for k in combos if float(k[1] or 0) == float(debuff)]
    if len(combos) != 1:
        raise LossError("図にするスタミナ・デバフの並びを1つに決められません（候補: %s）。--stamina と --debuff で選んでください"
                        % "、".join("スタミナ %s・デバフ %s%%" % (k[0], k[1] or 0) for k in combos))
    return [c for c in cases if (c.get("stamina"), c.get("debuff_percent")) == combos[0]]


def main(argv=None):
    p = argparse.ArgumentParser(description="遅れの散らばりの図（0.05 秒きざみ・回復の組ごとの切り替え）の HTML 断片を作る")
    p.add_argument("stamina_html")
    p.add_argument("--stamina")
    p.add_argument("--debuff")
    p.add_argument("--current")
    p.add_argument("--out")
    args = p.parse_args(argv)
    try:
        data = load_cases(args.stamina_html)
        fragment = render_panels(pick_cases(data, args.stamina, args.debuff), data["histogram_width"], args.current)
    except LossError as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    if args.out:
        with io.open(args.out, "w", encoding="utf-8", newline="") as f:
            f.write(fragment + "\n")
        print(args.out)
    else:
        sys.stdout.buffer.write((fragment + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
