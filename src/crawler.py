import asyncio
import re
from urllib.parse import urljoin

from playwright.async_api import async_playwright, Page

from src import db

HELP_BASE = "https://help.aliyun.com"
PRODUCT_MAP = {
    "model-studio": {"name": "百炼", "url": "https://help.aliyun.com/zh/model-studio/what-is-model-studio"},
    "user-center": {"name": "用户中心", "url": "https://help.aliyun.com/zh/user-center/"},
    "openapi": {"name": "OpenAPI", "url": "https://help.aliyun.com/zh/openapi/"},
    "oss": {"name": "对象存储OSS", "url": "https://help.aliyun.com/zh/oss/"},
    "ram": {"name": "RAM访问控制", "url": "https://help.aliyun.com/zh/ram/"},
    "account": {"name": "账号管理", "url": "https://help.aliyun.com/zh/account/"},
    "product-category": {"name": "工单系统API", "url": "https://help.aliyun.com/zh/product/163246.html"},
    "management-console": {"name": "管理控制台", "url": "https://help.aliyun.com/zh/management-console/"},
}


async def expand_all_menus(page: Page):
    print("[Crawler] 展开折叠菜单...")
    for i in range(500):
        clicked = 0
        wrappers = await page.query_selector_all('.Menu--menuItemWrapper--bovg08G')
        for w in wrappers:
            chevron = await w.query_selector('[data-icon="chevron-right"]')
            if chevron:
                try:
                    await w.click()
                    clicked += 1
                except Exception:
                    pass
        if clicked == 0:
            break
        await asyncio.sleep(0.1)
    await asyncio.sleep(2)
    print("[Crawler] 菜单展开完成")


async def extract_menu_tree(page: Page):
    tree = await page.evaluate("""
        () => {
            function extractLi(li) {
                let text = null;
                let url = null;
                const directSpan = li.querySelector(':scope > span.Menu--menuItemText--oK3zD0t');
                if (directSpan) text = directSpan.textContent.trim();
                if (!text) {
                    const wrapper = li.querySelector(':scope > .Menu--menuItemWrapper--bovg08G .Menu--menuItemText--oK3zD0t');
                    if (wrapper) text = wrapper.textContent.trim();
                }
                const link = li.querySelector(':scope > a');
                if (link) {
                    const href = link.getAttribute('href');
                    if (href) url = href.split('?')[0];
                    if (!text) {
                        const spanInLink = link.querySelector('.Menu--menuItemText--oK3zD0t');
                        if (spanInLink) text = spanInLink.textContent.trim();
                    }
                }
                if (!text) return null;
                const subUl = li.querySelector(':scope > ul');
                const children = subUl ? extractUl(subUl) : [];
                return { title: text, url, children };
            }
            function extractUl(ul) {
                const items = [];
                for (const child of ul.children) {
                    if (child.tagName === 'LI') {
                        const item = extractLi(child);
                        if (item) items.push(item);
                    }
                }
                return items;
            }
            const container = document.querySelector('#common-menu-container');
            if (!container) return [];
            const items = [];
            for (const child of container.children) {
                if (child.tagName === 'LI') {
                    const item = extractLi(child);
                    if (item) items.push(item);
                } else if (child.tagName === 'UL') {
                    items.push(...extractUl(child));
                }
            }
            return items;
        }
    """)
    return tree


def flatten_tree(tree_nodes, product="", parent_id=None, level=0, path_parts=None):
    if path_parts is None:
        path_parts = []
    flattened = []
    for i, node in enumerate(tree_nodes):
        current_path = path_parts + [node["title"]]
        full_path = " / ".join(current_path)
        url = node.get("url")
        if url and not url.startswith("http"):
            url = urljoin(HELP_BASE, url)
        node_id = db.insert_tree_node(
            parent_id=parent_id, title=node["title"], url=url,
            level=level, sort_order=i, full_path=full_path, product=product
        )
        flattened.append({"id": node_id, "title": node["title"], "url": url, "level": level, "full_path": full_path, "children_count": len(node.get("children", []))})
        if node.get("children"):
            child_flat = flatten_tree(node["children"], product=product, parent_id=node_id, level=level + 1, path_parts=current_path)
            flattened.extend(child_flat)
    return flattened


