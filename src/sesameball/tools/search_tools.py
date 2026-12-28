from langchain_core.tools import tool
import requests
from bs4 import BeautifulSoup
import urllib.parse

@tool
def web_search(query: str) -> str:
    """在互联网上搜索给定的关键词，返回搜索结果的摘要。"""
    try:
        # 使用 DuckDuckGo 的轻量级 HTML 接口（免费无需 API Key）
        url = "https://html.duckduckgo.com/html/"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.post(url, data={"q": query}, headers=headers, timeout=10)
        res.raise_for_status()
        
        soup = BeautifulSoup(res.text, "html.parser")
        results = []
        for result in soup.find_all("a", class_="result__snippet")[:5]:
            results.append(result.get_text(strip=True))
            
        if not results:
            return "没有搜索到相关结果。"
        return "\n\n".join(results)
    except Exception as e:
        return f"搜索失败: {str(e)}"

@tool
def web_fetch(url: str) -> str:
    """抓取指定 URL 的网页内容，并提取纯文本。"""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()
        
        soup = BeautifulSoup(res.text, "html.parser")
        # 移除 script 和 style 标签
        for script in soup(["script", "style"]):
            script.extract()
            
        text = soup.get_text(separator="\n", strip=True)
        # 限制返回长度
        if len(text) > 3000:
            text = text[:3000] + "\n\n... (内容过长，已截断)"
        return text
    except Exception as e:
        return f"抓取网页失败: {str(e)}"