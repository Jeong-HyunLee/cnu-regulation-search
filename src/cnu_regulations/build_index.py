"""
Build SQLite FTS5 index over collected CNU regulation texts.
"""

import sqlite3
from pathlib import Path

from .config import get_text_dir, get_db_path


def parse_metadata(text):
    """Extract metadata header from text file."""
    meta = {}
    lines = text.split('\n')
    for line in lines:
        if line.startswith('=' * 10):
            break
        if ':' in line:
            key, _, val = line.partition(':')
            meta[key.strip()] = val.strip()
    return meta


def get_body(text):
    """Get body text after metadata separator."""
    sep = '=' * 60
    if sep in text:
        return text.split(sep, 1)[1].strip()
    return text


def run(data_dir=None):
    """Build the FTS5 index. Returns count of indexed documents."""
    if data_dir is not None:
        text_dir = Path(data_dir) / "texts"
        db_path = Path(data_dir) / "index.db"
    else:
        text_dir = get_text_dir()
        db_path = get_db_path()

    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Remove old DB
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    # Create FTS5 table
    cur.execute("""
        CREATE VIRTUAL TABLE regulations USING fts5(
            name,
            source,
            category,
            subcategory,
            body,
            file_name,
            tokenize='unicode61'
        )
    """)

    # Also create a metadata table for non-FTS queries
    cur.execute("""
        CREATE TABLE reg_metadata (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            source TEXT,
            category TEXT,
            subcategory TEXT,
            file_name TEXT,
            body_length INTEGER
        )
    """)

    txt_files = sorted(text_dir.glob("*.txt"))
    indexed = 0

    for txt_path in txt_files:
        try:
            text = txt_path.read_text(encoding='utf-8')
            meta = parse_metadata(text)
            body = get_body(text)

            if not body or len(body) < 50:
                print(f"[skip] {txt_path.name} -- too short ({len(body)} chars)")
                continue

            source = meta.get('SOURCE', 'unknown')
            category = meta.get('CATEGORY', meta.get('SECTION', ''))
            subcategory = meta.get('SUBCATEGORY', '')
            name = meta.get('NAME', meta.get('FILE', txt_path.stem))

            # Normalize source labels
            if 'iuc' in txt_path.name or '산학협력단' in source:
                source = '산학협력단'
            elif 'univ' in txt_path.name:
                source = '대학규정'
            elif 'law_' in txt_path.name or '국가법령' in source:
                source = '국가법령'
            elif 'agency_' in txt_path.name:
                source = '기관지침'

            # Store filename only (not absolute path) for portability
            file_name = txt_path.name

            cur.execute(
                "INSERT INTO regulations (name, source, category, subcategory, body, file_name) VALUES (?, ?, ?, ?, ?, ?)",
                (name, source, category, subcategory, body, file_name)
            )
            cur.execute(
                "INSERT INTO reg_metadata (name, source, category, subcategory, file_name, body_length) VALUES (?, ?, ?, ?, ?, ?)",
                (name, source, category, subcategory, file_name, len(body))
            )
            indexed += 1
            print(f"[indexed] {txt_path.name} ({len(body)} chars)")

        except Exception as e:
            print(f"[error] {txt_path.name}: {e}")

    conn.commit()

    # Print summary
    cur.execute("SELECT source, COUNT(*) FROM reg_metadata GROUP BY source")
    counts = cur.fetchall()
    print(f"\nDone. Indexed {indexed} regulations.")
    for source, count in counts:
        print(f"  {source}: {count}")

    conn.close()
    return indexed


def main():
    run()


if __name__ == "__main__":
    main()
