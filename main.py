import asyncio
import argparse
import sys

from src import db
from src.crawler import crawl_document_tree, crawl_document_contents, PRODUCT_MAP
from src.notice_crawler import crawl_all_notices

PRODUCTS = [
    {"label": "model-studio", "name": "百炼", "url": "https://help.aliyun.com/zh/model-studio/what-is-model-studio"},
    {"label": "user-center", "name": "用户中心", "url": "https://help.aliyun.com/zh/user-center/"},
    {"label": "openapi", "name": "OpenAPI", "url": "https://help.aliyun.com/zh/openapi/"},
    {"label": "oss", "name": "对象存储OSS", "url": "https://help.aliyun.com/zh/oss/"},
    {"label": "ram", "name": "RAM访问控制", "url": "https://help.aliyun.com/zh/ram/"},
    {"label": "account", "name": "账号管理", "url": "https://help.aliyun.com/zh/account/"},
    {"label": "product-category", "name": "云产品分类", "url": "https://help.aliyun.com/zh/product/163246.html"},
    {"label": "management-console", "name": "管理控制台", "url": "https://help.aliyun.com/zh/management-console/"},
]


async def crawl_product(product, skip_tree=False, max_pages=None, delay=1.0, batch_size=200, concurrency=5):
    """爬取单个产品的文档（支持断点续传：树已存在则跳过目录爬取，内容已存在则跳过保存）"""
    label = product["label"]
    name = product["name"]
    url = product["url"]

    if skip_tree:
        leaf_nodes = db.get_leaf_nodes_by_product(label)
        print(f"\n[跳过目录] [{name}] 使用已有数据，共 {len(leaf_nodes)} 个文档页\n")
    elif db.has_product_tree(label):
        leaf_nodes = db.get_leaf_nodes_by_product(label)
        print(f"\n[断点续传] [{name}] 目录树已存在，跳过爬取，共 {len(leaf_nodes)} 个文档页\n")
    else:
        print(f"\n{'='*50}")
        print(f"  [{name}] 阶段1: 爬取文档目录树")
        print(f"{'='*50}\n")
        leaf_nodes = await crawl_document_tree(url, product_label=label)

    if leaf_nodes:
        saved_count = sum(1 for n in leaf_nodes if db.is_document_saved(n["url"]))
        todo_count = len(leaf_nodes) - saved_count
        print(f"\n  [{name}] 阶段2: 爬取文档内容 (已存 {saved_count}, 待爬 {todo_count}, 共 {len(leaf_nodes)})\n")

        if todo_count > 0:
            success, total = await crawl_document_contents(
                leaf_nodes, max_pages=max_pages, delay=delay,
                batch_size=batch_size, concurrency=concurrency
            )
            print(f"\n  [{name}] 文档内容爬取完成: {success}/{total}")
        else:
            print(f"\n  [{name}] 所有文档已保存，无需爬取\n")
    else:
        print(f"\n[注意] [{name}] 没有找到需要爬取的文档页面\n")


async def main():
    parser = argparse.ArgumentParser(description="阿里云文档爬虫")
    parser.add_argument("--skip-tree", action="store_true", help="跳过文档目录树爬取")
    parser.add_argument("--max-pages", type=int, default=None, help="每产品最大爬取文档页数")
    parser.add_argument("--delay", type=float, default=1.0, help="页面爬取间隔（秒）")
    parser.add_argument("--stats", action="store_true", help="仅显示统计信息")
    parser.add_argument("--notices", action="store_true", help="仅爬取公告（不爬文档）")
    parser.add_argument("--all", action="store_true", help="同时爬取产品和公告")
    parser.add_argument("--max-notices", type=int, default=100, help="最大爬取公告数量（默认100）")
    parser.add_argument("--batch-size", type=int, default=200, help="每批爬取页数后重启浏览器（默认200）")
    parser.add_argument("--concurrency", type=int, default=5, help="并发页面数（默认5）")
    parser.add_argument("--product", type=str, default=None,
                        help="指定爬取的产品标签，如 model-studio / user-center / openapi / oss，不指定则爬全部")
    args = parser.parse_args()

    db.init_db()

    if args.stats:
        stats = db.get_stats()
        print(f"\n{'='*55}")
        print(f"  数据库统计")
        print(f"{'='*55}")
        print(f"  公告列表条目:       {stats['notice_list']}")
        print(f"  已保存公告详情:     {stats['notice_detail']}")
        print(f"  常用产品链接:       {stats['common_links']}")
        print(f"  {'─'*50}")
        for p in stats['products']:
            product_label = p['product'] or '(未标记)'
            print(f"  {product_label:<20}  树节点: {p['nodes']:>4}  文档页: {p['leaves']:>4}")
        print(f"  {'─'*50}")
        print(f"  合计              树节点: {stats['tree_nodes']:>4}  文档页: {stats['leaf_pages']:>4}")
        print(f"  已保存内容页:      {stats['saved_pages']}")
        print(f"{'='*55}\n")
        return

    # 确定要爬取的产品列表
    should_crawl_docs = not args.notices or args.all
    should_crawl_notices = args.notices or args.all

    if should_crawl_docs:
        if args.product:
            products_to_crawl = [p for p in PRODUCTS if p["label"] == args.product]
            if not products_to_crawl:
                print(f"[错误] 未知产品标签: {args.product}，可选: {', '.join(p['label'] for p in PRODUCTS)}")
                return
        else:
            products_to_crawl = PRODUCTS

        for product in products_to_crawl:
            await crawl_product(product, skip_tree=args.skip_tree, max_pages=args.max_pages,
                                delay=args.delay, batch_size=args.batch_size, concurrency=args.concurrency)

    if should_crawl_notices:
        print(f"\n{'='*50}")
        print(f"  公告爬取")
        print(f"{'='*50}\n")
        notice_success, notice_total = await crawl_all_notices(
            max_list_items=args.max_notices,
            max_detail_items=args.max_notices,
            delay=args.delay
        )

    stats = db.get_stats()
    print(f"\n{'='*55}")
    print(f"  最终统计")
    print(f"{'='*55}")
    for p in stats['products']:
        product_label = p['product'] or '(未标记)'
        print(f"  {product_label:<20}  树节点: {p['nodes']:>4}  文档页: {p['leaves']:>4}")
    print(f"  {'─'*50}")
    print(f"  合计              树节点: {stats['tree_nodes']:>4}  文档页: {stats['leaf_pages']:>4}")
    print(f"  已保存文档内容:    {stats['saved_pages']}")
    print(f"  常用产品链接:      {stats['common_links']}")
    print(f"  公告列表条目:      {stats['notice_list']}")
    print(f"  已保存公告详情:    {stats['notice_detail']}")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    asyncio.run(main())
