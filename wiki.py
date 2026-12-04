import json
import os
import re
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, unquote  # 新增unquote用于解码URL编码
from tqdm import tqdm

# 配置
JSON_PATH = "all_pages.json"
SAVE_DIR = "wiki_original_images"
WIKI_DOMAIN = "pvzghtrpv.fandom.com"
BASE_URL = f"https://{WIKI_DOMAIN}/zh/wiki/"
TIMEOUT = 20
RETRY_TIMES = 3

# 全局去重记录
downloaded_urls = set()
downloaded_filenames = set()

def create_save_dir():
    if not os.path.exists(SAVE_DIR):
        os.makedirs(SAVE_DIR)
        print(f"保存目录: {os.path.abspath(SAVE_DIR)}")

def get_original_image_info(thumb_url):
    """提取原图URL + 解码后的正确文件名（核心修复）"""
    # 1. 提取原图URL
    original_url = re.sub(r'/revision/latest/scale-to-width-down/.*?(\?|$)', '/revision/latest\\1', thumb_url)
    
    # 2. 提取原始文件名并解码URL编码（解决%E8%AF%95这类问题）
    # 匹配/images/后的完整文件名（包含可能的URL编码）
    filename_match = re.search(r'/images/.*?/([^/]+?)\.(png|jpg|jpeg|gif|webp)', original_url, re.IGNORECASE)
    if filename_match:
        # 提取并解码文件名（关键步骤：将%XX转换为中文/符号）
        encoded_name = filename_match.group(1)
        decoded_name = unquote(encoded_name)  # 核心解码：%E8%AF%95 → 试
        ext = filename_match.group(2).lower()
        original_filename = f"{decoded_name}.{ext}"
    else:
        # 容错：无法提取时用哈希生成文件名
        original_filename = f"img_{hash(original_url) % 10000}.png"
    
    # 3. 替换操作系统不允许的特殊字符（避免保存失败）
    invalid_chars = r'[\\/:*?"<>|]'
    original_filename = re.sub(invalid_chars, "_", original_filename)
    
    return original_url, original_filename

def extract_images_from_page(title):
    """从页面提取图片信息"""
    encoded_title = quote(title.replace(" ", "_"), safe='/:~')
    page_url = f"{BASE_URL}{encoded_title}"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0 Safari/537.36",
        "Referer": BASE_URL
    }
    
    for retry in range(RETRY_TIMES):
        try:
            response = requests.get(page_url, headers=headers, timeout=TIMEOUT)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "html.parser")
            img_tags = soup.find_all("img", src=True)
            image_info_list = []
            
            for img in img_tags:
                src = img["src"]
                if f"static.wikia.nocookie.net/{WIKI_DOMAIN.split('.')[0]}" in src:
                    original_url, original_filename = get_original_image_info(src)
                    image_info_list.append((original_url, original_filename))
            
            return list(set(image_info_list))
        
        except Exception as e:
            if retry < RETRY_TIMES - 1:
                time.sleep(1)
            else:
                print(f"⚠️ 页面[{title}]提取失败: {str(e)}")
                return []

def download_image(url, filename):
    """下载图片（带编码修复和去重）"""
    if url in downloaded_urls:
        return False, "已下载过"
    
    # 处理文件名重复
    final_filename = filename
    if final_filename in downloaded_filenames:
        base, ext = os.path.splitext(filename)
        count = 1
        while f"{base}_{count}{ext}" in downloaded_filenames:
            count += 1
        final_filename = f"{base}_{count}{ext}"
    
    save_path = os.path.join(SAVE_DIR, final_filename)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=TIMEOUT, stream=True)
        if response.status_code == 200:
            with open(save_path, "wb") as f:
                for chunk in response.iter_content(1024):
                    if chunk:
                        f.write(chunk)
            downloaded_urls.add(url)
            downloaded_filenames.add(final_filename)
            return True, f"成功: {final_filename}"
        return False, f"失败（状态码: {response.status_code}）"
    except Exception as e:
        return False, f"失败（错误: {str(e)}）"

def main():
    create_save_dir()
    
    # 解析JSON
    try:
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        pages = data.get("query", {}).get("allpages", [])
        if not pages:
            raise ValueError("未找到query.allpages列表")
        print(f"已加载{len(pages)}个页面，开始处理...")
    except Exception as e:
        print(f"JSON解析失败: {str(e)}")
        return
    
    # 下载图片
    total_success = 0
    total_duplicates = 0
    failed_pages = []
    
    for page in tqdm(pages, desc="总进度"):
        title = page.get("title", f"未知页面_{page.get('pageid', '')}")
        image_info_list = extract_images_from_page(title)
        
        if not image_info_list:
            failed_pages.append(title)
            continue
        
        page_success = 0
        page_duplicates = 0
        for url, filename in image_info_list:
            if url in downloaded_urls:
                page_duplicates += 1
                continue
            
            success, msg = download_image(url, filename)
            if success:
                page_success += 1
                total_success += 1
        
        if page_success == 0 and page_duplicates == 0:
            failed_pages.append(title)
        else:
            total_duplicates += page_duplicates
    
    # 结果统计
    print(f"\n===== 下载结果 =====")
    print(f"总页面数: {len(pages)}")
    print(f"成功下载: {total_success}张，跳过重复: {total_duplicates}张")
    print(f"失败页面: {len(failed_pages)}个")
    print(f"保存目录: {os.path.abspath(SAVE_DIR)}")

if __name__ == "__main__":
    main()
    