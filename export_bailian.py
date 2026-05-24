"""百炼文档导出脚本
从 SQLite 数据库查询百炼相关文档 → 加载到内存 → 一次性写入 txt 文件
"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aliyun_docs.db")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "百炼_文档合集.txt")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # ── 1. 从数据库加载到内存 ──
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 方案 A：通过 document_content.product 匹配「大模型服务平台百炼」
    cursor.execute("""
        SELECT dc.url, dc.title, dc.product, dc.update_time, dc.content,
               dt.full_path, dt.title AS tree_title
        FROM document_content dc
        LEFT JOIN document_tree dt ON dc.tree_node_id = dt.id
        WHERE dc.product = '大模型服务平台百炼'
        ORDER BY dt.full_path
    """)
    rows_a = cursor.fetchall()

    # 方案 B：通过 document_tree.product = 'model-studio' 补充
    cursor.execute("""
        SELECT dc.url, dc.title, dc.product, dc.update_time, dc.content,
               dt.full_path, dt.title AS tree_title
        FROM document_tree dt
        JOIN document_content dc ON dt.id = dc.tree_node_id
        WHERE dt.product = 'model-studio'
          AND dt.url IS NOT NULL AND dt.url != ''
        ORDER BY dt.full_path
    """)
    rows_b = cursor.fetchall()

    conn.close()

    # ── 2. 合并去重（按 url）──
    seen = set()
    all_rows = []
    for rows in (rows_a, rows_b):
        for row in rows:
            url = row["url"]
            if url not in seen:
                seen.add(url)
                all_rows.append(row)

    print(f"[导出] 方案A (document_content.product) 找到 {len(rows_a)} 篇")
    print(f"[导出] 方案B (document_tree.product)   找到 {len(rows_b)} 篇")
    print(f"[导出] 去重后共计 {len(all_rows)} 篇文档")

    if not all_rows:
        print("[导出] 未找到百炼相关文档，退出。")
        return

    # ── 3. 构建导出文本（内存拼接）──
    chunks = []
    count = 0
    for row in all_rows:
        content = (row["content"] or "").strip()
        if not content:
            continue

        title = row["title"] or row["tree_title"] or ""
        product = row["product"] or "大模型服务平台百炼"
        url = row["url"] or ""
        update_time = row["update_time"] or ""
        full_path = row["full_path"] or ""

        buf = []
        buf.append("---\n")
        buf.append(f"title: {title}\n")
        buf.append(f"product: {product}\n")
        buf.append(f"url: {url}\n")
        if update_time:
            buf.append(f"update_time: {update_time}\n")
        if full_path:
            buf.append(f"full_path: {full_path}\n")
        buf.append("---\n\n")
        buf.append(content)
        buf.append("\n\n---\n\n")
        chunks.append("".join(buf))
        count += 1

    # ── 4. 一次性写入文件 ──
    full_text = "".join(chunks)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(full_text)

    file_size_kb = os.path.getsize(OUTPUT_FILE) / 1024
    print(f"[导出] ✅ 成功导出 {count} 篇百炼文档")
    print(f"[导出] 文件: {OUTPUT_FILE}")
    print(f"[导出] 大小: {file_size_kb:.1f} KB")


if __name__ == "__main__":
    main()
