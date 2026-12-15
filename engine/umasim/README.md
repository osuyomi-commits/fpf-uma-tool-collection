> **これは umasim の派生版（変更した版）です。元の umasim ではありません。**
> This is a modified version of umasim, changed by osuyomi-commits on 2026-12-11 (last changed on 2026-12-15).
>
> - 元: https://github.com/mee1080/umasim （mee1080）のコミット `38c8759`
> - 変えたこと: スキルの強さ（単騎の短縮秒数）を測る機能、スタミナの計算、手元のデータで動く MCP の起動口を足しました。位置取り争いの長さには脚質適性の係数を掛けています（元と動きが変わる所）。一覧は [CHANGES.md](CHANGES.md)
> - 置き場所: https://github.com/osuyomi-commits/fpf-uma-tool-collection の `engine/umasim`。道具の組み立てに要る部分（utility・race・mcp と Gradle の設定）だけを入れ、元の umasim のほかの部品（育成・Web 版・GUI など）と `data/` は入れていません（2026-12-15）
> - ライセンス: この派生版の全体を AGPL v3 で公開します（[LICENSE](LICENSE)）。無保証です
> - 派生版の不具合を、元の作者に問い合わせないでください
>
> 下は元の umasim の README です。

# ウマ娘育成シミュレータ (umasim)

## Author

Copyright (c) 2021 mee1080

## License

AGPL v3

## Other

Sources in /race was ported from uma-clock-emu by Romulus Urakagi Tsai(@urakagi).

https://github.com/urakagi/uma-clock-emu
