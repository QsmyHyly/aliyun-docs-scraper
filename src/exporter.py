import os
import sqlite3

from src import db

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exports")


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def export_product_docs(product_label, include_meta=True):
    ensure_output_dir()

    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT dt.full_path, dt.title, dc.url, dc.title, dc.product, dc.update_time, dc.content
        FROM document_tree dt
        JOIN document_content dc ON dt.id = dc.tree_node_id
        WHERE dt.product = ? AND dt.url IS NOT NULL AND dt.url != ''
        ORDER BY dt.full_path
    """, (product_label,))
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return None, 0, "未找到文档内容"

    safe_name = product_label.replace("/", "_").replace(" ", "_")
    output_path = os.path.join(OUTPUT_DIR, f"{safe_name}_docs.txt")

    chunks = []
    count = 0
    for row in rows:
        full_path, tree_title, url, doc_title, product, update_time, content = row
        if not content:
            continue

        buf = []
        if include_meta:
            buf.append("---\n")
            buf.append(f"title: {doc_title or tree_title}\n")
            buf.append(f"product: {product or product_label}\n")
            buf.append(f"url: {url}\n")
            if update_time:
                buf.append(f"update_time: {update_time}\n")
            buf.append(f"full_path: {full_path}\n")
            buf.append("---\n\n")

        buf.append(content.strip())
        buf.append("\n\n---\n\n")
        chunks.append("".join(buf))
        count += 1

    with open(output_path, "w", encoding="utf-8") as f:
        f.writelines(chunks)

    file_size = os.path.getsize(output_path)
    return output_path, count, f"成功导出 {count} 篇文档，文件大小: {file_size / 1024:.1f} KB"


def export_notices(max_items=None, include_meta=True):
    ensure_output_dir()
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM notice_detail ORDER BY release_time DESC")
    rows = cursor.fetchall()
    conn.close()

    items = rows[:max_items] if max_items else rows
    if not items:
        return None, 0, "未找到公告"

    output_path = os.path.join(OUTPUT_DIR, "notices.txt")
    chunks = []
    count = 0
    for row in items:
        if not row.get("content"):
            continue
        buf = []
        if include_meta:
            buf.append("---\n")
            buf.append(f"title: {row['title']}\n")
            buf.append(f"product: {row['product']}\n")
            buf.append(f"url: {row['url']}\n")
            buf.append(f"release_time: {row['release_time']}\n")
            buf.append("---\n\n")
        buf.append(row["content"].strip())
        buf.append("\n\n---\n\n")
        chunks.append("".join(buf))
        count += 1

    with open(output_path, "w", encoding="utf-8") as f:
        f.writelines(chunks)

    file_size = os.path.getsize(output_path)
    return output_path, count, f"成功导出 {count} 条公告，文件大小: {file_size / 1024:.1f} KB"


def export_doc_list(doc_ids, label="export", include_meta=True):
    """按 tree_node_id 列表导出文档合集"""
    ensure_output_dir()
    if not doc_ids:
        return None, 0, "导出列表为空"

    placeholders = ",".join("?" * len(doc_ids))
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute(f"""
        SELECT dt.full_path, dt.title, dc.url, dc.title, dc.product, dc.update_time, dc.content
        FROM document_tree dt
        JOIN document_content dc ON dt.id = dc.tree_node_id
        WHERE dt.id IN ({placeholders})
        ORDER BY dt.product, dt.full_path
    """, doc_ids)
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return None, 0, "未找到文档内容"

    safe_name = label.replace("/", "_").replace(" ", "_")
    output_path = os.path.join(OUTPUT_DIR, f"{safe_name}_export.txt")

    chunks = []
    count = 0
    for row in rows:
        full_path, tree_title, url, doc_title, product, update_time, content = row
        if not content:
            continue

        buf = []
        if include_meta:
            buf.append("---\n")
            buf.append(f"title: {doc_title or tree_title}\n")
            buf.append(f"product: {product or label}\n")
            buf.append(f"url: {url}\n")
            if update_time:
                buf.append(f"update_time: {update_time}\n")
            buf.append(f"full_path: {full_path}\n")
            buf.append("---\n\n")

        buf.append(content.strip())
        buf.append("\n\n---\n\n")
        chunks.append("".join(buf))
        count += 1

    with open(output_path, "w", encoding="utf-8") as f:
        f.writelines(chunks)

    file_size = os.path.getsize(output_path)
    return output_path, count, f"成功导出 {count} 篇文档，文件大小: {file_size / 1024:.1f} KB"


def get_export_dir():
    ensure_output_dir()
    return OUTPUT_DIR
