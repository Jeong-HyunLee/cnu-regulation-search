"""
Collect CNU university regulations from law.go.kr Open API.

Requires API key (OC parameter) from https://open.law.go.kr
"""

import json
import os
import re
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from pathlib import Path

from .config import get_text_dir

SEARCH_URL = "https://www.law.go.kr/DRF/lawSearch.do"
DETAIL_URL = "https://www.law.go.kr/DRF/lawService.do"

SESSION = requests.Session()
SESSION.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=5, status_forcelist=(502, 503, 504))))
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
})


def search_regulations(oc, query="충남대학교", page=1, display=100):
    """Search for CNU regulations on law.go.kr."""
    params = {
        "OC": oc,
        "target": "school",
        "type": "JSON",
        "query": query,
        "display": display,
        "page": page,
    }
    resp = SESSION.get(SEARCH_URL, params=params, timeout=30)
    resp.raise_for_status()

    try:
        data = resp.json()
    except json.JSONDecodeError:
        print(f"  [error] Non-JSON response: {resp.text[:200]}")
        return None, 0

    if isinstance(data, dict):
        inner = data.get("AdmRulSearch", data)
        total = int(inner.get("totalCnt", 0))
        items = inner.get("admrul", inner.get("school", []))
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            items = []
        return items, total
    return [], 0


def get_regulation_detail(oc, reg_id):
    """Get full text of a regulation by ID."""
    params = {
        "OC": oc,
        "target": "school",
        "type": "JSON",
        "ID": reg_id,
    }
    resp = SESSION.get(DETAIL_URL, params=params, timeout=30)
    resp.raise_for_status()

    try:
        data = resp.json()
    except json.JSONDecodeError:
        print(f"  [error] Non-JSON detail response for ID {reg_id}: {resp.text[:200]}")
        return None

    return data


def extract_articles(detail):
    """Extract article text from regulation detail response."""
    if not detail:
        return ""

    svc = detail.get("AdmRulService", detail)
    parts = []

    articles = svc.get("조문내용", [])
    if isinstance(articles, str):
        articles = [articles]
    if isinstance(articles, dict):
        articles = [articles]
    for art in articles:
        if isinstance(art, str) and art.strip():
            parts.append(art.strip())
        elif isinstance(art, dict):
            content = art.get("조문내용", "")
            if content:
                parts.append(str(content).strip())

    addenda = svc.get("부칙", {})
    if isinstance(addenda, dict):
        addenda = [addenda]
    if isinstance(addenda, list):
        for add in addenda:
            if isinstance(add, dict):
                content = add.get("부칙내용", "")
                if content:
                    parts.append(f"부칙\n{content}")

    text = "\n\n".join(parts)
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)

    return text.strip()


def run(oc=None, data_dir=None):
    """Collect university regulations. Returns count of collected texts."""
    oc = oc or os.environ.get("LAW_GO_KR_OC")
    if not oc:
        print("Error: API key required.")
        print("Provide via --oc argument or LAW_GO_KR_OC environment variable.")
        print("")
        print("To get an API key:")
        print("1. Register at https://open.law.go.kr")
        print("2. Apply for Open API usage")
        print("3. OC = your registered email ID")
        return 0

    if data_dir is not None:
        text_dir = Path(data_dir) / "texts"
        text_dir.mkdir(parents=True, exist_ok=True)
    else:
        text_dir = get_text_dir()

    print("Searching law.go.kr for 충남대학교 regulations...")
    all_items = []
    page = 1
    while True:
        items, total = search_regulations(oc, page=page)
        if items is None:
            print("API error. Check your OC key and IP registration.")
            return 0
        all_items.extend(items)
        print(f"  Page {page}: {len(items)} items (total: {total})")
        if len(all_items) >= total or not items:
            break
        page += 1
        time.sleep(1)

    print(f"\nFound {len(all_items)} regulations. Fetching full texts...\n")

    collected = 0
    for item in all_items:
        reg_id = item.get("행정규칙일련번호", "")
        # law.go.kr marks the search word in the name with <strong> tags
        name = re.sub(r"<[^>]+>", "", str(item.get("행정규칙명") or f"unknown_{reg_id}")).strip()
        prom_date = item.get("발령일자", "")
        reg_type = item.get("행정규칙종류", "")

        print(f"[{reg_id}] {name} ({reg_type}, {prom_date})")

        try:
            detail = get_regulation_detail(oc, reg_id)
            text = extract_articles(detail)

            if text and len(text) > 50:
                slug = re.sub(r'[\\/:*?"<>|\s]', '_', name)[:80]
                txt_path = text_dir / f"univ_{slug}_{reg_id}.txt"

                metadata = (
                    f"SOURCE: 충남대학교\n"
                    f"NAME: {name}\n"
                    f"TYPE: {reg_type}\n"
                    f"PROMULGATION_DATE: {prom_date}\n"
                    f"LAW_GO_KR_ID: {reg_id}\n"
                    f"{'='*60}\n\n"
                )
                txt_path.write_text(metadata + text, encoding='utf-8')
                collected += 1
                print(f"  [indexed] {txt_path.name} ({len(text)} chars)")
            else:
                print(f"  [skip] No/short text ({len(text) if text else 0} chars)")

            time.sleep(0.5)

        except Exception as e:
            print(f"  [error] {e}")

    print(f"\nDone. Collected {collected} university regulation texts.")
    return collected


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Collect CNU regulations from law.go.kr")
    parser.add_argument("--oc", help="API key (OC parameter)")
    args = parser.parse_args()
    run(oc=args.oc)


if __name__ == "__main__":
    main()
