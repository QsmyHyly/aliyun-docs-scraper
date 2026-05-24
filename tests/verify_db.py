import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3
from src import db

stats = db.get_stats()
print("=" * 50)
print("  数据库完整统计")
print("=" * 50)
print(f"  文档目录树节点:     {stats['tree_nodes']}")
print(f"  文档叶子页面:       {stats['leaf_pages']}")
print(f"  已保存文档内容:     {stats['saved_pages']}")
print(f"  公告列表条目:       {stats['notice_list']}")
print(f"  已保存公告详情:     {stats['notice_detail']}")

conn = sqlite3.connect(db.DB_PATH)
cursor = conn.cursor()

print("\n=== 公告时间范围 ===")
cursor.execute("SELECT MIN(release_time), MAX(release_time) FROM notice_detail")
row = cursor.fetchone()
print(f"  最早: {row[0]}")
print(f"  最晚: {row[1]}")

print("\n=== 前10条公告 ===")
cursor.execute("SELECT title, release_time FROM notice_list ORDER BY release_time DESC LIMIT 10")
for i, row in enumerate(cursor.fetchall(), 1):
    print(f"  {i}. [{row[1]}] {row[0]}")

print("\n=== 公告详情内容长度 TOP 5 ===")
cursor.execute("""
    SELECT title, LENGTH(content) as clen
    FROM notice_detail
    ORDER BY clen DESC LIMIT 5
""")
for row in cursor.fetchall():
    kb = row[1] / 1024
    print(f"  {row[0][:40]}: {kb:.1f} KB")

print(f"\n=== 数据库文件 ===")
db_size = os.path.getsize(db.DB_PATH)
print(f"  大小: {db_size / 1024 / 1024:.1f} MB")
print(f"  位置: {db.DB_PATH}")

conn.close()
