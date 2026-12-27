"""The periodic update and the replacement of a revised 산학협력단 file, without the network."""
import pytest

from cnu_regulations import collect_iuc, collect_law, collect_univ, update

from test_collectors import FakeResponse


def rule(text_dir, number, date, body):
    path = text_dir / f"univ_rule_{number}.txt"
    header = f"SOURCE: 충남대학교\nNAME: 연구 규정\nPROMULGATION_DATE: {date}\nLAW_GO_KR_ID: {number}\n{'=' * 60}\n\n"
    path.write_text(header + body, encoding="utf-8")


def test_new_edition_replaces_the_old_one(monkeypatch, tmp_path):
    (tmp_path / "texts").mkdir()
    rule(tmp_path / "texts", 100, "20250101", "제1조 옛 내용 " * 10)

    def univ(oc, data_dir):
        rule(data_dir / "texts", 200, "20260101", "제1조 새 내용 " * 10)
        return 1

    monkeypatch.setattr(collect_iuc, "run", lambda data_dir: 3)
    monkeypatch.setattr(collect_univ, "run", univ)
    monkeypatch.setattr(collect_law, "run", lambda oc, data_dir: 2)
    report = update.run(oc="key", data_dir=tmp_path)
    assert report["added"] == ["univ_rule_200.txt"]
    assert report["removed"] == ["univ_rule_100.txt"]
    assert report["problems"] == []
    assert (tmp_path / "texts-superseded" / "univ_rule_100.txt").exists()


def test_failed_and_shrunk_sources_are_reported_without_the_key(monkeypatch, tmp_path):
    (tmp_path / "update-state.json").write_text('{"iuc": 20}', encoding="utf-8")

    def broken(oc, data_dir):
        raise TimeoutError("https://example.invalid/?OC=secret-key")

    monkeypatch.setattr(collect_iuc, "run", lambda data_dir: 3)
    monkeypatch.setattr(collect_univ, "run", broken)
    monkeypatch.setattr(collect_law, "run", lambda oc, data_dir: 0)
    report = update.run(oc="secret-key", data_dir=tmp_path)
    assert report["problems"] == [
        "iuc: 3 texts, 20 last time", "univ: failed (TimeoutError)", "law: collected nothing"]
    assert "secret-key" not in str(report)


def test_followed_text_is_fetched_once_and_still_counted(monkeypatch, tmp_path):
    item = {"법령명한글": "공무원 여비 규정", "법령일련번호": "300", "법령구분명": "대통령령", "공포일자": "20260101"}
    monkeypatch.setattr(collect_law, "EXTRA", [("law", "공무원 여비 규정")])
    monkeypatch.setattr(collect_law, "search_law", lambda *a, **k: [item])
    monkeypatch.setattr(collect_law, "get_law_detail", lambda *a: {"법령": {"조문": {"조문단위": {"조문내용": "제1조 여비 " * 20}}}})
    monkeypatch.setattr(collect_law.time, "sleep", lambda seconds: None)
    assert collect_law.collect_extra("key", tmp_path) == 1
    monkeypatch.setattr(collect_law, "get_law_detail", lambda *a: pytest.fail("fetched again"))
    assert collect_law.collect_extra("key", tmp_path) == 1


def test_revised_iuc_file_under_the_same_name_is_replaced(monkeypatch, tmp_path):
    (tmp_path / "지침.pdf").write_bytes(b"%PDF-1.7 old")
    header = {"Content-Disposition": "attachment; filename*=UTF-8''%EC%A7%80%EC%B9%A8.pdf"}
    answer = FakeResponse(content=b"%PDF-1.7 new", headers=header)
    monkeypatch.setattr(collect_iuc.SESSION, "get", lambda *a, **k: answer)
    path = collect_iuc.download_pdf("1", "2", None, "연구비", "지침", tmp_path)
    assert path.read_bytes() == b"%PDF-1.7 new"
