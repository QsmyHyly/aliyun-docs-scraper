import asyncio
from playwright.async_api import async_playwright, Page

from src import db

NOTICE_LIST_URL = "https://www.aliyun.com/notice/"


async def extract_notice_list(page: Page):
    return await page.evaluate("""
        () => {
            const items = document.querySelectorAll('.a985a20c75ef5771a7e4a711f9ddb6b9_notice-info-container');
            const results = [];
            for (const item of items) {
                const link = item.querySelector('a');
                const titleEl = item.querySelector('.a985a20c75ef5771a7e4a711f9ddb6b9_notice-info-title');
                const timeEl = item.querySelector('.a985a20c75ef5771a7e4a711f9ddb6b9_notice-info-release-time');
                results.push({
                    title: titleEl?.textContent?.trim() || '',
                    releaseTime: timeEl?.textContent?.trim() || '',
                    url: link?.href || ''
                });
            }
            return results;
        }
    """)


async def has_next_page(page: Page):
    return await page.evaluate("""
        () => {
            const items = document.querySelectorAll('.ant-pagination-item');
            const active = document.querySelector('.ant-pagination-item-active');
            if (!active || items.length === 0) return false;
            return parseInt(active.textContent.trim()) < parseInt(items[items.length - 1].textContent.trim());
        }
    """)


async def click_next_page(page: Page):
    clicked = await page.evaluate("""
        () => {
            const active = document.querySelector('.ant-pagination-item-active');
            if (!active) return false;
            const nextPageNum = parseInt(active.textContent.trim()) + 1;
            const nextItem = document.querySelector('.ant-pagination-item-' + nextPageNum);
            if (nextItem) { nextItem.click(); return true; }
            const jumpNext = document.querySelector('.ant-pagination-jump-next');
            if (jumpNext) { jumpNext.click(); return true; }
            return false;
        }
    """)
    if clicked:
        await asyncio.sleep(2)
    return clicked


async def crawl_notice_list(max_items=100):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        print(f"[公告列表] 导航到 {NOTICE_LIST_URL}")
        await page.goto(NOTICE_LIST_URL, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)

        all_notices = []
        page_num = 0
        while len(all_notices) < max_items:
            page_num += 1
            notices = await extract_notice_list(page)
            print(f"[公告列表] 第 {page_num} 页: {len(notices)} 条")
            all_notices.extend(notices)
            if len(all_notices) >= max_items:
                break
            if not await has_next_page(page):
                break
            if not await click_next_page(page):
                break

        all_notices = all_notices[:max_items]
        saved = 0
        for n in all_notices:
            if db.save_notice_list_item(url=n["url"], title=n["title"], category="全部", release_time=n["releaseTime"]):
                saved += 1
        await browser.close()
        print(f"\n[公告列表] 完成! 爬取 {len(all_notices)} 条, 新收录 {saved} 条")
        return len(all_notices)


async def crawl_notice_detail(notice_list_items, max_items=None, delay=1.5):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        items = notice_list_items[:max_items] if max_items else notice_list_items
        total = len(items)
        success = 0
        for i, item in enumerate(items):
            url = item["url"]
            if db.is_notice_detail_saved(url):
                print(f"  [{i+1}/{total}] [跳过] {item['title']}")
                continue
            print(f"  [{i+1}/{total}] {item['title']}")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(3)
            except Exception as e:
                print(f"    [错误] {e}")
                continue
            detail = await page.evaluate("""
                () => {
                    function qs(sel) { const e = document.querySelector(sel); return e ? e.textContent.trim() : ''; }
                    function qsByClass(p) {
                        for (const e of document.querySelectorAll('[class]')) {
                            if (e.className && typeof e.className === 'string' && e.className.includes(p)) return e.textContent.trim();
                        }
                        return '';
                    }
                    const title = qs('h1') || qsByClass('notice-title');
                    const product = qsByClass('notice-product-name');
                    const releaseTime = qsByClass('notice-release-time');
                    let contentContainer = null;
                    for (const e of document.querySelectorAll('[class]')) {
                        if (e.className && typeof e.className === 'string' && e.className.includes('notice-content-container')) {
                            contentContainer = e; break;
                        }
                    }
                    return { title, product, releaseTime, content: contentContainer?.innerText || '' };
                }
            """)
            db.save_notice_detail(notice_list_id=item["id"], url=url, title=detail.get("title") or item["title"],
                                  product=detail.get("product", ""), release_time=detail.get("releaseTime") or item.get("release_time", ""),
                                  content=detail.get("content", ""))
            success += 1
            print(f"    [保存] {detail.get('title', '')[:40]}")
            await asyncio.sleep(delay)
        await browser.close()
        return success, total


async def crawl_all_notices(max_list_items=100, max_detail_items=None, delay=1.5):
    print("\n=== 阶段1: 爬取公告列表 ===\n")
    count = await crawl_notice_list(max_items=max_list_items)
    if count == 0:
        return 0, 0
    items = db.get_all_notice_list()
    print(f"\n=== 阶段2: 爬取公告详情 (共 {len(items)} 条) ===\n")
    return await crawl_notice_detail(items, max_items=max_detail_items, delay=delay)
