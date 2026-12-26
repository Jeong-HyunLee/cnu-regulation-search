"""Check how the collectors read web answers, with fake answers instead of the network."""
from cnu_regulations import collect_iuc, collect_univ


class FakeResponse:
    def __init__(self, text="", content=b"", headers=None):
        self.text, self.content, self.headers = text, content, headers or {}

    def raise_for_status(self):
        pass


def test_iuc_page_gives_download_ids_and_names(monkeypatch):
    page = '<a href="?mode=download&amp;articleNo=11&amp;attachNo=22">연구비관리지침.pdf</a>'
    monkeypatch.setattr(collect_iuc.SESSION, "get", lambda *a, **k: FakeResponse(text=page))
    assert collect_iuc.fetch_regulation_page("1", "2") == ([("11", "22")], ["연구비관리지침.pdf"])


def test_iuc_download_uses_the_server_file_name(monkeypatch, tmp_path):
    header = {"Content-Disposition": "attachment; filename*=UTF-8''%EC%A7%80%EC%B9%A8.pdf"}
    monkeypatch.setattr(collect_iuc.SESSION, "get", lambda *a, **k: FakeResponse(content=b"%PDF-1.7", headers=header))
    path = collect_iuc.download_pdf("1", "2", None, "연구비", "지침", tmp_path)
    assert path == tmp_path / "지침.pdf"
    assert path.read_bytes() == b"%PDF-1.7"


def test_iuc_download_refuses_an_error_page(monkeypatch, tmp_path):
    answer = FakeResponse(content=b"<html>", headers={"Content-Type": "text/html"})
    monkeypatch.setattr(collect_iuc.SESSION, "get", lambda *a, **k: answer)
    assert collect_iuc.download_pdf("1", "2", "지침.pdf", "연구비", "지침", tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_univ_articles_are_joined_and_cleaned():
    detail = {"AdmRulService": {"조문내용": ["제1조(목적)<br/>학칙 &amp; 규정", {"조문내용": "<b>제2조</b>"}],
                                "부칙": {"부칙내용": "이 학칙은 공포한 날부터 시행한다."}}}
    assert collect_univ.extract_articles(detail) == (
        "제1조(목적)\n학칙 & 규정\n\n제2조\n\n부칙\n이 학칙은 공포한 날부터 시행한다.")
    assert collect_univ.extract_articles(None) == ""


def test_univ_without_a_key_collects_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("LAW_GO_KR_OC", raising=False)
    assert collect_univ.run(data_dir=tmp_path) == 0