async def save_document_page(page: Page, tree_node_id: int, url: str):
    info = db.get_document_content_info(url)
    if info:
        print(f"  [跳过] 已保存: {url}")
        return True

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
    except Exception as e:
        print(f"  [错误] 导航失败 {url}: {e}")
        return False

    try:
        metadata = await page.evaluate("""
            () => ({
                title: document.querySelector('h1')?.textContent?.trim() || '',
                product: document.querySelector('.HelpBodyHead--menuTitleText--u3StJYK')?.textContent?.trim() || '',
                updateTime: document.querySelector('.Header--updateTime--YXGPhcZ')?.textContent?.replace('更新时间：', '') || ''
            })
        """)
    except Exception:
        metadata = {"title": "", "product": "", "updateTime": ""}

    info = db.get_document_content_info(url)
    if info and info["update_time"] and metadata.get("updateTime") and info["update_time"] == metadata["updateTime"]:
        print(f"  [未更新] 文档无变更，跳过")
        return True

    content = None
    try:
        copy_btn = await page.query_selector('.CopyAsMarkdown--copyButton--SVGoWIG')
        if copy_btn:
            await copy_btn.click()
            await asyncio.sleep(1)
            content = await page.evaluate("async () => { try { return await navigator.clipboard.readText(); } catch(e) { return null; } }")
    except Exception:
        pass

    if not content:
        try:
            content = await page.evaluate("""
                () => {
                    const body = document.querySelector('.markdown-body');
                    if (!body) return null;
                    const title = document.querySelector('h1')?.textContent?.trim() || '';
                    let md = '# ' + title + '\\n\\n';
                    const headings = body.querySelectorAll('h1, h2, h3, h4, h5, h6');
                    for (const h of headings) {
                        const level = h.tagName.toLowerCase();
                        const prefix = '#'.repeat(parseInt(level[1]));
                        md += prefix + ' ' + h.textContent.trim() + '\\n\\n';
                        let node = h.nextElementSibling;
                        while (node && !/^H[1-6]$/.test(node.tagName)) {
                            if (node.tagName === 'P') md += node.textContent.trim() + '\\n\\n';
                            else if (node.tagName === 'UL' || node.tagName === 'OL') {
                                for (const li of node.querySelectorAll('li')) md += '- ' + li.textContent.trim() + '\\n';
                                md += '\\n';
                            } else if (node.tagName === 'PRE') {
                                const code = node.querySelector('code');
                                if (code) md += '```\\n' + code.textContent.trim() + '\\n```\\n\\n';
                            } else if (node.tagName === 'TABLE') md += '[表格内容略]\\n\\n';
                            node = node.nextElementSibling;
                        }
                    }
                    return md;
                }
            """)
        except Exception:
            pass

    title = metadata["title"] or url.rstrip("/").split("/")[-1]
    db.save_document_content(tree_node_id=tree_node_id, url=url, title=title,
                             product=metadata.get("product", ""), update_time=metadata.get("updateTime", ""), content=content or "")
    print(f"  [保存] {title}")
    return True


async def crawl_document_tree(base_url, product_label=""):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        print(f"[Crawler] 导航到 {base_url}")
        await page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(5)
        try:
            await page.wait_for_selector("#common-menu-container", state="attached", timeout=30000)
            print("[Crawler] 菜单容器已加载")
        except Exception:
            print("[Crawler] 未找到标准菜单容器")
            await browser.close()
            return []
        await expand_all_menus(page)
        tree = await extract_menu_tree(page)
        print(f"[Crawler] 提取到 {len(tree)} 个顶级目录节点")
        flattened = flatten_tree(tree, product=product_label)
        leaf_nodes = [n for n in flattened if n.get("url")]
        print(f"[Crawler] 文档目录共 {len(flattened)} 个节点，其中 {len(leaf_nodes)} 个叶子文档页")
        await browser.close()
    return leaf_nodes


async def crawl_document_contents(leaf_nodes, max_pages=None, delay=1.0, batch_size=200, concurrency=5):
    pages_to_crawl = leaf_nodes[:max_pages] if max_pages else leaf_nodes
    total = len(pages_to_crawl)
    success_count = 0
    sem = asyncio.Semaphore(concurrency)

    async def worker(page: Page, queue: asyncio.Queue):
        nonlocal success_count
        while True:
            try:
                node = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            idx = node["idx"]
            url = node["url"]
            print(f"[{idx}/{total}] {node['full_path']}")
            async with sem:
                try:
                    ok = await save_document_page(page, node["id"], url)
                    if ok:
                        success_count += 1
                except Exception as e:
                    print(f"  [错误] {e}")
                    try:
                        await page.goto("about:blank")
                    except Exception:
                        pass
                await asyncio.sleep(delay)

    for batch_start in range(0, total, batch_size):
        batch = pages_to_crawl[batch_start:batch_start + batch_size]
        batch_end = min(batch_start + batch_size, total)
        print(f"\n  [批次] {batch_start + 1} - {batch_end} / {total}\n")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                permissions=["clipboard-read", "clipboard-write"],
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            pages = [await context.new_page() for _ in range(min(concurrency, len(batch)))]
            queue = asyncio.Queue()
            for i, node in enumerate(batch):
                queue.put_nowait({**node, "idx": batch_start + i + 1})
            workers = [asyncio.create_task(worker(p, queue)) for p in pages]
            await asyncio.gather(*workers)
            await browser.close()
    return success_count, total
