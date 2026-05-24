import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aliyun_docs.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_tree (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            parent_id INTEGER REFERENCES document_tree(id),
            title TEXT NOT NULL,
            url TEXT,
            level INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0,
            full_path TEXT,
            product TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    try:
        cursor.execute("ALTER TABLE document_tree ADD COLUMN product TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_content (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tree_node_id INTEGER REFERENCES document_tree(id),
            url TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            product TEXT,
            update_time TEXT,
            content TEXT,
            saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_document_tree_parent ON document_tree(parent_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_document_content_url ON document_content(url)")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notice_list (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT '',
            release_time TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notice_detail (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notice_list_id INTEGER REFERENCES notice_list(id),
            url TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            product TEXT DEFAULT '',
            release_time TEXT DEFAULT '',
            content TEXT,
            saved_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notice_list_url ON notice_list(url)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notice_detail_url ON notice_detail(url)")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS common_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            product TEXT DEFAULT '',
            url TEXT UNIQUE NOT NULL,
            category TEXT DEFAULT '',
            description TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_common_links_category ON common_links(category)")
    conn.commit()
    conn.close()
    print(f"[DB] 数据库初始化完成: {DB_PATH}")


def insert_tree_node(parent_id, title, url, level, sort_order, full_path, product=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO document_tree (parent_id, title, url, level, sort_order, full_path, product) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (parent_id, title, url, level, sort_order, full_path, product)
    )
    node_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return node_id


def save_document_content(tree_node_id, url, title, product, update_time, content):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO document_content (tree_node_id, url, title, product, update_time, content) VALUES (?, ?, ?, ?, ?, ?)",
        (tree_node_id, url, title, product, update_time, content)
    )
    conn.commit()
    conn.close()


def get_document_content_info(url):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, update_time, saved_at FROM document_content WHERE url = ?", (url,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def is_document_saved(url):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM document_content WHERE url = ?", (url,))
    row = cursor.fetchone()
    conn.close()
    return row is not None


def get_leaf_nodes_by_product(product):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, url, title, full_path FROM document_tree WHERE url IS NOT NULL AND url != '' AND product = ? ORDER BY full_path",
        (product,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def has_product_tree(product):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM document_tree WHERE product = ?", (product,))
    count = cursor.fetchone()["count"]
    conn.close()
    return count > 0


def save_notice_list_item(url, title, category, release_time):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO notice_list (url, title, category, release_time) VALUES (?, ?, ?, ?)",
                   (url, title, category, release_time))
    row_id = cursor.lastrowid
    if row_id is None:
        cursor.execute("SELECT id FROM notice_list WHERE url = ?", (url,))
        row = cursor.fetchone()
        row_id = row["id"] if row else None
    conn.commit()
    conn.close()
    return row_id


def save_notice_detail(notice_list_id, url, title, product, release_time, content):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO notice_detail (notice_list_id, url, title, product, release_time, content) VALUES (?, ?, ?, ?, ?, ?)",
                   (notice_list_id, url, title, product, release_time, content))
    conn.commit()
    conn.close()


def is_notice_detail_saved(url):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM notice_detail WHERE url = ?", (url,))
    row = cursor.fetchone()
    conn.close()
    return row is not None


def get_all_notice_list():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, url, title, category, release_time FROM notice_list ORDER BY release_time DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def save_common_link(title, product, url, category="", description=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO common_links (title, product, url, category, description) VALUES (?, ?, ?, ?, ?)",
                   (title, product, url, category, description))
    conn.commit()
    conn.close()


def get_all_common_links(category=None):
    conn = get_connection()
    cursor = conn.cursor()
    if category:
        cursor.execute("SELECT id, title, product, url, category, description FROM common_links WHERE category = ? ORDER BY product, title", (category,))
    else:
        cursor.execute("SELECT id, title, product, url, category, description FROM common_links ORDER BY category, product, title")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_stats():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM document_tree")
    tree_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM document_content")
    content_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM document_tree WHERE url IS NOT NULL AND url != ''")
    leaf_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM notice_list")
    notice_list_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM notice_detail")
    notice_detail_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM common_links")
    common_links_count = cursor.fetchone()["count"]
    cursor.execute("""
        SELECT product, COUNT(*) as nodes,
               SUM(CASE WHEN url IS NOT NULL AND url != '' THEN 1 ELSE 0 END) as leaves
        FROM document_tree GROUP BY product ORDER BY product
    """)
    product_stats = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {
        "tree_nodes": tree_count,
        "leaf_pages": leaf_count,
        "saved_pages": content_count,
        "notice_list": notice_list_count,
        "notice_detail": notice_detail_count,
        "common_links": common_links_count,
        "products": product_stats
    }


def get_product_tree(product):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, parent_id, title, url, level, sort_order, full_path FROM document_tree WHERE product = ? ORDER BY level, sort_order",
        (product,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_document_content(tree_node_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM document_content WHERE tree_node_id = ?", (tree_node_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_document_content_by_url(url):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM document_content WHERE url = ?", (url,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None
