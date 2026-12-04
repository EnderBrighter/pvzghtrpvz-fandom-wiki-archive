import os
import sys
import requests
import time

# 配置
SAVE_DIR = "wiki_original_images"      # 保存目录
WIKI_DOMAIN = "pvzghtrpv.fandom.com"
API_URL = f"https://{WIKI_DOMAIN}/zh/api.php"
PROXY = "http://127.0.0.1:7897"         # 你的代理端口

# 默认列表文件名
DEFAULT_LIST_FILE = "missing.txt"

def get_file_list(file_path):
    """从文件读取文件名列表，每行一个，忽略空行和注释（#开头）"""
    if not os.path.exists(file_path):
        print(f"❌ 文件不存在: {file_path}")
        sys.exit(1)
    with open(file_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    if not lines:
        print(f"⚠️ 文件 {file_path} 为空或没有有效条目")
        sys.exit(1)
    return lines

# 解析命令行参数
if len(sys.argv) > 1:
    list_file = sys.argv[1]
else:
    list_file = DEFAULT_LIST_FILE

missing_files = get_file_list(list_file)
print(f"从 '{list_file}' 读取到 {len(missing_files)} 个文件")

# 创建保存目录
os.makedirs(SAVE_DIR, exist_ok=True)

# 设置代理
proxies = {
    "http": PROXY,
    "https": PROXY,
} if PROXY else None

session = requests.Session()
if proxies:
    session.proxies.update(proxies)

def get_file_url(filename):
    """通过 MediaWiki API 获取文件的原始下载 URL"""
    params = {
        "action": "query",
        "titles": f"File:{filename}",
        "prop": "imageinfo",
        "iiprop": "url",
        "format": "json"
    }
    try:
        resp = session.get(API_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            if "imageinfo" in page:
                return page["imageinfo"][0]["url"]
        print(f"⚠️ 未找到文件: {filename}")
        return None
    except Exception as e:
        print(f"❌ API 请求失败 ({filename}): {e}")
        return None

def download_file(filename, url):
    """下载文件并保存到 SAVE_DIR，如果已存在则跳过"""
    local_path = os.path.join(SAVE_DIR, filename)
    if os.path.exists(local_path):
        print(f"⏭️ 已存在: {filename}")
        return True

    try:
        resp = session.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(local_path, "wb") as f:
            for chunk in resp.iter_content(8192):
                if chunk:
                    f.write(chunk)
        print(f"✅ 下载成功: {filename}")
        return True
    except Exception as e:
        print(f"❌ 下载失败 ({filename}): {e}")
        return False

def main():
    for name in missing_files:
        url = get_file_url(name)
        if url:
            download_file(name, url)
        time.sleep(0.5)  # 避免请求过快
    print("\n完成！")

if __name__ == "__main__":
    main()