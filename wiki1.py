import json
import os
import re
import time
import asyncio
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, unquote
from tqdm import tqdm
from playwright.async_api import async_playwright

# ==================== 配置 ====================
JSON_PATH = "all_pages.json"
SAVE_DIR = "wiki_original_images"
WIKI_DOMAIN = "pvzghtrpv.fandom.com"
BASE_URL = f"https://{WIKI_DOMAIN}/zh/wiki/"
PROXY = "http://127.0.0.1:7897"          # 你的代理端口（请确认）
MAX_RETRIES_PER_PAGE = 3                 # 每个页面最多尝试次数
MAX_EXTRA_ROUNDS = 2                     # 失败页面额外重试轮数

downloaded_urls = set()
downloaded_filenames = set()

# ==================== 辅助函数 ====================
def create_save_dir():
    if not os.path.exists(SAVE_DIR):
        os.makedirs(SAVE_DIR)
        print(f"保存目录: {os.path.abspath(SAVE_DIR)}")

def get_original_image_info(thumb_url):
    """提取原图 URL 和解码后的文件名"""
    original_url = re.sub(r'/revision/latest/scale-to-width-down/.*?(\?|$)', '/revision/latest\\1', thumb_url)
    filename_match = re.search(r'/images/.*?/([^/]+?)\.(png|jpg|jpeg|gif|webp)', original_url, re.IGNORECASE)
    if filename_match:
        encoded_name = filename_match.group(1)
        decoded_name = unquote(encoded_name)
        ext = filename_match.group(2).lower()
        filename = f"{decoded_name}.{ext}"
    else:
        filename = f"img_{hash(original_url) % 10000}.png"
    filename = re.sub(r'[\\/:*?"<>|]', '_', filename)   # 过滤非法字符
    return original_url, filename

# ==================== Playwright 页面获取（修复超时） ====================
async def fetch_page_with_playwright(page, title):
    """使用 Playwright 获取页面 HTML，自动绕过 Cloudflare"""
    encoded_title = quote(title.replace(" ", "_"), safe='/:~')
    page_url = f"{BASE_URL}{encoded_title}"
    for attempt in range(MAX_RETRIES_PER_PAGE):
        try:
            # 改为 domcontentloaded，避免等待广告/分析请求
            await page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
            
            # 尝试点击 Cookie 接受按钮（如果存在）
            try:
                accept_btn = await page.wait_for_selector('button:has-text("Accept")', timeout=3000)
                if accept_btn:
                    await accept_btn.click()
                    await page.wait_for_timeout(1000)
            except:
                pass

            # 额外等待 2 秒，让动态内容加载
            await page.wait_for_timeout(2000)

            content = await page.content()
            if "Just a moment" in content:
                print(f"  页面[{title}] 遇到 Cloudflare，等待 5 秒重试...")
                await asyncio.sleep(5)
                continue
            return BeautifulSoup(content, "html.parser")
        except Exception as e:
            print(f"  页面[{title}] 请求失败 (尝试 {attempt+1}/{MAX_RETRIES_PER_PAGE}): {str(e)}")
            await asyncio.sleep(2)
    return None

# ==================== 图片下载（使用 requests + 代理） ====================
def download_image_with_retry(url, filename):
    """使用 requests 下载图片（带重试）"""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"}
    proxies = {"http": PROXY, "https": PROXY} if PROXY else None
    for attempt in range(3):
        try:
            if url in downloaded_urls:
                return False, "已下载过"
            final_filename = filename
            if final_filename in downloaded_filenames:
                base, ext = os.path.splitext(filename)
                count = 1
                while f"{base}_{count}{ext}" in downloaded_filenames:
                    count += 1
                final_filename = f"{base}_{count}{ext}"
            save_path = os.path.join(SAVE_DIR, final_filename)
            response = requests.get(url, headers=headers, timeout=30, stream=True, proxies=proxies)
            if response.status_code == 200:
                with open(save_path, "wb") as f:
                    for chunk in response.iter_content(1024):
                        if chunk:
                            f.write(chunk)
                downloaded_urls.add(url)
                downloaded_filenames.add(final_filename)
                return True, f"成功: {final_filename}"
            else:
                raise Exception(f"状态码 {response.status_code}")
        except Exception as e:
            print(f"    下载重试 {attempt+1}/3: {str(e)}")
            time.sleep(2)
    return False, "下载失败"

