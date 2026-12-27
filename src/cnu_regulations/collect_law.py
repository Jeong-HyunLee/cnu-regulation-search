"""
Collect national laws and administrative rules from law.go.kr Open API.

Targets:
  - 국가연구개발혁신법 + 시행령 (target=law)
  - 국가연구개발사업 연구개발비 사용기준 (target=admrul)
  - Agency-specific administrative rules (target=admrul)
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

# Laws and decrees to collect (target=law)
LAW_QUERIES = [
    ("국가연구개발혁신법", "법률"),
    ("국가연구개발혁신법 시행령", "대통령령"),
]

# Administrative rules to collect (target=admrul)
ADMRUL_QUERIES = [
    # 과기정통부
    "국가연구개발사업 연구개발비 사용 기준",
    "국가연구개발사업의 관리 등에 관한 규정",
    # 한국연구재단 / 과기정통부
    "학술진흥 및 학제간 연구지원사업 처리규정",
    "기초연구사업 처리규정",
    "이공분야 학술연구지원사업 처리규정",
    # 산업부
    "산업기술혁신사업 공통 운영요령",
    # 기상청
    "기상업무에 관한 연구개발사업 처리규정",
    # 국가유산청 (구 문화재청)
    "국가유산 학술연구",
    "문화재 보수정비 및 손상방지를 위한 연구",
]


# Texts that the searches above miss: each is looked up by its exact name (add your own)
EXTRA = [
    ("law", "고등교육법 시행령"),
    ("law", "공무원 여비 규정"),
    ("law", "국가연구개발혁신법 시행규칙"),
    ("admrul", "과학기술정보통신부 과학기술분야 연구개발사업처리규정"),
    ("admrul", "과학기술정보통신부 소관 과학기술 분야 연구개발사업 보안관리지침"),
    ("admrul", "기상청 소관 연구개발사업 처리규정"),
    ("admrul", "국가유산청 소관 국가유산 연구개발사업 관리규정"),
    ("admrul", "환경기술개발사업 운영규정"),
    ("admrul", "에너지기술개발사업 공통 운영요령"),
    ("admrul", "국가연구개발 시설ㆍ장비의 관리 등에 관한 표준지침"),
    ("admrul", "국가연구개발정보처리기준"),
    ("admrul", "국가연구개발사업 보안대책"),
]


def clean_html(text):
    """Remove HTML tags and entities."""
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    return text.strip()


def search_law(oc, query, target="law", display=20):
    """Search law.go.kr for laws or admin rules."""
    params = {
        "OC": oc, "target": target, "type": "JSON",
        "query": query, "display": display, "page": 1,
    }
    resp = SESSION.get(SEARCH_URL, params=params, timeout=30)
    resp.raise_for_status()
    try:
        data = resp.json()
    except json.JSONDecodeError:
        print(f"  [error] Non-JSON response for '{query}'")
        return []

    if target == "law":
        inner = data.get("LawSearch", data)
        items = inner.get("law", [])
    else:
        inner = data.get("AdmRulSearch", data)
        items = inner.get("admrul", [])

    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        items = []
    return items


def get_law_detail(oc, mst):
    """Get full text of a law by MST (법령일련번호)."""
    params = {"OC": oc, "target": "law", "type": "JSON", "MST": mst}
    resp = SESSION.get(DETAIL_URL, params=params, timeout=30)
    resp.raise_for_status()
    try:
        return resp.json()
    except json.JSONDecodeError:
        print(f"  [error] Non-JSON detail for MST {mst}")
        return None


def get_admrul_detail(oc, reg_id):
    """Get full text of an administrative rule by ID."""
    params = {"OC": oc, "target": "admrul", "type": "JSON", "ID": reg_id}
    resp = SESSION.get(DETAIL_URL, params=params, timeout=30)
    resp.raise_for_status()
    try:
        return resp.json()
    except json.JSONDecodeError:
        print(f"  [error] Non-JSON detail for ID {reg_id}")
        return None


def extract_law_text(detail):
    """Extract article text from law detail (target=law)."""
    if not detail:
        return ""
    law = detail.get("법령", detail)
    parts = []

    articles = law.get("조문", {}).get("조문단위", [])
    if isinstance(articles, dict):
        articles = [articles]
    for art in articles:
        if isinstance(art, dict):
            content = art.get("조문내용", "")
            if content:
                parts.append(content.strip())

    addenda = law.get("부칙", {}).get("부칙단위", [])
    if isinstance(addenda, dict):
        addenda = [addenda]
    for add in addenda:
        if isinstance(add, dict):
            content = add.get("부칙내용", "")
            if content:
                parts.append(f"부칙\n{content}")

    return clean_html("\n\n".join(parts))


def extract_admrul_text(detail):
    """Extract article text from administrative rule detail (target=admrul)."""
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

    return clean_html("\n\n".join(parts))


def save_text(name, source_label, category, text, reg_id, prom_date, reg_type, text_dir):
    """Save regulation text to file."""
    slug = re.sub(r'[\\/:*?"<>|\s]', '_', name)[:80]
    prefix = "law"
    txt_path = text_dir / f"{prefix}_{slug}_{reg_id}.txt"

    metadata = (
        f"SOURCE: {source_label}\n"
        f"NAME: {name}\n"
        f"TYPE: {reg_type}\n"
        f"CATEGORY: {category}\n"
        f"PROMULGATION_DATE: {prom_date}\n"
        f"LAW_GO_KR_ID: {reg_id}\n"
        f"{'='*60}\n\n"
    )
    txt_path.write_text(metadata + text, encoding='utf-8')
    return txt_path


def collect_extra(oc, text_dir):
    """Follow the EXTRA texts by exact name. Returns how many are now current in text_dir."""
    found = 0
    squash = lambda value: re.sub(r"\s", "", str(value))
    for target, wanted in EXTRA:
        name_key, id_key = (("법령명한글", "법령일련번호") if target == "law"
                            else ("행정규칙명", "행정규칙일련번호"))
        items = [item for item in search_law(oc, wanted, target=target, display=50)
                 if squash(item.get(name_key, "")) == squash(wanted)
                 and (target == "law" or item.get("현행연혁구분") == "현행")]
        if not items:
            print(f"  [not found] {wanted}")
            continue
        item = max(items, key=lambda i: str(i.get("공포일자") or i.get("발령일자") or ""))
        reg_id = str(item.get(id_key, ""))
        if list(text_dir.glob(f"law_*_{reg_id}.txt")):
            print(f"  [current] {wanted} ({reg_id})")
            found += 1
            continue
        if target == "law":
            text = extract_law_text(get_law_detail(oc, reg_id))
            reg_type = category = item.get("법령구분명", "")
            prom_date = item.get("공포일자", "")
        else:
            text = extract_admrul_text(get_admrul_detail(oc, reg_id))
            reg_type, category = item.get("행정규칙종류", ""), item.get("소관부처명", "")
            prom_date = item.get("발령일자", "")
        if not text or len(text) <= 50:
            print(f"  [skip] {wanted}: no text")
            continue
        path = save_text(wanted, "국가법령", category, text, reg_id, prom_date, reg_type, text_dir)
        print(f"    [indexed] {path.name} ({len(text)} chars)")
        found += 1
        time.sleep(0.5)
    return found


def run(oc=None, data_dir=None):
    """Collect national laws/rules. Returns count of collected texts."""
    oc = oc or os.environ.get("LAW_GO_KR_OC")
    if not oc:
        print("Error: API key required. Provide via --oc or LAW_GO_KR_OC env var.")
        return 0

    if data_dir is not None:
        text_dir = Path(data_dir) / "texts"
        text_dir.mkdir(parents=True, exist_ok=True)
    else:
        text_dir = get_text_dir()

    collected = 0

    # --- Collect laws (법률, 시행령) ---
    print("=== Collecting laws (법률/시행령) ===\n")
    for query, expected_type in LAW_QUERIES:
        print(f"Searching: {query} ({expected_type})")
        items = search_law(oc, query, target="law")
        for item in items:
            name = item.get("법령명한글", "")
            law_type = item.get("법령구분명", "")
            mst = item.get("법령일련번호", "")
            prom_date = item.get("공포일자", "")
            agency = item.get("소관부처명", "")

            if expected_type and law_type != expected_type:
                continue
            if "연구개발" not in name and "혁신법" not in name:
                continue

            print(f"  [{mst}] {name} ({law_type}, {agency}, {prom_date})")
            detail = get_law_detail(oc, mst)
            text = extract_law_text(detail)

            if text and len(text) > 50:
                path = save_text(name, "국가법령", law_type, text, mst, prom_date, law_type, text_dir)
                collected += 1
                print(f"    [indexed] {path.name} ({len(text)} chars)")
            else:
                print(f"    [skip] No/short text ({len(text) if text else 0} chars)")

            time.sleep(0.5)

    # --- Collect administrative rules (고시, 훈령 등) ---
    print("\n=== Collecting administrative rules (고시/훈령) ===\n")
    seen_ids = set()
    for query in ADMRUL_QUERIES:
        print(f"Searching: {query}")
        items = search_law(oc, query, target="admrul")
        if not items:
            print(f"  [none] No results")
            continue

        for item in items:
            name = item.get("행정규칙명", "")
            reg_type = item.get("행정규칙종류", "")
            reg_id = item.get("행정규칙일련번호", "")
            prom_date = item.get("발령일자", "")
            agency = item.get("소관부처명", "")
            status = item.get("현행연혁구분", "")

            if status != "현행":
                continue
            if reg_id in seen_ids:
                continue
            seen_ids.add(reg_id)

            print(f"  [{reg_id}] {name} ({reg_type}, {agency}, {prom_date})")
            detail = get_admrul_detail(oc, reg_id)
            text = extract_admrul_text(detail)

            if text and len(text) > 50:
                category = agency
                path = save_text(name, "국가법령", category, text, reg_id, prom_date, reg_type, text_dir)
                collected += 1
                print(f"    [indexed] {path.name} ({len(text)} chars)")
            else:
                print(f"    [skip] No/short text ({len(text) if text else 0} chars)")

            time.sleep(0.5)

    print("\n=== Collecting the texts that are followed by exact name ===\n")
    collected += collect_extra(oc, text_dir)

    print(f"\nDone. Collected {collected} national laws/rules.")
    return collected


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Collect national laws from law.go.kr")
    parser.add_argument("--oc", help="API key (OC parameter)")
    args = parser.parse_args()
    run(oc=args.oc)


if __name__ == "__main__":
    main()
