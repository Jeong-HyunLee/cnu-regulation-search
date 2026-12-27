"""
Search CNU regulations via SQLite FTS5 index.

Usage:
    cnu-search --query "연구비 집행" [--source univ|iuc|law|all] [--limit 10] [--json]
"""

import argparse
import json
import sqlite3
from pathlib import Path

from .config import get_db_path, get_text_dir


def search(query, source="all", limit=10, db_path=None):
    """Search the FTS5 index. Returns list of result tuples."""
    if db_path is None:
        db_path = get_db_path()

    if not db_path.exists():
        print(f"Error: Index not found at {db_path}")
        print("Run cnu-build-index first.")
        return []

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    where = "regulations MATCH ?" if source == "all" else "regulations MATCH ? AND source = ?"
    extra = () if source == "all" else (source,)
    sql = f"""
        SELECT name, source, category, subcategory,
               snippet(regulations, 4, '>>>', '<<<', '...', 64) as snippet,
               file_name,
               rank
        FROM regulations
        WHERE {where}
        ORDER BY rank
        LIMIT ?
    """

    # The query is tried as written, so FTS5 syntax (phrases, OR, prefix*) keeps
    # working. Text such as "R&D" or "G-LAMP" is not valid FTS5 syntax; it is
    # then searched again with every word quoted.
    try:
        cur.execute(sql, (query, *extra, limit))
        results = cur.fetchall()
    except sqlite3.OperationalError:
        quoted = " ".join('"%s"' % word.replace('"', '""') for word in query.split())
        results = []
        if quoted:
            cur.execute(sql, (quoted, *extra, limit))
            results = cur.fetchall()
    conn.close()
    return results


def read_full_text(file_name, data_dir=None):
    """Read the full text of a regulation by its filename."""
    if data_dir is not None:
        text_dir = Path(data_dir) / "texts"
    else:
        text_dir = get_text_dir()

    txt_path = text_dir / file_name
    if txt_path.exists():
        return txt_path.read_text(encoding='utf-8')
    return None


def print_results(results, query):
    if not results:
        print(f"No results for: {query}")
        return

    print(f"\n{'='*70}")
    print(f"Search: {query}")
    print(f"Results: {len(results)}")
    print(f"{'='*70}\n")

    for i, (name, source, category, subcategory, snippet, file_name, rank) in enumerate(results, 1):
        cat_label = f"{category}"
        if subcategory:
            cat_label += f" > {subcategory}"

        print(f"[{i}] {name}")
        print(f"    Source: {source} | Category: {cat_label}")
        print(f"    Snippet: {snippet}")
        print(f"    File: {file_name}")
        print()


def main():
    parser = argparse.ArgumentParser(description="Search CNU regulations")
    parser.add_argument("--query", "-q", required=True, help="Search query")
    parser.add_argument("--source", "-s",
                        choices=["univ", "iuc", "law", "all"],
                        default="all",
                        help="Source filter (univ=대학규정, iuc=산학협력단, law=국가법령)")
    parser.add_argument("--limit", "-l", type=int, default=10, help="Max results")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    # Map CLI source aliases to DB source labels
    source_map = {"univ": "대학규정", "iuc": "산학협력단", "law": "국가법령", "all": "all"}
    source = source_map.get(args.source, args.source)
    results = search(args.query, source, args.limit)

    if args.json:
        output = []
        for name, source, category, subcategory, snippet, file_name, rank in results:
            output.append({
                "name": name,
                "source": source,
                "category": category,
                "subcategory": subcategory,
                "snippet": snippet,
                "file_name": file_name,
            })
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print_results(results, args.query)


if __name__ == "__main__":
    main()