async def process_page(page, title):
    """处理单个页面：提取图片列表并下载"""
    soup = await fetch_page_with_playwright(page, title)
    if soup is None:
        return 0, 0, True   # 完全失败

    img_tags = soup.find_all("img", src=True)
    image_info_list = []
    for img in img_tags:
        src = img.get("src")
        if src and f"static.wikia.nocookie.net/{WIKI_DOMAIN.split('.')[0]}" in src:
            original_url, filename = get_original_image_info(src)
            image_info_list.append((original_url, filename))
    image_info_list = list(set(image_info_list))

    if not image_info_list:
        return 0, 0, True

    page_success = 0
    page_duplicates = 0
    for url, filename in image_info_list:
        if url in downloaded_urls:
            page_duplicates += 1
            continue
        success, msg = download_image_with_retry(url, filename)
        if success:
            page_success += 1
        else:
            print(f"    ⚠️ {msg}")

    if page_success == 0 and page_duplicates == 0:
        return 0, 0, True
    return page_success, page_duplicates, False

# ==================== 主函数 ====================
async def main_async():
    create_save_dir()

    # 加载页面列表
    try:
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        pages = data.get("query", {}).get("allpages", [])
        if not pages:
            raise ValueError("未找到 query.allpages 列表")
        print(f"已加载 {len(pages)} 个页面")
    except Exception as e:
        print(f"JSON 解析失败: {str(e)}")
        return

    async with async_playwright() as p:
        # 启动浏览器（使用代理）
        browser = await p.chromium.launch(
            headless=False,                # 显示浏览器窗口，便于观察
            proxy={"server": PROXY} if PROXY else None,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context()
        page = await context.new_page()
        await page.set_viewport_size({"width": 1280, "height": 800})

        # 测试访问
        test_soup = await fetch_page_with_playwright(page, "0.01")
        if test_soup:
            print("✅ Playwright 初始化成功，开始下载...")
        else:
            print("❌ Playwright 测试失败，请检查网络和代理")
            await browser.close()
            return

        failed_pages = []
        total_success = 0
        total_duplicates = 0

        # 第一轮处理
        print("\n开始第一轮下载...")
        for page_item in tqdm(pages, desc="总进度"):
            title = page_item.get("title", f"未知页面_{page_item.get('pageid', '')}")
            success, dup, fail = await process_page(page, title)
            total_success += success
            total_duplicates += dup
            if fail:
                failed_pages.append(title)

        # 额外重试轮
        for round_num in range(1, MAX_EXTRA_ROUNDS + 1):
            if not failed_pages:
                break
            print(f"\n第 {round_num+1} 轮重试（剩余 {len(failed_pages)} 个失败页面）...")
            remaining = []
            for title in tqdm(failed_pages, desc=f"重试轮 {round_num}"):
                success, dup, fail = await process_page(page, title)
                total_success += success
                total_duplicates += dup
                if fail:
                    remaining.append(title)
            failed_pages = remaining

        # 最终统计
        print(f"\n===== 下载结果 =====")
        print(f"总页面数: {len(pages)}")
        print(f"成功下载: {total_success} 张")
        print(f"跳过重复: {total_duplicates} 张")
        print(f"最终失败页面: {len(failed_pages)} 个")
        if failed_pages:
            print("失败页面列表（前 10 个）:")
            for t in failed_pages[:10]:
                print(f"  - {t}")
            if len(failed_pages) > 10:
                print(f"  ... 还有 {len(failed_pages)-10} 个")
        print(f"保存目录: {os.path.abspath(SAVE_DIR)}")

        await browser.close()

def main():
    asyncio.run(main_async())

if __name__ == "__main__":
    main()