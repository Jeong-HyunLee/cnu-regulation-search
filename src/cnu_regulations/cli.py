"""
Unified collect CLI entry point.

Usage:
    cnu-collect --source iuc|univ|law|all [--oc API_KEY]
"""

import argparse
import sys


def collect_main():
    parser = argparse.ArgumentParser(
        description="Collect CNU regulations from various sources"
    )
    parser.add_argument(
        "--source", "-s",
        choices=["iuc", "univ", "law", "all"],
        default="all",
        help="Source to collect (default: all)"
    )
    parser.add_argument(
        "--oc",
        help="law.go.kr API key (for univ/law sources). "
             "Also reads LAW_GO_KR_OC env var."
    )
    args = parser.parse_args()

    sources = [args.source] if args.source != "all" else ["iuc", "univ", "law"]

    for source in sources:
        if source == "iuc":
            from .collect_iuc import run as run_iuc
            print("\n" + "=" * 60)
            print("Collecting 산학협력단 regulations (iuc.cnu.ac.kr)")
            print("=" * 60)
            run_iuc()

        elif source == "univ":
            from .collect_univ import run as run_univ
            print("\n" + "=" * 60)
            print("Collecting 대학규정 (law.go.kr)")
            print("=" * 60)
            run_univ(oc=args.oc)

        elif source == "law":
            from .collect_law import run as run_law
            print("\n" + "=" * 60)
            print("Collecting 국가법령 (law.go.kr)")
            print("=" * 60)
            run_law(oc=args.oc)

    print("\nCollection complete. Run cnu-build-index to rebuild the search index.")


if __name__ == "__main__":
    collect_main()
