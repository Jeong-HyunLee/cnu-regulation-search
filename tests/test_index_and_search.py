"""Build an index from small sample texts and search it. No network."""
import json
import sys

import pytest

from cnu_regulations import build_index, search

SEP = "=" * 60
BODY = "제1조(목적) 이 규정은 연구비 집행에 필요한 사항을 정함을 목적으로 한다. " * 3


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    texts = tmp_path / "texts"
    texts.mkdir()
    (texts / "iuc_연구비관리지침.txt").write_text(
        f"SOURCE: 산학협력단\nCATEGORY: 연구비\nSUBCATEGORY: 연구비관리지침\nFILE: 연구비관리지침.pdf\n{SEP}\n\n{BODY}",
        encoding="utf-8")
    (texts / "univ_학칙_1.txt").write_text(
        f"SOURCE: 충남대학교\nNAME: 충남대학교 학칙\n{SEP}\n\n" + "제1조(목적) 이 학칙은 교육과 졸업에 관한 사항을 정한다. " * 3,
        encoding="utf-8")
    (texts / "law_혁신법_1.txt").write_text(
        f"SOURCE: 국가법령\nNAME: 국가연구개발혁신법\n{SEP}\n\n" + "제1조(목적) 이 법은 연구비 사용과 국가연구개발을 정한다. " * 3,
        encoding="utf-8")
    (texts / "iuc_빈문서.txt").write_text(f"SOURCE: 산학협력단\n{SEP}\n\n짧음", encoding="utf-8")
    monkeypatch.setenv("CNU_REG_DATA_DIR", str(tmp_path))
    return tmp_path


def test_metadata_and_body_are_separated():
    text = f"NAME: 학칙\nTYPE: 규정: 본칙\n{SEP}\n\n본문: 내용"
    assert build_index.parse_metadata(text) == {"NAME": "학칙", "TYPE": "규정: 본칙"}
    assert build_index.get_body(text) == "본문: 내용"


def test_index_skips_texts_that_are_too_short(data_dir):
    assert build_index.run() == 3


def test_index_can_be_rebuilt(data_dir):
    assert build_index.run() == 3
    assert build_index.run() == 3
    assert len(search.search("목적")) == 3


def test_search_finds_text_and_labels_sources(data_dir):
    build_index.run()
    assert {(row[0], row[1]) for row in search.search("연구비")} == {
        ("연구비관리지침.pdf", "산학협력단"), ("국가연구개발혁신법", "국가법령")}


def test_source_filter_and_limit(data_dir):
    build_index.run()
    assert [row[0] for row in search.search("목적", source="대학규정")] == ["충남대학교 학칙"]
    assert len(search.search("목적", limit=2)) == 2


def test_missing_index_returns_nothing(data_dir):
    assert search.search("연구비") == []


def test_full_text_is_read_by_file_name(data_dir):
    assert "연구비 집행" in search.read_full_text("iuc_연구비관리지침.txt")
    assert search.read_full_text("없는파일.txt") is None


def test_command_line_prints_json(data_dir, monkeypatch, capsys):
    build_index.run()
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["cnu-search", "-q", "학칙", "-s", "univ", "--json"])
    search.main()
    assert [row["name"] for row in json.loads(capsys.readouterr().out)] == ["충남대학교 학칙"]


def test_words_with_symbols_do_not_stop_the_search(data_dir):
    (data_dir / "texts" / "law_사용기준_2.txt").write_text(
        f"SOURCE: 국가법령\nNAME: R&D 사용기준\n{SEP}\n\n" + "제1조(목적) 이 R&D 사용기준은 G-LAMP 사업비 집행을 정한다. " * 3,
        encoding="utf-8")
    build_index.run()
    assert [row[0] for row in search.search("R&D 사용기준")] == ["R&D 사용기준"]
    assert [row[0] for row in search.search("G-LAMP")] == ["R&D 사용기준"]
    assert search.search("&") == []


def test_fts_syntax_still_works(data_dir):
    build_index.run()
    assert len(search.search("졸업에 OR 국가연구개발을")) == 2
    assert search.search('"연구비 집행에"')
