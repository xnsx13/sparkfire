"""生成 APK 用的空种子库：只有表结构与默认设置，不含任何账号 / 好友 / 消息数据。

App 首次安装时若数据目录里没有 sparkfire.db，会把 assets/seed/sparkfire.db 种进去。
因此这个文件必须是空库 —— 任何真实数据一旦打进安装包，所有下载者都能看到。
"""
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from server import db  # 只取 SCHEMA / DEFAULT_SETTINGS，不触碰本机数据目录

out = pathlib.Path(__file__).resolve().parent / "app" / "assets" / "seed" / "sparkfire.db"
out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    out.unlink()

conn = sqlite3.connect(out)
conn.executescript(db.SCHEMA)
for key, value in db.DEFAULT_SETTINGS.items():
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
conn.commit()
conn.close()

print("wrote", out)
