"""取得真實財經新聞並儲存為 data/raw/news.json"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_OUTPUT = Path("data/raw/news.json")
NEWS_API_ENDPOINT = "https://newsapi.org/v2/everything"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="抓取真實財經新聞並寫入 data/raw/news.json")
    parser.add_argument(
        "--api-key",
        type=str,
        default=os.getenv("NEWSAPI_KEY"),
        help="NewsAPI API key，預設讀取環境變數 NEWSAPI_KEY",
    )
    parser.add_argument(
        "--query",
        type=str,
        default="(銀行 OR 理財 OR 金融 OR 財經) AND (台灣 OR 台股 OR 新聞)",
        help="查詢字串（NewsAPI everything 參數）",
    )
    parser.add_argument(
        "--language",
        type=str,
        default="zh",
        help="新聞語言（預設 zh）",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=30,
        help="每次抓取的篇數（NewsAPI 限制最多 100）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="輸出檔案路徑",
    )
    return parser.parse_args()


def fetch_articles(api_key: str, query: str, language: str, page_size: int) -> List[Dict[str, Any]]:
    params = {
        "apiKey": api_key,
        "q": query,
        "language": language,
        "sortBy": "publishedAt",
        "pageSize": page_size,
    }

    resp = requests.get(NEWS_API_ENDPOINT, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    if data.get("status") != "ok":
        raise RuntimeError(f"NewsAPI 回傳錯誤: {data}")

    return data.get("articles", [])


def normalize_timestamp(ts: str | None) -> str:
    if not ts:
        return datetime.now(timezone.utc).isoformat()
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        dt = datetime.now(timezone.utc)
    return dt.isoformat()


def transform_articles(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    transformed = []
    for idx, article in enumerate(articles):
        content = article.get("content") or article.get("description") or ""
        transformed.append(
            {
                "doc_id": f"news_{idx:04d}",
                "title": article.get("title") or "無標題",
                "source": "news",
                "source_name": (article.get("source") or {}).get("name"),
                "url": article.get("url"),
                "content": content,
                "mentions": [],
                "created_at": normalize_timestamp(article.get("publishedAt")),
            }
        )
    return transformed


def main():
    args = parse_args()
    if not args.api_key:
        print("❌ 請提供 NewsAPI API key（參數 --api-key 或環境變數 NEWSAPI_KEY）")
        sys.exit(1)

    try:
        articles = fetch_articles(args.api_key, args.query, args.language, args.page_size)
    except Exception as exc:  # pragma: no cover - 呼叫外部 API 失敗
        print(f"❌ 取得新聞失敗: {exc}")
        sys.exit(1)

    transformed = transform_articles(articles)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(transformed, f, ensure_ascii=False, indent=2)

    print(f"✓ 已將 {len(transformed)} 篇新聞寫入 {args.output}")
    print("⚠️ 請遵守 NewsAPI 與該來源網站的版權與授權規範。")


if __name__ == "__main__":
    main()
