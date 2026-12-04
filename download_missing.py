import os
import requests
import json
from urllib.parse import quote
import time

# 配置
SAVE_DIR = "wiki_original_images"      # 保存目录（和之前一样）
WIKI_DOMAIN = "pvzghtrpv.fandom.com"
API_URL = f"https://{WIKI_DOMAIN}/zh/api.php"
PROXY = "http://127.0.0.1:7897"         # 你的代理端口（请确认）

# 要下载的文件列表（从 all_pages.txt 中提取的 File: 名称，去掉 "File:" 前缀）
missing_files = [
    "Applayer Play.gif",
    "Opticaltrop Idle.gif",
    "GameInitBox.png",
    "GameInitBoxBottomLeft.png",
    "GameInitBoxBottomMiddle.png",
    "GameInitBoxBottomRight.png",
    "GameInitBoxCenterLeft.png",
    "GameInitBoxCenterMiddle.png",
    "GameInitBoxCenterRight.png",
    "GameInitBoxTopLeft.png",
    "GameInitBoxTopMiddle.png",
    "GameInitBoxTopRight.png",
    "PointsMap.png",
    "Seeds.png",
    "Site-background-dark",
    "Site-background-light",
    "T Charas.png",
    "Wiki.png",
    "关卡.jpg",
    "关卡制作器.png",
    "关卡开始时皇后地砖杀死坚果.png",
    "地图重置.png",
    "植物大战僵尸GhTr ~ Perfect Voyage.jpg",
    "湖居者的镇魂曲.mp3",
    "磁力菇吸取萤火虫灯.png",
    "谜题之洞 流淌之水.jpg",
    "Favicon.ico",
    "Sunflower_Idle.gif",
    "Peashooter_Attack.gif",
    "GIF_2026-1-28_2-24-02.gif",
    "Applayer Idle.gif",   # 你之前可能也缺这个
]

# 创建保存目录（如果不存在）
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
    """下载文件并保存到 SAVE_DIR"""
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
    print(f"将下载 {len(missing_files)} 个文件到 '{SAVE_DIR}'")
    for name in missing_files:
        # 注意：如果文件名包含空格，API 能处理，无需额外编码
        url = get_file_url(name)
        if url:
            download_file(name, url)
        time.sleep(0.5)  # 避免请求过快
    print("\n完成！")

if __name__ == "__main__":
    main()