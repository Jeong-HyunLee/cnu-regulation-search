"""
Collect 산학협력단 regulations from iuc.cnu.ac.kr.
Downloads PDFs and extracts text.
"""

import re
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    print("pypdf not installed. Run: pip install pypdf")
    raise

from .config import get_pdf_dir, get_text_dir

BASE_URL = "https://iuc.cnu.ac.kr/iuc/etc/regulations-new1.do"

# Category structure: (category_name, srRuleCd1, subcategories)
# subcategories: list of (subcategory_name, srRuleCd2)
CATEGORIES = [
    ("산학협력단", "28190", [
        ("정관", "28198"),
        ("안전보건", "28199"),
        ("산학협력발전계획시행지침", "28200"),
        ("지식재산규정및지침", "28201"),
        ("연구과제심의위원회지침", "30572"),
        ("기업협력센터규정", "30599"),
        ("국제협력센터운영규정", "32429"),
    ]),
    ("연구비", "28191", [
        ("연구비관리지침", "28202"),
        ("국가연구개발사업혁신법", "28203"),
        ("연구시설장비비통합관리지침", "30625"),
        ("회계사무운영및위임지침", "32571"),
    ]),
    ("충남대학교", "28192", [
        ("전문연구인력운영지침", "28204"),
        ("계약학과등운영규정", "30614"),
        ("계약학과등운영지침", "30615"),
        ("가족회사운영지침", "30616"),
        ("기자재심의위원회규정", "32570"),
    ]),
    ("연구윤리", "28194", [
        ("연구윤리", "28205"),
        ("연구보안", "28206"),
        ("연구노트", "28207"),
        ("생명윤리위원회", "28208"),
        ("동물실험윤리위원회", "28209"),
    ]),
    ("기타", "28197", [
        ("기타", "28210"),
    ]),
]

SESSION = requests.Session()
SESSION.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=5, status_forcelist=(502, 503, 504))))
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
})


def fetch_regulation_page(cd1, cd2):
    """Fetch a regulation subcategory page and extract download links."""
    url = f"{BASE_URL}?mode=view-rule&srRuleCd1={cd1}&srRuleCd2={cd2}&srRuleCd={cd2}"
    resp = SESSION.get(url, timeout=30)
    resp.raise_for_status()

    # Extract download links: ?mode=download&articleNo=XXX&attachNo=XXX
    pattern = r'mode=download&amp;articleNo=(\d+)&amp;attachNo=(\d+)'
    matches = re.findall(pattern, resp.text)

    # Also extract filenames
    fname_pattern = r'filename["\s]*[:=]["\s]*([^"<>]+\.pdf)'
    fnames = re.findall(fname_pattern, resp.text, re.IGNORECASE)

    # Try alternate pattern for filenames in links
    if not fnames:
        fname_pattern2 = r'>([^<]*\.pdf)<'
        fnames = re.findall(fname_pattern2, resp.text, re.IGNORECASE)

    return matches, fnames


def download_pdf(article_no, attach_no, filename, category, subcategory, pdf_dir):
    """Download a single PDF."""
    url = f"{BASE_URL}?mode=download&articleNo={article_no}&attachNo={attach_no}"

    resp = SESSION.get(url, timeout=60)
    resp.raise_for_status()

    # Determine filename from Content-Disposition header first (most reliable)
    safe_name = None
    cd_header = resp.headers.get('Content-Disposition', '')
    if cd_header:
        # Try RFC 5987 encoded filename (filename*=UTF-8''...)
        match = re.search(r"filename\*=(?:UTF-8|utf-8)''(.+?)(?:;|$)", cd_header)
        if match:
            from urllib.parse import unquote
            safe_name = unquote(match.group(1))
        else:
            # Try regular filename
            match = re.search(r'filename="?([^";\n]+)"?', cd_header)
            if match:
                raw = match.group(1).strip()
                # Try decoding as UTF-8 first, then EUC-KR/CP949
                for enc in ['utf-8', 'euc-kr', 'cp949', 'latin-1']:
                    try:
                        safe_name = raw.encode('latin-1').decode(enc)
                        break
                    except (UnicodeDecodeError, UnicodeEncodeError):
                        continue
                if not safe_name:
                    safe_name = raw

    # Fallback to provided filename or article/attach IDs
    if not safe_name:
        safe_name = filename if filename else f"{article_no}_{attach_no}.pdf"

    safe_name = re.sub(r'[\\/:*?"<>|]', '_', safe_name)
    if not safe_name.endswith('.pdf'):
        safe_name += '.pdf'

    out_path = pdf_dir / safe_name
    # a revision posted under the same file name replaces the saved copy
    if out_path.exists() and (resp.content[:5] != b'%PDF-' or out_path.read_bytes() == resp.content):
        print(f"  [skip] {safe_name} (already exists)")
        return out_path

    # Verify we got a PDF
    if not resp.content[:5] == b'%PDF-':
        content_type = resp.headers.get('Content-Type', '')
        if 'pdf' not in content_type.lower():
            print(f"  [skip] {safe_name} -- not a PDF (Content-Type: {content_type})")
            return None

    out_path.write_bytes(resp.content)
    print(f"  [downloaded] {safe_name} ({len(resp.content)} bytes)")
    return out_path


def extract_text_from_pdf(pdf_path):
    """Extract text from a PDF file."""
    try:
        reader = PdfReader(str(pdf_path))
        text_parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
        return "\n\n".join(text_parts)
    except Exception as e:
        print(f"  [error] Failed to extract text from {pdf_path.name}: {e}")
        return ""


def run(data_dir=None):
    """Collect IUC regulations. If data_dir is None, uses config default."""
    if data_dir is not None:
        pdf_dir = Path(data_dir) / "pdfs"
        text_dir = Path(data_dir) / "texts"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        text_dir.mkdir(parents=True, exist_ok=True)
    else:
        pdf_dir = get_pdf_dir()
        text_dir = get_text_dir()

    collected = 0
    for cat_name, cd1, subcats in CATEGORIES:
        print(f"\n=== {cat_name} (cd1={cd1}) ===")
        for subcat_name, cd2 in subcats:
            print(f"\n  -- {subcat_name} (cd2={cd2})")
            try:
                matches, fnames = fetch_regulation_page(cd1, cd2)
                if not matches:
                    print(f"     No PDFs found")
                    continue

                for i, (article_no, attach_no) in enumerate(matches):
                    fname = fnames[i] if i < len(fnames) else None
                    try:
                        pdf_path = download_pdf(article_no, attach_no, fname, cat_name, subcat_name, pdf_dir)
                        if pdf_path and pdf_path.exists():
                            text = extract_text_from_pdf(pdf_path)
                            if text.strip():
                                slug = pdf_path.stem
                                txt_path = text_dir / f"iuc_{slug}.txt"
                                metadata = f"SOURCE: 산학협력단\nCATEGORY: {cat_name}\nSUBCATEGORY: {subcat_name}\nFILE: {pdf_path.name}\n{'='*60}\n\n"
                                txt_path.write_text(metadata + text, encoding='utf-8')
                                collected += 1
                                print(f"     [indexed] {txt_path.name}")
                            else:
                                print(f"     [empty] No text extracted from {pdf_path.name}")
                    except Exception as e:
                        print(f"     [error] {article_no}/{attach_no}: {e}")

                time.sleep(1)  # polite delay
            except Exception as e:
                print(f"     [error] Failed to fetch page: {e}")

    print(f"\n\nDone. Collected {collected} regulation texts.")
    return collected


def main():
    run()


if __name__ == "__main__":
    main()
