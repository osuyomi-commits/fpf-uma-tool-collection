# data/

umasim のデータを置くフォルダです。**今は中身がリポジトリに入りません**（`.gitignore` で外してあります。この README だけが入ります）。データを同梱するかは検討中です（決まるまで外し方は変えません）。

| 場所 | 何が置かれるか | 作るコマンド |
|---|---|---|
| `umasim/` | umasim の `data/` から取ってきた、そのままのファイル（`support_card.txt`・`skill_data.txt`・`chara.txt`・`team_member.txt`）と、取得日時・コミットの記録 `_fetched.json` | `python scripts/uma_data.py fetch` |
| `converted/` | 上を扱いやすい JSON に変換したもの（`skills.json`・`cards.json`・`charas.json`・`team_members.json`）と、変換の記録 `_meta.json` | `python scripts/uma_data.py convert` |

使い方は [../docs/tools/umasim-data.md](../docs/tools/umasim-data.md) を見てください。

## 今は各自が取ってくる形です

- 2026-12-11 から、このリポジトリ全体が AGPL-3.0 です（umasim と同じ）。umasim のデータ・コードを入れたり呼んだりしてよい方針になりました。ただし、データを同梱するかは検討中で、今は各自が自分の PC に取ってきて、手元で使います。
- 取ってきたデータを Discord に一覧のまま貼らないでください（使いたい人が自分で取ってこられます。Claude に頼むときも、必要な数行だけを使います）。
- データは更新されることがあります。必要なときに `fetch` をやり直してください。ふだんは手元のものを使います。

## 出典・ライセンスの表示

- 出典: umasim（作者 mee1080）https://github.com/mee1080/umasim の `data/` の下のファイル。
- umasim のプログラムは AGPL-3.0 です。umasim のリポジトリの README には、データの出どころや、データそのものに適用される条件の記載がなく、確認できていません（未確認）。
- このリポジトリの LICENSE は AGPL-3.0 で、文章とスクリプト（`scripts/uma_data.py` など）に適用されます。`scripts/uma_data.py` は、データファイルの形式を見て自分たちで書いたもので、今のところ umasim のコードは含みません。umasim のデータ・コードを同梱するときは、出典と AGPL-3.0 の表示を付けます。

## 変換後のデータで、意味を確かめていない項目

変換後の JSON で `unknown_14` のように名前が「unknown_列番号」になっている項目は、意味を確かめていません。そのほかの項目の確かめ具合は [../docs/tools/umasim-data.md](../docs/tools/umasim-data.md) の「変換後の JSON の項目」に書いてあります。
