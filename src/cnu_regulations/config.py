"""
Data directory resolution for cnu-regulation-search.

Resolution order:
  1. CNU_REG_DATA_DIR environment variable
  2. ~/.cnu-regulations/

Subdirectories: texts/, pdfs/
Index file: index.db
"""

import os
from pathlib import Path

_DEFAULT_DIR_NAME = ".cnu-regulations"


def get_data_dir() -> Path:
    """Return the data directory, creating subdirectories if needed."""
    env = os.environ.get("CNU_REG_DATA_DIR")
    if env:
        data_dir = Path(env)
    else:
        data_dir = Path.home() / _DEFAULT_DIR_NAME

    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "texts").mkdir(exist_ok=True)
    (data_dir / "pdfs").mkdir(exist_ok=True)
    return data_dir


def get_text_dir() -> Path:
    return get_data_dir() / "texts"


def get_pdf_dir() -> Path:
    return get_data_dir() / "pdfs"


def get_db_path() -> Path:
    return get_data_dir() / "index.db"
