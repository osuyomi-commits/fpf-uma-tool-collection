# inventory/

因子の在庫を置くフォルダです。中身はリポジトリに入りません（`.gitignore` で外してあります）。

- `my-inventory.csv` … 自分の在庫（`factor-inventory` スキルが作る・更新する）
- `server/` … サーバーの共有の在庫から取ってきた CSV（`server-share` スキルが置く）

形式は [../docs/share/inventory-format.md](../docs/share/inventory-format.md) を見てください。
